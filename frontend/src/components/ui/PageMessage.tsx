import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'
import { CloudOff } from 'lucide-react'
import { apiErrorMessage } from '../../services/api'

interface Props {
  icon: LucideIcon
  title: string
  children?: ReactNode
  action?: ReactNode
}

/** Fills a page or section that has nothing to list. */
export default function PageMessage({ icon: Icon, title, children, action }: Props) {
  return (
    <div className="page-message">
      <span className="page-message-icon"><Icon size={30} strokeWidth={1.6} /></span>
      <h2>{title}</h2>
      {children && <p>{children}</p>}
      {action}
    </div>
  )
}

export function LoadError({ error, what, retry }: { error: unknown; what: string; retry: () => void }) {
  return (
    <div role="alert">
      <PageMessage
        icon={CloudOff}
        title={`We couldn't load ${what}`}
        action={<button type="button" className="button secondary" onClick={retry}>Try again</button>}
      >
        {apiErrorMessage(error, 'Something went wrong on our side. Please try again.')}
      </PageMessage>
    </div>
  )
}
