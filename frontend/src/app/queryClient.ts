import { QueryClient } from '@tanstack/react-query'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      gcTime: 5 * 60 * 1000,
      // Report being offline as an error instead of loading forever.
      networkMode: 'always',
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
})

export default queryClient
