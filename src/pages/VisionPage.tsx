import { useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, FileImage, Info, ScanEye, ShieldCheck, Sparkles, Upload, X } from 'lucide-react'
import { Button, SectionHeading, StatusBadge } from '../components/ui'
import { ComplaintInspectionHistory } from '../components/vision/ComplaintInspectionHistory'
import { analyzeVisionImage, getVisionStatus, type VisionResult, type VisionStatus } from '../lib/api'
import './vision.css'

const displayCategory: Record<string, string> = {
  LEAKAGE: 'Visible water leakage',
  PIPE_DAMAGE: 'Damaged pipe',
  TAP_DAMAGE: 'Damaged public tap',
  WATERLOGGING: 'Waterlogging',
  TANK_OVERFLOW: 'Tank overflow',
  TANK_DAMAGE: 'Tank damage',
  CORROSION: 'Corrosion',
  VALVE_DAMAGE: 'Valve damage',
  OTHER_DAMAGE: 'Other infrastructure damage',
  UNCERTAIN: 'Uncertain',
  visible_water_leakage: 'Visible water leakage',
  damaged_pipeline: 'Damaged pipeline',
  broken_public_tap: 'Broken public water tap',
  waterlogging: 'Waterlogging',
  infrastructure_damage: 'Infrastructure damage',
}

export function VisionPage() {
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState('')
  const [result, setResult] = useState<VisionResult | null>(null)
  const [service, setService] = useState<VisionStatus | null>(null)
  const [serviceLoading, setServiceLoading] = useState(true)
  const [serviceError, setServiceError] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => { let active = true; getVisionStatus().then(value => { if (active) { setService(value); setServiceError('') } }).catch(reason => { if (active) setServiceError(reason instanceof Error ? reason.message : 'Analysis service is unavailable.') }).finally(() => { if (active) setServiceLoading(false) }); return () => { active = false } }, [])
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])

  const chooseFile = (next: File | undefined) => {
    setError(''); setResult(null)
    if (!next) return
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(next.type)) { setFile(null); setPreview(''); setError('Choose a JPEG, PNG, or WebP image.'); return }
    if (next.size > 10 * 1024 * 1024) { setFile(null); setPreview(''); setError('The image must be 10 MB or smaller.'); return }
    if (preview) URL.revokeObjectURL(preview)
    setFile(next); setPreview(URL.createObjectURL(next))
  }

  const analyze = async () => {
    if (!file) return
    setLoading(true); setError(''); setResult(null)
    try { setResult(await analyzeVisionImage(file)) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Image analysis could not be completed.') }
    finally { setLoading(false) }
  }

  const clear = () => { setFile(null); setResult(null); setError(''); if (preview) URL.revokeObjectURL(preview); setPreview('') }

  return <div className="page-stack vision-page">
    <SectionHeading title="Infrastructure image analysis" subtitle="Review an uploaded photograph for visible water infrastructure damage." action={<StatusBadge>{serviceLoading ? 'Checking service' : serviceError ? 'Service unavailable' : service?.model_available ? 'Model ready' : service?.model_configured ? 'Model unavailable' : 'Demo mode'}</StatusBadge>} />
    <div className={`vision-mode-banner ${service?.model_available ? 'vision-model-ready' : ''}`}>
      <span className="vision-mode-icon">{service?.model_available ? <CheckCircle2 size={19}/> : serviceError ? <AlertTriangle size={19}/> : <Info size={19}/>}</span>
      <div><strong>{serviceLoading ? 'Checking analysis service' : serviceError ? 'Analysis service unavailable' : service?.model_available ? 'Configured detection model available' : service?.model_configured ? 'Configured model is unavailable' : 'Demonstration mode · no trained model configured'}</strong><small>{serviceLoading ? 'Connecting to the backend…' : serviceError || service?.message || 'No trained model is configured.'}</small></div>
      <StatusBadge>{serviceLoading ? 'Connecting' : serviceError ? 'Unavailable' : service?.model_available ? 'Inference enabled' : service?.model_configured ? 'Inference unavailable' : 'No predictions'}</StatusBadge>
    </div>
    <div className="vision-layout">
      <section className="panel vision-upload-panel">
        <div className="panel-head"><div><h3>Upload a photograph</h3><p>Use a clear image of visible infrastructure conditions.</p></div><ScanEye size={18} className="vision-head-icon"/></div>
        {!preview ? <label className="vision-dropzone"><input type="file" accept="image/jpeg,image/png,image/webp" onChange={e => chooseFile(e.target.files?.[0])}/><span className="vision-upload-icon"><Upload size={20}/></span><strong>Choose an image to analyze</strong><small>JPEG, PNG or WebP · Up to 10 MB</small><span className="btn btn-outline"><FileImage size={15}/>Browse files</span></label> : <div className="vision-preview-wrap"><img src={preview} alt="Selected infrastructure photograph"/><button className="vision-clear icon-btn" aria-label="Remove image" onClick={clear}><X size={17}/></button><div className="vision-file-caption"><FileImage size={14}/><span>{file?.name}</span><small>{file ? `${(file.size / 1024 / 1024).toFixed(2)} MB` : ''}</small></div></div>}
        {error&&<div className="vision-error" role="alert"><AlertTriangle size={15}/>{error}</div>}
        <div className="vision-upload-actions"><Button onClick={analyze} disabled={!file||loading||serviceLoading||Boolean(serviceError)}>{loading?<><span className="spin-dot"/>Analyzing image…</>:<><Sparkles size={15}/>Analyze photograph</>}</Button><span>Analysis is advisory and requires human review.</span></div>
      </section>
      <section className="panel vision-result-panel">
        <div className="panel-head"><div><h3>Analysis result</h3><p>Category and confidence are returned only for real model inference.</p></div>{result&&<StatusBadge>{result.status==='classified'?'Classified':result.status==='needs_review'?'Needs review':'Demo mode'}</StatusBadge>}</div>
        {!result ? <div className="vision-empty"><span><ScanEye size={23}/></span><strong>Results will appear here</strong><p>Upload a photograph and start analysis to see the model response.</p></div> : <div className="vision-result-content">
          {result.status==='demo_mode' ? <div className="vision-demo-result"><span><Info size={21}/></span><strong>No prediction was produced</strong><p>This request ran in demonstration mode. The image was validated and preprocessed, but no trained model was available. No category or confidence score is being shown.</p></div> : <>
            <div className="vision-prediction"><span className="vision-pred-icon">{result.status==='classified'?<CheckCircle2 size={19}/>:<AlertTriangle size={19}/>}</span><div><small>{result.status==='classified'?'PREDICTED CATEGORY':'CATEGORY NOT ASSERTED'}</small><strong>{result.predicted_category ? displayCategory[result.predicted_category] || result.predicted_category : 'Human review recommended'}</strong></div></div>
            <div className="vision-confidence"><div><span>Model confidence score</span><strong>{result.confidence===null?'Not available':`${(result.confidence*100).toFixed(1)}%`}</strong></div>{result.confidence!==null&&<div className="vision-confidence-track"><span style={{width:`${Math.min(100,result.confidence*100)}%`}}/></div>}<small>Review threshold: {(result.threshold*100).toFixed(0)}% · A model score is not a calibrated probability.</small></div>
          </>}
          <div className="vision-explanation"><strong>Explanation</strong><p>{result.explanation}</p></div>
          <div className="vision-quality"><strong>Image readability assessment</strong>{result.image_quality?.assessment_available ? <><span>{result.image_quality.is_usable ? 'No readability warnings' : 'Readability concerns'} · heuristic score {result.image_quality.quality_score === null ? 'unavailable' : `${(result.image_quality.quality_score * 100).toFixed(0)}/100`}</span>{result.image_quality.warnings.map((warning,index)=><small key={index}>{warning}</small>)}{result.image_quality.suggested_action&&<small>{result.image_quality.suggested_action}</small>}</> : <span>Image readability assessment unavailable. This does not affect the no-prediction demo response.</span>}<small>Readability indicators are not damage confidence or a water safety assessment.</small></div>
          <div className="vision-meta"><span>Image dimensions <strong>{result.image_width} × {result.image_height}</strong></span><span>Analysis mode <strong>{result.mode==='demo'?'Demonstration':result.model_name||'Configured model'}</strong></span><span>Model version <strong>{result.model_version||'Not available'}</strong></span><span>Prediction review <strong>{result.human_review_required?'Required before action':'No model prediction to review'}</strong></span><span>Inference time <strong>{new Date(result.inference_timestamp).toLocaleString('en-IN')}</strong></span><span>Request ID <strong>{result.request_id.slice(0,8)}</strong></span></div>
        </div>}
      </section>
    </div>
    <div className="vision-categories"><div><strong>Supported visible-condition categories</strong><small>These classes concern infrastructure appearance only.</small></div><div className="vision-category-chips">{(service?.supported_categories||Object.keys(displayCategory)).map(key=><span key={key}>{displayCategory[key]||key.replaceAll('_',' ')}</span>)}</div></div>
    <div className="synthetic-note"><ShieldCheck size={14}/>{result?.disclaimer || 'This feature cannot determine water contamination, chemical composition, or potability from photographs. Use verified laboratory or sensor tests for water quality.'}</div>
    <ComplaintInspectionHistory />
  </div>
}
