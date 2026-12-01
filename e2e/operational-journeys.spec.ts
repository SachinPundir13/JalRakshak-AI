import { expect, test, type Page } from '@playwright/test'
import { mkdir } from 'node:fs/promises'
import { join } from 'node:path'

type Role = 'citizen' | 'field_worker' | 'department_admin' | 'super_admin'
type ComplaintStatus = 'submitted' | 'assigned' | 'in_progress' | 'resolved'

function complaint(status:ComplaintStatus='submitted') {
  return {id:'00000000-0000-0000-0000-000000000001',public_id:'JR-E2E-0001',reporter_id:'00000000-0000-0000-0000-000000000099',title:'Pipeline leakage at test park',description:'Water is leaking beside the marked test location.',category:'leakage',priority:'high',status,address:'Test Park, Delhi',area:'Test Ward',jurisdiction:'Delhi',jurisdiction_id:'00000000-0000-0000-0000-000000000010',latitude:status==='submitted'?null:28.6139,longitude:status==='submitted'?null:77.2090,created_at:'2026-11-20T08:00:00Z'}
}

async function mockApi(page:Page,role:Role,seed:ReturnType<typeof complaint>[] = []) {
  const rows=[...seed]
  const createdPayloads:Record<string,unknown>[]=[]
  const inspectionReviews:Record<string,unknown>[]=[]
  const inspection={id:'00000000-0000-0000-0000-000000000401',complaint_id:'00000000-0000-0000-0000-000000000001',image_id:'00000000-0000-0000-0000-000000000402',model_type:'torchscript_classifier',model_name:'reviewed-classifier',model_version:'v1',predicted_category:'LEAKAGE',confidence:0.81,alternative_categories:[{category_id:'PIPE_DAMAGE',score:0.14}],prediction_payload:{status:'classified',threshold:0.55,explanation:'Configured model output; requires human review.',image_width:160,image_height:160,image_quality:{assessment_available:true,is_usable:true,quality_score:0.9,blur_score:120,brightness_score:120,contrast_score:50,image_width:160,image_height:160,warnings:[],suggested_action:null}},processing_status:'completed',review_status:'pending',created_at:'2026-11-20T08:00:00Z',public_id:'JR-E2E-0001',complaint_title:'Pipeline leakage at test park',category_description:'Water visibly escaping from infrastructure.',image_url:'/complaints/00000000-0000-0000-0000-000000000001/images/00000000-0000-0000-0000-000000000402/file',image_quality:null,reviews:[]}
  await page.route('**/api/v1/**',async route=>{
    const request=route.request();const url=new URL(request.url());const path=url.pathname.replace('/api/v1','')
    const json=(data:unknown,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)})
    if(path==='/auth/login'&&request.method()==='POST')return json({access_token:'e2e-access-token',refresh_token:'e2e-refresh-token'})
    if(path==='/auth/me')return json({id:'00000000-0000-0000-0000-000000000099',full_name:role==='field_worker'?'E2E Field Worker':role==='department_admin'?'E2E Department Admin':'E2E Citizen',email:'e2e@example.invalid',role,jurisdiction:'Delhi'})
    if(path==='/complaints'&&request.method()==='GET')return json(rows)
    if(path==='/complaints'&&request.method()==='POST'){
      const payload=request.postDataJSON() as Record<string,unknown>;createdPayloads.push(payload)
      const saved={...complaint(),...payload,id:`00000000-0000-0000-0000-${String(createdPayloads.length).padStart(12,'0')}`,public_id:`JR-E2E-${String(createdPayloads.length).padStart(4,'0')}`,reporter_id:'00000000-0000-0000-0000-000000000099',status:'submitted',created_at:new Date().toISOString()}
      rows.unshift(saved as ReturnType<typeof complaint>);return json(saved,201)
    }
    if(/^\/complaints\/[^/]+\/status$/.test(path)&&request.method()==='PATCH'){
      const id=path.split('/')[2];const target=rows.find(row=>row.id===id)
      if(!target)return json({detail:'Complaint not found'},404)
      Object.assign(target,request.postDataJSON());return json(target)
    }
    if(path==='/admin/analytics/summary')return json({total_complaints:rows.length,open_complaints:rows.filter(row=>row.status==='submitted').length,in_progress_complaints:rows.filter(row=>row.status==='assigned'||row.status==='in_progress').length,resolved_complaints:rows.filter(row=>row.status==='resolved').length,resolution_rate_percent:0,total_assets:0,quality_records:1,critical_complaints:0,high_priority_complaints:0,average_resolution_hours:null,active_assignments:rows.filter(row=>row.status==='assigned'||row.status==='in_progress').length,active_field_workers:1,monthly_trends:[],category_distribution:[],status_distribution:[]})
    if(path==='/water-quality')return json([{id:'00000000-0000-0000-0000-000000000020',asset_id:null,recorded_by_id:'00000000-0000-0000-0000-000000000099',jurisdiction:'Delhi',jurisdiction_id:'00000000-0000-0000-0000-000000000010',location:'Test ward sample point',ph:7.2,turbidity_ntu:null,chlorine_mg_l:0.3,tds_mg_l:220,source:'manual',notes:null,sampled_at:'2026-11-20T08:00:00Z'}])
    if(path==='/gis/features')return json({data_source:'operational_database',truncated:false,features:[],statistics:{total_incidents:0,open_incidents:0,assets:0,maintenance_locations:0,synthetic_features:0,by_category:[],by_area:[]}})
    if(path==='/vision/analytics')return json({total_inspections:1,pending_reviews:1,confirmed_reviews:inspectionReviews.length,rejected_reviews:0,uncertain_reviews:0,demo_inspections:0,model_inspections:1,category_distribution:[{category_id:'LEAKAGE',count:1}],review_distribution_by_model_type:[{model_type:'torchscript_classifier',review_status:'pending',count:1}]})
    if(path==='/vision/reviews'&&request.method()==='GET')return json([inspection])
    if(/^\/vision\/inspections\/[^/]+\/reviews$/.test(path)&&request.method()==='POST'){const payload=request.postDataJSON() as Record<string,unknown>;inspectionReviews.push(payload);Object.assign(inspection,{review_status:payload.review_status,reviews:[{id:'review-1',inspection_id:inspection.id,reviewer_id:'admin-1',review_status:payload.review_status,confirmed_category:payload.confirmed_category,reviewer_notes:payload.reviewer_notes,reviewed_at:new Date().toISOString()}]});return json(inspectionReviews[inspectionReviews.length-1],201)}
    if(path.endsWith('/file'))return route.fulfill({status:200,contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/wxoAAAAASUVORK5CYII=','base64')})
    return json({})
  })
  await page.route(/tile\.openstreetmap\.org/,route=>route.abort())
  return {createdPayloads,rows,inspectionReviews,inspection}
}

async function login(page:Page) {
  await page.goto('/login')
  await page.getByLabel('Email address').fill('e2e@example.invalid')
  await page.getByLabel('Password').fill('isolated-e2e-password')
  await page.getByRole('button',{name:/Sign in/}).click()
}

async function fillComplaint(page:Page) {
  await page.getByLabel('What is the issue? *').fill('Water leak at test park')
  await page.locator('select[name="category"]').selectOption({label:'Leakage'})
  await page.locator('select[name="priority"]').selectOption({label:'High'})
  await page.getByLabel('Location or landmark *').fill('Test Park, Delhi')
  await page.getByLabel('Additional details').fill('A pipe joint is leaking at the test park entrance.')
  await page.getByRole('checkbox').check()
}

test('citizen submits without coordinates and sees the new report',async({page})=>{
  const api=await mockApi(page,'citizen')
  await login(page)
  await expect(page).toHaveURL(/\/app\/dashboard$/)
  await page.goto('/app/complaints/new')
  await fillComplaint(page)
  await page.getByRole('button',{name:/Submit report/}).click()
  await expect(page).toHaveURL(/\/app\/tracking$/,{timeout:5000})
  await expect(page.getByText('JR-E2E-0001')).toBeVisible()
  expect(api.createdPayloads).toHaveLength(1)
  expect(api.createdPayloads[0]).not.toHaveProperty('latitude')
  expect(api.createdPayloads[0]).not.toHaveProperty('longitude')
})

test('citizen receives geolocation denial and can manually select a map point',async({page})=>{
  const api=await mockApi(page,'citizen')
  await page.addInitScript(()=>{
    Object.defineProperty(navigator,'geolocation',{configurable:true,value:{getCurrentPosition:(_success:unknown,error:(value:{code:number;PERMISSION_DENIED:number;message:string})=>void)=>error({code:1,PERMISSION_DENIED:1,message:'denied'})}})
  })
  await login(page)
  await page.goto('/app/complaints/new')
  await page.getByRole('button',{name:/Use my location/}).click()
  await expect(page.getByRole('status')).toContainText('permission was denied')
  const map=page.locator('.complaint-location-map')
  const box=await map.boundingBox();expect(box).not.toBeNull()
  await map.click({position:{x:box!.width/2,y:box!.height/2}})
  await expect(page.getByText(/^Selected:/)).toBeVisible()
  await fillComplaint(page)
  await page.getByRole('button',{name:/Submit report/}).click()
  await expect(page).toHaveURL(/\/app\/tracking$/,{timeout:5000})
  expect(api.createdPayloads).toHaveLength(1)
  expect(api.createdPayloads[0]).toHaveProperty('latitude')
  expect(api.createdPayloads[0]).toHaveProperty('longitude')
})

test('citizen cannot open the department admin page',async({page})=>{
  await mockApi(page,'citizen')
  await login(page)
  await page.goto('/app/admin')
  await expect(page).toHaveURL(/\/app\/dashboard$/)
  await expect(page.getByRole('heading',{name:/Operations dashboard/})).toHaveCount(0)
})

test('citizen cannot open staff-only water-quality monitoring',async({page})=>{
  await mockApi(page,'citizen')
  await login(page)
  await expect(page.getByRole('link',{name:'Water quality'})).toHaveCount(0)
  await page.goto('/app/quality')
  await expect(page).toHaveURL(/\/app\/dashboard$/)
})

test('citizen stores complaint-linked inspection history without inventing a demo prediction',async({page})=>{
  const seeded=complaint('submitted');await mockApi(page,'citizen',[seeded])
  const history:Record<string,unknown>[]=[]
  const demo={id:'inspection-demo-1',complaint_id:seeded.id,image_id:'image-1',model_type:'demo',model_name:null,model_version:null,predicted_category:null,confidence:null,alternative_categories:[],prediction_payload:{status:'demo_mode',threshold:.55,explanation:'No trained model is configured; no prediction was produced.',image_width:160,image_height:160,image_quality:null},processing_status:'completed',review_status:'not_applicable',created_at:'2026-11-20T08:00:00Z'}
  await page.route('**/api/v1/**',async route=>{
    const request=route.request();const path=new URL(request.url()).pathname.replace('/api/v1','')
    const json=(data:unknown,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)})
    if(path==='/vision/status')return json({mode:'demo',model_configured:false,model_available:false,model_type:'demo',model_name:null,model_version:null,supported_categories:[],taxonomy:[],confidence_threshold:.55,message:'No trained model is available; requests return no category or confidence prediction.'})
    if(path===`/complaints/${seeded.id}/images`)return json([{id:'image-1',original_filename:'private-photo.png',content_type:'image/png',size_bytes:1024,created_at:'2026-11-20T08:00:00Z'}])
    if(path===`/vision/complaints/${seeded.id}/inspections`&&request.method()==='GET')return json(history)
    if(path===`/vision/complaints/${seeded.id}/images/image-1/inspections`&&request.method()==='POST'){history.unshift(demo);return json(demo,201)}
    return route.fallback()
  })
  await login(page);await page.goto('/app/vision')
  await expect(page.getByRole('heading',{name:'Infrastructure image analysis'})).toBeVisible()
  await expect(page.getByRole('heading',{name:'Saved complaint image history'})).toBeVisible()
  await page.getByRole('button',{name:'Analyze and save'}).click()
  await expect(page.getByText('Saved analyses (1)')).toBeVisible()
  await expect(page.getByText('No model prediction')).toBeVisible()
  await expect(page.getByText('No confidence score')).toBeVisible()
  await expect(page.getByText(/No trained model is configured; no prediction was produced\./)).toBeVisible()
  expect(history).toHaveLength(1)
  const screenshotDirectory=join(process.cwd(),'docs','screenshots')
  await mkdir(screenshotDirectory,{recursive:true})
  await page.locator('.vision-history').screenshot({path:join(screenshotDirectory,'ai-inspection-demo-no-model.png')})
  await page.setViewportSize({width:390,height:844})
  const dimensions=await page.evaluate(()=>({viewport:document.documentElement.clientWidth,content:document.documentElement.scrollWidth}))
  expect(dimensions.content).toBeLessThanOrEqual(dimensions.viewport+1)
  await page.locator('.vision-history').screenshot({path:join(screenshotDirectory,'ai-inspection-demo-no-model-mobile.png')})
})

test('temporary refresh-service failure preserves the stored session for retry',async({page})=>{
  let refreshAttempts=0
  let complaintAttempts=0
  await page.route('**/api/v1/**',async route=>{
    const request=route.request();const path=new URL(request.url()).pathname.replace('/api/v1','')
    const json=(data:unknown,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)})
    if(path==='/auth/login'&&request.method()==='POST')return json({access_token:'e2e-access-token',refresh_token:'e2e-refresh-token'})
    if(path==='/auth/me')return json({id:'user-1',full_name:'E2E Citizen',email:'e2e@example.invalid',role:'citizen',jurisdiction:'Delhi'})
    if(path==='/complaints'&&request.method()==='GET'){complaintAttempts++;return json({detail:'Access token expired'},401)}
    if(path==='/auth/refresh'){refreshAttempts++;return json({detail:'Temporarily unavailable'},503)}
    return json([])
  })
  await login(page)
  await expect.poll(()=>complaintAttempts).toBeGreaterThan(0)
  await expect.poll(()=>refreshAttempts).toBeGreaterThan(0)
  const tokens=await page.evaluate(()=>({access:localStorage.getItem('jr-access-token'),refresh:localStorage.getItem('jr-refresh-token')}))
  expect(tokens).toEqual({access:'e2e-access-token',refresh:'e2e-refresh-token'})
})

test('field worker opens an assigned complaint and uses an allowed status transition',async({page})=>{
  const seeded=complaint('assigned');const api=await mockApi(page,'field_worker',[seeded])
  await login(page)
  await expect(page).toHaveURL(/\/app\/field$/)
  await page.getByRole('button',{name:'View details'}).click()
  await expect(page.getByText('Water is leaking beside the marked test location.')).toBeVisible()
  await page.getByRole('button',{name:'Update',exact:true}).click()
  await expect.poll(()=>api.rows[0].status).toBe('in_progress')
})

test('department admin sees scoped dashboard, quality history, and GIS without external tiles',async({page})=>{
  await mockApi(page,'department_admin',[complaint('submitted')])
  await login(page)
  await expect(page).toHaveURL(/\/app\/admin$/)
  await expect(page.getByRole('heading',{name:'Operations dashboard'})).toBeVisible()
  await page.goto('/app/tracking')
  await expect(page.getByText('JR-E2E-0001')).toBeVisible()
  await page.goto('/app/quality')
  await expect(page.getByRole('heading',{name:'Water quality monitoring'})).toBeVisible()
  await expect(page.getByRole('cell',{name:'Test ward sample point'})).toBeVisible()
  await page.goto('/app/map')
  await expect(page.locator('.leaflet-map')).toBeVisible()
  await expect(page.getByText('0 features')).toBeVisible()
})

test('BIS reference check treats residual chlorine above the permissible limit as a failure',async({page})=>{
  await mockApi(page,'department_admin')
  await login(page)
  await page.goto('/app/quality')
  await page.getByLabel('Free residual chlorine').fill('1.01')
  await page.getByRole('button',{name:'Check against IS 10500'}).click()
  const chlorineRow=page.locator('.bis-result tbody tr').filter({hasText:'Free residual chlorine'})
  await expect(chlorineRow.locator('td').nth(2)).toHaveText('≥ 0.2')
  await expect(chlorineRow.locator('td').nth(3)).toHaveText('≤ 1')
  await expect(chlorineRow.locator('.bis-chip')).toHaveClass(/bis-chip-fail/)
  await expect(page.locator('.bis-banner')).toHaveText('Not suitable for drinking')
})

test('admin dashboard reports an API failure without substituting demo figures',async({page})=>{
  await mockApi(page,'department_admin')
  await page.route('**/api/v1/admin/analytics/summary',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({detail:'Service unavailable'})}))
  await login(page)
  await expect(page.getByText('Dashboard data unavailable')).toBeVisible()
  await expect(page.getByText('1,284')).toHaveCount(0)
})

test('admin dashboard exposes its loading state while analytics are pending',async({page})=>{
  await mockApi(page,'department_admin')
  await page.route('**/api/v1/admin/analytics/summary',async route=>{
    await new Promise(resolve=>setTimeout(resolve,700))
    await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({total_complaints:0,open_complaints:0,in_progress_complaints:0,resolved_complaints:0,resolution_rate_percent:0,total_assets:0,quality_records:0,critical_complaints:0,high_priority_complaints:0,average_resolution_hours:null,active_assignments:0,active_field_workers:0,monthly_trends:[],category_distribution:[],status_distribution:[]})})
  })
  await login(page)
  await expect(page.getByText('Loading jurisdiction-scoped dashboard…')).toBeVisible()
  await expect(page.getByRole('heading',{name:'Operations dashboard'})).toBeVisible()
})

test('department admin dashboard remains usable at desktop, tablet, and mobile widths',async({page})=>{
  await mockApi(page,'department_admin')
  await login(page)
  await expect(page.getByRole('heading',{name:'Operations dashboard'})).toBeVisible()
  for(const width of [1440,1024,390]){
    await page.setViewportSize({width,height:844})
    await expect(page.getByRole('heading',{name:'Operations dashboard'})).toBeVisible()
    const dimensions=await page.evaluate(()=>({viewport:document.documentElement.clientWidth,content:document.documentElement.scrollWidth}))
    expect(dimensions.content,`horizontal overflow at ${width}px`).toBeLessThanOrEqual(dimensions.viewport+1)
  }
})

test('department admin reviews a stored inspection without changing complaint status',async({page})=>{
  const api=await mockApi(page,'department_admin',[complaint('submitted')])
  await login(page)
  await page.goto('/app/inspection-reviews')
  await expect(page.getByRole('heading',{name:'AI inspection review'})).toBeVisible()
  await expect(page.locator('.inspection-prediction strong')).toHaveText('Visible water leakage')
  await expect(page.getByText('Image readability')).toBeVisible()
  await page.getByLabel('Reviewer notes').fill('Visible water flow at the pipe joint.')
  await page.getByRole('button',{name:'Confirm observation'}).click()
  await expect.poll(()=>api.rows[0].status).toBe('submitted')
  expect(api.inspectionReviews).toHaveLength(1)
  expect(api.inspectionReviews[0]).toMatchObject({review_status:'confirmed',confirmed_category:'LEAKAGE',reviewer_notes:'Visible water flow at the pipe joint.'})
})

test('inspection review workspace has an explicit empty state for no stored records',async({page})=>{
  await mockApi(page,'department_admin')
  await page.route('**/api/v1/vision/reviews**',route=>route.fulfill({status:200,contentType:'application/json',body:'[]'}))
  await login(page)
  await page.goto('/app/inspection-reviews')
  await expect(page.getByText('No inspections in this view')).toBeVisible()
})

test('demo inspection records are labelled as having no prediction or confidence',async({page})=>{
  const api=await mockApi(page,'department_admin')
  await page.route('**/api/v1/vision/reviews**',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify([{...api.inspection,model_type:'demo',model_name:null,model_version:null,predicted_category:null,confidence:null,alternative_categories:[],review_status:'not_applicable',prediction_payload:{status:'demo_mode',threshold:.55,explanation:'No model is configured; no result is asserted.',image_width:160,image_height:160,image_quality:null},image_quality:null}])}))
  await login(page)
  await page.goto('/app/inspection-reviews')
  await page.getByLabel('Records').selectOption('not_applicable')
  await expect(page.getByText('Demonstration result: no trained model ran and no category or confidence is asserted.')).toBeVisible()
  await expect(page.getByText('No model category was produced.')).toBeVisible()
  await expect(page.getByText(/Model score:/)).toHaveCount(0)
})

test('citizen cannot open the admin inspection review workspace',async({page})=>{
  await mockApi(page,'citizen')
  await login(page)
  await page.goto('/app/inspection-reviews')
  await expect(page).toHaveURL(/\/app\/dashboard$/)
})

test('department admin opens the dataset workspace and reviews a rights-pending image',async({page})=>{
  await mockApi(page,'department_admin')
  const collection={id:'collection-1',name:'Ward maintenance photos',description:null,department_id:'department-1',department_name:'Delhi Water Board',jurisdiction_id:'ward-1',jurisdiction_name:'Ward 12',created_by_id:'admin-1',status:'active',created_at:'2026-11-20T08:00:00Z',updated_at:'2026-11-20T08:00:00Z'}
  const image={id:'image-1',collection_id:collection.id,import_id:'import-1',content_type:'image/png',file_size_bytes:900,image_width:96,image_height:96,source_type:'municipal_water_department',source_organization:'Delhi Water Board',source_reference:'work-order:88',source_license:'Department-owned use pending reviewer confirmation',permission_reference:'record:permit-88',intended_usage:'Infrastructure damage annotation',consent_status:'not_required',consent_reference:null,rights_status:'PENDING_VERIFICATION',annotation_status:'PENDING',rights_reviewer_id:null,rights_reviewed_at:null,rights_evidence_reference:null,created_at:'2026-11-20T08:00:00Z'}
  let rightsStatus='PENDING_VERIFICATION'
  await page.route('**/api/v1/**',async route=>{
    const request=route.request();const url=new URL(request.url());const path=url.pathname.replace('/api/v1','')
    const json=(data:unknown,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)})
    if(path==='/auth/login'&&request.method()==='POST')return json({access_token:'e2e-access-token',refresh_token:'e2e-refresh-token'})
    if(path==='/auth/me')return json({id:'admin-1',full_name:'E2E Department Admin',email:'admin@example.invalid',role:'department_admin',jurisdiction:'Ward 12',department_id:'department-1'})
    if(path==='/complaints'&&request.method()==='GET')return json([])
    if(path==='/admin/analytics/summary')return json({total_complaints:0,open_complaints:0,in_progress_complaints:0,resolved_complaints:0,resolution_rate_percent:0,total_assets:0,quality_records:0,critical_complaints:0,high_priority_complaints:0,average_resolution_hours:null,active_assignments:0,active_field_workers:0,monthly_trends:[],category_distribution:[],status_distribution:[]})
    if(path==='/datasets'&&request.method()==='GET')return json([collection])
    if(path==='/admin/departments')return json([{id:'department-1',name:'Delhi Water Board',code:'dwb',jurisdiction_ids:['ward-1']}])
    if(path==='/admin/jurisdictions')return json([{id:'ward-1',name:'Ward 12',code:'ward-12',level:'ward'}])
    if(path==='/admin/field-workers')return json([])
    if(path===`/datasets/${collection.id}/images`)return json([{...image,rights_status:rightsStatus}])
    if(path===`/datasets/${collection.id}/imports`)return json([])
    if(path===`/datasets/${collection.id}/rights-queue`)return json(rightsStatus==='PENDING_VERIFICATION'?[{...image,rights_status:rightsStatus}]:[])
    if(path===`/datasets/${collection.id}/readiness`)return json({collection_id:collection.id,total_imported_images:1,total_image_records:1,valid_images:1,missing_storage_files:0,rights_verified:rightsStatus==='VERIFIED'?1:0,rights_pending:rightsStatus==='PENDING_VERIFICATION'?1:0,rights_rejected:0,rights_expired:0,rights_revoked:0,annotated_images:0,verified_annotations:0,rejected_annotations:0,counts_by_category:{},eligible_for_future_release:0})
    if(path===`/datasets/${collection.id}/annotation-tasks`)return json([])
    if(path===`/datasets/${collection.id}/releases`)return json([])
    if(path===`/datasets/${collection.id}/annotators`)return json([])
    if(path===`/datasets/${collection.id}/images/${image.id}/download`)return route.fulfill({status:200,contentType:'image/png',body:Buffer.from('png-fixture')})
    if(path===`/datasets/${collection.id}/images/${image.id}/rights-history`)return json([])
    if(path===`/datasets/${collection.id}/images/${image.id}/rights`&&request.method()==='POST'){rightsStatus='VERIFIED';return json({...image,rights_status:rightsStatus,rights_reviewer_id:'admin-1',rights_reviewed_at:new Date().toISOString(),rights_evidence_reference:'permit:88'})}
    return json({})
  })
  await login(page)
  await page.goto('/app/datasets')
  await expect(page.getByRole('heading',{name:'Dataset management'})).toBeVisible()
  await page.getByRole('button',{name:'Rights review'}).click()
  await expect(page.getByText('Delhi Water Board · municipal water department')).toBeVisible()
  const answers=['permit:88','Department license and purpose checked against the permit record.']
  page.on('dialog',dialog=>dialog.accept(answers.shift()||'Reviewed evidence.'))
  await page.getByRole('button',{name:'Verify rights'}).click()
  await expect(page.getByText('Rights status updated to verify.')).toBeVisible()
})

test('inspection queue exposes its loading and API error states',async({page})=>{
  await mockApi(page,'department_admin')
  await page.route('**/api/v1/vision/reviews**',async route=>{await new Promise(resolve=>setTimeout(resolve,500));await route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({detail:'Inspection service unavailable'})})})
  await login(page)
  await page.goto('/app/inspection-reviews')
  await expect(page.getByText('Loading jurisdiction-scoped inspection records…')).toBeVisible()
  await expect(page.getByRole('alert').getByText('Inspection service unavailable')).toBeVisible()
})

test('infrastructure analysis page renders API quality and human-review metadata',async({page})=>{
  await mockApi(page,'citizen')
  await page.route('**/api/v1/vision/status',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({mode:'configured_model',model_configured:true,model_available:true,model_type:'torchscript_classifier',model_name:'reviewed-baseline',model_version:'baseline-1',supported_categories:['LEAKAGE'],taxonomy:[],confidence_threshold:.55,message:'Configured classifier status.'})}))
  await page.route('**/api/v1/vision/analyze',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({request_id:'12345678-1234-1234-1234-123456789012',status:'classified',mode:'torchscript_classifier',model_type:'torchscript_classifier',model_name:'reviewed-baseline',model_version:'baseline-1',predicted_category:'LEAKAGE',confidence:.81,alternative_categories:[],threshold:.55,image_width:160,image_height:160,image_quality:{assessment_available:true,is_usable:false,quality_score:.62,blur_score:.4,brightness_score:.8,contrast_score:.6,image_width:160,image_height:160,warnings:['The image appears soft or out of focus.'],suggested_action:'Retake the photograph with steady focus.'},inference_timestamp:'2026-11-24T10:00:00Z',human_review_required:true,explanation:'Fixture response for UI verification.',disclaimer:'Photographs cannot establish water quality.'})}))
  await login(page)
  await page.goto('/app/vision')
  await page.locator('input[type=file]').setInputFiles({name:'test.png',mimeType:'image/png',buffer:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/wxoAAAAASUVORK5CYII=','base64')})
  await page.getByRole('button',{name:'Analyze photograph'}).click()
  await expect(page.locator('.vision-prediction strong')).toHaveText('Visible water leakage')
  await expect(page.getByText('The image appears soft or out of focus.')).toBeVisible()
  await expect(page.getByText('Required before action')).toBeVisible()
  await expect(page.getByText('baseline-1')).toBeVisible()
})

test('JalSaathi loads the existing GLB and cycles Idle, Nod and Talk in both languages',async({page})=>{
  test.setTimeout(60_000)
  await mockApi(page,'citizen')
  await page.route('https://fonts.googleapis.com/**',route=>route.fulfill({status:200,contentType:'text/css',body:''}))
  await page.route('https://fonts.gstatic.com/**',route=>route.fulfill({status:200,contentType:'font/woff2',body:Buffer.alloc(0)}))
  const pageErrors:string[]=[]
  const consoleErrors:string[]=[]
  page.on('pageerror',error=>pageErrors.push(error.message))
  page.on('console',message=>{if(message.type()==='error')consoleErrors.push(message.text())})
  await page.addInitScript(()=>{
    const browser=window as unknown as {SpeechSynthesisUtterance:new(text:string)=>{text:string;lang:string;onstart:(()=>void)|null;onend:(()=>void)|null;onerror:(()=>void)|null};speechSynthesis:{cancel:()=>void;getVoices:()=>SpeechSynthesisVoice[];speak:(utterance:{onstart:(()=>void)|null;onend:(()=>void)|null;lang:string})=>void};__jalSpokenLanguages:string[]}
    browser.__jalSpokenLanguages=[]
    Object.defineProperty(window,'SpeechSynthesisUtterance',{configurable:true,writable:true,value:class {text:string;lang='';onstart:(()=>void)|null=null;onend:(()=>void)|null=null;onerror:(()=>void)|null=null;constructor(text:string){this.text=text}}})
    Object.defineProperty(window,'speechSynthesis',{configurable:true,value:{cancel:()=>{},getVoices:()=>[{name:'Prabhat',lang:'en-IN'},{name:'Madhur',lang:'hi-IN'}] as SpeechSynthesisVoice[],addEventListener:()=>{},removeEventListener:()=>{},speak:(utterance:{onstart:(()=>void)|null;onend:(()=>void)|null;lang:string})=>{browser.__jalSpokenLanguages.push(utterance.lang);utterance.onstart?.();window.setTimeout(()=>utterance.onend?.(),1500)}}})
  })
  await login(page)
  await page.goto('/app/assistant')
  const stage=page.locator('.jalsaathi-canvas')
  await expect(stage).toHaveAttribute('data-animation-clip','Idle',{timeout:15000})
  await page.evaluate(()=>{
    const modelStage=document.querySelector('.jalsaathi-canvas')
    const browser=window as unknown as {__jalAnimationClips:string[]}
    browser.__jalAnimationClips=['Idle']
    if(modelStage)new MutationObserver(()=>{const clip=modelStage.getAttribute('data-animation-clip');if(clip&&browser.__jalAnimationClips.at(-1)!==clip)browser.__jalAnimationClips.push(clip)}).observe(modelStage,{attributes:true,attributeFilter:['data-animation-clip']})
  })
  const expectCycle=async(start:number)=>{
    const waitForClip=(clip:string)=>expect.poll(()=>page.evaluate(({index,name})=>(window as unknown as {__jalAnimationClips:string[]}).__jalAnimationClips.slice(index).includes(name),{index:start,name:clip}),{timeout:5000}).toBe(true)
    await waitForClip('Nod');await waitForClip('Talk');await waitForClip('Idle')
    const cycle=await page.evaluate(index=>(window as unknown as {__jalAnimationClips:string[]}).__jalAnimationClips.slice(index),start)
    expect(cycle.indexOf('Nod')).toBeLessThan(cycle.indexOf('Talk'))
    expect(cycle.indexOf('Talk')).toBeLessThan(cycle.lastIndexOf('Idle'))
  }
  const modelResponse=await page.request.head(new URL('/models/jalrakshak_avatar.glb',page.url()).toString())
  expect(modelResponse.status()).toBe(200)
  expect(Number(modelResponse.headers()['content-length'])).toBeGreaterThan(1_000_000)

  await page.getByRole('button',{name:'How do I report a leak?'}).click()
  await expectCycle(1)
  await expect(page.getByText(/Choose .*Open complaint form/)).toBeVisible()

  const secondStart=await page.evaluate(()=>(window as unknown as {__jalAnimationClips:string[]}).__jalAnimationClips.length)
  await page.getByRole('button',{name:'How do I report a leak?'}).click()
  await expectCycle(secondStart)

  await page.locator('.jalsaathi-language button').nth(1).click()
  await page.locator('.jalsaathi-input input').fill('मुझे शिकायत दर्ज करने में मदद करें')
  const hindiStart=await page.evaluate(()=>(window as unknown as {__jalAnimationClips:string[]}).__jalAnimationClips.length)
  await page.locator('.jalsaathi-input button.send').click()
  await expectCycle(hindiStart)
  await expect(page.locator('.jalsaathi-message.assistant').last()).toContainText('नई शिकायत')
  expect(await page.evaluate(()=>((window as unknown as {__jalSpokenLanguages:string[]}).__jalSpokenLanguages).slice(-1)[0])).toBe('hi-IN')

  await page.setViewportSize({width:390,height:844})
  await expect(stage).toBeVisible()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBeTruthy()
  expect(pageErrors).toEqual([])
  expect(consoleErrors).toEqual([])
  // Release the WebGL context before the worker fixture tears down this page.
  await page.close()
})

