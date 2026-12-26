import { useQuery } from '@tanstack/react-query'
import queryClient from '../app/queryClient'
import type { User } from '../types'
import api from './api'

export function useUser(enabled = true) {
  return useQuery({
    queryKey: ['user'],
    queryFn: async () => (await api.get<{ user: User }>('/auth/me')).data.user,
    enabled,
  })
}

export async function saveUser(changes: Partial<User>): Promise<User> {
  const { data } = await api.patch<{ user: User }>('/auth/me', changes)
  queryClient.setQueryData(['user'], data.user)

  // The city, diet and allergies decide which restaurants and dishes are shown.
  void queryClient.invalidateQueries({ queryKey: ['restaurants'] })
  void queryClient.invalidateQueries({ queryKey: ['menu'] })

  return data.user
}
