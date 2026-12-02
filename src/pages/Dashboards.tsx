import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Activity, AlertTriangle, ArrowRight, CheckCircle2, Clock3, Droplets, Filter, MapPin, Plus, RefreshCw, ShieldCheck, Wrench } from 'lucide-react'
import type { Complaint } from '../data/mock'
import { Button, EmptyState, Input, MetricCard, SearchBox, SectionHeading, Select, StatusBadge, TableWrap, useToast } from '../components/ui'
import { ComplaintLocationPicker, type Coordinates } from '../components/ComplaintLocationPicker'
import { RowActionsMenu } from '../components/RowActionsMenu'

function Panel({ title, subtitle, action, children, className = '' }: { title: string; subtitle?: string; action?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return <section className={`panel ${className}`}><div className="panel-head"><div><h3>{title}</h3>{subtitle&&<p>{subtitle}</p>}</div>{action}</div>{children}</section>
}

function ComplaintDetailsModal({ row, onClose }: { row: Complaint; onClose: () => void }) {
  const fields: [string, string][] = [
    ['Complaint ID', row.id], ['Category', row.category], ['Location', row.area],
    ['Priority', row.priority], ['Status', row.status], ['Reported', row.date],
  ]
  return (
    <div
      onClick={onClose}
      style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,.45)', display: 'grid', placeItems: 'center', zIndex: 100 }}
    >
      <div
        role="dialog"
        aria-modal="true"
        onClick={e => e.stopPropagation()}
        style={{ background: '#fff', borderRadius: 14, padding: 24, width: 'min(480px, 92vw)', boxShadow: '0 20px 50px rgba(0,0,0,.25)' }}
      >
        <h3 style={{ margin: '0 0 16px' }}>{row.title}</h3>
        <dl style={{ display: 'grid', gridTemplateColumns: '120px 1fr', gap: '10px 12px', margin: 0, fontSize: 14 }}>
          {fields.map(([label, value]) => (
            <div key={label} style={{ display: 'contents' }}>
              <dt style={{ color: '#64748b' }}>{label}</dt>
              <dd style={{ margin: 0 }}>{value}</dd>
            </div>
          ))}
        </dl>
        {row.description && (
          <p style={{ margin: '16px 0 0', fontSize: 14, color: '#475569', whiteSpace: 'pre-wrap' }}>{row.description}</p>
        )}
        <div style={{ marginTop: 20, textAlign: 'right' }}>
          <Button variant="outline" onClick={onClose}>Close</Button>
        </div>
      </div>
    </div>
  )
}

function ComplaintTable({ rows, compact = false, onStatus, onEdit, onDelete }: {
  rows: Complaint[]
  compact?: boolean
  onStatus?: (id: string) => void
  onEdit?: (row: Complaint) => void
  onDelete?: (row: Complaint) => void | Promise<void>
}) {
  const [viewing, setViewing] = useState<Complaint | null>(null)
  if (!rows.length) return <EmptyState title="No complaints found" detail="Try adjusting your filters or search terms." />
  return (
    <>
      <TableWrap>
        <thead>
          <tr><th>COMPLAINT</th><th>LOCATION</th><th>PRIORITY</th><th>STATUS</th><th>REPORTED</th><th></th></tr>
        </thead>
        <tbody>
          {rows.slice(0, compact ? 4 : undefined).map(row => (
            <tr key={row.id}>
              <td><div className="primary-cell">{row.title}<small>{row.id} · {row.category}</small></div></td>
              <td><span className="location-cell"><MapPin size={13} />{row.area}</span></td>
              <td><StatusBadge>{row.priority}</StatusBadge></td>
              <td>
                {onStatus
                  ? <button className="status-action" onClick={() => onStatus(row.id)}><StatusBadge>{row.status}</StatusBadge></button>
                  : <StatusBadge>{row.status}</StatusBadge>}
              </td>
              <td className="muted-cell">{row.date}</td>
              <td>
                <RowActionsMenu
                  label={row.id}
                  onView={() => setViewing(row)}
                  onEdit={onEdit && (() => onEdit(row))}
                  onDelete={onDelete && (() => onDelete(row))}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </TableWrap>
      {viewing && <ComplaintDetailsModal row={viewing} onClose={() => setViewing(null)} />}
    </>
  )
}

export { CitizenDashboard } from './CitizenDashboard'


function ClipboardIcon(){return <Activity size={19}/>}

export { AdminDashboard } from './AdminDashboard'

export { FieldDashboard } from './FieldDashboard'


export function TrackingPage({ complaints, onStatus, onEdit, onDelete, allowStatusUpdates = false }: {
  complaints: Complaint[]
  onStatus: (id: string) => void
  onEdit?: (row: Complaint) => void
  onDelete?: (row: Complaint) => void | Promise<void>
  allowStatusUpdates?: boolean
}) {
  const [q,setQ]=useState('');const [status,setStatus]=useState('All statuses');const [priority,setPriority]=useState('All priorities');const [moreFilters,setMoreFilters]=useState(false)
  const filtered=useMemo(()=>complaints.filter(c=>(status==='All statuses'||c.status===status)&&(priority==='All priorities'||c.priority===priority)&&`${c.id} ${c.title} ${c.area} ${c.reporter}`.toLowerCase().includes(q.toLowerCase())),[complaints,status,priority,q])
  return <div className="page-stack"><SectionHeading title="Complaint tracking" subtitle="Monitor reports from across your community and track their resolution." action={<Button onClick={()=>location.assign('/app/complaints/new')}><Plus size={16}/>Report an issue</Button>}/><div className="metric-grid"><MetricCard label="Total reports" value={String(complaints.length).padStart(2,'0')} icon={<ClipboardIcon/>} footnote="All time"/><MetricCard label="Open" value={String(complaints.filter(c=>c.status==='Open').length).padStart(2,'0')} icon={<AlertTriangle size={19}/>} iconClass="amber" footnote="Awaiting assignment"/><MetricCard label="In progress" value={String(complaints.filter(c=>c.status==='In progress').length).padStart(2,'0')} icon={<Wrench size={19}/>} iconClass="blue" footnote="With field teams"/><MetricCard label="Resolved" value={String(complaints.filter(c=>c.status==='Resolved').length).padStart(2,'0')} icon={<CheckCircle2 size={19}/>} iconClass="green" footnote="Successfully closed"/></div><Panel title="All complaints" subtitle={`${filtered.length} reports match your filters`} action={<Button variant="outline"><RefreshCw size={14}/>Refresh</Button>}><div className="table-toolbar"><SearchBox value={q} onChange={setQ} placeholder="Search ID, issue or location..."/><Select options={['All statuses','Open','In progress','Resolved']} value={status} onChange={setStatus}/><Select options={['All priorities','Critical','High','Medium','Low']} value={priority} onChange={setPriority}/><button className={`btn btn-outline ${moreFilters?'filter-active':''}`} onClick={()=>setMoreFilters(!moreFilters)}><Filter size={15}/>{moreFilters?'Hide filters':'More filters'}</button></div>{moreFilters&&<div className="extra-filters"><Select label="Complaint type" options={['All categories','Leakage','Supply','Infrastructure','Quality']}/><Select label="Reported period" options={['Any time','Today','This week','This month']}/><span className="extra-filter-note">Filters currently apply to the records loaded from the API.</span></div>}<ComplaintTable rows={filtered} onStatus={allowStatusUpdates?onStatus:undefined} onEdit={onEdit} onDelete={onDelete}/><div className="table-bottom"><span>Showing {filtered.length} of {complaints.length} complaints</span><div><button className="btn btn-outline btn-sm" disabled>Previous</button><button className="btn btn-outline btn-sm" disabled>Next</button></div></div></Panel></div>
}

export function ComplaintForm({ onSubmit }: { onSubmit: (complaint: Omit<Complaint,'id'|'apiId'|'date'|'status'>, details: string, files: File[], coordinates: Coordinates|null) => Promise<void> }) {
  const [loading,setLoading]=useState(false);const [coordinates,setCoordinates]=useState<Coordinates|null>(null);const {message,show,clear}=useToast();const navigate=useNavigate()
  const submit=async(e:React.FormEvent<HTMLFormElement>)=>{e.preventDefault();setLoading(true);const fd=new FormData(e.currentTarget);const category=String(fd.get('category'));const files=(fd.getAll('images') as File[]).filter(file=>file.size>0);try{await onSubmit({title:String(fd.get('title')),area:String(fd.get('area')),category,priority:String(fd.get('priority')) as Complaint['priority'],reporter:'Citizen'},String(fd.get('details')||''),files,coordinates);show('Your report has been submitted successfully.');window.setTimeout(()=>navigate('/app/tracking'),700)}catch(error){show(error instanceof Error?error.message:'Unable to submit report. Please try again.')}finally{setLoading(false)}}
  return <div className="page-stack"><SectionHeading title="Report a water issue" subtitle="Tell us what’s happening. Your local team will review and respond."/><div className="form-layout"><form className="panel complaint-form" onSubmit={submit}><div className="form-intro"><span className="form-intro-icon"><FilePlusIcon/></span><div><h3>Issue details</h3><p>Fields marked with * are required.</p></div></div><Input name="title" label="What is the issue? *" placeholder="Briefly describe the problem" required/><div className="form-grid"><Select name="category" label="Issue category *" options={['Leakage','Water supply','Infrastructure damage','Water quality','Drainage','Other']}/><Select name="priority" label="How urgent is this? *" options={['Medium','High','Low']}/></div><Input name="area" label="Location or landmark *" placeholder="e.g. Near Dwarka Sector 21 Metro Station" required/><ComplaintLocationPicker value={coordinates} onChange={setCoordinates}/><div className="form-grid"><Input label="City" value="New Delhi" readOnly/><Input label="State / UT" value="Delhi" readOnly/></div><label className="field-wrap"><span className="field-label">Additional details</span><textarea className="input textarea" name="details" placeholder="Share any details that could help our team respond..." rows={4}/></label><label className="upload-box"><span className="upload-icon"><Plus size={18}/></span><span><strong>Add photos</strong><small>Help us understand the issue · JPG, PNG or WebP up to 10 MB</small></span><input type="file" name="images" accept="image/jpeg,image/png,image/webp" multiple/></label><label className="consent-check"><input type="checkbox" required/><span>I confirm that the information provided is accurate and consent to share my location with the relevant water authority.</span></label><div className="form-actions"><Button variant="outline" onClick={()=>navigate('/app/dashboard')}>Cancel</Button><Button type="submit" disabled={loading}>{loading?'Submitting...':<>Submit report <ArrowRight size={16}/></>}</Button></div></form><div className="form-aside"><div className="response-card"><span className="response-icon"><Clock3 size={19}/></span><h3>What happens next?</h3><div className="response-step"><span>01</span><p><strong>We review your report</strong><small>Your local authority checks the details.</small></p></div><div className="response-step"><span>02</span><p><strong>A team is assigned</strong><small>Field workers receive the task.</small></p></div><div className="response-step"><span>03</span><p><strong>Track every update</strong><small>Follow progress in your dashboard.</small></p></div></div><div className="form-help"><ShieldCheck size={17}/><p><strong>Your report is secure</strong><small>Only authorized water officials in your service area can view your details.</small></p></div></div></div>{message&&<button className="toast" onClick={clear}><CheckCircle2 size={17}/>{message}<span>×</span></button>}</div>
}
function FilePlusIcon(){return <Droplets size={20}/>}