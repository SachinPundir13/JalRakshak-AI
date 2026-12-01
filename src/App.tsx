import { BisCheckPanel } from './components/BisCheckPanel'
import { lazy, Suspense, useEffect, useState } from 'react'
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
import { Toast, useToast } from './components/ui'
import type { Coordinates } from './components/ComplaintLocationPicker'
import { createComplaint, fetchComplaints, getAccessToken, readSavedUser, toFrontendComplaint, updateComplaintStatus, uploadComplaintImage } from './lib/api'

const AssistantPage = lazy(() => import('./components/assistant/JalSaathiAssistant').then(module => ({ default: module.JalSaathiAssistant })))

function Workspace() {
  const [complaints,setComplaints]=useState<Complaint[]>([])
  const {message,show,clear}=useToast()
  const token=getAccessToken()
  const user=readSavedUser()
  useEffect(()=>{if(!token)return;fetchComplaints().then(items=>setComplaints(items.map(toFrontendComplaint))).catch(error=>show(error instanceof Error?error.message:'Could not load complaints from the API.'))},[token])
  const updateStatus=(id:string)=>{if(!token){show('Sign in to update complaint status.');return}const current=complaints.find(c=>c.id===id);if(!current?.apiId)return;const nextStatus=current.apiStatus==='submitted'?'under_review':current.apiStatus==='assigned'?'in_progress':current.apiStatus==='in_progress'?'resolved':null;if(!nextStatus){show(current.apiStatus==='under_review'?'Assign a field worker before starting resolution.':'This complaint has no available status transition.');return}updateComplaintStatus(current.apiId,nextStatus,nextStatus==='resolved'?'Field team completed the repair and verified service restoration.':undefined).then(result=>{setComplaints(rows=>rows.map(row=>row.id===id?toFrontendComplaint(result):row));show('Complaint status updated.')}).catch(error=>show(error instanceof Error?error.message:'Could not update complaint status.'))}
  const addComplaint=async(data:Omit<Complaint,'id'|'apiId'|'date'|'status'>,details:string,files:File[],coordinates:Coordinates|null)=>{if(!token)throw new Error('Sign in to submit a complaint.');const created=await createComplaint({title:data.title,description:details||`${data.title}. Reported at ${data.area}.`,category:data.category.toLowerCase().replaceAll(' ','_'),priority:data.priority.toLowerCase(),address:data.area,area:data.area,...(coordinates?{latitude:coordinates.latitude,longitude:coordinates.longitude}:{})});for(const file of files)await uploadComplaintImage(created.id,file);setComplaints(rows=>[toFrontendComplaint(created),...rows]);show('Your report has been submitted to the water authority.')}
  if (!token) return <Navigate to="/login" replace />
  return <div className="app-shell"><AppLayout><div className="toast-host">{message&&<Toast message={message} onClose={clear}/>}</div><Routes><Route path="dashboard" element={<CitizenDashboard complaints={complaints} onStatus={updateStatus} userName={user?.full_name}/>}/><Route path="admin" element={user?.role==='department_admin'||user?.role==='super_admin'?<AdminDashboard complaints={complaints} onStatus={updateStatus}/>:<Navigate to="/app/dashboard" replace/>}/><Route path="inspection-reviews" element={user?.role==='department_admin'||user?.role==='super_admin'?<InspectionReviewsPage/>:<Navigate to="/app/dashboard" replace/>}/><Route path="research" element={user?.role==='department_admin'||user?.role==='super_admin'?<ResearchResultsPage/>:<Navigate to="/app/dashboard" replace/>}/><Route path="datasets" element={user?.role==='department_admin'||user?.role==='super_admin'?<DatasetManagementPage/>:<Navigate to="/app/dashboard" replace/>}/><Route path="dataset-tasks" element={user?.role==='field_worker'?<FieldDatasetTasksPage/>:<Navigate to="/app/dashboard" replace/>}/><Route path="field" element={user?.role==='field_worker'||user?.role==='department_admin'||user?.role==='super_admin'?<FieldDashboard complaints={complaints} onStatus={updateStatus} userName={user?.full_name}/>:<Navigate to="/app/dashboard" replace/>}/><Route path="tracking" element={<TrackingPage complaints={complaints} onStatus={updateStatus} allowStatusUpdates={user?.role==='field_worker'||user?.role==='department_admin'||user?.role==='super_admin'}/>}/><Route path="complaints/new" element={<ComplaintForm onSubmit={addComplaint}/>}/><Route path="map" element={<GISPage/>}/><Route path="quality" element={user?.role==='field_worker'||user?.role==='department_admin'||user?.role==='super_admin'?<QualityPage/>:<Navigate to="/app/dashboard" replace/>}/><Route path="insights" element={<InsightsPage/>}/><Route path="vision" element={<VisionPage/>}/><Route path="reports" element={user?.role==='department_admin'||user?.role==='super_admin'?<ReportsPage/>:<Navigate to="/app/dashboard" replace/>}/><Route path="assistant" element={<Suspense fallback={<div className="panel">Loading JalSaathi assistant…</div>}><AssistantPage/></Suspense>}/><Route path="*" element={<Navigate to="/app/dashboard" replace/>}/></Routes></AppLayout></div>

}

export default function App() {
  return <Routes><Route path="/" element={<LandingPage/>}/><Route path="/login" element={<AuthPage mode="login"/>}/><Route path="/register" element={<AuthPage mode="register"/>}/><Route path="/app/*" element={<Workspace/>}/><Route path="/bis-check" element={<div style={{maxWidth:1000,margin:'24px auto',padding:'0 16px'}}><BisCheckPanel/></div>}/><Route path="*" element={<Navigate to="/" replace/>}/></Routes>
  
}

