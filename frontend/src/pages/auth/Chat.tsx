
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { isAxiosError } from 'axios'
import { ArrowUp, ChefHat, LoaderCircle, MessagesSquare, Plus } from 'lucide-react'

import queryClient from '../../app/queryClient'
import { CartBar, CartPanel } from '../../components/chat/ChatCart'
import LiveOrder from '../../components/chat/LiveOrder'
import ToolTrace from '../../components/chat/ToolTrace'
import type { TabProps } from '../../components/layout/tabs'
import FormMessage from '../../components/ui/FormMessage'
import api, { API_URL, apiErrorMessage } from '../../services/api'
import { describeResult, describeStep, summarizeResult, type Step } from '../../services/chatStatus'
import { readEvents } from '../../services/events'
import { expireSession, getToken } from '../../services/session'

interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  steps?: Step[]
  /** The order that was placed while writing this reply. */
  orderId?: string
}

const suggestions = [
  'Something healthy for lunch',
  'A filling meal under ₹200',
  'I want something spicy',
  'A dessert to share',
]

export default function Chat({
  active,
  conversationId,
  openConversation,
  onConversationSaved,
}: TabProps) {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const bottomRef = useRef<HTMLDivElement>(null)
  const abortRef = useRef<AbortController | null>(null)

  // Null until the server saves a new conversation. AppShell remounts Chat to
  // show a different one, so only the first value matters here.
  const conversation = useRef(conversationId)
  const [opening, setOpening] = useState(conversationId !== null)

  useEffect(() => {
    if (!conversation.current) return
    let stale = false

    api.get(`/conversations/${conversation.current}`)
      .then((r) => {
        if (stale) return
        setMessages(
          (r.data.messages as Message[]).filter((m) => m.role === 'user' || m.role === 'assistant'),
        )
        setOpening(false)
      })
      .catch((err) => {
        if (stale) return
        if (isAxiosError(err) && err.response?.status === 404) {
          openConversation(null)
          return
        }
        setError(apiErrorMessage(err, "We couldn't open this chat. Please try again."))
        setOpening(false)
      })

    return () => { stale = true }
  }, [openConversation])

  // Follow new content, including any that arrived while another tab was open.
  const shownMessages = useRef(messages)
  useEffect(() => {
    if (!active || (shownMessages.current === messages && !status)) return
    shownMessages.current = messages
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, status, active])

  useEffect(() => {
    return () => abortRef.current?.abort()
  }, [])

  // Slow steps get a second message, so the loader never looks stuck.
  useEffect(() => {
    if (!status) return
    const timer = setTimeout(() => {
      setStatus('Still on it, this one is taking a little longer...')
    }, 12000)
    return () => clearTimeout(timer)
  }, [status])

  async function sendMessage(text = input) {
    const message = text.trim()
    if (!message || loading || opening) return

    setInput('')
    setError('')
    setStatus('Thinking...')
    setLoading(true)

    let failure = 'Genie is having trouble answering right now. Please try again in a moment.'

    const userMessage: Message = {
      id: crypto.randomUUID(),
      role: 'user',
      content: message,
    }

    const assistantId = crypto.randomUUID()

    setMessages((previous) => [
      ...previous,
      userMessage,
      { id: assistantId, role: 'assistant', content: '' },
    ])

    const updateReply = (change: (reply: Message) => Message) =>
      setMessages((previous) => previous.map((m) => (m.id === assistantId ? change(m) : m)))

    const controller = new AbortController()
    abortRef.current = controller

    try {
      const response = await fetch(`${API_URL}/chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
        },
        body: JSON.stringify({
          token: getToken(),
          session_id: conversation.current,
          message,
        }),
        signal: controller.signal,
      })

      if (!response.ok) {
        if (response.status === 401) {
          expireSession()
          return
        }
        throw new Error('Chat request failed')
      }

      let stepArgs = {}

      for await (const event of readEvents(response)) {
        if (event.type === 'conversation') {
          conversation.current = event.id
          onConversationSaved(event.id)
        }

        if (event.type === 'text') {
          updateReply((reply) => ({ ...reply, content: reply.content + (event.delta || '') }))
          setStatus('')
        }

        // What was shown so far wasn't the answer, so Genie starts again.
        if (event.type === 'text_reset') {
          updateReply((reply) => ({ ...reply, content: '' }))
          setStatus('Thinking...')
        }

        if (event.type === 'model_status') {
          setStatus(event.message || 'Thinking...')
        }

        if (event.type === 'tool_call') {
          stepArgs = event.args ?? {}
          const label = describeStep(event.name, stepArgs)
          setStatus(label)
          updateReply((reply) => ({
            ...reply,
            steps: [...(reply.steps ?? []), { name: event.name, label: label.replace('...', '') }],
          }))
        }

        if (event.type === 'tool_result') {
          setStatus(describeResult(event.name, stepArgs, event.data, event.isError))
          updateReply((reply) => ({
            ...reply,
            steps: reply.steps?.map((step, i, all) => i < all.length - 1 ? step : {
              ...step,
              failed: event.isError,
              result: event.isError ? 'not possible' : summarizeResult(event.name, event.data),
            }),
            orderId: event.name === 'place_order' && !event.isError ? event.data.order_id : reply.orderId,
          }))
          // Shows Genie's changes in the cart next to the chat right away.
          if (['add_to_cart', 'update_cart_item', 'place_order'].includes(event.name)) {
            void queryClient.invalidateQueries({ queryKey: ['cart'] })
          }
        }

        if (event.type === 'done') {
          setStatus('')
        }

        if (event.type === 'error') {
          failure = event.message || failure
          if (event.retry_at) {
            const time = new Date(event.retry_at).toLocaleString(undefined, {
              weekday: 'long',
              hour: 'numeric',
              minute: '2-digit',
            })
            failure = `Genie has reached its limit for now. Please try again after ${time}.`
          }
          throw new Error('Chat reply failed')
        }
      }

      setStatus('')
    } catch (err) {
      if (err instanceof Error && err.name === 'AbortError') return

      setError(failure)

      // Drop the unfinished reply, but never hide that an order was placed.
      setMessages((previous) =>
        previous.filter((item) => item.id !== assistantId || item.orderId),
      )
    } finally {
      setLoading(false)
      setStatus('')
      abortRef.current = null
      // Genie may have changed the cart, orders or profile.
      void queryClient.invalidateQueries()
    }
  }

  return (
    <div className="chat-layout container">
      <div className="chat-page">
        <div className="chat-heading">
          <h1>Ask Genie</h1>
          <Link to="/history" className="button secondary"><MessagesSquare size={18} /> Your chats</Link>
          <button type="button" className="button secondary" onClick={() => openConversation(null)} disabled={loading}>
            <Plus size={18} /> New chat
          </button>
        </div>

        {opening ? (
          <p className="chat-loader" role="status">Opening your chat...</p>
        ) : messages.length === 0 ? (
          <div className="chat-empty">
            <span className="genie-avatar large"><ChefHat size={30} /></span>
            <h2>What would you like to eat?</h2>
            <p>
              Tell Genie what you're craving. It knows your diet, allergies and budget, and can fill
              your cart and place the order.
            </p>
            <div className="chips">
              {suggestions.map((suggestion) => (
                <button key={suggestion} type="button" className="chip" onClick={() => sendMessage(suggestion)} disabled={loading}>
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="chat-messages">
            {messages.map((message, i) => (
              <article key={message.id} className={`chat-message ${message.role}`}>
                {message.role === 'assistant' && <span className="genie-avatar"><ChefHat size={18} /></span>}
                <div className="message-content">
                  {message.steps && (
                    <ToolTrace steps={message.steps} working={loading && i === messages.length - 1} />
                  )}
                  {message.content || (loading && (
                    <span className="chat-loader" role="status">{status || 'Thinking...'}</span>
                  ))}
                  {message.orderId && <LiveOrder id={message.orderId} />}
                </div>
              </article>
            ))}
            {status && messages.at(-1)?.content && <p className="chat-status">{status}</p>}
            <div ref={bottomRef} className="chat-end" />
          </div>
        )}

        <div className="chat-composer-area">
          <FormMessage message={error} type="error" />
          <CartBar active={active} />
          <form
            className="chat-composer"
            onSubmit={(event) => {
              event.preventDefault()
              sendMessage()
            }}
          >
            <textarea
              value={input}
              onChange={(event) => setInput(event.target.value)}
              aria-label="Message to Genie"
              placeholder="What are you craving?"
              rows={1}
              disabled={loading || opening}
              onKeyDown={(event) => {
                if (event.key === 'Enter' && !event.shiftKey) {
                  event.preventDefault()
                  sendMessage()
                }
              }}
            />
            <button type="submit" disabled={loading || !input.trim()} aria-label="Send message">
              {loading ? <LoaderCircle size={20} className="spin" /> : <ArrowUp size={20} />}
            </button>
          </form>
          <p className="muted">Genie can make mistakes. Check allergy details with the restaurant.</p>
        </div>
      </div>
      <CartPanel active={active} locked={loading} />
    </div>
  )
}
