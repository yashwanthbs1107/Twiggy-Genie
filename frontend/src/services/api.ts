import axios from 'axios'
import { expireSession, getToken } from './session'

export const API_URL: string = import.meta.env.VITE_API_URL || '/api'

const api = axios.create({
  baseURL: API_URL,
  timeout: 20000,
  headers: {
    'Content-Type': 'application/json',
  },
})

api.interceptors.request.use((config) => {
  const token = getToken()

  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }

  return config
})

// Here a 401 means the details were wrong, not that a session ended.
const signInPaths = /^\/auth\/(login|google|signup|forgot-password|reset-password)$/

api.interceptors.response.use(undefined, (error) => {
  if (
    axios.isAxiosError(error)
    && error.response?.status === 401
    && !signInPaths.test(error.config?.url ?? '')
  ) {
    expireSession()
  }

  return Promise.reject(error)
})

/** A message for people: never status codes or technical details. */
export function apiErrorMessage(error: unknown, fallback: string): string {
  if (!axios.isAxiosError(error)) return fallback

  const { response } = error

  if (!response) {
    return "We can't reach Twiggy right now. Please check your connection and try again."
  }

  const message = response.data?.detail?.message ?? response.data?.message

  // Only 4xx messages are written for people; server faults use the page's own wording.
  if (response.status < 500 && typeof message === 'string') return message

  return fallback
}

/** The server's name for what went wrong, for deciding what to do next. */
export const apiErrorCode = (error: unknown): string | undefined =>
  axios.isAxiosError(error) ? error.response?.data?.error : undefined

export default api
