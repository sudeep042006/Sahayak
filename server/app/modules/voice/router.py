"""HTTP routes for dual-mode agentic voice calls and GPS reverse geocoding."""

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.modules.voice import controller
from app.modules.voice.schema import (
    VoiceGreetIn,
    VoiceLocationIn,
    VoiceTurnJsonIn,
    VoiceTurnOut,
)

router = APIRouter(prefix="/api/voice", tags=["voice"])


@router.post("/greet", response_model=VoiceTurnOut)
async def voice_greet(
    payload: VoiceGreetIn, db: Session = Depends(get_db)
) -> VoiceTurnOut:
    """Return opening agentic voice greeting when a call connects."""
    return await controller.handle_voice_greet(
        db,
        session_id=payload.session_id,
        elder_id=payload.elder_id,
        language=payload.language,
    )


@router.post("/turn", response_model=VoiceTurnOut)
async def voice_turn(request: Request, db: Session = Depends(get_db)) -> VoiceTurnOut:
    """Handle JSON {transcript, language, elder_id, session_id} or multipart audio upload."""
    content_type = (request.headers.get("content-type") or "").lower()

    if "multipart/form-data" in content_type or "application/x-www-form-urlencoded" in content_type:
        form = await request.form()
        raw_elder_id = form.get("elder_id", 1)
        try:
            elder_id = int(raw_elder_id)
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="elder_id must be an integer.",
            ) from exc

        language = str(form.get("language") or "mr-IN")
        transcript_val = form.get("transcript")
        transcript = str(transcript_val) if transcript_val is not None else None
        session_val = form.get("session_id")
        session_id = str(session_val) if session_val is not None else None

        audio_field = form.get("audio") or form.get("file")
        audio_bytes: bytes | None = None
        audio_filename: str | None = None
        audio_content_type: str | None = None
        if isinstance(audio_field, UploadFile) or hasattr(audio_field, "read"):
            audio_bytes = await audio_field.read()
            audio_filename = getattr(audio_field, "filename", None)
            audio_content_type = getattr(audio_field, "content_type", None)

        return await controller.handle_voice_turn(
            db,
            elder_id=elder_id,
            language=language,
            transcript=transcript,
            session_id=session_id,
            audio_bytes=audio_bytes,
            audio_filename=audio_filename,
            audio_content_type=audio_content_type,
        )

    try:
        raw_json = await request.json()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload.",
        ) from exc

    payload = VoiceTurnJsonIn.model_validate(raw_json)
    return await controller.handle_voice_turn(
        db,
        elder_id=payload.elder_id,
        language=payload.language,
        transcript=payload.transcript,
        session_id=payload.session_id,
    )


@router.post("/location", response_model=VoiceTurnOut)
async def voice_location(
    payload: VoiceLocationIn, db: Session = Depends(get_db)
) -> VoiceTurnOut:
    """Receive GPS coords during Step 4 and return reverse-geocoded confirmation prompt."""
    return await controller.handle_voice_location(
        db,
        session_id=payload.session_id,
        elder_id=payload.elder_id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        language=payload.language,
    )
