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
export function useVoiceSession({conversationId, elderId, language, onMessage, onUiAction, onLanguageShift}) {
  const [phase, setPhase] = useState('idle')
  const [permission, setPermission] = useState('unknown')
  const [error, setError] = useState('')
  const [interim, setInterim] = useState('')
  const [volume, setVolume] = useState(1)
  const [micLevel, setMicLevel] = useState(0)
  const [speakerLevel, setSpeakerLevel] = useState(0)

  const callbacks = useRef({onMessage, onUiAction, onLanguageShift})
  callbacks.current = {onMessage, onUiAction, onLanguageShift}
  const context = useRef({conversationId, elderId, language, volume})
  context.current = {conversationId, elderId, language, volume}

  const cloud=useRef(null), cloudTurn=useRef(null), playReply=useRef(null)
  const audioUrlRef = useRef(null)
  useEffect(()=>{fetch('/api/health').then(r=>r.json()).then(h=>{cloud.current=h.voice_mode==='SARVAM_LIVE'}).catch(()=>{cloud.current=false})},[])
  const active = useRef(false)
  const recognition = useRef(null)
  const audio = useRef(null)
  const stream = useRef(null)
  const audioContext = useRef(null)
  const analyserFrame = useRef(0)
  const playbackAnalyser = useRef(null)
  const playbackSource = useRef(null)
  const playbackFrame = useRef(0)
  const playbackBuffer = useRef(null)
  const lastMicUpdate = useRef(0)
  const lastSpeakerUpdate = useRef(0)
  const speaking = useRef(false)
  const muted = useRef(false)
  const paused = useRef(false)
  const restartTimer = useRef(null)
  const speakTimer = useRef(null)
  const turnController = useRef(null)
  const lastFinal = useRef({text: '', at: 0})
  const cleanupRef = useRef(() => {})

  const unlockAudio = useCallback(() => {
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext
      if (Ctx) {
        const ctx = audioContext.current || new Ctx()
        audioContext.current = ctx
        if (ctx.state === 'suspended') ctx.resume().catch(() => {})
      }
      const el = audio.current || new Audio()
      el.preload = 'auto'
      if (!el.src) {
        el.src = 'data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA'
      }
      el.volume = 0
      el.play().catch(() => {})
      audio.current = el
    } catch { /* ignore unlock failure */ }
  }, [])

  /** Real playback level from the actual audio element when TTS audio is returned. */
  const initPlaybackAnalyser = useCallback(player => {
    try {
      const ctx = audioContext.current
      if (!ctx || playbackSource.current || !player) return
      const source = ctx.createMediaElementSource(player)
      const analyser = ctx.createAnalyser()
      analyser.fftSize = 256
      source.connect(analyser)
      analyser.connect(ctx.destination)
      playbackSource.current = source
      playbackAnalyser.current = analyser
      playbackBuffer.current = new Uint8Array(analyser.frequencyBinCount)
      const monitor = () => {
        const data = playbackBuffer.current
        if (!playbackAnalyser.current || !data) return
        analyser.getByteTimeDomainData(data)
        let sum = 0
        for (const sample of data) sum += ((sample - 128) / 128) ** 2
        const now = performance.now()
        if (now - lastSpeakerUpdate.current > 80) {
          lastSpeakerUpdate.current = now
          setSpeakerLevel(Math.min(1, Math.sqrt(sum / data.length) * 7))
        }
        playbackFrame.current = requestAnimationFrame(monitor)
      }
      monitor()
    } catch { /* analyser is optional; playback still works */ }
  }, [])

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
    setSpeakerLevel(0)
    clearTimeout(speakTimer.current)
    try { audio.current?.pause() } catch { /* no audio */ }
    if (audioUrlRef.current) {
      try { URL.revokeObjectURL(audioUrlRef.current) } catch { /* already revoked */ }
      audioUrlRef.current = null
    }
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
        if (result?.language && result.language !== context.current.language) {
          context.current.language = result.language
          callbacks.current.onLanguageShift?.(result.language)
        }
        if (result.transcript) callbacks.current.onMessage?.({role:'user',text:result.transcript})
        callbacks.current.onUiAction?.({type:'VOICE_RESULT',result})
        callbacks.current.onMessage?.({role:'assistant',text:result.readback_text,intent:result.intent,audioBase64:result.audio_base64,language:result.language})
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

  /** Stops the current turn without ending the underlying voice session. */
  const stop = useCallback(() => {
    turnController.current?.abort()
    cancelSpeech()
    stopRecognition()
    setInterim('')
    setMicLevel(0)
    if (active.current) {
      changePhase('listening')
      restartTimer.current = setTimeout(startListening, 240)
    } else changePhase('idle')
  }, [cancelSpeech, changePhase, startListening, stopRecognition])

  const speak = useCallback((text, audioBase64, lang) => {
    if (!text) { if (active.current) startListening(); return }
    cancelSpeech()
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
      else changePhase('idle')
    }
    speakTimer.current = setTimeout(done, Math.max(9000, text.length * 100))
    if (audioBase64) {
      try {
        const mime = audioBase64.startsWith('UklGR') ? 'audio/wav' : 'audio/mpeg'
        const binary = atob(audioBase64)
        const bytes = new Uint8Array(binary.length)
        for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i)
        const url = URL.createObjectURL(new Blob([bytes], {type: mime}))
        audioUrlRef.current = url
        const player = audio.current || new Audio()
        initPlaybackAnalyser(player)
        player.src = url
        player.volume = level
        audio.current = player
        player.onended = done
        player.onerror = done
        player.play().catch(err => {
          setError('Browser blocked automatic audio playback — tap Send or Mute/Unmute once to allow speaker sound.')
          done()
        })
        return
      } catch { done(); return }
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
  }, [cancelSpeech, changePhase, initPlaybackAnalyser, startListening, stopRecognition])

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
      if (result?.language && result.language !== context.current.language) {
        context.current.language = result.language
        callbacks.current.onLanguageShift?.(result.language)
      }
      if (result.pharmacy_comparison) changePhase('searching')
      else if (result.order?.status === 'DRAFT') changePhase('executing')
      callbacks.current.onUiAction?.({type: 'VOICE_RESULT', result})
      callbacks.current.onMessage?.({
        role: 'assistant',
        text: result.readback_text,
        intent: result.intent,
        status: result.status,
        voiceMode: result.voice_mode,
        context: result.ui_action || result.intent,
        audioBase64: result.audio_base64,
        language: result.language,
      })
      speak(result.readback_text, result.audio_base64, result.language)
    } catch (err) {
      if (err?.name === 'AbortError' || controller.signal.aborted) return
      const message = errorMessage(err)
      setError(message)
      changePhase('error')
      callbacks.current.onMessage?.({role: 'system', text: message, kind: 'error'})
      if (active.current) restartTimer.current = setTimeout(startListening, 1800)
    } finally {
      if (turnController.current === controller) turnController.current = null
    }
  }, [cancelSpeech, changePhase, speak, startListening, stopRecognition])

  const sendTextTurn = useCallback(async text => {
    const trimmed = String(text || '').trim()
    if (!trimmed) return null
    unlockAudio()
    const wasActive = active.current
    callbacks.current.onMessage?.({role: 'user', text: trimmed})
    setError('')
    changePhase('understanding')
    const controller = new AbortController()
    turnController.current = controller
    try {
      const {conversationId: id, elderId: elder, language: lang} = context.current
      const result = await apiPost('/voice/turn', {
        transcript: trimmed, language: lang, elder_id: Number(elder), session_id: id,
      }, {signal: controller.signal})
      if (controller.signal.aborted) return null
      if (result?.language && result.language !== context.current.language) {
        context.current.language = result.language
        callbacks.current.onLanguageShift?.(result.language)
      }
      callbacks.current.onUiAction?.({type: 'VOICE_RESULT', result})
      callbacks.current.onMessage?.({
        role: 'assistant',
        text: result.readback_text,
        intent: result.intent,
        status: result.status,
        voiceMode: result.voice_mode,
        context: result.ui_action || result.intent,
        audioBase64: result.audio_base64,
        language: result.language,
      })
      if (wasActive || result.audio_base64) speak(result.readback_text, result.audio_base64, result.language)
      else changePhase('idle')
      return result
    } catch (err) {
      if (err?.name === 'AbortError' || controller.signal.aborted) return null
      const message = errorMessage(err)
      setError(message)
      changePhase(wasActive ? 'listening' : 'idle')
      callbacks.current.onMessage?.({role: 'system', text: message, kind: 'error'})
      return null
    } finally {
      if (turnController.current === controller) turnController.current = null
    }
  }, [changePhase, speak])

  const handleTurnRef = useRef(handleTurn)
  handleTurnRef.current = handleTurn

  const setupMicrophone = useCallback(async () => {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error(window.isSecureContext === false
        ? 'Browser blocked microphone on HTTP. On Android Chrome, open chrome://flags/#unsafely-treat-insecure-origin-as-secure, add this URL, and relaunch — or use HTTPS / adb reverse.'
        : 'Microphone capture is not available in this browser.')
    }
    const media = await navigator.mediaDevices.getUserMedia({
      audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true},
    })
    stream.current = media
    setPermission('granted')
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext
      if (!AudioCtx) return
      const ctx = audioContext.current && audioContext.current.state !== 'closed' ? audioContext.current : new AudioCtx()
      audioContext.current = ctx
      if (ctx.state === 'suspended') await ctx.resume().catch(() => {})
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
        const rms = Math.sqrt(sum / buffer.length)
        if (speaking.current && rms > 0.035) interruptRef.current?.()
        const now = performance.now()
        if (now - lastMicUpdate.current > 80) {
          lastMicUpdate.current = now
          setMicLevel(Math.min(1, rms * 8))
        }
        analyserFrame.current = requestAnimationFrame(monitor)
      }
      monitor()
      cleanupRef.current = () => { running = false; cancelAnimationFrame(analyserFrame.current) }
      await ctx.resume().catch(() => {})
    } catch { /* analyser is optional; Web Speech still works */ }
  }, [])

  const start = useCallback(async () => {
    unlockAudio()
    if (cloud.current === null) {
      try {
        const h = await fetch('/api/health').then(r => r.json())
        cloud.current = h.voice_mode === 'SARVAM_LIVE'
      } catch { cloud.current = false }
    }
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
        callbacks.current.onMessage?.({role: 'assistant', text: greeting.readback_text, intent: 'GREETING', audioBase64: greeting.audio_base64, language: greeting.language})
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
    cancelAnimationFrame(playbackFrame.current)
    playbackAnalyser.current = null
    playbackSource.current = null
    playbackBuffer.current = null
    try { audio.current?.pause(); audio.current.src = ''; audio.current = null } catch { /* no audio */ }
    try { stream.current?.getTracks().forEach(track => track.stop()) } catch { /* no stream */ }
    stream.current = null
    try { audioContext.current?.close() } catch { /* already closed */ }
    audioContext.current = null
    setInterim('')
    setMicLevel(0)
    setSpeakerLevel(0)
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
    cancelAnimationFrame(playbackFrame.current)
    try { stream.current?.getTracks().forEach(track => track.stop()) } catch { /* no stream */ }
    try { audioContext.current?.close() } catch { /* no context */ }
  }, [cancelSpeech, stopRecognition])

  return {
    phase, permission, error, interim, volume, micLevel, speakerLevel,
    setVolume: level => { context.current.volume = level; setVolume(level) },
    setError,
    start, end, toggleMute, togglePause, interrupt, stop, sendTextTurn,
    pushAssistant: (text, meta = {}) => callbacks.current.onMessage?.({role: 'assistant', text, ...meta}),
    speakResponse: result => speak(result?.readback_text, result?.audio_base64, result?.language),
    stopSpeech: () => { cancelSpeech(); setSpeakerLevel(0); changePhase(active.current ? 'listening' : 'idle') },
    isMuted: phase === 'muted', isPaused: phase === 'paused', isActive: phase !== 'idle' && phase !== 'error',
  }
}
