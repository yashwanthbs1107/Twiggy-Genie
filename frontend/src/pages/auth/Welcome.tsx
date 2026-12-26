import { Link } from 'react-router-dom'
import AuthLayout from '../../components/auth/AuthLayout'

export default function Welcome() {
  return (
    <AuthLayout title="You're all set" subtitle="From now on you'll only see food that fits your preferences.">
      <div className="form">
        <Link to="/home" replace className="button primary wide">Browse restaurants</Link>
        <Link to="/chat" replace className="button secondary wide">Ask Genie for a suggestion</Link>
      </div>
    </AuthLayout>
  )
}
