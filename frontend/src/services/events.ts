/** Reads what the server sends, one event at a time, while it is still arriving. */
export async function* readEvents(response: Response) {
  if (!response.body) throw new Error('The server did not return a response stream.')

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { value, done } = await reader.read()
    if (done) return

    buffer += decoder.decode(value, { stream: true })
    const events = buffer.split('\n\n')
    buffer = events.pop() ?? ''

    for (const event of events) {
      const data = event.split('\n').find((line) => line.startsWith('data:'))?.slice(5).trim()
      if (data) yield JSON.parse(data)
    }
  }
}
