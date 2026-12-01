import { useEffect, useState } from 'react'
import { AlertTriangle, History, ScanEye } from 'lucide-react'
import { Button } from '../ui'
import { createComplaintImageInspection, fetchComplaintImages, fetchComplaintInspections, fetchComplaints, type ApiComplaint, type ComplaintImage, type Inspection } from '../../lib/api'

const labels: Record<string, string> = {
  LEAKAGE: 'Visible water leakage', PIPE_DAMAGE: 'Damaged pipe', TAP_DAMAGE: 'Damaged public tap',
  TANK_OVERFLOW: 'Tank overflow', TANK_DAMAGE: 'Tank damage', CORROSION: 'Corrosion',
  VALVE_DAMAGE: 'Valve damage', OTHER_DAMAGE: 'Other infrastructure damage',
}

export function ComplaintInspectionHistory() {
  const [complaints, setComplaints] = useState<ApiComplaint[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [images, setImages] = useState<ComplaintImage[]>([])
  const [inspections, setInspections] = useState<Inspection[]>([])
  const [loadingComplaints, setLoadingComplaints] = useState(true)
  const [loadingHistory, setLoadingHistory] = useState(false)
  const [workingImageId, setWorkingImageId] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    fetchComplaints().then(rows => {
      if (!active) return
      setComplaints(rows)
      setSelectedId(rows[0]?.id || '')
    }).catch(reason => {
      if (active) setError(reason instanceof Error ? reason.message : 'Complaint history could not be loaded.')
    }).finally(() => { if (active) setLoadingComplaints(false) })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!selectedId) { setImages([]); setInspections([]); return }
    let active = true
    setLoadingHistory(true); setError('')
    Promise.all([fetchComplaintImages(selectedId), fetchComplaintInspections(selectedId)]).then(([imageRows, historyRows]) => {
      if (active) { setImages(imageRows); setInspections(historyRows) }
    }).catch(reason => {
      if (active) setError(reason instanceof Error ? reason.message : 'Complaint image history could not be loaded.')
    }).finally(() => { if (active) setLoadingHistory(false) })
    return () => { active = false }
  }, [selectedId])

  const analyze = async (imageId: string) => {
    if (!selectedId) return
    setWorkingImageId(imageId); setError('')
    try {
      await createComplaintImageInspection(selectedId, imageId)
      setInspections(await fetchComplaintInspections(selectedId))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Image analysis could not be saved.')
    } finally { setWorkingImageId('') }
  }

  return <section className="panel vision-history" aria-labelledby="vision-history-title">
    <div className="panel-head"><div><h3 id="vision-history-title"><History size={17}/> Saved complaint image history</h3><p>Analyze images attached to one of your accessible complaints. Results are saved against that complaint and follow its access permissions.</p></div></div>
    {error && (loadingComplaints || complaints.length === 0) && <div className="vision-error" role="alert"><AlertTriangle size={15}/>{error}</div>}
    {loadingComplaints ? <div className="vision-history-state" role="status">Loading accessible complaints…</div> : complaints.length === 0 ? <div className="vision-history-state">No accessible complaints are available yet. Submit a complaint with an image to create an inspection history.</div> : <>
      <label className="vision-history-select">Complaint
        <select value={selectedId} onChange={event => setSelectedId(event.target.value)}>
          {complaints.map(complaint => <option value={complaint.id} key={complaint.id}>{complaint.public_id} · {complaint.title}</option>)}
        </select>
      </label>
      {error && <div className="vision-error" role="alert"><AlertTriangle size={15}/>{error}</div>}
      {loadingHistory ? <div className="vision-history-state" role="status">Loading image and inspection history…</div> : <>
        <div className="vision-history-images"><strong>Attached images</strong>{images.length === 0 ? <p>No images are attached to this complaint.</p> : images.map((image, index) => <div className="vision-history-image" key={image.id}>
          <span>Image {index + 1}<small>{new Date(image.created_at).toLocaleString('en-IN')} · {(image.size_bytes / 1024 / 1024).toFixed(2)} MB</small></span>
          <Button variant="outline" disabled={Boolean(workingImageId)} onClick={() => analyze(image.id)}>{workingImageId === image.id ? <><span className="spin-dot"/>Saving analysis…</> : <><ScanEye size={15}/>Analyze and save</>}</Button>
        </div>)}</div>
        <div className="vision-history-results"><strong>Saved analyses ({inspections.length})</strong>{inspections.length === 0 ? <p>No saved analyses for this complaint.</p> : inspections.map(item => <article className="vision-history-result" key={item.id}>
          <div><span className="vision-history-result-title">{item.predicted_category ? labels[item.predicted_category] || item.predicted_category : 'No model prediction'}</span><small>{new Date(item.created_at).toLocaleString('en-IN')} · {item.model_type === 'demo' ? 'Demo mode' : `${item.model_name || 'Model'} ${item.model_version || ''}`}</small></div>
          <span className="vision-history-score">{item.confidence === null ? 'No confidence score' : `${(item.confidence * 100).toFixed(1)}% score`}</span>
          <p>{item.prediction_payload.explanation}</p>
        </article>)}</div>
      </>}
    </>}
  </section>
}
