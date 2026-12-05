'use client'
import { Suspense, useEffect, useState } from 'react'
import { usePathname, useSearchParams } from 'next/navigation'
import Link from 'next/link'
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { Activity, BarChart3, Braces, CircuitBoard, Database, GitBranch, History, LayoutDashboard, Menu, Moon, Settings, ShieldCheck, Sun, Workflow } from 'lucide-react'
import { create } from 'zustand'
import { api, ApiError } from '@/lib/client'
import { record } from '@/lib/contracts'
import { sections, studioUrl } from '@/lib/navigation'
import { Brand } from './brand'

const icons = [LayoutDashboard,Braces,Workflow,CircuitBoard,ShieldCheck,GitBranch,BarChart3,Activity,History,Database,Settings]
const useShell = create<{collapsed:boolean; toggle:()=>void}>((set) => ({collapsed:false,toggle:()=>set((state)=>({collapsed:!state.collapsed}))}))
function Sidebar() {
  const path = usePathname()
  const execution = useSearchParams().get('execution') ?? undefined
  return <nav aria-label="Studio navigation">{sections.map(([key,label],index) => {
    const Icon = icons[index]
    const selected = path === '/studio/' + key
    return <Link title={label} aria-current={selected ? 'page' : undefined} href={studioUrl(key,execution)} key={key}><Icon size={18}/><span>{label}</span></Link>
  })}</nav>
}
function Connection() {
  const query = useQuery({queryKey:['health'], queryFn: ({signal}) => api('healthz', record, {signal}), refetchInterval:30000})
  return <span role="status" className="connection"><span className={'dot ' + (query.isSuccess ? 'online' : '')}/>{query.isPending ? 'Checking backend' : query.isSuccess ? 'Backend reachable' : 'Backend unavailable'}</span>
}
export function Shell({workspace,children}: {workspace: string | null; children:React.ReactNode}) {
  const [client] = useState(() => new QueryClient({defaultOptions:{queries:{staleTime:10000,retry:(count,error) => !(error instanceof ApiError && error.status < 500) && count < 1}}}))
  const collapsed = useShell((state)=>state.collapsed)
  const toggle = useShell((state)=>state.toggle)
  useEffect(() => {
    const theme = localStorage.getItem('neuroroute-theme') ?? 'dark'
    document.documentElement.dataset.theme = theme
  }, [])
  return <QueryClientProvider client={client}><a className="skip" href="#studio-content">Skip to content</a>
    <div className={'shell ' + (collapsed ? 'collapsed' : '')}>
      <aside id="studio-navigation"><div className="sidebar-brand"><Brand/></div><Suspense><Sidebar/></Suspense></aside>
      <div className="shell-body"><header className="topbar"><button className="icon-button" aria-label="Toggle navigation" aria-controls="studio-navigation" aria-expanded={!collapsed} onClick={toggle}><Menu size={20}/></button>
        <strong>Computational Intelligence Studio</strong><Connection/>
        <span className="workspace" title={workspace ?? undefined}>{workspace ? 'Workspace ' + workspace.slice(0,8) : 'Workspace unavailable'}</span>
        <button className="icon-button" aria-label="Toggle light and dark theme" onClick={() => {
          const next = document.documentElement.dataset.theme !== 'light'
          document.documentElement.dataset.theme = next ? 'light' : 'dark'
          localStorage.setItem('neuroroute-theme',next ? 'light' : 'dark')
        }}><Sun size={19} className="theme-sun" aria-hidden="true"/><Moon size={19} className="theme-moon" aria-hidden="true"/></button>
      </header><main id="studio-content" className="studio-content">{children}</main></div>
    </div></QueryClientProvider>
}
