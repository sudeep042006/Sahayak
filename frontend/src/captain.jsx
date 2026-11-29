import React, {useEffect, useRef, useState} from 'react'
import {LocateFixed} from 'lucide-react'
import {api} from './api'

export function Captain({Brand,token}) {
  const [status,setStatus] = useState('')
  const [sharing,setSharing] = useState(false)
  const watch = useRef(null)
  const timer = useRef(null)
  const position = useRef(null)
  const updating = useRef(false)
  function stop() {
    if (watch.current !== null) navigator.geolocation.clearWatch(watch.current)
    clearInterval(timer.current)
    watch.current = null
    position.current = null
  }
  useEffect(() => stop,[])
  async function upload() {
    const point = position.current
    if (!point || watch.current === null || updating.current || Date.now() - point.timestamp > 90000) return
    updating.current = true
    try {
      await api('/tracking/captain-position',{token,latitude:point.coords.latitude,longitude:point.coords.longitude})
      if (watch.current !== null) setStatus('Location shared. Keep this page open during delivery.')
    } catch (err) {
      if (watch.current !== null) {stop();setSharing(false);setStatus(err.message)}
    } finally {updating.current = false}
  }
  function start() {
    if (!navigator.geolocation) {setStatus('Location services are unavailable.');return}
    setStatus('Waiting for a GPS reading…')
    setSharing(true)
    watch.current = navigator.geolocation.watchPosition(point => {
      const first = !position.current
      position.current = point
      if (first) upload()
    },() => {stop();setSharing(false);setStatus('Unable to access your location. Check the browser permissions.')},{enableHighAccuracy:true,maximumAge:10000,timeout:20000})
    timer.current = setInterval(upload,15000)
  }
  return <div className="voice-app"><header className="workspace-head"><Brand/></header><main className="welcome-shell"><section className="welcome">
    <span className="welcome-icon"><LocateFixed size={32}/></span><h1>Share delivery location</h1>
    <p>Share your GPS position with the customer for this delivery.</p>
    <button className="button primary" onClick={sharing ? () => {stop();setSharing(false);setStatus('Location sharing stopped.')} : start}>{sharing ? 'Stop sharing' : 'Start sharing'}</button>
    <p role="status">{status}</p>
  </section></main></div>
}
