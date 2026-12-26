import { useRef } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { ChevronDown, LogOut, Menu, MessagesSquare, ShoppingBag, UserRound } from 'lucide-react'
import { useCart } from '../../services/cart'
import { plural } from '../../services/format'
import { endSession } from '../../services/session'
import { useUser } from '../../services/user'
import Brand from '../auth/Brand'
import { useFeedback } from '../ui/feedback'

const links = [
  { to: '/home', label: 'Restaurants' },
  { to: '/chat', label: 'Ask Genie' },
  { to: '/orders', label: 'Orders' },
]

export default function Header() {
  const navigate = useNavigate()
  const { confirm } = useFeedback()
  const { data: user } = useUser()
  const { data: cart } = useCart()
  const menu = useRef<HTMLDivElement>(null)
  const closeMenu = () => menu.current?.hidePopover()

  const count = cart?.item_count ?? 0
  const firstName = user?.name?.split(' ')[0] || 'Account'

  async function logout() {
    closeMenu()
    const agreed = await confirm({
      title: 'Log out?',
      message: "You'll need to sign in again to order or chat with Genie.",
      confirmLabel: 'Log out',
      cancelLabel: 'Stay signed in',
    })
    if (!agreed) return
    endSession()
    navigate('/')
  }

  const navLinks = links.map(({ to, label }) => (
    <NavLink key={to} to={to} className="nav-link" onClick={closeMenu}>{label}</NavLink>
  ))

  return (
    <header className="header">
      <div className="container header-row">
        <Brand to="/home" />
        <nav className="header-nav" aria-label="Main">{navLinks}</nav>

        <NavLink
          to="/cart"
          className="nav-link cart-link"
          aria-label={count ? `Cart, ${plural(count, 'item')}` : 'Cart'}
        >
          <ShoppingBag size={20} />
          <span className="cart-link-text">Cart</span>
          {count > 0 && <span className="cart-count">{count}</span>}
        </NavLink>

        <button type="button" className="menu-button" popoverTarget="account-menu" aria-label="Menu">
          <span className="menu-button-name">
            <span className="avatar">{firstName[0].toUpperCase()}</span>
            {firstName}
            <ChevronDown size={16} />
          </span>
          <Menu size={24} className="menu-button-icon" />
        </button>

        <div ref={menu} id="account-menu" popover="auto" className="menu">
          <nav className="menu-nav" aria-label="Main menu">{navLinks}</nav>
          <NavLink to="/profile" className="nav-link" onClick={closeMenu}><UserRound size={18} /> Profile</NavLink>
          <NavLink to="/history" className="nav-link" onClick={closeMenu}><MessagesSquare size={18} /> Your chats</NavLink>
          <button type="button" className="nav-link" onClick={logout}><LogOut size={18} /> Log out</button>
        </div>
      </div>
    </header>
  )
}
