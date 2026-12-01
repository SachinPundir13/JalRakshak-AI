import { useEffect, useMemo, useState } from 'react'
import { Archive, Check, Download, FileUp, Image as ImageIcon, RefreshCw, ShieldCheck, Tags } from 'lucide-react'
import { Button, EmptyState, SectionHeading, StatusBadge } from '../components/ui'
import {
  adjudicateDatasetAnnotation, assignDatasetTask, createDatasetCollection, createDatasetRelease,
  datasetCategories, decideDatasetRelease, decideDatasetRights, exportDatasetRelease,
  fetchDatasetDepartments, fetchDatasetImages, fetchDatasetImports, fetchDatasetPrivateImage,
  fetchDatasetReadiness, fetchDatasetReleases, fetchDatasetTasks, fetchDatasetJurisdictions, fetchDatasetRightsQueue,
  fetchDatasetRightsHistory, fetchDatasetRelease, fetchMyDatasetTasks,
  fetchDatasetWorkers, importDatasetZip, reviewDatasetAnnotation, listDatasetCollections,
  readSavedUser, submitDatasetAnnotation, fetchAssignedDatasetImage,
  type DatasetCollection, type DatasetImage, type DatasetImport,
  type DatasetReadiness, type DatasetRelease, type DatasetTask,
} from '../lib/api'
import './datasets.css'

const categoryLabels: Record<string, string> = {
  LEAKAGE: 'Visible leakage', PIPE_DAMAGE: 'Damaged pipe', TAP_DAMAGE: 'Damaged public tap',
  TANK_OVERFLOW: 'Tank overflow', TANK_DAMAGE: 'Tank damage', CORROSION: 'Corrosion',
  VALVE_DAMAGE: 'Valve damage', OTHER_DAMAGE: 'Other damage', UNCERTAIN: 'Uncertain',
}
const tabs = ['Overview', 'Imports & images', 'Rights review', 'Annotations', 'Readiness', 'Releases']

function PrivateDatasetImage({ collectionId, imageId }: { collectionId: string; imageId: string }) {
  const [url, setUrl] = useState('')
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let active = true; let local = ''
    fetchDatasetPrivateImage(collectionId, imageId).then(value => { local = value; if (active) setUrl(value); else URL.revokeObjectURL(value) }).catch(() => { if (active) setFailed(true) })
    return () => { active = false; if (local) URL.revokeObjectURL(local) }
  }, [collectionId, imageId])
  if (failed) return <div className="dataset-image-placeholder">Private image unavailable</div>
  return url ? <img className="dataset-image-thumb" src={url} alt="Privately served dataset image for review" /> : <div className="dataset-image-placeholder" role="status">Loading image…</div>
}

function CollectionSetup({ onCreated }: { onCreated: (value: DatasetCollection) => void }) {
  const actor = readSavedUser()
  const [departments, setDepartments] = useState<{id:string;name:string;jurisdiction_ids:string[]}[]>([])
  const [jurisdictions, setJurisdictions] = useState<{id:string;name:string;code:string;level:string}[]>([])
  const [departmentId, setDepartmentId] = useState(actor?.department_id || '')
  const [jurisdictionId, setJurisdictionId] = useState('')
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { Promise.all([fetchDatasetDepartments(), fetchDatasetJurisdictions()]).then(([d,j]) => { setDepartments(d); setJurisdictions(j); const department = d.find(row => row.id === (actor?.department_id || d[0]?.id)); if (department) setDepartmentId(department.id) }).catch(reason => setError(reason instanceof Error ? reason.message : 'Authorized collection scope could not be loaded.')) }, [])
  const availableJurisdictions = useMemo(() => { const ids = departments.find(row => row.id === departmentId)?.jurisdiction_ids || []; return jurisdictions.filter(row => ids.includes(row.id)) }, [departments, jurisdictions, departmentId])
  useEffect(() => { if (!availableJurisdictions.some(row => row.id === jurisdictionId)) setJurisdictionId(availableJurisdictions[0]?.id || '') }, [availableJurisdictions, jurisdictionId])
  const create = async () => {
    setBusy(true); setError('')
    try { const saved = await createDatasetCollection({ name: name.trim(), description: description.trim() || undefined, department_id: departmentId, jurisdiction_id: jurisdictionId }); onCreated(saved); setName(''); setDescription('') }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Collection could not be created.') }
    finally { setBusy(false) }
  }
  return <section className="dataset-create panel"><div><h3>Create a collection</h3><p>Collection ownership is fixed to an authorized department and jurisdiction.</p></div><div className="dataset-create-grid"><label>Collection name<input value={name} onChange={event => setName(event.target.value)} minLength={2} maxLength={160} /></label><label>Department<select value={departmentId} onChange={event => setDepartmentId(event.target.value)} disabled={actor?.role === 'department_admin'}>{departments.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>Jurisdiction<select value={jurisdictionId} onChange={event => setJurisdictionId(event.target.value)}>{availableJurisdictions.map(item => <option key={item.id} value={item.id}>{item.name} · {item.level}</option>)}</select></label><label>Description<input value={description} onChange={event => setDescription(event.target.value)} maxLength={2000} /></label></div>{error && <div className="dataset-alert" role="alert">{error}</div>}<Button disabled={busy || name.trim().length < 2 || !departmentId || !jurisdictionId} onClick={create}>Create collection</Button></section>
}

export function DatasetManagementPage() {
  const actor = readSavedUser()
  const [collections, setCollections] = useState<DatasetCollection[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [tab, setTab] = useState('Overview')
  const [images, setImages] = useState<DatasetImage[]>([])
  const [pendingRights, setPendingRights] = useState<DatasetImage[]>([])
  const [imports, setImports] = useState<DatasetImport[]>([])
  const [readiness, setReadiness] = useState<DatasetReadiness | null>(null)
  const [tasks, setTasks] = useState<DatasetTask[]>([])
  const [releases, setReleases] = useState<DatasetRelease[]>([])
  const [workers, setWorkers] = useState<{id:string;full_name:string;department_id:string|null}[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [zipFile, setZipFile] = useState<File | null>(null)
  const [version, setVersion] = useState('')

  const selected = collections.find(row => row.id === selectedId) || null
  const refreshCollections = async (preferId?: string) => {
    setError(''); const rows = await listDatasetCollections(); setCollections(rows)
    if (rows.length) setSelectedId(current => preferId && rows.some(row => row.id === preferId) ? preferId : rows.some(row => row.id === current) ? current : rows[0].id)
    else setSelectedId('')
  }
  useEffect(() => { setLoading(true); refreshCollections().catch(reason => setError(reason instanceof Error ? reason.message : 'Collections could not be loaded.')).finally(() => setLoading(false)) }, [])
  useEffect(() => {
    if (!selected) return
    let active = true
    setLoading(true); setError('')
    Promise.allSettled([
      fetchDatasetImages(selected.id), fetchDatasetImports(selected.id), fetchDatasetReadiness(selected.id),
      fetchDatasetTasks(selected.id), fetchDatasetReleases(selected.id), fetchDatasetWorkers(selected.id), fetchDatasetRightsQueue(selected.id),
    ]).then(results => {
      if (!active) return
      const setters = [setImages, setImports, setReadiness, setTasks, setReleases, setWorkers, setPendingRights] as const
      const failures: string[] = []
      results.forEach((result, index) => { if (result.status === 'fulfilled') setters[index](result.value as never); else failures.push(result.reason instanceof Error ? result.reason.message : 'Some collection data could not be loaded.') })
      if (failures.length) setError(failures[0])
    }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [selectedId, collections.length])

  const refreshData = async (announce = true) => {
    if (!selected) return
    setLoading(true); setError('')
    try { const [i, im, r, t, re, rights] = await Promise.all([fetchDatasetImages(selected.id), fetchDatasetImports(selected.id), fetchDatasetReadiness(selected.id), fetchDatasetTasks(selected.id), fetchDatasetReleases(selected.id), fetchDatasetRightsQueue(selected.id)]); setImages(i); setImports(im); setReadiness(r); setTasks(t); setReleases(re); setPendingRights(rights); if (announce) setNotice('Collection data refreshed.') }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Collection data could not be refreshed.') }
    finally { setLoading(false) }
  }
  const perform = async (operation: () => Promise<unknown>, message: string) => { setBusy(true); setError(''); setNotice(''); try { await operation(); await refreshData(false); setNotice(message) } catch (reason) { setError(reason instanceof Error ? reason.message : 'The requested action could not be completed.') } finally { setBusy(false) } }
  const submitImport = () => { if (!selected || !zipFile) return; void perform(async () => { const result = await importDatasetZip(selected.id, zipFile); setZipFile(null); return result }, 'ZIP import completed. Review the returned import summary and image records.') }
  const createRelease = () => { if (selected && version.trim()) void perform(() => createDatasetRelease(selected.id, version.trim()), 'Immutable release snapshot created and queued for independent approval.') }
  const downloadRelease = async (release: DatasetRelease) => { if (!selected) return; setBusy(true); setError(''); try { const blob = await exportDatasetRelease(selected.id, release.id); const url = URL.createObjectURL(blob); const link = document.createElement('a'); link.href = url; link.download = `dataset-${release.version}.zip`; link.click(); URL.revokeObjectURL(url); setNotice('Approved dataset export downloaded and audited.') } catch (reason) { setError(reason instanceof Error ? reason.message : 'Dataset export failed.') } finally { setBusy(false) } }

  const actionsForRights = (image: DatasetImage, action: 'verify'|'reject'|'expire'|'revoke') => {
    if (!selected) return
    const evidence = window.prompt('Enter a rights evidence reference (document or registry ID):')
    if (!evidence?.trim()) return
    const reason = window.prompt('Record the reviewer rationale:')
    if (!reason?.trim()) return
    const consent = image.source_type === 'citizen_complaint' && action === 'verify' ? window.prompt('Purpose-specific consent reference:') || undefined : undefined
    void perform(() => decideDatasetRights(selected.id, image.id, { action, evidence_reference: evidence.trim(), consent_reference: consent, reason: reason.trim() }), `Rights status updated to ${action}.`)
  }

  if (actor?.role !== 'department_admin' && actor?.role !== 'super_admin') return <div className="panel"><EmptyState title="Restricted dataset workspace" detail="Dataset collection and governance access requires an authorized department or super administrator account." /></div>
  return <div className="page-stack dataset-page">
    <SectionHeading title="Dataset management" subtitle="Manage department-owned image collections, rights, annotations, and audited releases." action={<Button variant="outline" onClick={() => void refreshData()} disabled={!selected || loading}><RefreshCw size={15}/>Refresh</Button>} />
    {error && <div className="dataset-alert" role="alert">{error}</div>}{notice && <div className="dataset-success" role="status"><Check size={16}/>{notice}</div>}
    <CollectionSetup onCreated={async row => { await refreshCollections(row.id); setNotice('Collection created in its authorized scope.') }} />
    {loading && !selected ? <div className="panel" role="status">Loading authorized collections…</div> : collections.length === 0 ? <div className="panel"><EmptyState title="No dataset collections yet" detail="Create a collection above to begin secure image intake and review." /></div> : <>
      <section className="dataset-collection-bar panel"><div><small>AUTHORIZED COLLECTION</small><select aria-label="Dataset collection" value={selectedId} onChange={event => setSelectedId(event.target.value)}>{collections.map(item => <option key={item.id} value={item.id}>{item.name} · {item.jurisdiction_name}</option>)}</select></div><StatusBadge>{selected?.status || 'active'}</StatusBadge><span>{selected?.department_name} · {selected?.jurisdiction_name}</span></section>
      <nav className="dataset-tabs" aria-label="Dataset workflow">{tabs.map(item => <button key={item} className={tab === item ? 'selected' : ''} onClick={() => setTab(item)}>{item}</button>)}</nav>
      {loading ? <div className="panel" role="status">Loading collection records…</div> : selected && <>
        {tab === 'Overview' && <Overview collection={selected} readiness={readiness} imports={imports} images={images} onOpen={setTab}/>} 
        {tab === 'Imports & images' && <ImportImages collection={selected} imports={imports} images={images} file={zipFile} setFile={setZipFile} busy={busy} onImport={submitImport}/>} 
        {tab === 'Rights review' && <RightsReview collection={selected} images={images} pending={pendingRights} busy={busy} onAction={actionsForRights}/>} 
        {tab === 'Annotations' && <Annotations collection={selected} images={images} tasks={tasks} workers={workers} busy={busy} onAssign={(imageId, workerId) => void perform(() => assignDatasetTask(selected.id, imageId, workerId), 'Annotation task assigned to an authorized field worker.')} onReview={(annotationId, input) => void perform(() => reviewDatasetAnnotation(selected.id, annotationId, input), 'Independent annotation review recorded.')} onAdjudicate={(annotationId, category, reason) => void perform(() => adjudicateDatasetAnnotation(selected.id, annotationId, category, reason), 'Annotation disagreement adjudicated.')}/>} 
        {tab === 'Readiness' && <Readiness readiness={readiness}/>} 
        {tab === 'Releases' && <Releases collection={selected} releases={releases} version={version} setVersion={setVersion} actorId={actor.id} busy={busy} onCreate={createRelease} onDecision={(release, action) => { const reason = window.prompt(action === 'approve' ? 'Approval rationale:' : 'Rejection rationale:'); if (reason?.trim()) void perform(() => decideDatasetRelease(selected.id, release.id, action, reason.trim()), `Release ${action}d.`) }} onExport={downloadRelease}/>} 
      </>}
    </>}
  </div>
}

function Overview({ collection, readiness, imports, images, onOpen }: { collection: DatasetCollection; readiness: DatasetReadiness | null; imports: DatasetImport[]; images: DatasetImage[]; onOpen: (tab:string)=>void }) {
  const cards = [['Imported images', readiness?.total_imported_images], ['Rights verified', readiness?.rights_verified], ['Verified labels', readiness?.verified_annotations], ['Release eligible', readiness?.eligible_for_future_release]] as const
  return <div className="dataset-overview"><div className="dataset-metrics">{cards.map(([label,value])=><article className="dataset-metric" key={label}><small>{label}</small><strong>{value ?? '—'}</strong><span>Database-backed collection count</span></article>)}</div><div className="dataset-columns"><section className="panel"><h3>{collection.name}</h3><p>{collection.description || 'No collection description was provided.'}</p><dl><div><dt>Department</dt><dd>{collection.department_name}</dd></div><div><dt>Jurisdiction</dt><dd>{collection.jurisdiction_name}</dd></div><div><dt>Images</dt><dd>{images.length} in current page</dd></div><div><dt>Imports</dt><dd>{imports.length} recorded</dd></div></dl></section><section className="panel dataset-quick-actions"><h3>Workflow</h3><button onClick={()=>onOpen('Imports & images')}><FileUp size={17}/> Import reviewed source imagery</button><button onClick={()=>onOpen('Rights review')}><ShieldCheck size={17}/> Verify rights and consent</button><button onClick={()=>onOpen('Annotations')}><Tags size={17}/> Assign and review annotations</button><button onClick={()=>onOpen('Releases')}><Archive size={17}/> Prepare an immutable release</button></section></div></div>
}

function ImportImages({ collection, imports, images, file, setFile, busy, onImport }: { collection: DatasetCollection; imports: DatasetImport[]; images: DatasetImage[]; file: File|null; setFile:(f:File|null)=>void; busy:boolean; onImport:()=>void }) {
  return <div className="dataset-columns"><section className="panel"><h3>Import a ZIP collection</h3><p>Images are validated by the shared intake pipeline. New records remain rights-pending and are not training-eligible.</p><label className="dataset-file"><FileUp size={19}/><span>{file?.name || 'Choose a ZIP archive'}</span><input aria-label="ZIP archive" type="file" accept=".zip,application/zip" onChange={event=>setFile(event.target.files?.[0]||null)}/></label><Button disabled={busy||!file} onClick={onImport}>Upload and validate</Button></section><section className="panel"><h3>Recent imports</h3>{imports.length===0?<EmptyState title="No imports" detail="Imports appear here after an authorized ZIP is submitted."/>:<div className="dataset-list">{imports.map(item=><div key={item.id}><strong>{item.dataset_version||'Invalid archive'}</strong><StatusBadge>{item.status}</StatusBadge><small>{item.accepted_count} accepted · {item.rejected_count} rejected · {item.duplicate_count} duplicates</small><small>{new Date(item.created_at).toLocaleString('en-IN')}</small></div>)}</div>}</section><section className="panel dataset-wide"><h3>Accepted image records</h3>{images.length===0?<EmptyState title="No accepted images" detail="Images are listed only after validation and private persistence."/>:<div className="dataset-table-scroll"><table><thead><tr><th>Image</th><th>Source</th><th>Rights</th><th>Annotation</th><th>Dimensions</th></tr></thead><tbody>{images.map(image=><tr key={image.id}><td><code>{image.id.slice(0,8)}</code></td><td>{image.source_type.replaceAll('_',' ')}</td><td><StatusBadge>{image.rights_status}</StatusBadge></td><td><StatusBadge>{image.annotation_status}</StatusBadge></td><td>{image.image_width} × {image.image_height}</td></tr>)}</tbody></table></div>}<small className="dataset-help">Showing at most 100 records in this view.</small></section></div>
}

function RightsHistory({collectionId,imageId}:{collectionId:string;imageId:string}) {
  const [events,setEvents]=useState<{id:string;reviewer_id:string;from_status:string;to_status:string;evidence_reference:string;consent_reference:string|null;reason:string;reviewed_at:string}[]|null>(null)
  const [error,setError]=useState('')
  const [open,setOpen]=useState(false)
  useEffect(()=>{if(!open)return;let active=true;setEvents(null);setError('');fetchDatasetRightsHistory(collectionId,imageId).then(rows=>{if(active)setEvents(rows)}).catch(reason=>{if(active){setError(reason instanceof Error?reason.message:'Rights history could not be loaded.');setEvents([])}});return()=>{active=false}},[collectionId,imageId,open])
  return <div><Button variant="outline" onClick={()=>setOpen(value=>!value)} aria-expanded={open}>{open?'Hide':'View'} rights history</Button>{open&&<div aria-live="polite">{events===null?<small role="status">Loading rights history…</small>:error?<small role="alert">{error}</small>:events.length===0?<small>No recorded rights review events.</small>:<div className="dataset-history-list">{events.map(event=><small className="dataset-history" key={event.id}>{event.from_status} → {event.to_status} · reviewer {event.reviewer_id.slice(0,8)} · {new Date(event.reviewed_at).toLocaleString('en-IN')} · {event.reason} · evidence {event.evidence_reference}{event.consent_reference?` · consent ${event.consent_reference}`:''}</small>)}</div>}</div>}</div>
}

function RightsReview({ collection, images, pending, busy, onAction }: { collection:DatasetCollection; images:DatasetImage[]; pending:DatasetImage[]; busy:boolean; onAction:(image:DatasetImage,action:'verify'|'reject'|'expire'|'revoke')=>void }) {
  const decided=images.filter(row=>row.rights_status!=='PENDING_VERIFICATION')
  return <div className="dataset-review-list"><div className="panel dataset-warning"><ShieldCheck size={18}/><span>Review evidence and purpose-specific rights. Viewing an image does not grant training permission. Citizen images require documented, purpose-specific consent and still need independent rights verification.</span></div>{pending.length===0?<div className="panel"><EmptyState title="Rights queue is clear" detail="No pending rights records are available in this authorized collection."/></div>:pending.map(image=><article className="panel dataset-review-card" key={image.id}><PrivateDatasetImage collectionId={collection.id} imageId={image.id}/><div className="dataset-review-info"><h3>{image.source_organization} · {image.source_type.replaceAll('_',' ')}</h3><p>License: {image.source_license}</p><p>Permission: {image.permission_reference}</p><p>Consent: {image.consent_status}{image.consent_reference?` · ${image.consent_reference}`:''}</p><p>Intended use: {image.intended_usage}</p><small>Image {image.id} · imported {new Date(image.created_at).toLocaleDateString('en-IN')}</small><div className="dataset-actions"><Button disabled={busy} onClick={()=>onAction(image,'verify')}>Verify rights</Button><Button variant="outline" disabled={busy} onClick={()=>onAction(image,'reject')}>Reject rights</Button></div><RightsHistory collectionId={collection.id} imageId={image.id}/></div></article>)}{decided.length>0&&<section className="panel"><h3>Previously reviewed</h3><div className="dataset-list">{decided.map(image=><div key={image.id}><strong>{image.id.slice(0,10)}</strong><StatusBadge>{image.rights_status}</StatusBadge><small>Reviewer {image.rights_reviewer_id||'not recorded'} · {image.rights_reviewed_at?new Date(image.rights_reviewed_at).toLocaleString('en-IN'):'time unavailable'}</small><small>Evidence reference: {image.rights_evidence_reference||'unavailable'}</small><RightsHistory collectionId={collection.id} imageId={image.id}/><div className="dataset-actions">{image.rights_status==='VERIFIED'&&<><Button variant="outline" disabled={busy} onClick={()=>onAction(image,'expire')}>Expire</Button><Button variant="outline" disabled={busy} onClick={()=>onAction(image,'revoke')}>Revoke</Button></>}</div></div>)}</div></section>}</div>
}

function Annotations({ collection, images, tasks, workers, busy, onAssign, onReview, onAdjudicate }: { collection:DatasetCollection; images:DatasetImage[]; tasks:DatasetTask[]; workers:{id:string;full_name:string;department_id:string|null}[]; busy:boolean; onAssign:(imageId:string,workerId:string)=>void; onReview:(annotationId:string,input:{action:'verify'|'reject'|'disagree';category_id?:typeof datasetCategories[number];reason:string})=>void; onAdjudicate:(annotationId:string,category:typeof datasetCategories[number],reason:string)=>void }) {
  const verified = images.filter(row=>row.rights_status==='VERIFIED')
  const scopedWorkers = workers.filter(worker=>worker.department_id===collection.department_id)
  const [imageId,setImageId]=useState(''); const [workerId,setWorkerId]=useState('')
  const [category,setCategory]=useState<typeof datasetCategories[number]>('UNCERTAIN'); const [reason,setReason]=useState('')
  useEffect(()=>{if(!verified.some(image=>image.id===imageId))setImageId(verified[0]?.id||'')},[verified.length,imageId])
  useEffect(()=>{if(!scopedWorkers.some(worker=>worker.id===workerId))setWorkerId(scopedWorkers[0]?.id||'')},[scopedWorkers.length,workerId])
  return <div className="dataset-columns"><section className="panel"><h3>Assign an annotation task</h3><p>Only rights-verified images and active field workers in this department can be assigned.</p>{verified.length===0?<EmptyState title="No rights-verified images" detail="Complete rights review before assigning annotations."/>:<><label className="dataset-field">Image<select value={imageId} onChange={event=>setImageId(event.target.value)}>{verified.map(image=><option key={image.id} value={image.id}>{image.id.slice(0,10)} · {image.source_type}</option>)}</select></label><label className="dataset-field">Field worker<select value={workerId} onChange={event=>setWorkerId(event.target.value)}>{scopedWorkers.map(worker=><option key={worker.id} value={worker.id}>{worker.full_name}</option>)}</select></label><Button disabled={busy||!imageId||!workerId} onClick={()=>onAssign(imageId,workerId)}>Assign task</Button></>}</section><section className="panel dataset-wide"><h3>Annotation queue and history</h3>{tasks.length===0?<EmptyState title="No annotation tasks" detail="Tasks and their review history will appear here."/>:<div className="dataset-task-list">{tasks.map(task=><article key={task.id} className="dataset-task"><div className="dataset-task-head"><div><strong>Image {task.image_id.slice(0,10)}</strong><small>Assigned to {task.annotator_name} · {new Date(task.created_at).toLocaleString('en-IN')}</small></div><StatusBadge>{task.status}</StatusBadge></div>{task.annotation&&<><p><strong>{categoryLabels[task.annotation.category_id]||task.annotation.category_id}</strong> · {task.annotation.notes}</p>{task.annotation.history.map(event=><small className="dataset-history" key={event.id}>{event.action} · actor {event.actor_id.slice(0,8)} · {event.reason}</small>)}{task.annotation.status==='PENDING_REVIEW'&&<div className="dataset-decision"><label>Disagreement category<select value={category} onChange={event=>setCategory(event.target.value as typeof category)}>{datasetCategories.map(value=><option key={value} value={value}>{categoryLabels[value]}</option>)}</select></label><label>Review rationale<textarea value={reason} onChange={event=>setReason(event.target.value)} maxLength={2000}/></label><Button disabled={busy||reason.trim().length<5} onClick={()=>onReview(task.annotation!.id,{action:'verify',reason:reason.trim()})}>Verify annotation</Button><Button variant="outline" disabled={busy||reason.trim().length<5} onClick={()=>onReview(task.annotation!.id,{action:'reject',reason:reason.trim()})}>Reject annotation</Button><Button variant="secondary" disabled={busy||reason.trim().length<5} onClick={()=>onReview(task.annotation!.id,{action:'disagree',category_id:category,reason:reason.trim()})}>Record disagreement</Button></div>}{task.annotation.status==='DISAGREEMENT'&&<div className="dataset-decision"><label>Final adjudicated category<select value={category} onChange={event=>setCategory(event.target.value as typeof category)}>{datasetCategories.map(value=><option key={value} value={value}>{categoryLabels[value]}</option>)}</select></label><label>Adjudication rationale<textarea value={reason} onChange={event=>setReason(event.target.value)} maxLength={2000}/></label><Button disabled={busy||reason.trim().length<10} onClick={()=>onAdjudicate(task.annotation!.id,category,reason.trim())}>Adjudicate</Button></div>}</>}</article>)}</div>}</section></div>
}

function Readiness({readiness}: {readiness:DatasetReadiness|null}) {
  if(!readiness)return <div className="panel"><EmptyState title="Readiness unavailable" detail="Readiness is calculated from persisted images and review records."/></div>
  const metrics=[['Imported images',readiness.total_imported_images],['Valid stored images',readiness.valid_images],['Missing files',readiness.missing_storage_files],['Hash mismatches',readiness.corrupt_storage_files],['Rights verified',readiness.rights_verified],['Rights pending',readiness.rights_pending],['Rights rejected',readiness.rights_rejected],['Rights expired',readiness.rights_expired],['Rights revoked',readiness.rights_revoked],['Annotated images',readiness.annotated_images],['Verified annotations',readiness.verified_annotations],['Rejected annotations',readiness.rejected_annotations],['Eligible for future release',readiness.eligible_for_future_release]] as const
  return <div className="panel dataset-readiness"><div className="dataset-metrics">{metrics.map(([name,value])=><article className="dataset-metric" key={name}><small>{name}</small><strong>{value}</strong><span>Persisted record count</span></article>)}</div><section><h3>Verified annotation counts by category</h3>{Object.keys(readiness.counts_by_category).length===0?<EmptyState title="No verified labels" detail="Category totals appear after independent annotation verification."/>:<div className="dataset-category-counts">{Object.entries(readiness.counts_by_category).map(([name,count])=><div key={name}><span>{categoryLabels[name]||name}</span><strong>{count}</strong></div>)}</div>}</section><p className="dataset-help">Release eligibility requires currently verified rights, a verified or adjudicated non-UNCERTAIN label, an available private image file, and documented consent for citizen-source imagery. These counts do not approve or activate model training.</p></div>
}

function Releases({collection,releases,version,setVersion,actorId,busy,onCreate,onDecision,onExport}:{collection:DatasetCollection;releases:DatasetRelease[];version:string;setVersion:(value:string)=>void;actorId:string;busy:boolean;onCreate:()=>void;onDecision:(release:DatasetRelease,action:'approve'|'reject')=>void;onExport:(release:DatasetRelease)=>void}) {
  const [manifest,setManifest]=useState<DatasetRelease|null>(null); const [manifestError,setManifestError]=useState('')
  const showManifest=async(release:DatasetRelease)=>{setManifestError('');try{setManifest(await fetchDatasetRelease(collection.id,release.id))}catch(reason){setManifestError(reason instanceof Error?reason.message:'Release manifest could not be loaded.')}}
  return <div className="dataset-columns"><section className="panel"><h3>Create immutable release snapshot</h3><p>The server snapshots only rights-verified images with independently verified non-uncertain labels. Another authorized administrator must approve it.</p><label className="dataset-field">Version identifier<input value={version} onChange={event=>setVersion(event.target.value)} placeholder="department-v1" maxLength={64} pattern="[A-Za-z0-9][A-Za-z0-9._-]*"/></label><Button disabled={busy||version.trim().length<1} onClick={onCreate}>Create pending release</Button></section><section className="panel dataset-wide"><h3>Release registry · {collection.name}</h3>{manifestError&&<div role="alert" className="dataset-alert">{manifestError}</div>}{manifest&&<pre className="dataset-manifest" aria-label="Immutable release manifest">{JSON.stringify(manifest,null,2)}</pre>}{releases.length===0?<EmptyState title="No release snapshots" detail="A release can be prepared after eligible image and annotation reviews are complete."/>:<div className="dataset-release-list">{releases.map(release=><article key={release.id}><div><strong>{release.version}</strong><StatusBadge>{release.status}</StatusBadge><small>{release.image_count} images · created {new Date(release.created_at).toLocaleString('en-IN')}</small><code>Manifest SHA-256: {release.manifest_sha256}</code>{release.approved_by_id&&<small>Approved by {release.approved_by_id} · {release.approved_at?new Date(release.approved_at).toLocaleString('en-IN'):''}</small>}</div><div className="dataset-actions"><Button variant="outline" disabled={busy} onClick={()=>void showManifest(release)}>View manifest</Button>{release.status==='PENDING_APPROVAL'&&<><Button disabled={busy||release.created_by_id===actorId} onClick={()=>onDecision(release,'approve')}>{release.created_by_id===actorId?'Creator cannot approve':'Approve'}</Button><Button variant="outline" disabled={busy} onClick={()=>onDecision(release,'reject')}>Reject</Button></>}{release.status==='APPROVED'&&<Button disabled={busy} onClick={()=>onExport(release)}><Download size={15}/>Export approved ZIP</Button>}</div></article>)}</div>}</section></div>
}

export function FieldDatasetTasksPage() {
  const [tasks,setTasks]=useState<DatasetTask[]>([]); const [loading,setLoading]=useState(true); const [error,setError]=useState(''); const [busy,setBusy]=useState(false)
  const [category,setCategory]=useState<Record<string,typeof datasetCategories[number]>>({}); const [notes,setNotes]=useState<Record<string,string>>({}); const [reload,setReload]=useState(0)
  useEffect(()=>{setLoading(true);fetchMyDatasetTasks().then(setTasks).catch(reason=>setError(reason instanceof Error?reason.message:'Assigned annotation tasks could not be loaded.')).finally(()=>setLoading(false))},[reload])
  const submit=async(task:DatasetTask)=>{setBusy(true);setError('');try{await submitDatasetAnnotation(task.id,category[task.id]||'UNCERTAIN',notes[task.id]||'');setReload(value=>value+1)}catch(reason){setError(reason instanceof Error?reason.message:'Annotation could not be submitted.')}finally{setBusy(false)}}
  return <div className="page-stack dataset-page"><SectionHeading title="Assigned image annotations" subtitle="Record visible evidence using the JalRakshak damage taxonomy. Do not infer cause, contamination, safety, or repair urgency." action={<Button variant="outline" onClick={()=>setReload(value=>value+1)}><RefreshCw size={15}/>Refresh</Button>}/>{error&&<div className="dataset-alert" role="alert">{error}</div>}{loading?<div className="panel" role="status">Loading assigned tasks…</div>:tasks.length===0?<div className="panel"><EmptyState title="No assigned annotation tasks" detail="A department administrator must assign a rights-verified image task to your account."/></div>:tasks.map(task=><article className="panel dataset-review-card" key={task.id}><PrivateTaskImage taskId={task.id}/><div className="dataset-review-info"><h3>Annotation task · {task.id.slice(0,10)}</h3><p>Image {task.image_id}</p><StatusBadge>{task.status}</StatusBadge>{task.status==='ASSIGNED'&&<><label className="dataset-field">Visible category<select value={category[task.id]||'UNCERTAIN'} onChange={event=>setCategory(current=>({...current,[task.id]:event.target.value as typeof datasetCategories[number]}))}>{datasetCategories.map(item=><option value={item} key={item}>{categoryLabels[item]}</option>)}</select></label><label className="dataset-field">Evidence and limitations<textarea rows={4} value={notes[task.id]||''} onChange={event=>setNotes(current=>({...current,[task.id]:event.target.value}))} placeholder="Describe visible evidence or why the image is uncertain."/></label><Button disabled={busy||(notes[task.id]||'').trim().length<5} onClick={()=>void submit(task)}>Submit annotation</Button></>}</div></article>)}</div>
}
function PrivateTaskImage({taskId}:{taskId:string}){const [url,setUrl]=useState('');const [failed,setFailed]=useState(false);useEffect(()=>{let live=true;let local='';fetchAssignedDatasetImage(taskId).then(value=>{local=value;if(live)setUrl(value);else URL.revokeObjectURL(value)}).catch(()=>{if(live)setFailed(true)});return()=>{live=false;if(local)URL.revokeObjectURL(local)}},[taskId]);return failed?<div className="dataset-image-placeholder">Assigned image unavailable</div>:url?<img className="dataset-image-thumb" src={url} alt="Assigned private infrastructure image"/>:<div className="dataset-image-placeholder" role="status"><ImageIcon size={18}/>Loading assigned image…</div>}
