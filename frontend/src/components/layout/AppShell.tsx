import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { matchPath, useLocation } from 'react-router-dom'
import Restaurant from '../../pages/Restaurant'
import { getConversationId, saveConversationId } from '../../services/session'
import Header from './Header'
import { tabs } from './tabs'

export default function AppShell() {
  const { pathname } = useLocation()
  const restaurantId = matchPath('/restaurant/:id', pathname)?.params.id
  const tab = tabs.find((t) => matchPath(t.to, pathname))
  const current = tab?.to ?? pathname

  // Tabs mount on first visit and then stay mounted, so their state survives switching.
  const [visited, setVisited] = useState<string[]>([])
  if (tab && !visited.includes(tab.to)) setVisited([...visited, tab.to])

  // Kept for this browser tab, so a page refresh reopens the same conversation.
  const [chat, setChat] = useState(() => ({ id: getConversationId(), key: 0 }))
  useEffect(() => saveConversationId(chat.id), [chat.id])

  // A new key remounts Chat, which then loads the conversation from scratch.
  const openConversation = useCallback(
    (id: string | null) => setChat((current) => ({ id, key: current.key + 1 })),
    [],
  )
  const onConversationSaved = useCallback(
    (id: string) => setChat((current) => ({ ...current, id })),
    [],
  )

  // All tabs share the window's scrollbar, so remember the position of each one.
  const scrollPositions = useRef<Record<string, number>>({})
  useLayoutEffect(() => {
    window.scrollTo(0, scrollPositions.current[current] ?? 0)
    if (!tab) return
    document.title = `${tab.title} | Twiggy Genie`
    const remember = () => { scrollPositions.current[current] = window.scrollY }
    window.addEventListener('scroll', remember, { passive: true })
    return () => window.removeEventListener('scroll', remember)
  }, [current, tab])

  return (
    <div className="shell">
      <Header />
      <main className="shell-main">
        {tabs.filter((t) => visited.includes(t.to)).map(({ to, Page }) => (
          <div key={to} hidden={to !== current}>
            <Page
              key={to === '/chat' ? chat.key : to}
              active={to === current}
              conversationId={chat.id}
              openConversation={openConversation}
              onConversationSaved={onConversationSaved}
            />
          </div>
        ))}
        {restaurantId && <Restaurant key={restaurantId} id={restaurantId} />}
      </main>
      {current !== '/chat' && (
        <footer className="footer">
          <div className="container footer-row">
            <span>© {new Date().getFullYear()} Twiggy Genie</span>
            <a href="/photo-credits.html">Photo credits</a>
          </div>
        </footer>
      )}
    </div>
  )
}
