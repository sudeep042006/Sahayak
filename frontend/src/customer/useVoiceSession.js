import {captureTurn} from '../capture'
import {useCallback, useEffect, useRef, useState} from 'react'
import {apiPost, errorMessage} from '../api'

const LOCAL_COMMANDS = [
  {test: /^(close (the )?panel|hide panel|close this panel|पॅネル बंद करा|पैनल बंद करो)\b/i, action: 'CLOSE_PANEL'},
  {test: /^(show (it )?again|show the panel|पुन्हा दाखवा|पैनल दाखवो)\b/i, action: 'SHOW_AGAIN'},
  {test: /^(make (it )?bigger|expand panel|मोठे करा)\b/i, action: 'EXPAND_PANEL'},
  {test: /^(previous result|go back a result|मागील निकाल)\b/i, action: 'PREVIOUS_RESULT'},
  {test: /^(confirm (the )?order|yes confirm|place the order|हाँ पुष्टि|होय पुष्टी|ऑर्डर पक्का करा)\b/i, action: 'CONFIRM_PENDING'},
  {test: /^(cancel (the )?(draft|order)|don't place it|रद्द करा)\b/i, action: 'CANCEL_PENDING'},
]

/** Continuous, state-driven voice pipeline backed by the FastAPI voice turn endpoint. */
export function useVoiceSession({conversationId, elderId, language, onMessage, onUiAction}) {
  const [phase, setPhase] = useState('idle')
  const [permission, setPermission] = useState('unknown')
  const [error, setError] = useState('')
  const [interim, setInterim] = useState('')
  const [volume, setVolume] = useState(1)

  const callbacks = useRef({onMessage, onUiAction})
  callbacks.current = {onMessage, onUiAction}
  const context = useRef({conversationId, elderId, language, volume})
  context.current = {conversationId, elderId, language, volume}

  const cloud=useRef(false), cloudTurn=useRef(null), playReply=useRef(null)
  useEffect(()=>{fetch('/api/health').then(r=>r.json()).then(h=>{cloud.current=h.voice_mode==='SARVAM_LIVE'}).catch(()=>{})},[])
  const active = useRef(false)
  const recognition = useRef(null)
  const audio = useRef(null)
  const stream = useRef(null)
  const audioContext = useRef(null)
  const analyserFrame = useRef(0)
  const speaking = useRef(false)
  const muted = useRef(false)
  const paused = useRef(false)
  const restartTimer = useRef(null)
  const speakTimer = useRef(null)
  const turnController = useRef(null)
  const lastFinal = useRef({text: '', at: 0})
  const cleanupRef = useRef(() => {})

  const changePhase = useCallback(next => setPhase(next), [])

  const stopRecognition = useCallback(() => {
    clearTimeout(restartTimer.current)
    const previous=cloudTurn.current
    cloudTurn.current=null
    previous?.release?.()
    try { recognition.current?.abort() } catch { /* already stopped */ }
    recognition.current = null
  }, [])

  const cancelSpeech = useCallback(() => {
    speaking.current = false
    clearTimeout(speakTimer.current)
    try { audio.current?.pause() } catch { /* no audio */ }
    audio.current = null
    try { window.speechSynthesis?.cancel() } catch { /* unsupported */ }
  }, [])

  const startListening = useCallback(() => {
    if (!active.current || muted.current || paused.current || speaking.current) return
    const Support = window.SpeechRecognition || window.webkitSpeechRecognition
    stopRecognition()
    if(cloud.current && window.MediaRecorder && navigator.mediaDevices){
      const turn={...context.current,id:context.current.conversationId,stream:stream.current}
      cloudTurn.current=turn
      captureTurn(turn,()=>active.current && cloudTurn.current===turn,changePhase,result=>{
        callbacks.current.onMessage?.({role:'user',text:result.transcript})
        callbacks.current.onUiAction?.({type:'VOICE_RESULT',result})
        callbacks.current.onMessage?.({role:'assistant',text:result.readback_text,intent:result.intent})
        playReply.current(result.readback_text,result.audio_base64,result.language)
      },message=>{setError(message);changePhase('error');active.current=false;stream.current?.getTracks().forEach(t=>t.stop())})
      return
    }
    if (!Support) return
    let capture
    try { capture = new Support() } catch { setError('Speech recognition could not start on this device.'); changePhase('error'); return }
    capture.lang = context.current.language || 'en-IN'
    capture.continuous = true
    capture.interimResults = true
    capture.maxAlternatives = 1
    capture.onresult = event => {
      let finalText = ''
      let partial = ''
      for (let index = event.resultIndex; index < event.results.length; index += 1) {
        const result = event.results[index]
        const text = result[0]?.transcript?.trim() || ''
        if (result.isFinal) finalText += `${text} `
        else partial += `${text} `
      }
      if (partial && !finalText) {
        setInterim(partial)
        if (speaking.current && partial.length > 2) interruptRef.current?.()
      }
      if (finalText.trim()) {
        setInterim('')
        const text = finalText.trim()
        if (text === lastFinal.current.text && Date.now() - lastFinal.current.at < 700) return
        lastFinal.current = {text, at: Date.now()}
        handleTurnRef.current?.(text)
      }
    }
    capture.onerror = event => {
      if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
        setPermission('denied')
        setError('Microphone access is blocked. Allow it in your browser, then start the session again.')
        active.current = false
        changePhase('error')
      } else if (event.error === 'network') {
        changePhase('disconnected')
        restartTimer.current = setTimeout(startListening, 2000)
      } else if (event.error !== 'no-speech' && event.error !== 'aborted') {
        setError('Speech recognition paused. It will try again shortly.')
        restartTimer.current = setTimeout(startListening, 1500)
      }
    }
    capture.onend = () => {
      if (active.current && !muted.current && !paused.current && !speaking.current) {
        clearTimeout(restartTimer.current)
        restartTimer.current = setTimeout(startListening, 220)
      }
    }
    recognition.current = capture
    try {
      capture.start()
      changePhase('listening')
    } catch {
      restartTimer.current = setTimeout(startListening, 400)
    }
  }, [changePhase, stopRecognition])

  const interrupt = useCallback(() => {
    if (!speaking.current) return
    cancelSpeech()
    turnController.current?.abort()
    changePhase('interrupted')
    setInterim('')
    restartTimer.current = setTimeout(startListening, 180)
  }, [cancelSpeech, changePhase, startListening])

  const interruptRef = useRef(interrupt)
  interruptRef.current = interrupt

  const speak = useCallback((text, audioBase64, lang) => {
    if (!active.current || !text) { startListening(); return }
    const {volume: level} = context.current
    speaking.current = true
    stopRecognition()
    changePhase('speaking')
    let finished = false
    const done = () => {
      if (finished) return
      finished = true
      clearTimeout(speakTimer.current)
      cancelSpeech()
      if (active.current) restartTimer.current = setTimeout(startListening, 300)
    }
    speakTimer.current = setTimeout(done, Math.max(7000, text.length * 95))
    if (audioBase64) {
      try {
        const player = new Audio(`data:audio/mpeg;base64,${audioBase64}`)
        player.volume = level
        audio.current = player
        player.onended = done
        player.onerror = done
        player.play().catch(() => {
          try {
            const voice = new SpeechSynthesisUtterance(text)
            voice.lang = lang || 'en-IN'
            voice.rate = 0.9
            voice.volume = level
            voice.onend = done
            voice.onerror = done
            window.speechSynthesis?.speak(voice)
          } catch { done() }
        })
        return
      } catch { /* fall through to browser voice */ }
    }
    try {
      const voice = new SpeechSynthesisUtterance(text)
      voice.lang = lang || 'en-IN'
      voice.rate = 0.9
      voice.volume = level
      voice.onend = done
      voice.onerror = done
      window.speechSynthesis?.speak(voice)
    } catch { done() }
  }, [cancelSpeech, changePhase, startListening, stopRecognition])

  playReply.current=speak
  const handleTurn = useCallback(async text => {
    const trimmed = String(text || '').trim()
    if (!trimmed) return
    const command = LOCAL_COMMANDS.find(item => item.test.test(trimmed))
    if (command) {
      callbacks.current.onUiAction?.({type: command.action, source: 'voice', text: trimmed})
      callbacks.current.onMessage?.({role: 'user', text: trimmed, kind: 'command'})
      changePhase('listening')
      restartTimer.current = setTimeout(startListening, 200)
      return
    }
    if (/^(end (the )?(session|call)|stop listening|goodbye|कॉल बंद|सेशन संपवा)\b/i.test(trimmed)) {
      callbacks.current.onMessage?.({role: 'user', text: trimmed})
      active.current = false
      stopRecognition()
      cancelSpeech()
      changePhase('idle')
      return
    }
    callbacks.current.onMessage?.({role: 'user', text: trimmed})
    setError('')
    changePhase('speech')
    const controller = new AbortController()
    turnController.current = controller
    changePhase('transcribing')
    try {
      const {conversationId: id, elderId: elder, language: lang} = context.current
      changePhase('understanding')
      const result = await apiPost('/voice/turn', {
        transcript: trimmed, language: lang, elder_id: Number(elder), session_id: id,
      }, {signal: controller.signal})
      if (!active.current || controller.signal.aborted) return
      if (result.pharmacy_comparison) changePhase('searching')
      else if (result.order?.status === 'DRAFT') changePhase('executing')
      callbacks.current.onUiAction?.({type: 'VOICE_RESULT', result})
      callbacks.current.onMessage?.({
        role: 'assistant',
        text: result.readback_text,
        intent: result.intent,
        status: result.status,
        voiceMode: result.voice_mode,
      })
      speak(result.readback_text, result.audio_base64, result.language)
    } catch (err) {
      if (err?.name === 'AbortError' || controller.signal.aborted) return
      const message = errorMessage(err)
      setError(message)
      changePhase('error')
      callbacks.current.onMessage?.({role: 'system', text: message, kind: 'error'})
      if (active.current) restartTimer.current = setTimeout(startListening, 1800)
    }
  }, [cancelSpeech, changePhase, speak, startListening, stopRecognition])

  const handleTurnRef = useRef(handleTurn)
  handleTurnRef.current = handleTurn

  const setupMicrophone = useCallback(async () => {
    if (!navigator.mediaDevices?.getUserMedia) throw new Error('Microphone capture is not available in this browser.')
    const media = await navigator.mediaDevices.getUserMedia({
      audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true},
    })
    stream.current = media
    setPermission('granted')
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext
      if (!AudioCtx) return
      const ctx = new AudioCtx()
      audioContext.current = ctx
      const source = ctx.createMediaStreamSource(media)
      const analyser = ctx.createAnalyser()
      analyser.fftSize = 512
      source.connect(analyser)
      const buffer = new Uint8Array(analyser.frequencyBinCount)
      let running = true
      const monitor = () => {
        if (!running) return
        analyser.getByteTimeDomainData(buffer)
        let sum = 0
        for (const sample of buffer) sum += ((sample - 128) / 128) ** 2
        if (speaking.current && Math.sqrt(sum / buffer.length) > 0.035) interruptRef.current?.()
        analyserFrame.current = requestAnimationFrame(monitor)
      }
      monitor()
      cleanupRef.current = () => { running = false; cancelAnimationFrame(analyserFrame.current) }
      await ctx.resume().catch(() => {})
    } catch { /* analyser is optional; Web Speech still works */ }
  }, [])

  const start = useCallback(async () => {
    const Support = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!Support && !(cloud.current && window.MediaRecorder)) {
      setPermission('unsupported')
      setError('This browser does not support continuous speech recognition. Try Chrome or Edge.')
      changePhase('error')
      return
    }
    setError('')
    try { await setupMicrophone() } catch (err) {
      setPermission('denied')
      setError(err?.name === 'NotAllowedError' || err?.name === 'PermissionDeniedError'
        ? 'Microphone access is blocked. Allow it in your browser, then try again.'
        : errorMessage(err))
      changePhase('error')
      return
    }
    active.current = true
    muted.current = false
    paused.current = false
    changePhase('connecting')
    try {
      const {conversationId: id, elderId: elder, language: lang} = context.current
      const greeting = await apiPost('/voice/greet', {session_id: id, elder_id: Number(elder), language: lang})
      if (active.current && greeting?.readback_text) {
        callbacks.current.onMessage?.({role: 'assistant', text: greeting.readback_text, intent: 'GREETING'})
        speak(greeting.readback_text, greeting.audio_base64, greeting.language)
        return
      }
    } catch { /* greeting is optional; continue to listening */ }
    if (active.current) startListening()
  }, [changePhase, setupMicrophone, speak, startListening])

  const end = useCallback(() => {
    active.current = false
    stopRecognition()
    cancelSpeech()
    cleanupRef.current()
    cleanupRef.current = () => {}
    try { stream.current?.getTracks().forEach(track => track.stop()) } catch { /* no stream */ }
    stream.current = null
    try { audioContext.current?.close() } catch { /* already closed */ }
    audioContext.current = null
    setInterim('')
    setPhase('idle')
  }, [cancelSpeech, stopRecognition])

  const toggleMute = useCallback(() => {
    muted.current = !muted.current
    if (muted.current) {
      stopRecognition()
      cancelSpeech()
      changePhase('muted')
    } else {
      changePhase('listening')
      startListening()
    }
    return muted.current
  }, [cancelSpeech, changePhase, startListening, stopRecognition])

  const togglePause = useCallback(() => {
    paused.current = !paused.current
    if (paused.current) {
      stopRecognition()
      cancelSpeech()
      changePhase('paused')
    } else {
      changePhase('listening')
      startListening()
    }
    return paused.current
  }, [cancelSpeech, changePhase, startListening, stopRecognition])

  useEffect(() => () => {
    active.current = false
    stopRecognition()
    cancelSpeech()
    cleanupRef.current()
    try { stream.current?.getTracks().forEach(track => track.stop()) } catch { /* no stream */ }
    try { audioContext.current?.close() } catch { /* no context */ }
  }, [cancelSpeech, stopRecognition])

  return {
    phase, permission, error, interim, volume,
    setVolume: level => { context.current.volume = level; setVolume(level) },
    setError,
    start, end, toggleMute, togglePause, interrupt,
    pushAssistant: (text, meta = {}) => callbacks.current.onMessage?.({role: 'assistant', text, ...meta}),
    speakResponse: result => speak(result?.readback_text, result?.audio_base64, result?.language),
    isMuted: phase === 'muted', isPaused: phase === 'paused', isActive: phase !== 'idle' && phase !== 'error',
  }
}
