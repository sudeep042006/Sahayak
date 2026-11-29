"""Small scoped WebSocket hub for live UI events.

Connections declare the scopes they are allowed to see. Events are delivered only
to connections with a matching scope, so a pharmacy workspace never receives a
customer conversation event and vice versa.
"""

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter(tags=["realtime"])

SCOPE_KEYS = ("pharmacy_id", "conversation_id", "order_id", "elder_id", "role")


class _Client:
    def __init__(self, socket: WebSocket, scopes: dict[str, str]):
        self.socket = socket
        self.scopes = scopes


class Hub:
    def __init__(self) -> None:
        self._clients: set[_Client] = set()

    async def register(self, socket: WebSocket, scopes: dict[str, str]) -> _Client:
        await socket.accept()
        client = _Client(socket, {key: value for key, value in scopes.items() if key in SCOPE_KEYS and value})
        self._clients.add(client)
        await socket.send_json({"type": "realtime.connected", "scopes": client.scopes, "at": self._timestamp()})
        return client

    def unregister(self, client: _Client) -> None:
        self._clients.discard(client)

    @staticmethod
    def _timestamp() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _matches(client: _Client, event: dict[str, Any]) -> bool:
        scopes = event.get("scopes") or {}
        if scopes.get("role") and client.scopes.get("role") != str(scopes["role"]):
            return False
        for key in ("pharmacy_id", "conversation_id", "order_id", "elder_id"):
            if scopes.get(key) is not None and str(scopes[key]) == client.scopes.get(key):
                return True
        return False

    async def publish(self, event_type: str, payload: dict[str, Any] | None = None, **scopes: Any) -> None:
        """Broadcast an event. Silently drops dead sockets."""
        if not self._clients:
            return
        message = {
            "type": event_type,
            "payload": payload or {},
            "scopes": {key: str(value) for key, value in scopes.items() if value is not None},
            "at": self._timestamp(),
        }
        stale: list[_Client] = []
        for client in list(self._clients):
            if not self._matches(client, message):
                continue
            try:
                from app.config.database import SessionLocal
                from app.modules.workspace.session import current
                with SessionLocal() as db:
                    authorized = current(client.socket, db) is not None
                if not authorized:
                    await client.socket.close(code=1008)
                    stale.append(client)
                    continue
                await client.socket.send_json(message)
            except Exception:
                stale.append(client)
        for client in stale:
            self.unregister(client)

    def snapshot(self) -> dict[str, int]:
        return {"clients": len(self._clients)}


hub = Hub()


@router.websocket("/ws")
async def websocket_events(
    socket: WebSocket,
    role: str | None = None,
    pharmacy_id: str | None = None,
    conversation_id: str | None = None,
    order_id: str | None = None,
    elder_id: str | None = None,
) -> None:
    """Subscribe to scoped events for one workspace or conversation."""
    from app.config.database import SessionLocal
    from app.modules.workspace.session import current
    with SessionLocal() as db:
        session=current(socket,db)
        if not session:
            await socket.close(code=1008)
            return
        owner=str(session.profile_id)
        customer=session.role=="USER"
        if (pharmacy_id and (customer or pharmacy_id!=owner)) or (elder_id and (not customer or elder_id!=owner)):
            await socket.close(code=1008)
            return
    scopes = {
        "role": "CUSTOMER" if customer else "PHARMACIST",
        "pharmacy_id": None if customer else owner,
        "elder_id": owner if customer else None,
    }
    client = await hub.register(socket, scopes)
    try:
        while True:
            await socket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        hub.unregister(client)


@router.get("/api/realtime/status")
def realtime_status() -> dict[str, object]:
    """Expose the transport status for the frontend health banner."""
    return {"transport": "websocket", **hub.snapshot()}
