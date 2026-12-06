'use client'
import { Suspense, useEffect, useState } from 'react'
import { usePathname, useSearchParams } from 'next/navigation'
import Link from 'next/link'
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { Activity, ArrowUpRight, BarChart3, Braces, ChevronRight, CircuitBoard, Database, GitBranch, History, LayoutDashboard, Menu, Moon, PanelLeftClose, Settings, ShieldCheck, Sun, Workflow, X } from 'lucide-react'
import { ApiError } from '@/lib/client'
import { record } from '@/lib/contracts'
import { sections, studioUrl } from '@/lib/navigation'
import { Brand } from './brand'

const icons = [LayoutDashboard,Braces,Workflow,CircuitBoard,ShieldCheck,GitBranch,BarChart3,Activity,History,Database,Settings]
const groups = [{label:'Workspace', indices:[0,1,8,9]}, {label:'Inspect', indices:[2,3,4,5,7]}, {label:'Project', indices:[6,10]}]
function Sidebar({close}: {close:()=>void}) {
  const path = usePathname()
  const execution = useSearchParams().get('execution') ?? undefined
  return <nav aria-label="Studio navigation">{groups.map(({label,indices})=><div className="nav-group" key={label}><p>{label}</p>{indices.map((index) => {
    const [key,label] = sections[index]
    const Icon = icons[index]
    const selected = path === '/studio/' + key
    return <Link title={label} aria-label={label} aria-current={selected ? 'page' : undefined} href={studioUrl(key,execution)} key={key} onClick={close}><Icon size={17}/><span>{label}</span></Link>
  })}</div>)}</nav>
}
function Connection() {
  const query = useQuery({queryKey:['readiness'], queryFn: async ({signal}) => {
    const response = await fetch('/api/studio/readyz',{signal})
    const data = record.parse(await response.json())
    if (!response.ok && data.status !== 'unready') throw new Error('Backend unavailable')
    return data
  }, refetchInterval:30000})
  const ready = query.data?.status === 'ready'
  return <span role="status" className="connection"><span className={'dot ' + (ready ? 'online' : '')}/>{query.isPending ? 'Checking backend' : ready ? 'System ready' : query.error ? 'Backend unavailable' : 'System unready'}</span>
}
export function Shell({workspace,children}: {workspace: string | null; children:React.ReactNode}) {
  const [client] = useState(() => new QueryClient({defaultOptions:{queries:{staleTime:10000,retry:(count,error) => !(error instanceof ApiError && error.status < 500) && count < 1}}}))
  const [collapsed,setCollapsed] = useState(false)
  const [mobileOpen,setMobileOpen] = useState(false)
  const path = usePathname()
  const current = sections.find(([key])=>path === '/studio/'+key)?.[1] ?? 'Overview'
  useEffect(() => {
    const theme = localStorage.getItem('neuroroute-theme') ?? 'dark'
    document.documentElement.dataset.theme = theme
  }, [])
  return <QueryClientProvider client={client}><a className="skip" href="#studio-content">Skip to content</a>
    <div className={'shell ' + (collapsed ? 'collapsed ' : '') + (mobileOpen ? 'mobile-open' : '')} onKeyDown={(event)=>{if(event.key==='Escape')setMobileOpen(false)}}>
      {mobileOpen && <button className="nav-scrim" aria-label="Close navigation overlay" onClick={()=>setMobileOpen(false)}/>}
      <aside id="studio-navigation"><div className="sidebar-brand"><Brand/><button className="icon-button mobile-close" aria-label="Close navigation" onClick={()=>setMobileOpen(false)}><X size={18}/></button></div><Suspense><Sidebar close={()=>setMobileOpen(false)}/></Suspense>
        <Link className="sidebar-evaluation" href="/evaluation" aria-label="Public evaluation"><ArrowUpRight size={16}/><span>Public evaluation</span></Link>
      </aside>
      <div className="shell-body"><header className="topbar">
        <button className="icon-button desktop-toggle" aria-label="Toggle navigation" aria-controls="studio-navigation" aria-expanded={!collapsed} onClick={()=>setCollapsed(!collapsed)}><PanelLeftClose size={18}/></button>
        <button className="icon-button mobile-toggle" aria-label="Toggle navigation" aria-controls="studio-navigation" aria-expanded={mobileOpen} onClick={()=>setMobileOpen(!mobileOpen)}><Menu size={19}/></button>
        <nav className="breadcrumbs" aria-label="Breadcrumb"><Link href="/studio/overview">Studio</Link><ChevronRight size={13} aria-hidden="true"/><span aria-current="page">{current}</span></nav><Connection/>
        <span className="workspace" title={workspace ?? undefined}>{workspace ? 'Workspace ' + workspace.slice(0,8) : 'Workspace unavailable'}</span>
        <button className="icon-button" aria-label="Toggle light and dark theme" onClick={() => {
          const next = document.documentElement.dataset.theme !== 'light'
          document.documentElement.dataset.theme = next ? 'light' : 'dark'
          localStorage.setItem('neuroroute-theme',next ? 'light' : 'dark')
        }}><Sun size={19} className="theme-sun" aria-hidden="true"/><Moon size={19} className="theme-moon" aria-hidden="true"/></button>
      </header><main id="studio-content" className="studio-content">{children}</main></div>
    </div></QueryClientProvider>
}
