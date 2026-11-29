// Record a single speech turn and release the microphone before playing the reply.
function pickMimeType() {
  if (typeof MediaRecorder === 'undefined' || typeof MediaRecorder.isTypeSupported !== 'function') return ''
  const candidates = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']
  return candidates.find(type => MediaRecorder.isTypeSupported(type)) || ''
}

export async function captureTurn(call, isCurrent, setPhase, onReply, onError){
  let stream, context, frame, recorder
  function release(){
    cancelAnimationFrame(frame)
    if(recorder?.state==='recording')recorder.stop()
    if(!call.stream)stream?.getTracks().forEach(track=>track.stop())
    if(context && context.state!=='closed')context.close().catch(()=>{})
  }
  call.release=release
  try{
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error(window.isSecureContext === false
        ? 'Microphone blocked on HTTP. Open via HTTPS, localhost (adb reverse), or enable chrome://flags/#unsafely-treat-insecure-origin-as-secure for this URL.'
        : 'Microphone is unavailable in this browser.')
    }
    stream=call.stream||await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}})
    if(!isCurrent()){release();return}
    const AudioCtx = window.AudioContext || window.webkitAudioContext
    context=new AudioCtx()
    await context.resume()
    if(!isCurrent()){release();return}
    const analyser=context.createAnalyser()
    context.createMediaStreamSource(stream).connect(analyser)
    const samples=new Uint8Array(analyser.fftSize)
    const chunks=[]
    const mimeType = pickMimeType()
    recorder = mimeType ? new MediaRecorder(stream, {mimeType}) : new MediaRecorder(stream)
    const start=performance.now()
    let lastVoice=0,heard=false
    recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)}
    recorder.onstop=async()=>{
      if(!isCurrent())return
      if(!heard){captureTurn(call,isCurrent,setPhase,onReply,onError);return}
      setPhase('transcribing')
      const actualType = recorder.mimeType || mimeType || 'audio/webm'
      const ext = actualType.includes('mp4') ? 'mp4' : actualType.includes('ogg') ? 'ogg' : 'webm'
      const form=new FormData()
      form.set('audio',new Blob(chunks,{type:actualType}),`turn.${ext}`)
      for(const [k,v] of Object.entries({elder_id:call.elderId,session_id:call.id,language:call.language}))form.set(k,v)
      try{
        const r=await fetch('/api/voice/turn',{method:'POST',body:form})
        if(!r.ok)throw Error('Voice service could not process this turn. Please try again.')
        const data=await r.json()
        if(isCurrent())onReply(data)
      }catch(e){if(isCurrent())onError(e.message)}
    }
    recorder.start(200)
    setPhase('listening')
    function sample(){
      if(!isCurrent()){release();return}
      analyser.getByteTimeDomainData(samples)
      const rms=Math.sqrt(samples.reduce((n,v)=>n+((v-128)/128)**2,0)/samples.length)
      const now=performance.now()
      if(rms>.015){if(!heard)setPhase('detected');heard=true;lastVoice=now}
      if((heard && now-lastVoice>700)||now-start>14000){release();return}
      frame=requestAnimationFrame(sample)
    }
    sample()
  }catch(err){release();if(isCurrent())onError(err?.message || 'Microphone unavailable. Check permission and try again.')}
}
