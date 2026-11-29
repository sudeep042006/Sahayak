// Record a single speech turn and release the microphone before playing the reply.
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
    stream=call.stream||await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}})
    if(!isCurrent()){release();return}
    context=new AudioContext()
    await context.resume()
    if(!isCurrent()){release();return}
    const analyser=context.createAnalyser()
    context.createMediaStreamSource(stream).connect(analyser)
    const samples=new Uint8Array(analyser.fftSize)
    const chunks=[]
    recorder=new MediaRecorder(stream)
    const start=performance.now()
    let lastVoice=0,heard=false
    recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)}
    recorder.onstop=async()=>{
      if(!isCurrent())return
      if(!heard){captureTurn(call,isCurrent,setPhase,onReply,onError);return}
      setPhase('transcribing')
      const form=new FormData()
      form.set('audio',new Blob(chunks,{type:recorder.mimeType}),'turn.'+(recorder.mimeType.includes('mp4')?'mp4':'webm'))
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
      if(rms>.025){if(!heard)setPhase('detected');heard=true;lastVoice=now}
      if((heard && now-lastVoice>950)||now-start>18000){release();return}
      frame=requestAnimationFrame(sample)
    }
    sample()
  }catch{release();if(isCurrent())onError('Microphone unavailable. Check permission and try again.')}
}
