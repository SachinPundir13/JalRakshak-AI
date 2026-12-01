import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ClipboardCheck, Droplets, ShieldCheck, Smartphone } from 'lucide-react'
import { loginUser } from '../lib/api'

// LOCAL DEMO ONLY. AuthPage renders this only in the Vite dev server (import.meta.env.DEV) and only when
// VITE_DEMO_LOGIN=true. The password comes from the developer's own .env (VITE_DEMO_PASSWORD), never from source.
// Sign-in is the real API login, so every backend role and jurisdiction check stays active.
const roles = [
  { key: 'citizen', title: 'Citizen', tagline: 'The JalRakshak app for residents.', accent: 'blue', Icon: Smartphone,
    bullets: ['Report leaks with a photo and location', 'Track your complaints to resolution', 'Check water quality against BIS limits'],
    account: 'Sachin Pundir', email: 'citizen.demo@example.com', cta: 'Log in as citizen' },
  { key: 'worker', title: 'Field worker', tagline: 'The task view for the person on site.', accent: 'teal', Icon: ClipboardCheck,
    bullets: ['See complaints assigned to you', 'Move a job through allowed status steps', 'Record what you found on site'],
    account: 'Demo Field Worker', email: 'worker.demo@example.com', cta: 'Log in as field worker' },
  { key: 'admin', title: 'Department admin', tagline: 'The department\'s monitoring console.', accent: 'navy', Icon: ShieldCheck,
    bullets: ['Scoped dashboard, GIS and water quality', 'Assign complaints to field workers', 'Inspection reviews, datasets and AI research results'],
    account: 'Demo Department Admin', email: 'admin.demo@example.com', cta: 'Log in as department admin' },
] as const

function homeFor(role: string) {
  return role === 'super_admin' || role === 'department_admin' ? '/app/admin' : role === 'field_worker' ? '/app/field' : '/app/dashboard'
}

export function DemoRolePicker({ onUseForm }: { onUseForm: () => void }) {
  const navigate = useNavigate()
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const password = (import.meta.env.VITE_DEMO_PASSWORD as string | undefined) ?? ''

  const signIn = async (key: string, email: string) => {
    setBusy(key); setError('')
    try { navigate(homeFor((await loginUser(email, password)).role)) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Unable to sign in. Is the API running and are the demo accounts created?') }
    finally { setBusy('') }
  }

  return <div className="demo-picker">
    <div className="demo-picker-inner">
      <span className="demo-eyebrow"><Droplets size={15} />JALRAKSHAK AI · LOCAL DEMO</span>
      <h1>One water system, three people.</h1>
      <p className="demo-lead">Residents report problems, field workers resolve them, and department admins see the whole picture. To follow one complaint from report to resolution, open each role in its own private window or a different browser, because sign-in is stored per browser profile and tabs would sign each other out.</p>
      {!password && <p className="demo-warning" role="alert">Demo sign-in is enabled but VITE_DEMO_PASSWORD is not set in your .env. Add it and restart <code>npm run dev</code>.</p>}
      <div className="demo-grid">
        {roles.map(({ key, title, tagline, accent, Icon, bullets, account, email, cta }) =>
          <section key={key} className={`demo-card demo-${accent}`} aria-label={title}>
            <span className="demo-icon"><Icon size={22} /></span>
            <h2>{title}</h2>
            <p className="demo-tagline">{tagline}</p>
            <ul>{bullets.map(item => <li key={item}>{item}</li>)}</ul>
            <label>Demo account<select aria-label={`${title} demo account`}><option>{account}</option></select></label>
            <label>Area<select aria-label={`${title} demo area`}><option>Dwarka Ward (demo)</option></select></label>
            <button type="button" className="demo-cta" disabled={!password || Boolean(busy)} onClick={() => signIn(key, email)}>{busy === key ? 'Signing in…' : `${cta} →`}</button>
          </section>)}
      </div>
      {error && <p className="demo-error" role="alert">{error}</p>}
      <div className="demo-foot">
        <p><strong>For the demo:</strong> these accounts exist only on your local demo database and use the real sign-in, so every role and jurisdiction check stays active. AI predictions stay off.</p>
        <div className="demo-links"><button type="button" onClick={onUseForm}>Sign in with email and password</button><span>·</span><button type="button" onClick={() => navigate('/register')}>Create a citizen account</button></div>
      </div>
    </div>
  </div>
}
