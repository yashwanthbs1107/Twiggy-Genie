import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import AuthLayout from '../../components/auth/AuthLayout'
import GoogleButton from '../../components/auth/GoogleButton'
import AuthDivider from '../../components/auth/AuthDivider'
import PasswordField from '../../components/auth/PasswordField'
import FormMessage from '../../components/ui/FormMessage'
import { apiErrorMessage } from '../../services/api'
import { googleLogin, signup, startSession } from '../../services/authService'
import type { AuthResponse } from '../../services/authService'

export default function Signup() {
  const navigate = useNavigate()

  const [form, setForm] = useState({
    name: '',
    email: '',
    password: '',
    confirmPassword: '',
  })

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  function update(key: keyof typeof form, value: string) {
    setForm((current) => ({ ...current, [key]: value }))
  }

  async function start(request: () => Promise<AuthResponse>, fallback: string) {
    setLoading(true)
    setError('')

    try {
      navigate(startSession(await request(), true), { replace: true })
    } catch (err) {
      setError(apiErrorMessage(err, fallback))
    } finally {
      setLoading(false)
    }
  }

  function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()

    if (form.password !== form.confirmPassword) {
      setError('Passwords do not match.')
      return
    }

    start(
      () => signup({
        name: form.name.trim(),
        email: form.email.trim(),
        password: form.password,
      }),
      "We couldn't create your account. Please try again.",
    )
  }

  return (
    <AuthLayout title="Create your account" subtitle="It takes a minute. Next, we'll ask what you like to eat.">
      {/* Google creates the account on first use, and signs in to an existing one. */}
      <GoogleButton
        onCredential={(credential) => start(
          () => googleLogin(credential, true),
          "Google sign-up isn't working right now. Please use your email instead.",
        )}
        onError={() => setError('Google sign-up failed. Please try again.')}
      />
      <AuthDivider />

      <form onSubmit={handleSubmit} className="form">
        <label className="field">
          <span>Your name</span>
          <input
            className="input"
            type="text"
            value={form.name}
            onChange={(e) => update('name', e.target.value)}
            placeholder="Full name"
            autoComplete="name"
            required
          />
        </label>

        <label className="field">
          <span>Email address</span>
          <input
            className="input"
            type="email"
            value={form.email}
            onChange={(e) => update('email', e.target.value)}
            placeholder="you@example.com"
            autoComplete="email"
            required
          />
        </label>

        <PasswordField
          value={form.password}
          onChange={(value) => update('password', value)}
          label="Create a password"
          placeholder="At least 8 characters"
          autoComplete="new-password"
        />

        <PasswordField
          value={form.confirmPassword}
          onChange={(value) => update('confirmPassword', value)}
          label="Confirm password"
          placeholder="Type it again"
          autoComplete="new-password"
        />

        <FormMessage message={error} type="error" />

        <button className="button primary wide" type="submit" disabled={loading}>
          {loading ? 'Creating account...' : 'Create account'}
        </button>
      </form>

      <p className="switch-auth">
        Already have an account? <Link to="/" className="text-link">Sign in</Link>
      </p>
    </AuthLayout>
  )
}
