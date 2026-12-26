import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import AuthLayout from '../../components/auth/AuthLayout'
import PasswordField from '../../components/auth/PasswordField'
import FormMessage from '../../components/ui/FormMessage'
import { apiErrorMessage } from '../../services/api'
import { resetPassword } from '../../services/authService'
import { endSession } from '../../services/session'

export default function ResetPassword() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''

  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(
    token ? '' : 'This reset link is incomplete. Please request a new one.',
  )

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()

    if (password !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }

    setLoading(true)
    setError('')

    try {
      const data = await resetPassword(token, password)
      // The reset ends existing sessions, so a saved one no longer works.
      endSession()
      navigate('/', { replace: true, state: { notice: data.message } })
    } catch (err) {
      setError(apiErrorMessage(err, 'Could not change your password. Please try again.'))
      setLoading(false)
    }
  }

  return (
    <AuthLayout title="Choose a new password" subtitle="You'll be signed out everywhere and can sign in with the new one.">
      <form onSubmit={handleSubmit} className="form">
        <PasswordField
          value={password}
          onChange={setPassword}
          label="New password"
          placeholder="At least 8 characters"
          autoComplete="new-password"
        />

        <PasswordField
          value={confirmPassword}
          onChange={setConfirmPassword}
          label="Confirm new password"
          placeholder="Type it again"
          autoComplete="new-password"
        />

        <FormMessage message={error} type="error" />

        <button className="button primary wide" type="submit" disabled={loading || !token}>
          {loading ? 'Saving...' : 'Change password'}
        </button>
      </form>

      <p className="switch-auth">
        Link not working? <Link to="/forgot-password" className="text-link">Request a new one</Link>
      </p>
    </AuthLayout>
  )
}
