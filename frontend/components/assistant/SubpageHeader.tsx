'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { Moon, Sun } from 'lucide-react'
import { Brand } from '@/components/brand'

const NAV_ITEMS = [
  ['/', 'Assistant'],
  ['/history', 'History'],
  ['/analytics', 'Analytics'],
  ['/evaluation', 'Evaluation'],
  ['/archive', 'Archive'],
] as const

export function SubpageHeader() {
  const path = usePathname()
  const [theme, setTheme] = useState<'dark' | 'light'>('light')

  useEffect(() => {
    const saved = (localStorage.getItem('neuroroute-theme') as 'dark' | 'light' | null) ?? 'light'
    document.documentElement.dataset.theme = saved
    if (saved !== 'light') {
      queueMicrotask(() => setTheme(saved))
    }
  }, [])

  const toggleTheme = () => {
    const next = theme === 'light' ? 'dark' : 'light'
    setTheme(next)
    document.documentElement.dataset.theme = next
    localStorage.setItem('neuroroute-theme', next)
  }

  return (
    <header className="nr-topbar">
      <div className="nr-topbar-left">
        <Brand />
        <nav className="nr-nav-links" aria-label="Primary navigation">
          {NAV_ITEMS.map(([href, label]) => (
            <Link
              key={href}
              href={href}
              className="nr-nav-link"
              data-active={path === href}
            >
              {label}
            </Link>
          ))}
        </nav>
      </div>
      <div className="nr-topbar-right">
        <Link href="/" className="nr-icon-btn nr-send-btn">
          Open Assistant
        </Link>
        <button
          type="button"
          className="nr-icon-btn"
          aria-label="Toggle light and dark theme"
          onClick={toggleTheme}
        >
          {theme === 'light' ? <Moon size={16} /> : <Sun size={16} />}
        </button>
      </div>
    </header>
  )
}
