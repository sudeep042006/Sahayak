import React,{useState} from 'react'
import {PanelLeftClose,PanelLeftOpen,LogOut} from 'lucide-react'
import {api} from './api'

export function useRail(key){
  const [small,set]=useState(()=>localStorage.getItem('rail-'+key)==='small')
  function toggle(){localStorage.setItem('rail-'+key,small?'wide':'small');set(!small)}
  const Icon=small?PanelLeftOpen:PanelLeftClose
  return [small,<button className="button quiet rail-toggle" title={small?'Expand sidebar':'Minimize sidebar'} aria-label={small?'Expand sidebar':'Minimize sidebar'} aria-expanded={!small} onClick={toggle}><Icon size={19}/></button>]
}
export function Logout(){
  const [error,setError]=useState('')
  return <><button className="button quiet" aria-label="Sign out" title="Sign out" onClick={async()=>{try{await api('/session/logout',{});location.hash='/';window.dispatchEvent(new Event('session-change'))}catch(e){setError(e.message)}}}><LogOut size={17}/></button>{error&&<small role="alert">{error}</small>}</>
}
