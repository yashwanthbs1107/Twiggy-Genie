
interface Props {
  message: string
  type?: 'error' | 'success' | 'info'
}

export default function FormMessage({ message, type = 'info' }: Props) {
  if (!message) return null

  return (
    <div className={`form-message ${type}-message`} role="status">
      {message}
    </div>
  )
}
