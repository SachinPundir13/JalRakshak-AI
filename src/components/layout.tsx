import { useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  Activity, BarChart3, Bell, Bot, ChevronDown, ClipboardList, Database, Droplet, Droplets,
  Eye, EyeOff, FilePlus2, Gauge, Globe2, LayoutDashboard, LogOut, Map, Menu, ScanLine,
  Search, ShieldCheck, Sparkles, Tags, Users, X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Input } from './ui'
import { loginUser, logoutUser, readSavedUser, registerCitizen } from '../lib/api'
import { DemoRolePicker } from './DemoRolePicker'

/* -------------------------------------------------------------------------- */
/* Helpers                                                                    */
/* -------------------------------------------------------------------------- */

const titleCase = (name?: string) =>
  (name ?? '')
    .trim()
    .split(/\s+/)
    .map(word => (word ? word[0].toLocaleUpperCase() + word.slice(1) : word))
    .join(' ')

const initials = (name?: string) =>
  titleCase(name)
    .split(' ')
    .map(part => part[0])
    .filter(Boolean)
    .slice(0, 2)
    .join('') || 'JR'

const formatRole = (role?: string) => titleCase(role?.replaceAll('_', ' '))

/* -------------------------------------------------------------------------- */
/* Navigation config                                                          */
/* -------------------------------------------------------------------------- */

type Role = string | undefined

interface NavItem {
  label: string
  icon: LucideIcon
  to: string
  section: string
}

const NAV_ITEMS: NavItem[] = [
  { label: 'Overview', icon: LayoutDashboard, to: '/app/dashboard', section: 'WORKSPACE' },
  { label: 'Complaints', icon: ClipboardList, to: '/app/tracking', section: 'WORKSPACE' },
  { label: 'Report an issue', icon: FilePlus2, to: '/app/complaints/new', section: 'WORKSPACE' },
  { label: 'GIS monitoring', icon: Map, to: '/app/map', section: 'MONITORING' },
  { label: 'Water quality', icon: Droplets, to: '/app/quality', section: 'MONITORING' },
  { label: 'AI insights', icon: Sparkles, to: '/app/insights', section: 'MONITORING' },
  { label: 'Image analysis', icon: ScanLine, to: '/app/vision', section: 'MONITORING' },
  { label: 'Annotation tasks', icon: Tags, to: '/app/dataset-tasks', section: 'OPERATIONS' },
  { label: 'Field operations', icon: Users, to: '/app/field', section: 'OPERATIONS' },
  { label: 'Reports & analytics', icon: BarChart3, to: '/app/reports', section: 'OPERATIONS' },
  { label: 'Administration', icon: ShieldCheck, to: '/app/admin', section: 'GOVERNANCE' },
  { label: 'Dataset management', icon: Database, to: '/app/datasets', section: 'GOVERNANCE' },
  { label: 'AI research results', icon: Gauge, to: '/app/research', section: 'GOVERNANCE' },
  { label: 'Virtual assistant', icon: Bot, to: '/app/assistant', section: 'GOVERNANCE' },
]

const ADMIN_ROLES = ['department_admin', 'super_admin']
const QUALITY_ROLES = ['field_worker', ...ADMIN_ROLES]

function canSeeNavItem(item: NavItem, role: Role): boolean {
  switch (item.to) {
    case '/app/datasets':
    case '/app/research':
      return ADMIN_ROLES.includes(role ?? '')
    case '/app/dataset-tasks':
      return role === 'field_worker'
    case '/app/quality':
      return QUALITY_ROLES.includes(role ?? '')
    default:
      return true
  }
}

/* -------------------------------------------------------------------------- */
/* Shared pieces                                                              */
/* -------------------------------------------------------------------------- */

function Brand({ light = false }: { light?: boolean }) {
  return (
    <div className={`brand ${light ? 'brand-light' : ''}`}>
      <span className="brand-mark"><Droplet size={21} fill="currentColor" /></span>
      <span className="brand-type">
        <strong>JalRakshak<span> AI</span></strong>
        <small>WATER INTELLIGENCE</small>
      </span>
    </div>
  )
}

/* -------------------------------------------------------------------------- */
/* App shell: sidebar, topbar, layout                                         */
/* -------------------------------------------------------------------------- */

function Sidebar({ onClose }: { onClose?: () => void }) {
  const currentUser = readSavedUser()
  const visibleItems = NAV_ITEMS.filter(item => canSeeNavItem(item, currentUser?.role))
  const sections = [...new Set(NAV_ITEMS.map(item => item.section))]

  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <Brand />
        <button className="mobile-close icon-btn" onClick={onClose}><X size={18} /></button>
      </div>

      <div className="jurisdiction">
        <span className="juris-icon"><Globe2 size={16} /></span>
        <span>
          <strong>Authorized service area</strong>
          <small>{currentUser?.jurisdiction || 'Assigned jurisdiction'}</small>
        </span>
        <ChevronDown size={14} />
      </div>

      <nav className="side-nav">
        {sections.map(section => (
          <div className="nav-section" key={section}>
            <span className="nav-section-label">{section}</span>
            {visibleItems
              .filter(item => item.section === section)
              .map(item => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={onClose}
                  className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                >
                  <item.icon size={17} strokeWidth={1.8} />
                  <span>{item.label}</span>
                </NavLink>
              ))}
          </div>
        ))}
      </nav>

      <div className="sidebar-bottom">
        <div className="service-card">
          <div className="service-top"><span className="service-pulse" />Service data</div>
          <p>Operational records are shown according to your account permissions.</p>
          <a href="/app/reports">View reports <span>→</span></a>
        </div>
        <button className="profile-row">
          <span className="avatar">{initials(currentUser?.full_name)}</span>
          <span className="profile-text">
            <strong>{titleCase(currentUser?.full_name) || 'Account'}</strong>
            <small>{formatRole(currentUser?.role) || 'Signed out'}</small>
          </span>
          <ChevronDown size={15} />
        </button>
      </div>
    </aside>
  )
}

function Topbar({ title, onMenu }: { title: string; onMenu: () => void }) {
  const [query, setQuery] = useState('')
  const [noticeOpen, setNoticeOpen] = useState(false)
  const navigate = useNavigate()
  const user = readSavedUser()

  const submitSearch = (event: FormEvent) => {
    event.preventDefault()
    if (query.trim()) navigate('/app/tracking?q=' + encodeURIComponent(query))
  }

  const signOut = async () => {
    await logoutUser()
    navigate('/login')
  }

  return (
    <header className="topbar">
      <div className="topbar-left">
        <button className="menu-trigger icon-btn" onClick={onMenu}><Menu size={20} /></button>
        <div className="breadcrumbs">
          <span>JalRakshak AI</span>
          <span className="crumb-slash">/</span>
          <strong>{title}</strong>
        </div>
      </div>

      <form className="top-search" onSubmit={submitSearch}>
        <Search size={16} />
        <input placeholder="Search anything..." value={query} onChange={e => setQuery(e.target.value)} />
        <kbd>⌘ K</kbd>
      </form>

      <div className="top-actions">
        <span className="env-pill">Authenticated workspace</span>
        <button
          className={`icon-btn notification-btn ${noticeOpen ? 'notice-active' : ''}`}
          aria-label="Notifications"
          onClick={() => setNoticeOpen(open => !open)}
        >
          <Bell size={18} /><i />
        </button>
        <button className="top-user" onClick={signOut} title="Sign out">
          <span className="avatar">{initials(user?.full_name)}</span>
          <span>
            <strong>{titleCase(user?.full_name) || 'User'}</strong>
            <small>{formatRole(user?.role) || 'Account'} · Sign out</small>
          </span>
          <LogOut size={14} />
        </button>
      </div>

      {noticeOpen && (
        <div className="notification-popover">
          <strong>Notifications</strong>
          <p>Account notifications will appear here when available.</p>
        </div>
      )}
    </header>
  )
}

export function AppLayout({ children }: { children: ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false)
  const { pathname } = useLocation()
  const closeMobile = () => setMobileOpen(false)

  const page = NAV_ITEMS.find(item => item.to === pathname)
  const title = pathname === '/app/dashboard' ? 'Overview' : page?.label || 'Overview'

  return (
    <div className="app-shell">
      <Sidebar onClose={closeMobile} />

      <div className="main-column">
        <Topbar title={title} onMenu={() => setMobileOpen(true)} />
        <main className="page-content">
          <Outlet />
          {children}
        </main>
        <footer className="app-footer">
          <span>© 2026 JalRakshak AI · A public water infrastructure initiative</span>
          <span>
            <a href="#accessibility">Accessibility</a>
            <a href="#privacy">Privacy</a>
            <span className="footer-status"><span />Service data depends on API</span>
          </span>
        </footer>
      </div>

      {mobileOpen && (
        <div className="mobile-overlay" onClick={closeMobile}>
          <div onClick={e => e.stopPropagation()}>
            <Sidebar onClose={closeMobile} />
          </div>
        </div>
      )}
    </div>
  )
}

/* -------------------------------------------------------------------------- */
/* Landing page                                                               */
/* -------------------------------------------------------------------------- */

const LANDING_FEATURES: { icon: LucideIcon; title: string; text: string }[] = [
  {
    icon: ClipboardList,
    title: 'Citizen reporting',
    text: 'Raise an issue in minutes, track every update, and see what happens next.',
  },
  {
    icon: Map,
    title: 'GIS monitoring',
    text: 'See assets, incidents and field activity across the water network.',
  },
  {
    icon: Sparkles,
    title: 'Intelligent insights',
    text: 'Bring emerging patterns to the surface to help teams act sooner.',
  },
]

function HeroVisual() {
  return (
    <div className="hero-visual">
      <div className="hero-map">
        <div className="map-terrain">
          <span className="road road-a" />
          <span className="road road-b" />
          <span className="road road-c" />
          <span className="park park-a" />
          <span className="park park-b" />
          <span className="water-line" />
          <span className="map-label label-a">DWARKA SECTOR 12</span>
          <span className="map-label label-b">PALAM VIHAR</span>
          <span className="map-label label-c">DDA PARK</span>
          <span className="map-node node-a"><i /></span>
          <span className="map-node node-b"><i /></span>
          <span className="map-node node-c"><i /></span>
          <span className="map-node node-d"><i /></span>
        </div>

        <div className="map-card map-card-top">
          <span className="live-indicator" />
          <span>MAP PREVIEW</span>
          <strong>Illustrative water-service map</strong>
          <small>Not connected to live municipal infrastructure</small>
        </div>

        <div className="map-card map-card-bottom">
          <span className="mini-drop"><Droplet size={17} /></span>
          <span>
            <small>DATA STATUS</small>
            <strong>Demonstration preview</strong>
          </span>
          <span className="sparkline">⌁</span>
        </div>

        <div className="hero-coordinate">28°35' N &nbsp; 77°02' E</div>
      </div>

      <div className="hero-stats">
        <div><strong>Citizen</strong><small>Issue reporting</small></div>
        <i />
        <div><strong>Authority</strong><small>Scoped operations</small></div>
        <i />
        <div><strong>GIS</strong><small>Map monitoring</small></div>
      </div>
    </div>
  )
}

export function LandingPage() {
  const navigate = useNavigate()

  return (
    <div className="landing">
      <header className="landing-nav">
        <Brand />
        <nav>
          <a href="#platform">Platform</a>
          <a href="#impact">Impact</a>
          <a href="#how-it-works">How it works</a>
        </nav>
        <div className="landing-actions">
          <button className="btn btn-ghost" onClick={() => navigate('/login')}>Sign in</button>
          <button className="btn btn-primary" onClick={() => navigate('/register')}>Get started <span>→</span></button>
        </div>
        <button className="menu-trigger icon-btn"><Menu size={20} /></button>
      </header>

      <section className="hero">
        <div className="hero-copy">
          <div className="eyebrow"><span className="eyebrow-dot" />SMART WATER. STRONGER COMMUNITIES.</div>
          <h1>Every drop.<br />Accounted <span>for.</span></h1>
          <p className="hero-lede">
            One intelligent platform bringing citizens and water authorities together to protect the
            infrastructure every community depends on.
          </p>
          <div className="hero-ctas">
            <button className="btn btn-primary btn-large" onClick={() => navigate('/register')}>
              Report an issue <span>→</span>
            </button>
            <button className="btn btn-secondary btn-large" onClick={() => navigate('/app/map')}>
              <Map size={17} /> Explore GIS map
            </button>
          </div>
          <div className="hero-proof">
            <div className="proof-avatars"><span>JR</span></div>
            <span>Built for citizens and water authorities</span>
          </div>
        </div>

        <HeroVisual />

        <div className="hero-bottom-note">
          <span><Activity size={15} /> ILLUSTRATIVE PLATFORM PREVIEW</span>
          <span>BUILT FOR INDIA'S WATER FUTURE <span>↘</span></span>
        </div>
      </section>

      <section className="trust-strip" id="impact">
        <span>POWERING BETTER WATER GOVERNANCE</span>
        <strong>Citizen-first</strong><i />
        <strong>Data-informed</strong><i />
        <strong>Built for Bharat</strong><i />
        <strong>Accountable by design</strong>
      </section>

      <section className="landing-platform" id="platform">
        <div className="landing-section-label">A CONNECTED WATER ECOSYSTEM</div>
        <h2>From first report to<br />lasting resolution.</h2>
        <p>Tools for every part of the water stewardship journey — connected in one accountable platform.</p>
        <div className="feature-grid">
          {LANDING_FEATURES.map(feature => (
            <article key={feature.title}>
              <span className="feature-icon"><feature.icon size={19} /></span>
              <h3>{feature.title}</h3>
              <p>{feature.text}</p>
              <button onClick={() => navigate('/app/dashboard')}>Explore platform <span>→</span></button>
            </article>
          ))}
        </div>
      </section>

      <section className="landing-cta" id="how-it-works">
        <div>
          <span className="landing-section-label">YOUR VOICE, YOUR WATER</span>
          <h2>Better water starts<br />with being heard.</h2>
          <p>Join citizens and local teams working towards reliable, safe and accountable water services.</p>
        </div>
        <button className="btn btn-white btn-large" onClick={() => navigate('/register')}>
          Create your account <span>→</span>
        </button>
      </section>

      <footer className="landing-footer">
        <Brand />
        <span>© 2026 JalRakshak AI · Made for public service</span>
        <span>Accessibility&nbsp;&nbsp; · &nbsp;&nbsp;Privacy&nbsp;&nbsp; · &nbsp;&nbsp;Help</span>
      </footer>
    </div>
  )
}

/* -------------------------------------------------------------------------- */
/* Login / register                                                           */
/* -------------------------------------------------------------------------- */

function homeRouteForRole(role?: string) {
  if (role === 'super_admin' || role === 'department_admin') return '/app/admin'
  if (role === 'field_worker') return '/app/field'
  return '/app/dashboard'
}

export function AuthPage({ mode }: { mode: 'login' | 'register' }) {
  const navigate = useNavigate()
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [showPasswordForm, setShowPasswordForm] = useState(false)
  const [showPassword, setShowPassword] = useState(false)

  const isRegister = mode === 'register'
  const demoLoginEnabled =
    import.meta.env.DEV && import.meta.env.VITE_DEMO_LOGIN === 'true' && mode === 'login'

  const submitAuth = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setSubmitting(true)
    setError('')

    const form = new FormData(event.currentTarget)
    const email = String(form.get('email'))
    const password = String(form.get('password'))

    try {
      if (isRegister) {
        await registerCitizen({
          full_name: String(form.get('full_name')),
          email,
          password,
          phone: String(form.get('phone') || '') || undefined,
        })
      }
      const user = await loginUser(email, password)
      navigate(homeRouteForRole(user.role))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to sign in. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  if (demoLoginEnabled && !showPasswordForm) {
    return <DemoRolePicker onUseForm={() => setShowPasswordForm(true)} />
  }

  return (
    <div className="auth-page">
      <div className="auth-side">
        <Brand light />
        <div className="auth-side-content">
          <span className="eyebrow"><span className="eyebrow-dot" />A BETTER WAY TO MANAGE WATER</span>
          <h1>Stronger systems.<br /><span>Everywhere.</span></h1>
          <p>Connect with your local water authority, report concerns and help build more resilient communities.</p>
          <div className="auth-stat-row">
            <div><strong>Role-aware</strong><small>Government workflows</small></div>
            <div><strong>Location-ready</strong><small>Citizen reporting</small></div>
          </div>
        </div>
        <div className="auth-side-foot">© 2025 JalRakshak AI · Public water intelligence</div>
      </div>

      <div className="auth-main">
        <button className="auth-back" onClick={() => navigate('/')}><span>←</span> Back to home</button>

        <div className="auth-form-area">
          <div className="auth-icon"><Droplets size={22} /></div>
          <span className="auth-kicker">CITIZEN PORTAL</span>
          <h2>{isRegister ? 'Create your account' : 'Welcome back'}</h2>
          <p className="auth-sub">
            {isRegister
              ? 'Join your community in protecting water resources.'
              : 'Sign in to continue to your JalRakshak account.'}
          </p>

          <form onSubmit={submitAuth}>
            {isRegister && (
              <Input name="full_name" label="Full name" placeholder="e.g. Sachin Pundir" required />
            )}
            <Input name="email" label="Email address" type="email" placeholder="you@example.com" required />
            <Input
              name="password"
              label="Password"
              type={showPassword ? 'text' : 'password'}
              placeholder="Enter your password"
              required
              minLength={10}
              hint={isRegister ? 'Use at least 10 characters.' : undefined}
            />
            <button
              type="button"
              onClick={() => setShowPassword(visible => !visible)}
              aria-pressed={showPassword}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 6,
                marginLeft: 'auto',
                background: 'none',
                border: 'none',
                cursor: 'pointer',
                fontSize: 12,
                padding: '4px 0',
              }}
            >
              {showPassword ? <EyeOff size={14} /> : <Eye size={14} />}
              {showPassword ? 'Hide password' : 'Show password'}
            </button>
            {isRegister && (
              <Input name="phone" label="Mobile number" type="tel" placeholder="+91 98765 43210" required />
            )}
            <button type="submit" disabled={submitting} className="btn btn-primary auth-submit">
              {isRegister ? 'Create account' : 'Sign in'} <span>→</span>
            </button>
          </form>

          {error && <p className="auth-error" role="alert">{error}</p>}

          <div className="auth-switch">
            {isRegister ? 'Already have an account?' : 'New to JalRakshak?'}{' '}
            <button onClick={() => navigate(isRegister ? '/login' : '/register')}>
              {isRegister ? 'Sign in' : 'Create an account'}
            </button>
          </div>

          <div className="auth-divider"><span />OR CONTINUE WITH<span /></div>
          <button className="btn btn-outline govt-login" onClick={() => navigate('/login')}>
            <ShieldCheck size={17} />Government official portal
          </button>
          <div className="auth-note"><ShieldCheck size={14} />Your information is protected and handled securely.</div>
        </div>

        <div className="auth-footer">
          By continuing, you agree to our <a href="#terms">Terms of Service</a> and <a href="#privacy">Privacy Policy</a>.
        </div>
      </div>
    </div>
  )
}

export function PageFrame({ children }: { children: ReactNode }) {
  return <>{children}</>
}