import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { MessageSquare, Trash2 } from 'lucide-react'
import queryClient from '../app/queryClient'
import type { TabProps } from '../components/layout/tabs'
import { useFeedback } from '../components/ui/feedback'
import PageMessage, { LoadError } from '../components/ui/PageMessage'
import api, { apiErrorMessage } from '../services/api'
import { formatTime } from '../services/format'
import type { Conversation } from '../types'

export default function History({ active, conversationId, openConversation }: TabProps) {
  const { confirm, toast } = useFeedback()
  const { data: chats, error, refetch } = useQuery({
    queryKey: ['conversations'],
    queryFn: async () =>
      (await api.get<{ conversations: Conversation[] }>('/conversations')).data.conversations,
    enabled: active,
  })

  async function remove(chat: Conversation) {
    const agreed = await confirm({
      title: 'Delete this chat?',
      message: `“${chat.title || 'Chat'}” will be gone for good.`,
      confirmLabel: 'Delete chat',
      cancelLabel: 'Keep it',
      danger: true,
    })
    if (!agreed) return

    try {
      await api.delete(`/conversations/${chat.id}`)
      if (chat.id === conversationId) openConversation(null)
      toast('Chat deleted')
    } catch (e) {
      toast(apiErrorMessage(e, "We couldn't delete that chat. Please try again."), 'error')
    }
    void queryClient.invalidateQueries({ queryKey: ['conversations'] })
  }

  return (
    <div className="container page narrow">
      <h1>Your chats</h1>

      {error && !chats ? (
        <LoadError error={error} what="your chats" retry={refetch} />
      ) : !chats ? (
        <div className="skeleton panel-skeleton" role="status" aria-label="Loading your chats" />
      ) : chats.length === 0 ? (
        <PageMessage
          icon={MessageSquare}
          title="No chats yet"
          action={<Link to="/chat" className="button primary">Ask Genie</Link>}
        >
          Your conversations with Genie are saved here.
        </PageMessage>
      ) : (
        <ul className="panel chat-list">
          {chats.map((chat) => (
            <li key={chat.id}>
              <Link
                to="/chat"
                onClick={() => { if (chat.id !== conversationId) openConversation(chat.id) }}
              >
                <strong>{chat.title || 'Chat'}</strong>
                <span className="muted">{formatTime(chat.updated_at)}</span>
              </Link>
              <button
                type="button"
                className="icon-button"
                aria-label={`Delete ${chat.title || 'chat'}`}
                onClick={() => remove(chat)}
              >
                <Trash2 size={18} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
