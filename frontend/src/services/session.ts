/*
 * "Remember me" keeps the session in localStorage, which survives closing the
 * browser. Otherwise it is in sessionStorage and ends with the browser tab.
 */

import queryClient from '../app/queryClient'

const TOKEN = 'twiggy_token'
const CONVERSATION = 'twiggy_conversation'
const NOTICE = 'twiggy_notice'

export const getToken = () =>
  localStorage.getItem(TOKEN) ?? sessionStorage.getItem(TOKEN)

export function endSession() {
  localStorage.removeItem(TOKEN)
  sessionStorage.removeItem(TOKEN)
  sessionStorage.removeItem(CONVERSATION)
  // The next person to sign in must not see this one's data.
  queryClient.clear()
}

export function saveToken(token: string, remember: boolean) {
  endSession()
  const storage = remember ? localStorage : sessionStorage
  storage.setItem(TOKEN, token)
}

/** Signs out and explains why on the sign-in page. */
export function expireSession() {
  endSession()
  sessionStorage.setItem(NOTICE, 'Your session has ended. Please sign in again.')
  window.location.assign('/')
}

export const getNotice = () => sessionStorage.getItem(NOTICE) ?? ''
export const clearNotice = () => sessionStorage.removeItem(NOTICE)

export const getConversationId = () => sessionStorage.getItem(CONVERSATION)

export function saveConversationId(id: string | null) {
  if (id) sessionStorage.setItem(CONVERSATION, id)
  else sessionStorage.removeItem(CONVERSATION)
}
