import { useState } from 'react'
import { Link } from 'react-router-dom'
import AuthLayout from '../../components/auth/AuthLayout'
import FormMessage from '../../components/ui/FormMessage'
import { apiErrorMessage } from '../../services/api'
import { requestPasswordReset } from '../../services/authService'

export default function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setLoading(true)
    setMessage('')
    setError('')

    try {
      const data = await requestPasswordReset(email)
      setMessage(data.message)
    } catch (err) {
      setError(apiErrorMessage(err, 'Could not request a reset link. Please try again.'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthLayout title="Forgot your password?" subtitle="Enter your email and we'll send you a link to choose a new one.">
      <form onSubmit={handleSubmit} className="form">
        <label className="field">
          <span>Email address</span>
          <input
            className="input"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            required
            autoComplete="email"
          />
        </label>

        <FormMessage message={message} type="info" />
        <FormMessage message={error} type="error" />

        <button className="button primary wide" type="submit" disabled={loading}>
          {loading ? 'Sending...' : 'Send reset link'}
        </button>
      </form>

      <p className="switch-auth">
        Remembered it? <Link to="/" className="text-link">Back to sign in</Link>
      </p>
    </AuthLayout>
  )
}
