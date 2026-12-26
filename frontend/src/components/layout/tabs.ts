import type { ComponentType } from 'react'

import Chat from '../../pages/auth/Chat'
import Cart from '../../pages/Cart'
import History from '../../pages/History'
import Home from '../../pages/Home'
import Orders from '../../pages/Orders'
import Profile from '../../pages/Profile'

export interface TabProps {
  /** Whether this tab is the one on screen. Tabs stay mounted while hidden. */
  active: boolean
  /** The saved conversation shown in Chat, or null for a new one. */
  conversationId: string | null
  /** Shows another conversation in Chat; null starts a new one. */
  openConversation: (id: string | null) => void
  /** Chat reports the ID its new conversation was saved under. */
  onConversationSaved: (id: string) => void
}

export const tabs: { to: string; title: string; Page: ComponentType<TabProps> }[] = [
  { to: '/home', title: 'Restaurants', Page: Home },
  { to: '/chat', title: 'Ask Genie', Page: Chat },
  { to: '/cart', title: 'Your cart', Page: Cart },
  { to: '/orders', title: 'Your orders', Page: Orders },
  { to: '/profile', title: 'Your profile', Page: Profile },
  { to: '/history', title: 'Your chats', Page: History },
]
