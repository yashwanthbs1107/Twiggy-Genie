import { createContext, useContext } from 'react'
import type { ReactNode } from 'react'

export interface ConfirmOptions {
  title: string
  message?: ReactNode
  confirmLabel: string
  cancelLabel?: string
  /** For actions that delete something or can't be undone. */
  danger?: boolean
}

export interface Feedback {
  /** Opens a popup and resolves to true if the person agrees. */
  confirm: (options: ConfirmOptions) => Promise<boolean>
  /** Shows a short message that goes away by itself. */
  toast: (text: string, type?: 'success' | 'error') => void
}

export const FeedbackContext = createContext<Feedback | null>(null)

export function useFeedback(): Feedback {
  const feedback = useContext(FeedbackContext)
  if (!feedback) throw new Error('useFeedback needs a FeedbackProvider')
  return feedback
}
