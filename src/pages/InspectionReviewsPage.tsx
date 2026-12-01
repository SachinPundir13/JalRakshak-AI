import { useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, RefreshCw, ShieldCheck } from 'lucide-react'
import { Button, EmptyState, SectionHeading, StatusBadge } from '../components/ui'
import { fetchInspectionReviews, fetchPrivateImage, getVisionStatus, submitInspectionReview, type Inspection, type VisionStatus } from '../lib/api'
import { readSavedUser } from '../lib/api'
import './inspection-reviews.css'

const labels: Record<string, string> = {
  LEAKAGE: 'Visible water leakage', PIPE_DAMAGE: 'Damaged pipe', TAP_DAMAGE: 'Damaged public tap',
  WATERLOGGING: 'Waterlogging', TANK_OVERFLOW: 'Tank overflow', TANK_DAMAGE: 'Tank damage', CORROSION: 'Corrosion',
  VALVE_DAMAGE: 'Valve damage', OTHER_DAMAGE: 'Other infrastructure damage', UNCERTAIN: 'Uncertain',
}
const categoryIds = Object.keys(labels)

function PrivateImage({ path, title }: { path: string; title: string }) {
  const [url, setUrl] = useState('')
  const [error, setError] = useState(false)
  useEffect(() => {
    let objectUrl = ''
    let active = true
    fetchPrivateImage(path).then(value => { objectUrl = value; if (active) setUrl(value); else URL.revokeObjectURL(value) }).catch(() => { if (active) setError(true) })
    return () => { active = false; if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [path])
  if (error) return <div className="inspection-image-error">Authorized complaint image unavailable.</div>
  return url ? <img className="inspection-image" src={url} alt={`Complaint evidence: ${title}`} /> : <div className="inspection-image-loading" role="status">Loading authorized image…</div>
}

function ReviewCard({ item, onReviewed, taxonomy }: { item: Inspection; onReviewed: () => void; taxonomy: VisionStatus['taxonomy'] }) {
  const [category, setCategory] = useState(item.predicted_category || 'LEAKAGE')
  const [notes, setNotes] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const isDemo = item.model_type === 'demo'
  const quality = item.image_quality || item.prediction_payload.image_quality
  const categoryLabel = (id: string) => taxonomy.find(category => category.category_id === id)?.label || labels[id] || id
  const review = async (review_status: 'confirmed' | 'rejected' | 'uncertain') => {
    setSubmitting(true); setError(''); setSuccess('')
    try {
      await submitInspectionReview(item.id, { review_status, confirmed_category: review_status === 'confirmed' ? category : review_status === 'uncertain' ? 'UNCERTAIN' : null, reviewer_notes: notes.trim() || undefined })
      setSuccess('Human review recorded. Complaint status was not changed.')
      onReviewed()
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Review could not be saved.') }
    finally { setSubmitting(false) }
  }
  return <article className="panel inspection-review-card">
    <div className="inspection-review-card-head"><div><h3>{item.public_id} · {item.complaint_title}</h3><p>Inspection {item.id.slice(0, 8)} · {new Date(item.created_at).toLocaleString('en-IN')}</p></div><div className="inspection-badges"><StatusBadge>{isDemo ? 'Demo · no prediction' : 'Model result'}</StatusBadge><StatusBadge>{item.review_status.replaceAll('_', ' ')}</StatusBadge></div></div>
    <div className="inspection-review-body">
      <div className="inspection-evidence"><PrivateImage path={item.image_url || ''} title={item.complaint_title || item.public_id || 'complaint'} /><div className="inspection-quality"><strong>Image readability</strong>{quality?.assessment_available ? <><span>{quality.is_usable ? 'Usable for review' : 'Quality concerns'} · score {quality.quality_score === null ? 'N/A' : `${(quality.quality_score * 100).toFixed(0)}/100`}</span><small>Readability heuristic only; not damage confidence or a universal image-quality standard.</small><small>{quality.image_width} × {quality.image_height} px</small>{quality.warnings.length > 0 && <ul>{quality.warnings.map((warning, i) => <li key={i}>{warning}</li>)}</ul>}{quality.suggested_action && <small>{quality.suggested_action}</small>}</> : <span>Quality assessment unavailable; upload and complaint workflows continue normally.</span>}</div></div>
      <div className="inspection-finding">
        <div className={`inspection-mode-note ${isDemo ? 'demo' : ''}`}><ShieldCheck size={17}/><span>{isDemo ? 'Demonstration result: no trained model ran and no category or confidence is asserted.' : 'AI output is advisory and requires an authorized human review.'}</span></div>
        {item.predicted_category ? <div className="inspection-prediction"><small>MODEL PREDICTION</small><strong>{categoryLabel(item.predicted_category)}</strong>{item.confidence !== null && <span>Model score: {(item.confidence * 100).toFixed(1)}% · not a calibrated probability</span>}</div> : <div className="inspection-no-prediction">No model category was produced.</div>}
        <div className="inspection-model-meta"><span>Model type <strong>{item.model_type === 'demo' ? 'Demo' : 'TorchScript classifier'}</strong></span><span>Name/version <strong>{item.model_name || 'Not supplied'}{item.model_version ? ` / ${item.model_version}` : ''}</strong></span><span>Processing <strong>{item.processing_status}</strong></span></div>
        {item.alternative_categories.length > 0 && <div className="inspection-alternatives"><strong>Alternative model outputs</strong>{item.alternative_categories.map(option => <span key={option.category_id}>{categoryLabel(option.category_id)}: {(option.score * 100).toFixed(1)}% score</span>)}</div>}
        <p className="inspection-explanation">{item.prediction_payload.explanation}</p>
        {item.reviews && item.reviews.length > 0 && <div className="inspection-history"><strong>Review history</strong>{item.reviews.map(review => <div key={review.id}><span>{review.review_status} · {review.confirmed_category ? categoryLabel(review.confirmed_category) : 'No category'} · {new Date(review.reviewed_at).toLocaleString('en-IN')}</span>{review.reviewer_notes && <small>{review.reviewer_notes}</small>}</div>)}</div>}
        <div className="inspection-review-form"><label>Human observation category<select value={category} onChange={event => setCategory(event.target.value)}>{(taxonomy.length ? taxonomy : categoryIds.map(id => ({category_id:id,label:labels[id],description:'',qualifies:[],does_not_qualify:[]}))).map(item => <option key={item.category_id} value={item.category_id}>{item.label}</option>)}</select></label><label>Reviewer notes<textarea value={notes} maxLength={5000} rows={3} onChange={event => setNotes(event.target.value)} placeholder="Record visible evidence and limitations" /></label><div className="inspection-review-actions"><Button disabled={submitting} onClick={() => review('confirmed')}><CheckCircle2 size={15}/>Confirm observation</Button>{!isDemo&&<Button variant="outline" disabled={submitting} onClick={() => review('rejected')}>Reject model suggestion</Button>}<Button variant="secondary" disabled={submitting} onClick={() => review('uncertain')}>Mark uncertain</Button></div>{error && <div role="alert" className="inspection-error"><AlertTriangle size={15}/>{error}</div>}{success && <p role="status" className="inspection-success">Human review recorded. Complaint status was not changed.</p>}</div>
      </div>
    </div>
  </article>
}

export function InspectionReviewsPage() {
  const user = readSavedUser()
  const [filter, setFilter] = useState('pending')
  const [items, setItems] = useState<Inspection[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [taxonomy, setTaxonomy] = useState<VisionStatus['taxonomy']>([])
  const load = () => { setLoading(true); setError(''); fetchInspectionReviews(filter).then(setItems).catch(reason => setError(reason instanceof Error ? reason.message : 'Inspection records could not be loaded.')).finally(() => setLoading(false)) }
  useEffect(() => { load() }, [filter])
  useEffect(() => { getVisionStatus().then(value => setTaxonomy(value.taxonomy || [])).catch(() => setTaxonomy([])) }, [])
  if (user?.role !== 'department_admin' && user?.role !== 'super_admin') return <div className="panel"><EmptyState title="Restricted review workspace" detail="Only authorized Department Administrators and Super Administrators can review inspection results." /></div>
  return <div className="page-stack inspection-review-page"><SectionHeading title="AI inspection review" subtitle="Review image evidence and model output within your authorized jurisdiction. AI output never changes complaint status." action={<Button variant="outline" onClick={load}><RefreshCw size={15}/>Refresh</Button>} />
    <div className="inspection-review-toolbar"><label>Records<select value={filter} onChange={event => setFilter(event.target.value)}><option value="pending">Pending model review</option><option value="not_applicable">Demo results · no model prediction</option><option value="confirmed">Human confirmed</option><option value="rejected">Human rejected</option><option value="uncertain">Marked uncertain</option></select></label><span>Training use is not enabled. Complaint uploads are not automatically included in datasets.</span></div>
    {error && <div className="inspection-error" role="alert"><AlertTriangle size={16}/>{error}</div>}
    {loading ? <div className="panel" role="status">Loading jurisdiction-scoped inspection records…</div> : items.length ? items.map(item => <ReviewCard key={item.id} item={item} onReviewed={load} taxonomy={taxonomy}/>) : <div className="panel"><EmptyState title="No inspections in this view" detail="Inspection records appear after an authorized user requests image analysis." /></div>}
    <div className="synthetic-note"><ShieldCheck size={14}/>Image-quality scores describe readability only. Human confirmation is an observation, not a complaint status update, cause determination, or water-safety assessment.</div>
  </div>
}
