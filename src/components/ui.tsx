import { useState, type ReactNode } from 'react'
import { Search, ChevronDown, Check, LoaderCircle } from 'lucide-react'

export function Button({ children, onClick, variant = 'primary', className = '', type = 'button', disabled = false }: { children: ReactNode; onClick?: () => void; variant?: 'primary' | 'secondary' | 'ghost' | 'outline'; className?: string; type?: 'button' | 'submit'; disabled?: boolean }) {
  return <button type={type} disabled={disabled} onClick={onClick} className={`btn btn-${variant} ${className}`}>{disabled ? <LoaderCircle size={16} className="spin" /> : children}</button>
}

export function Input({ label, hint, className = '', ...props }: React.InputHTMLAttributes<HTMLInputElement> & { label?: string; hint?: string }) {
  return <label className={`field-wrap ${className}`}>{label && <span className="field-label">{label}</span>}<input className="input" {...props} />{hint && <span className="field-hint">{hint}</span>}</label>
}

export function Select({ label, options, value, onChange, name }: { label?: string; options: string[]; value?: string; onChange?: (value: string) => void; name?: string }) {
  return <label className="field-wrap">{label && <span className="field-label">{label}</span>}<span className="select-wrap"><select name={name} className="input select-input" value={value} onChange={e => onChange?.(e.target.value)}>{options.map(o => <option key={o}>{o}</option>)}</select><ChevronDown size={15} /></span></label>
}

export function StatusBadge({ children }: { children: string }) {
  const cls = /resolved|good|active|complete|normal|verified|done/i.test(children) ? 'good' : /progress|review|monitor|assigned/i.test(children) ? 'warn' : /high|action|critical|overdue|urgent/i.test(children) ? 'bad' : 'neutral'
  return <span className={`badge badge-${cls}`}><span className="badge-dot" />{children}</span>
}

export function MetricCard({ label, value, change, icon, iconClass = 'teal', footnote }: { label: string; value: string; change?: string; icon: ReactNode; iconClass?: string; footnote?: string }) {
  return <article className="metric-card"><div className="metric-top"><span className="metric-label">{label}</span><span className={`metric-icon metric-icon-${iconClass}`}>{icon}</span></div><div className="metric-value">{value}</div><div className="metric-foot">{change && <span className="trend">↗ {change}</span>}<span>{footnote || 'vs. last month'}</span></div></article>
}

export function SectionHeading({ title, subtitle, action }: { title: string; subtitle?: string; action?: ReactNode }) {
  return <div className="section-heading"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</div>
}

export function EmptyState({ title, detail }: { title: string; detail: string }) {
  return <div className="empty-state"><span className="empty-icon">⌕</span><strong>{title}</strong><p>{detail}</p></div>
}

export function SearchBox({ placeholder = 'Search...', value, onChange }: { placeholder?: string; value: string; onChange: (value: string) => void }) {
  return <label className="search-box"><Search size={16} /><input placeholder={placeholder} value={value} onChange={e => onChange(e.target.value)} /></label>
}

export function Tabs({ items, value, onChange }: { items: string[]; value: string; onChange: (value: string) => void }) {
  return <div className="tabs">{items.map(item => <button key={item} className={`tab ${value === item ? 'active' : ''}`} onClick={() => onChange(item)}>{item}</button>)}</div>
}

export function Toast({ message, onClose }: { message: string; onClose: () => void }) {
  return <button className="toast" onClick={onClose}><Check size={17} />{message}<span>×</span></button>
}

export function useToast() {
  const [message, setMessage] = useState('')
  const show = (msg: string) => { setMessage(msg); window.setTimeout(() => setMessage(''), 3200) }
  return { message, show, clear: () => setMessage('') }
}

export function TableWrap({ children }: { children: ReactNode }) { return <div className="table-scroll"><table className="data-table">{children}</table></div> }
