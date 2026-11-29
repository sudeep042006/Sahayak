import React,{useState} from 'react'
import {PanelLeftClose,PanelLeftOpen,LogOut} from 'lucide-react'

export function useRail(key){
  const [small,set]=useState(()=>localStorage.getItem('rail-'+key)==='small')
  function toggle(){localStorage.setItem('rail-'+key,small?'wide':'small');set(!small)}
  const Icon=small?PanelLeftOpen:PanelLeftClose
  return [small,<button className="button quiet rail-toggle" title={small?'Expand sidebar':'Minimize sidebar'} aria-label={small?'Expand sidebar':'Minimize sidebar'} aria-expanded={!small} onClick={toggle}><Icon size={19}/></button>]
}
