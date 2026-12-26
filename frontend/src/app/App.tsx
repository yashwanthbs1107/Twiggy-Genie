import { Navigate, Outlet, Route, Routes } from 'react-router-dom'

import AppShell from '../components/layout/AppShell'
import { tabs } from '../components/layout/tabs'
import FoodPreferences from '../pages/auth/FoodPreferences'
import ForgotPassword from '../pages/auth/ForgotPassword'
import Login from '../pages/auth/Login'
import ResetPassword from '../pages/auth/ResetPassword'
import Signup from '../pages/auth/Signup'
import Welcome from '../pages/auth/Welcome'
import { getToken } from '../services/session'

const SignedIn = () => (getToken() ? <Outlet /> : <Navigate to="/" replace />)
const SignedOut = () => (getToken() ? <Navigate to="/home" replace /> : <Outlet />)

export default function App() {
  return (
    <Routes>
      <Route element={<SignedOut />}>
        <Route path="/" element={<Login />} />
        <Route path="/signup" element={<Signup />} />
      </Route>

      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />

      <Route element={<SignedIn />}>
        <Route path="/preferences" element={<FoodPreferences />} />
        <Route path="/welcome" element={<Welcome />} />

        <Route element={<AppShell />}>
          {/* AppShell renders these pages itself, to keep the tabs mounted. */}
          {tabs.map((t) => <Route key={t.to} path={t.to} element={null} />)}
          <Route path="/restaurant/:id" element={null} />
        </Route>
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
