import { BisCheckPanel } from './components/BisCheckPanel'
import { lazy, Suspense, useEffect, useState } from 'react'
import type { CSSProperties, ReactElement } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import type { Complaint } from './data/mock'
import { AppLayout, AuthPage, LandingPage } from './components/layout'
import { AdminDashboard, CitizenDashboard, ComplaintForm, FieldDashboard, TrackingPage } from './pages/Dashboards'
import { GISPage } from './pages/GISPage'
import { InsightsPage, QualityPage, ReportsPage } from './pages/Monitoring'
import { VisionPage } from './pages/VisionPage'
import { InspectionReviewsPage } from './pages/InspectionReviewsPage'
import { ResearchResultsPage } from './pages/ResearchResultsPage'
import { DatasetManagementPage, FieldDatasetTasksPage } from './pages/DatasetManagementPage'
import { Button, Toast, useToast } from './components/ui'
import type { Coordinates } from './components/ComplaintLocationPicker'
import {
  createComplaint,
  deleteComplaint,
  fetchComplaints,
  getAccessToken,
  readSavedUser,
  toFrontendComplaint,
  updateComplaint,
  updateComplaintStatus,
  uploadComplaintImage,
} from './lib/api'

const AssistantPage = lazy(() =>
  import('./components/assistant/JalSaathiAssistant').then(module => ({ default: module.JalSaathiAssistant })),
)

type EditChanges = { title: string; description: string; priority: string; address: string }

const overlay: CSSProperties = { position: 'fixed', inset: 0, background: 'rgba(0,0,0,.45)', display: 'grid', placeItems: 'center', zIndex: 100 }
const card: CSSProperties = { background: '#fff', borderRadius: 14, padding: 24, width: 'min(480px, 92vw)', boxShadow: '0 20px 50px rgba(0,0,0,.25)' }
const field: CSSProperties = { width: '100%', padding: '8px 10px', border: '1px solid #cbd5e1', borderRadius: 8, font: 'inherit', boxSizing: 'border-box' }

function EditComplaintModal({ row, onClose, onSave }: { row: Complaint; onClose: () => void; onSave: (changes: EditChanges) => Promise<void> }) {
  const [title, setTitle] = useState(row.title)
  const [description, setDescription] = useState(row.description ?? '')
  const [priority, setPriority] = useState(row.priority.toLowerCase())
  const [address, setAddress] = useState(row.area)
  const [saving, setSaving] = useState(false)

  const submit = async () => {
    setSaving(true)
    try {
      await onSave({ title: title.trim(), description: description.trim(), priority, address: address.trim() })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div style={overlay} onClick={onClose}>
      <div role="dialog" aria-modal="true" style={card} onClick={e => e.stopPropagation()}>
        <h3 style={{ margin: '0 0 16px' }}>Edit complaint {row.id}</h3>
        <div style={{ display: 'grid', gap: 12 }}>
          <label>Title<input style={field} value={title} onChange={e => setTitle(e.target.value)} /></label>
          <label>Description<textarea style={{ ...field, minHeight: 90 }} value={description} onChange={e => setDescription(e.target.value)} /></label>
          <label>Location<input style={field} value={address} onChange={e => setAddress(e.target.value)} /></label>
          <label>Priority
            <select style={field} value={priority} onChange={e => setPriority(e.target.value)}>
              {['low', 'medium', 'high', 'critical'].map(p => (
                <option key={p} value={p}>{p[0].toUpperCase() + p.slice(1)}</option>
              ))}
            </select>
          </label>
        </div>
        <div style={{ marginTop: 20, display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={submit} disabled={saving || !title.trim() || !address.trim()}>{saving ? 'Saving…' : 'Save changes'}</Button>
        </div>
      </div>
    </div>
  )
}

function DeleteComplaintModal({ row, onClose, onConfirm }: { row: Complaint; onClose: () => void; onConfirm: () => Promise<void> }) {
  const [busy, setBusy] = useState(false)
  const confirm = async () => {
    setBusy(true)
    try {
      await onConfirm()
    } finally {
      setBusy(false)
    }
  }
  return (
    <div style={overlay} onClick={onClose}>
      <div role="dialog" aria-modal="true" style={card} onClick={e => e.stopPropagation()}>
        <h3 style={{ margin: '0 0 8px' }}>Delete report?</h3>
        <p style={{ margin: 0, color: '#475569' }}>“{row.title}” ({row.id}) will be removed. This cannot be undone.</p>
        <div style={{ marginTop: 20, display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={confirm} disabled={busy}>{busy ? 'Deleting…' : 'Delete'}</Button>
        </div>
      </div>
    </div>
  )
}

function Workspace() {
  const [complaints, setComplaints] = useState<Complaint[]>([])
  const [editing, setEditing] = useState<Complaint | null>(null)
  const [deleting, setDeleting] = useState<Complaint | null>(null)
  const { message, show, clear } = useToast()
  const token = getAccessToken()
  const user = readSavedUser()

  const isAdmin = user?.role === 'department_admin' || user?.role === 'super_admin'
  const isStaff = user?.role === 'field_worker' || isAdmin
  const isCitizen = user?.role === 'citizen'

  useEffect(() => {
    if (!token) return
    fetchComplaints()
      .then(items => setComplaints(items.map(toFrontendComplaint)))
      .catch(error => show(error instanceof Error ? error.message : 'Could not load complaints from the API.'))
  }, [token])

  const updateStatus = (id: string) => {
    if (!token) { show('Sign in to update complaint status.'); return }
    const current = complaints.find(c => c.id === id)
    if (!current?.apiId) return
    const nextStatus =
      current.apiStatus === 'submitted' ? 'under_review'
      : current.apiStatus === 'assigned' ? 'in_progress'
      : current.apiStatus === 'in_progress' ? 'resolved'
      : null
    if (!nextStatus) {
      show(current.apiStatus === 'under_review' ? 'Assign a field worker before starting resolution.' : 'This complaint has no available status transition.')
      return
    }
    updateComplaintStatus(
      current.apiId,
      nextStatus,
      nextStatus === 'resolved' ? 'Field team completed the repair and verified service restoration.' : undefined,
    )
      .then(result => {
        setComplaints(rows => rows.map(row => (row.id === id ? toFrontendComplaint(result) : row)))
        show('Complaint status updated.')
      })
      .catch(error => show(error instanceof Error ? error.message : 'Could not update complaint status.'))
  }

  const isOwnOpen = (row: Complaint) => row.reporter === user?.id && row.apiStatus === 'submitted'

  const startEdit = (row: Complaint) => {
    if (!isOwnOpen(row)) { show('You can only edit your own complaints while they are still Open.'); return }
    setEditing(row)
  }

  const startDelete = (row: Complaint) => {
    if (!isAdmin && !isOwnOpen(row)) { show('You can only delete your own complaints while they are still Open.'); return }
    setDeleting(row)
  }

  const saveEdit = async (changes: EditChanges) => {
    if (!editing?.apiId) return
    try {
      const updated = await updateComplaint(editing.apiId, changes)
      setComplaints(rows => rows.map(r => (r.apiId === updated.id ? toFrontendComplaint(updated) : r)))
      setEditing(null)
      show('Complaint updated.')
    } catch (error) {
      show(error instanceof Error ? error.message : 'Could not update complaint.')
    }
  }

  const confirmDelete = async () => {
    if (!deleting?.apiId) return
    try {
      await deleteComplaint(deleting.apiId)
      setComplaints(rows => rows.filter(r => r.apiId !== deleting.apiId))
      setDeleting(null)
      show('Complaint deleted.')
    } catch (error) {
      show(error instanceof Error ? error.message : 'Could not delete complaint.')
    }
  }

  const addComplaint = async (
    data: Omit<Complaint, 'id' | 'apiId' | 'date' | 'status'>,
    details: string,
    files: File[],
    coordinates: Coordinates | null,
  ) => {
    if (!token) throw new Error('Sign in to submit a complaint.')
    const created = await createComplaint({
      title: data.title,
      description: details || `${data.title}. Reported at ${data.area}.`,
      category: data.category.toLowerCase().replaceAll(' ', '_'),
      priority: data.priority.toLowerCase(),
      address: data.area,
      area: data.area,
      ...(coordinates ? { latitude: coordinates.latitude, longitude: coordinates.longitude } : {}),
    })
    for (const file of files) await uploadComplaintImage(created.id, file)
    setComplaints(rows => [toFrontendComplaint(created), ...rows])
    show('Your report has been submitted to the water authority.')
  }

  if (!token) return <Navigate to="/login" replace />

 const adminOnly = (element: ReactElement) => (isAdmin ? element : <Navigate to="/app/dashboard" replace />)
const staffOnly = (element: ReactElement) => (isStaff ? element : <Navigate to="/app/dashboard" replace />)
  return (
    <div className="app-shell">
      <AppLayout>
        <div className="toast-host">{message && <Toast message={message} onClose={clear} />}</div>
        <Routes>
          <Route path="dashboard" element={<CitizenDashboard complaints={complaints} onStatus={updateStatus} userName={user?.full_name} />} />
          <Route path="admin" element={adminOnly(<AdminDashboard complaints={complaints} onStatus={updateStatus} />)} />
          <Route path="inspection-reviews" element={adminOnly(<InspectionReviewsPage />)} />
          <Route path="research" element={adminOnly(<ResearchResultsPage />)} />
          <Route path="datasets" element={adminOnly(<DatasetManagementPage />)} />
          <Route path="dataset-tasks" element={user?.role === 'field_worker' ? <FieldDatasetTasksPage /> : <Navigate to="/app/dashboard" replace />} />
          <Route path="field" element={staffOnly(<FieldDashboard complaints={complaints} onStatus={updateStatus} userName={user?.full_name} />)} />
          <Route
            path="tracking"
            element={
              <TrackingPage
                complaints={complaints}
                onStatus={updateStatus}
                onEdit={isCitizen ? startEdit : undefined}
                onDelete={isCitizen || isAdmin ? startDelete : undefined}
                allowStatusUpdates={isStaff}
              />
            }
          />
          <Route path="complaints/new" element={<ComplaintForm onSubmit={addComplaint} />} />
          <Route path="map" element={<GISPage />} />
          <Route path="quality" element={staffOnly(<QualityPage />)} />
          <Route path="insights" element={<InsightsPage />} />
          <Route path="vision" element={<VisionPage />} />
          <Route path="reports" element={adminOnly(<ReportsPage />)} />
          <Route
            path="assistant"
            element={
              <Suspense fallback={<div className="panel">Loading JalSaathi assistant…</div>}>
                <AssistantPage />
              </Suspense>
            }
          />
          <Route path="*" element={<Navigate to="/app/dashboard" replace />} />
        </Routes>
        {editing && <EditComplaintModal row={editing} onClose={() => setEditing(null)} onSave={saveEdit} />}
        {deleting && <DeleteComplaintModal row={deleting} onClose={() => setDeleting(null)} onConfirm={confirmDelete} />}
      </AppLayout>
    </div>
  )
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<AuthPage mode="login" />} />
      <Route path="/register" element={<AuthPage mode="register" />} />
      <Route path="/app/*" element={<Workspace />} />
      <Route
        path="/bis-check"
        element={
          <div style={{ maxWidth: 1000, margin: '24px auto', padding: '0 16px' }}>
            <BisCheckPanel />
          </div>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}