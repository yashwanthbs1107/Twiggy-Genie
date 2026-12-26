import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import AuthLayout from '../../components/auth/AuthLayout'
import GoogleButton from '../../components/auth/GoogleButton'
import AuthDivider from '../../components/auth/AuthDivider'
import PasswordField from '../../components/auth/PasswordField'
import FormMessage from '../../components/ui/FormMessage'
import { apiErrorMessage } from '../../services/api'
import { login, googleLogin, startSession } from '../../services/authService'
import type { AuthResponse } from '../../services/authService'
import { clearNotice, getNotice } from '../../services/session'

export default function Login() {
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState<string>(location.state?.notice ?? '')
  const [notice, setNotice] = useState(getNotice)

  useEffect(clearNotice, [])

  async function signIn(request: () => Promise<AuthResponse>, fallback: string) {
    setLoading(true)
    setError('')
    setSuccess('')
    setNotice('')

    try {
      navigate(startSession(await request(), remember), { replace: true })
    } catch (err) {
      setError(apiErrorMessage(err, fallback))
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthLayout title="Sign in" subtitle="Welcome back. Let's find you something good.">
      <GoogleButton
        onCredential={(credential) => signIn(
          () => googleLogin(credential, remember),
          "Google sign-in isn't working right now. Please use your email instead.",
        )}
        onError={() => setError('Google sign-in failed. Please try again.')}
      />
      <AuthDivider />

      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault()
          signIn(() => login(email, password, remember), "We couldn't sign you in. Please try again.")
        }}
      >
        <label className="field">
          <span>Email address</span>
          <input
            className="input"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            autoComplete="email"
            required
          />
        </label>

        <PasswordField value={password} onChange={setPassword} />

        <div className="form-options">
          <label className="checkbox">
            <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
            Remember me
          </label>
          <Link to="/forgot-password" className="text-link">Forgot password?</Link>
        </div>

        <FormMessage message={notice} type="info" />
        <FormMessage message={error} type="error" />
        <FormMessage message={success} type="success" />

        <button className="button primary wide" type="submit" disabled={loading}>
          {loading ? 'Signing in...' : 'Sign in'}
        </button>
      </form>

      <p className="switch-auth">
        New to Twiggy? <Link to="/signup" className="text-link">Create an account</Link>
      </p>
    </AuthLayout>
  )
}
