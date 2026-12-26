import type { User } from '../types'
import api from './api'
import { saveToken } from './session'

export interface AuthResponse {
  token: string
  user: User
}

export interface SignupData {
  name: string
  email: string
  password: string
}

/** Saves the session and returns the page to open next. */
export function startSession({ token, user }: AuthResponse, remember: boolean): string {
  saveToken(token, remember)
  return user.city && user.diet ? '/home' : '/preferences'
}

export async function login(
  email: string,
  password: string,
  remember: boolean,
): Promise<AuthResponse> {
  const { data } = await api.post<AuthResponse>('/auth/login', { email, password, remember })
  return data
}

export async function googleLogin(
  credential: string,
  remember: boolean,
): Promise<AuthResponse> {
  const { data } = await api.post<AuthResponse>('/auth/google', { credential, remember })
  return data
}

export async function signup(payload: SignupData): Promise<AuthResponse> {
  const { data } = await api.post<AuthResponse>('/auth/signup', payload)
  return data
}

export async function requestPasswordReset(
  email: string,
): Promise<{ message: string }> {
  const { data } = await api.post('/auth/forgot-password', { email })
  return data
}

export async function resetPassword(
  token: string,
  password: string,
): Promise<{ message: string }> {
  const { data } = await api.post('/auth/reset-password', { token, password })
  return data
}
