import { useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { CircleAlert, CircleCheck } from 'lucide-react'
import { FeedbackContext } from './feedback'
import type { ConfirmOptions, Feedback } from './feedback'

type Request = ConfirmOptions & { resolve: (agreed: boolean) => void }

export default function FeedbackProvider({ children }: { children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [request, setRequest] = useState<Request | null>(null)
  const [message, setMessage] = useState<{ text: string; type: 'success' | 'error' } | null>(null)

  const feedback = useMemo<Feedback>(() => ({
    confirm: (options) => new Promise((resolve) => setRequest({ ...options, resolve })),
    toast: (text, type = 'success') => setMessage({ text, type }),
  }), [])

  useEffect(() => {
    if (request && !dialog.current?.open) dialog.current?.showModal()
  }, [request])

  useEffect(() => {
    if (!message) return
    const timer = setTimeout(() => setMessage(null), 4000)
    return () => clearTimeout(timer)
  }, [message])

  function answer(agreed: boolean) {
    request?.resolve(agreed)
    dialog.current?.close()
    setRequest(null)
  }

  return (
    <FeedbackContext value={feedback}>
      {children}

      <dialog
        ref={dialog}
        className="dialog"
        aria-labelledby="dialog-title"
        onCancel={(e) => { e.preventDefault(); answer(false) }}
        onClick={(e) => { if (e.target === dialog.current) answer(false) }}
      >
        {request && (
          <div className="dialog-body">
            <h2 id="dialog-title">{request.title}</h2>
            {request.message && <div className="dialog-message">{request.message}</div>}
            <div className="dialog-actions">
              <button type="button" className="button secondary" onClick={() => answer(false)}>
                {request.cancelLabel ?? 'Cancel'}
              </button>
              <button
                type="button"
                className={`button ${request.danger ? 'danger' : 'primary'}`}
                onClick={() => answer(true)}
              >
                {request.confirmLabel}
              </button>
            </div>
          </div>
        )}
      </dialog>

      <div className="toast-area" role="status">
        {message && (
          <p className={`toast ${message.type}`}>
            {message.type === 'success' ? <CircleCheck size={18} /> : <CircleAlert size={18} />}
            {message.text}
          </p>
        )}
      </div>
    </FeedbackContext>
  )
}
