import { useEffect } from 'react'
import type { ReactNode } from 'react'
import Brand from './Brand'

interface Props {
  title: string
  subtitle: string
  children: ReactNode
}

export default function AuthLayout({ title, subtitle, children }: Props) {
  useEffect(() => { document.title = `${title} | Twiggy Genie` }, [title])

  return (
    <div className="auth">
      <div className="auth-photo">
        <img src="/food/hero.jpg" alt="" width={1800} height={1200} />
        <p>Food that fits your taste, your diet and your budget.</p>
      </div>
      <main className="auth-main">
        <div className="auth-content">
          <Brand />
          <h1>{title}</h1>
          <p className="auth-subtitle">{subtitle}</p>
          {children}
        </div>
      </main>
    </div>
  )
}
