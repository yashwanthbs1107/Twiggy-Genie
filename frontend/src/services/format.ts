/** The server stores UTC times like "2026-01-31 18:05:00". */
export const formatTime = (utc: string) =>
  new Date(`${utc.replace(' ', 'T')}Z`).toLocaleString(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  })

export const formatPrice = (amount: number) => `₹${amount.toLocaleString('en-IN')}`

export const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`
