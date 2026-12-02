export type ApiUser = { id: string; full_name: string; email: string; role: 'citizen' | 'field_worker' | 'department_admin' | 'super_admin'; jurisdiction?: string | null; department_id?: string | null }
export type ApiComplaint = { id: string; public_id: string; title: string; description: string; category: string; priority: string; status: string; address: string; created_at: string; reporter_id: string }
export type ComplaintUpdate = Partial<{ title: string; description: string; category: string; priority: string; address: string }>
export type VisionResult = { request_id: string; status: 'classified' | 'needs_review' | 'demo_mode'; mode: 'torchscript_classifier' | 'demo'; model_type: 'torchscript_classifier' | 'demo'; model_name: string | null; model_version: string | null; predicted_category: string | null; confidence: number | null; alternative_categories: { category_id: string; score: number }[]; threshold: number; image_width: number; image_height: number; image_quality: ImageQuality | null; inference_timestamp: string; human_review_required: boolean; explanation: string; disclaimer: string }
export type VisionStatus = { mode: string; model_configured: boolean; model_available: boolean; model_type: string; model_name: string | null; model_version: string | null; supported_categories: string[]; taxonomy: { category_id: string; label: string; description: string; qualifies: string[]; does_not_qualify: string[] }[]; confidence_threshold: number; message: string }
export type ImageQuality = { assessment_available: boolean; is_usable: boolean | null; quality_score: number | null; blur_score: number | null; brightness_score: number | null; contrast_score: number | null; image_width: number | null; image_height: number | null; warnings: string[]; suggested_action: string | null }
export type InspectionReview = { id: string; inspection_id: string; reviewer_id: string; review_status: 'confirmed' | 'rejected' | 'uncertain'; confirmed_category: string | null; reviewer_notes: string | null; reviewed_at: string }
export type Inspection = { id: string; complaint_id: string; image_id: string; model_type: 'demo' | 'torchscript_classifier'; model_name: string | null; model_version: string | null; predicted_category: string | null; confidence: number | null; alternative_categories: { category_id: string; score: number }[]; prediction_payload: { status: string; threshold: number; explanation: string; image_width: number; image_height: number; image_quality?: ImageQuality }; processing_status: string; review_status: string; created_at: string; public_id?: string; complaint_title?: string; category_description?: string | null; image_url?: string; image_quality?: ImageQuality | null; reviews?: InspectionReview[] }
export type ComplaintImage = { id: string; original_filename: string; content_type: string; size_bytes: number; created_at: string }
export type InspectionAnalytics = { total_inspections: number; pending_reviews: number; confirmed_reviews: number; rejected_reviews: number; uncertain_reviews: number; demo_inspections: number; model_inspections: number; category_distribution: { category_id: string; count: number }[]; review_distribution_by_model_type: { model_type: string; review_status: string; count: number }[] }
export type GISFeature = { id: string; kind: 'incident' | 'asset' | 'maintenance'; category: string; title: string; status: string; latitude: number; longitude: number; address: string; area: string; jurisdiction: string; priority?: string | null; public_id?: string | null; reported_at?: string | null; is_synthetic: boolean; detail?: string | null }
export type GISResponse = { data_source: string; truncated: boolean; features: GISFeature[]; statistics: { total_incidents: number; open_incidents: number; assets: number; maintenance_locations: number; synthetic_features: number; by_category: { name: string; count: number }[]; by_area: { name: string; count: number }[] } }
export type QualityRecord = { id: string; asset_id: string | null; recorded_by_id: string; jurisdiction: string; jurisdiction_id: string | null; location: string; ph: number | null; turbidity_ntu: number | null; chlorine_mg_l: number | null; tds_mg_l: number | null; source: string; notes: string | null; sampled_at: string }
export type AnalyticsSummary = { total_complaints: number; open_complaints: number; in_progress_complaints: number; resolved_complaints: number; resolution_rate_percent: number; total_assets: number; quality_records: number; critical_complaints: number; high_priority_complaints: number; average_resolution_hours: number | null; active_assignments: number; active_field_workers: number; monthly_trends: { month: string; received: number; resolved: number }[]; category_distribution: { name: string; count: number }[]; status_distribution: { name: string; count: number }[] }
export type DatasetCollection = { id: string; name: string; description: string | null; department_id: string; department_name: string; jurisdiction_id: string; jurisdiction_name: string; created_by_id: string; status: 'active' | 'archived'; created_at: string; updated_at: string }
export type DatasetImage = { id: string; collection_id: string; import_id: string; content_type: string; file_size_bytes: number; image_width: number; image_height: number; source_type: string; source_organization: string; source_reference: string; source_license: string; permission_reference: string; intended_usage: string; consent_status: string; consent_reference: string | null; rights_status: string; annotation_status: string; rights_reviewer_id: string | null; rights_reviewed_at: string | null; rights_evidence_reference: string | null; created_at: string }
export type DatasetImport = { id: string; collection_id: string; uploaded_by_id: string; dataset_version: string | null; status: string; submitted_count: number; accepted_count: number; rejected_count: number; duplicate_count: number; summary: Record<string, unknown>; created_at: string; completed_at: string | null }
export type DatasetTask = { id: string; image_id: string; collection_id: string; assigned_annotator_id: string; annotator_name: string; status: string; created_at: string; submitted_at: string | null; closed_at: string | null; annotation: null | { id: string; annotator_id: string; category_id: string; notes: string; status: string; submitted_at: string; history: { id: string; actor_id: string; action: string; category_id: string | null; reason: string; reviewed_at: string }[] } }
export type DatasetReadiness = { collection_id: string; total_imported_images: number; total_image_records: number; valid_images: number; missing_storage_files: number; corrupt_storage_files: number; rights_verified: number; rights_pending: number; rights_rejected: number; rights_expired: number; rights_revoked: number; annotated_images: number; verified_annotations: number; rejected_annotations: number; counts_by_category: Record<string, number>; eligible_for_future_release: number }
export type DatasetRelease = { id: string; collection_id: string; version: string; created_by_id: string; status: string; manifest_sha256: string; image_count: number; approved_by_id: string | null; approved_at: string | null; decision_reason: string | null; created_at: string; manifest?: { records: { image_id: string; content_sha256: string; category_id: string }[]; [key: string]: unknown } }
export const datasetCategories = ['LEAKAGE','PIPE_DAMAGE','TAP_DAMAGE','TANK_OVERFLOW','TANK_DAMAGE','CORROSION','VALVE_DAMAGE','OTHER_DAMAGE','UNCERTAIN'] as const

const configuredBase = import.meta.env.VITE_API_BASE_URL as string | undefined
export const apiBase = (configuredBase || 'http://localhost:8000/api/v1').replace(/\/$/, '')
export const hasApiConfiguration = true

export function getAccessToken() { return localStorage.getItem('jr-access-token') }
export function saveSession(access: string, refresh: string) { localStorage.setItem('jr-access-token', access); localStorage.setItem('jr-refresh-token', refresh) }
export function clearSession() { localStorage.removeItem('jr-access-token'); localStorage.removeItem('jr-refresh-token'); localStorage.removeItem('jr-user') }
let refreshInFlight: Promise<string | null> | null = null
async function refreshSession() {
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      const refreshToken = localStorage.getItem('jr-refresh-token')
      if (!refreshToken) return null
      try {
        const response = await fetch(`${apiBase}/auth/refresh`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh_token: refreshToken }) })
        if (!response.ok) {
          // Only a definitive authentication rejection makes the stored refresh token invalid.
          // Transient server/rate-limit responses should not destroy a recoverable session.
          if (response.status === 401 || response.status === 403) clearSession()
          return null
        }
        const pair = await response.json() as { access_token: string; refresh_token: string }
        saveSession(pair.access_token, pair.refresh_token)
        return pair.access_token
      } catch {
        // Network failures are transient; retain the refresh token for a later retry.
        return null
      }
    })().finally(() => { refreshInFlight = null })
  }
  return refreshInFlight
}
export async function logoutUser() {
  const refreshToken = localStorage.getItem('jr-refresh-token')
  const controller = new AbortController()
  const timeout = window.setTimeout(() => controller.abort(), 3000)
  try {
    if (refreshToken) await fetch(`${apiBase}/auth/logout`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh_token: refreshToken }), signal: controller.signal })
  } catch {
    // Clear the local session even when the revocation service is unreachable.
  } finally {
    window.clearTimeout(timeout)
    clearSession()
  }
}
export function readSavedUser(): ApiUser | null { try { const raw = localStorage.getItem('jr-user'); return raw ? JSON.parse(raw) as ApiUser : null } catch { return null } }

async function request<T>(path: string, options: RequestInit = {}, authenticated = true): Promise<T> {
  const headers = new Headers(options.headers)
  if (!(options.body instanceof FormData) && options.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  const token = getAccessToken()
  if (authenticated && token) headers.set('Authorization', `Bearer ${token}`)
  let response = await fetch(`${apiBase}${path}`, { ...options, headers })
  if (authenticated && response.status === 401) {
    const accessToken = await refreshSession()
    if (accessToken) {
      headers.set('Authorization', `Bearer ${accessToken}`)
      response = await fetch(`${apiBase}${path}`, { ...options, headers })
    }
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null
    throw new Error(body?.detail || `API request failed (${response.status})`)
  }
  return response.status === 204 ? undefined as T : await response.json() as T
}

export async function registerCitizen(input: { full_name: string; email: string; password: string; phone?: string }) {
  return request<ApiUser>('/auth/register', { method: 'POST', body: JSON.stringify(input) }, false)
}
export async function loginUser(email: string, password: string) {
  const pair = await request<{ access_token: string; refresh_token: string }>('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }, false)
  saveSession(pair.access_token, pair.refresh_token)
  const user = await request<ApiUser>('/auth/me')
  localStorage.setItem('jr-user', JSON.stringify(user))
  return user
}
export async function fetchComplaints() { return request<ApiComplaint[]>('/complaints') }
export async function fetchAnalyticsSummary() { return request<AnalyticsSummary>('/admin/analytics/summary') }
export async function fetchQualityRecords(limit = 100, offset = 0) { return request<QualityRecord[]>(`/water-quality?limit=${limit}&offset=${offset}`) }
export async function createComplaint(payload: { title: string; description: string; category: string; priority: string; address: string; area?: string; latitude?: number; longitude?: number }) {
  return request<ApiComplaint>('/complaints', { method: 'POST', body: JSON.stringify(payload) })
}
export async function updateComplaintStatus(id: string, status: string, notes?: string) {
  return request<ApiComplaint>(`/complaints/${id}/status`, { method: 'PATCH', body: JSON.stringify({ status, notes }) })
}
export async function updateComplaint(id: string, payload: ComplaintUpdate) {
  return request<ApiComplaint>(`/complaints/${id}`, { method: 'PATCH', body: JSON.stringify(payload) })
}
export async function deleteComplaint(id: string) {
  return request<void>(`/complaints/${id}`, { method: 'DELETE' })
}
export async function uploadComplaintImage(id: string, file: File) {
  const body = new FormData(); body.append('file', file)
  return request(`/complaints/${id}/images`, { method: 'POST', body })
}
export async function fetchComplaintImages(id: string) { return request<ComplaintImage[]>(`/complaints/${id}/images`) }
export async function analyzeVisionImage(file: File) {
  const body = new FormData(); body.append('file', file)
  return request<VisionResult>('/vision/analyze', { method: 'POST', body })
}
export async function getVisionStatus() { return request<VisionStatus>('/vision/status') }
export async function createComplaintImageInspection(complaintId: string, imageId: string) { return request<Inspection>(`/vision/complaints/${complaintId}/images/${imageId}/inspections`, { method: 'POST' }) }
export async function fetchComplaintInspections(complaintId: string) { return request<Inspection[]>(`/vision/complaints/${complaintId}/inspections`) }
export async function fetchInspectionReviews(status: string | null = 'pending') { return request<Inspection[]>(`/vision/reviews${status ? `?status=${encodeURIComponent(status)}` : ''}`) }
export async function submitInspectionReview(id: string, payload: { review_status: 'confirmed' | 'rejected' | 'uncertain'; confirmed_category?: string | null; reviewer_notes?: string }) { return request<InspectionReview>(`/vision/inspections/${id}/reviews`, { method: 'POST', body: JSON.stringify(payload) }) }
export async function fetchInspectionAnalytics() { return request<InspectionAnalytics>('/vision/analytics') }
export async function listDatasetCollections() { return request<DatasetCollection[]>('/datasets') }
export async function createDatasetCollection(input: { name: string; description?: string; department_id: string; jurisdiction_id: string }) { return request<DatasetCollection>('/datasets', { method: 'POST', body: JSON.stringify(input) }) }
export async function fetchDatasetImports(collectionId: string) { return request<DatasetImport[]>(`/datasets/${collectionId}/imports`) }
export async function importDatasetZip(collectionId: string, file: File) { const body = new FormData(); body.append('archive', file); return request<DatasetImport>(`/datasets/${collectionId}/imports`, { method: 'POST', body }) }
export async function fetchDatasetImages(collectionId: string) { return request<DatasetImage[]>(`/datasets/${collectionId}/images?limit=100`) }
export async function fetchDatasetRightsQueue(collectionId: string, status = 'PENDING_VERIFICATION') { return request<DatasetImage[]>(`/datasets/${collectionId}/rights-queue?status=${encodeURIComponent(status)}&limit=100`) }
export async function decideDatasetRights(collectionId: string, imageId: string, input: { action: 'verify'|'reject'|'expire'|'revoke'; evidence_reference: string; consent_reference?: string; reason: string }) { return request<DatasetImage>(`/datasets/${collectionId}/images/${imageId}/rights`, { method: 'POST', body: JSON.stringify(input) }) }
export async function fetchDatasetRightsHistory(collectionId: string, imageId: string) { return request<{ id: string; reviewer_id: string; from_status: string; to_status: string; evidence_reference: string; consent_reference: string | null; reason: string; reviewed_at: string }[]>(`/datasets/${collectionId}/images/${imageId}/rights-history`) }
export async function fetchDatasetReadiness(collectionId: string) { return request<DatasetReadiness>(`/datasets/${collectionId}/readiness`) }
export async function fetchDatasetTasks(collectionId: string) { return request<DatasetTask[]>(`/datasets/${collectionId}/annotation-tasks?limit=100`) }
export async function fetchMyDatasetTasks() { return request<DatasetTask[]>('/datasets/annotation-tasks/mine?limit=100') }
export async function assignDatasetTask(collectionId: string, image_id: string, annotator_id: string) { return request<DatasetTask>(`/datasets/${collectionId}/annotation-tasks`, { method: 'POST', body: JSON.stringify({ image_id, annotator_id }) }) }
export async function submitDatasetAnnotation(taskId: string, category_id: typeof datasetCategories[number], notes: string) { return request<DatasetTask>(`/datasets/annotation-tasks/${taskId}/submission`, { method: 'POST', body: JSON.stringify({ category_id, notes }) }) }
export async function reviewDatasetAnnotation(collectionId: string, annotationId: string, input: { action: 'verify'|'reject'|'disagree'; category_id?: typeof datasetCategories[number]; reason: string }) { return request<DatasetTask>(`/datasets/${collectionId}/annotations/${annotationId}/review`, { method: 'POST', body: JSON.stringify(input) }) }
export async function adjudicateDatasetAnnotation(collectionId: string, annotationId: string, category_id: typeof datasetCategories[number], reason: string) { return request<DatasetTask>(`/datasets/${collectionId}/annotations/${annotationId}/adjudicate`, { method: 'POST', body: JSON.stringify({ category_id, reason }) }) }
export async function fetchDatasetReleases(collectionId: string) { return request<DatasetRelease[]>(`/datasets/${collectionId}/releases`) }
export async function fetchDatasetRelease(collectionId: string, releaseId: string) { return request<DatasetRelease>(`/datasets/${collectionId}/releases/${releaseId}`) }
export async function createDatasetRelease(collectionId: string, version: string) { return request<DatasetRelease>(`/datasets/${collectionId}/releases`, { method: 'POST', body: JSON.stringify({ version }) }) }
export async function decideDatasetRelease(collectionId: string, releaseId: string, action: 'approve'|'reject', reason: string) { return request<DatasetRelease>(`/datasets/${collectionId}/releases/${releaseId}/decision`, { method: 'POST', body: JSON.stringify({ action, reason }) }) }
export async function fetchDatasetDepartments() { return request<{id:string;name:string;code:string;jurisdiction_ids:string[]}[]>('/admin/departments') }
export async function fetchDatasetJurisdictions() { return request<{id:string;name:string;code:string;level:string}[]>('/admin/jurisdictions') }
export async function fetchDatasetWorkers(collectionId: string) { return request<{id:string;full_name:string;department_id:string|null;jurisdiction:string|null}[]>(`/datasets/${collectionId}/annotators`) }
async function authorizedBlob(path: string) {
  const headers = new Headers(); const token = getAccessToken(); if (token) headers.set('Authorization', `Bearer ${token}`)
  let response = await fetch(`${apiBase}${path}`, { headers })
  if (response.status === 401) { const refreshed = await refreshSession(); if (refreshed) { headers.set('Authorization', `Bearer ${refreshed}`); response = await fetch(`${apiBase}${path}`, { headers }) } }
  if (!response.ok) { const body = await response.json().catch(() => null) as {detail?:string}|null; throw new Error(body?.detail || `Download failed (${response.status})`) }
  return response.blob()
}
export async function fetchDatasetPrivateImage(collectionId: string, imageId: string) { return URL.createObjectURL(await authorizedBlob(`/datasets/${collectionId}/images/${imageId}/download`)) }
export async function fetchAssignedDatasetImage(taskId: string) { return URL.createObjectURL(await authorizedBlob(`/datasets/annotation-tasks/${taskId}/image`)) }
export async function exportDatasetRelease(collectionId: string, releaseId: string) {
  const headers = new Headers(); const token = getAccessToken(); if (token) headers.set('Authorization', `Bearer ${token}`)
  let response = await fetch(`${apiBase}/datasets/${collectionId}/releases/${releaseId}/export`, { method: 'POST', headers })
  if (response.status === 401) { const refreshed = await refreshSession(); if (refreshed) { headers.set('Authorization', `Bearer ${refreshed}`); response = await fetch(`${apiBase}/datasets/${collectionId}/releases/${releaseId}/export`, { method: 'POST', headers }) } }
  if (!response.ok) { const body = await response.json().catch(() => null) as {detail?:string}|null; throw new Error(body?.detail || `Export failed (${response.status})`) }
  return response.blob()
}
export async function fetchPrivateImage(path: string) {
  const headers = new Headers(); const token = getAccessToken(); if (token) headers.set('Authorization', `Bearer ${token}`)
  let response = await fetch(`${apiBase}${path}`, { headers })
  if (response.status === 401) { const refreshed = await refreshSession(); if (refreshed) { headers.set('Authorization', `Bearer ${refreshed}`); response = await fetch(`${apiBase}${path}`, { headers }) } }
  if (!response.ok) throw new Error('Inspection image could not be loaded.')
  return URL.createObjectURL(await response.blob())
}
export async function fetchGISFeatures(filters: { bounds?: { west: number; south: number; east: number; north: number } | null; statuses?: string[]; categories?: string[]; search?: string; layers?: string[] }) {
  const query = new URLSearchParams()
  if (filters.bounds) for (const [key, value] of Object.entries(filters.bounds)) query.set(key, value.toFixed(5))
  for (const status of filters.statuses || []) query.append('status', status)
  for (const category of filters.categories || []) query.append('category', category)
  for (const layer of filters.layers || ['incidents', 'assets', 'maintenance']) query.append('layers', layer)
  if (filters.search) query.set('search', filters.search)
  return request<GISResponse>(`/gis/features?${query.toString()}`)
}

const statusLabels: Record<string, ApiComplaint['status']> = { submitted: 'Open', under_review: 'In progress', assigned: 'In progress', in_progress: 'In progress', resolved: 'Resolved', rejected: 'Resolved' }
export function toFrontendComplaint(item: ApiComplaint) {
  return { id: item.public_id, apiId: item.id, apiStatus: item.status, title: item.title, description:item.description, area: item.address, category: item.category, status: statusLabels[item.status] || 'Open', priority: item.priority[0].toUpperCase() + item.priority.slice(1), date: new Date(item.created_at).toLocaleString('en-IN'), reporter: item.reporter_id } as import('../data/mock').Complaint
}
