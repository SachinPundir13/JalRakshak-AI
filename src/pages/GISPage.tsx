import { useEffect, useMemo, useRef, useState } from 'react'
import { MapContainer, Marker, Popup, TileLayer, useMap } from 'react-leaflet'
import { divIcon, latLngBounds } from 'leaflet'
import { Activity, AlertTriangle, CheckCircle2, Filter, Layers3, LocateFixed, MapPin, RefreshCw, Search, Wrench } from 'lucide-react'
import { Button, SectionHeading, StatusBadge } from '../components/ui'
import { fetchGISFeatures, type GISFeature, type GISResponse } from '../lib/api'
import './gis.css'
import 'leaflet/dist/leaflet.css'

const categoryNames: Record<string, string> = {
  leakage: 'Water leakage', visible_water_leakage: 'Water leakage', damaged_pipeline: 'Damaged pipeline',
  broken_public_tap: 'Broken public tap', waterlogging: 'Waterlogging', suspected_contamination: 'Suspected contamination',
  infrastructure_damage: 'Infrastructure damage', water_supply: 'Water supply', public_tap: 'Public tap',
  pipeline: 'Pipeline', valve: 'Valve', reservoir: 'Reservoir', maintenance: 'Maintenance',
}
const colors: Record<string, string> = {
  leakage: '#dc665d', visible_water_leakage: '#dc665d', damaged_pipeline: '#bd4e4a',
  broken_public_tap: '#3d83b8', waterlogging: '#806bc0', suspected_contamination: '#c48d27',
  infrastructure_damage: '#d0783f', water_supply: '#4b90a2', public_tap: '#3d83b8',
  pipeline: '#13888a', valve: '#487d9e', reservoir: '#4e86ad', maintenance: '#4b9468',
}
const categoryFilters = ['leakage','damaged_pipeline','broken_public_tap','waterlogging','suspected_contamination','infrastructure_damage','water_supply']
const statusFilters = [
  { value: 'submitted', label: 'Submitted' }, { value: 'under_review', label: 'Under review' },
  { value: 'assigned', label: 'Assigned' }, { value: 'in_progress', label: 'In progress' },
  { value: 'resolved', label: 'Resolved' }, { value: 'rejected', label: 'Rejected' },
]

function titleCategory(value: string) { return categoryNames[value] || value.replaceAll('_',' ').replace(/\b\w/g, letter => letter.toUpperCase()) }
function statusLabel(value: string) { return value.replaceAll('_',' ').replace(/\b\w/g, letter => letter.toUpperCase()) }
function iconFor(feature: GISFeature) {
  const color = colors[feature.kind === 'asset' ? feature.category : feature.kind === 'maintenance' ? 'maintenance' : feature.category] || '#14868a'
  const glyph = feature.kind === 'asset' ? 'A' : feature.kind === 'maintenance' ? 'M' : '•'
  return divIcon({ className: 'jr-map-marker-shell', html: `<span class="jr-map-marker" style="--marker-color:${color}">${glyph}</span>`, iconSize: [28, 34], iconAnchor: [14, 31], popupAnchor: [0, -29] })
}

function ViewportWatcher({ onBounds }: { onBounds: (bounds: { west: number; south: number; east: number; north: number }) => void }) {
  const map = useMap()
  const report = () => { const b = map.getBounds(); onBounds({ west:b.getWest(), south:b.getSouth(), east:b.getEast(), north:b.getNorth() }) }
  useEffect(() => { report(); map.on('moveend', report); map.on('zoomend', report); return () => { map.off('moveend', report); map.off('zoomend', report) } }, [map])
  return null
}

function MapFocus({ feature, version }: { feature: GISFeature | null; version: number }) {
  const map = useMap()
  useEffect(() => { if (feature && version > 0) map.flyTo([feature.latitude, feature.longitude], Math.max(map.getZoom(), 16), { duration: .6 }) }, [feature, version, map])
  return null
}

function SearchFit({ features, version }: { features: GISFeature[]; version: number }) {
  const map = useMap()
  useEffect(() => {
    if (version < 1 || !features.length) return
    const bounds = latLngBounds(features.map(f => [f.latitude, f.longitude] as [number,number]))
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [40,40], maxZoom: 15 })
  }, [features, map, version])
  return null
}

export function GISPage() {
  const [bounds,setBounds]=useState<{west:number;south:number;east:number;north:number}|null>(null)
  const [response,setResponse]=useState<GISResponse|null>(null)
  const [search,setSearch]=useState('')
  const [activeSearch,setActiveSearch]=useState('')
  const [statuses,setStatuses]=useState(statusFilters.map(s=>s.value))
  const [categories,setCategories]=useState(categoryFilters)
  const [layers,setLayers]=useState(['incidents','assets','maintenance'])
  const [selected,setSelected]=useState<GISFeature|null>(null)
  const [focusVersion,setFocusVersion]=useState(0)
  const [searchVersion,setSearchVersion]=useState(0)
  const [loading,setLoading]=useState(true)
  const [error,setError]=useState('')
  const timer=useRef<number|undefined>(undefined)

  useEffect(()=>{
    if(!bounds){setLoading(true);return}
    let cancelled=false
    window.clearTimeout(timer.current)
    timer.current=window.setTimeout(()=>{
      setLoading(true);setError('')
      fetchGISFeatures({bounds,statuses:layers.includes('incidents')?statuses:[],categories:layers.includes('incidents')?categories:[],search:activeSearch,layers})
        .then(data=>{if(!cancelled)setResponse(data)})
        .catch(reason=>{if(!cancelled)setError(reason instanceof Error?reason.message:'Map data could not be loaded.')})
        .finally(()=>{if(!cancelled)setLoading(false)})
    },220)
    return ()=>{cancelled=true;window.clearTimeout(timer.current)}
  },[bounds,statuses,categories,activeSearch,layers])

  const features=response?.features||[]
  const issueFeatures=features.filter(feature=>feature.kind==='incident')
  const visibleFeatures=features
  const selectedFeature=useMemo(()=>selected?features.find(feature=>feature.id===selected.id)||selected:null,[features,selected])

  const toggle=(values:string[],setValues:(next:string[])=>void,value:string)=>setValues(values.includes(value)?values.filter(item=>item!==value):[...values,value])
  const runSearch=(event:React.FormEvent)=>{event.preventDefault();setActiveSearch(search.trim());if(search.trim())setSearchVersion(version=>version+1)}
  const resetMap=()=>{setSearch('');setActiveSearch('');setSelected(null);setStatuses(statusFilters.map(s=>s.value));setCategories(categoryFilters);setLayers(['incidents','assets','maintenance'])}
  const selectFeature=(feature:GISFeature)=>{setSelected(feature);setFocusVersion(version=>version+1)}

  return <div className="page-stack gis-page">
    <SectionHeading title="GIS monitoring" subtitle="Explore reports, assets and maintenance locations on an OpenStreetMap base." action={<><form className="gis-search" onSubmit={runSearch}><Search size={15}/><input value={search} onChange={event=>setSearch(event.target.value)} placeholder="Search reports, assets, areas…"/><button type="submit">Search</button></form><Button variant="outline" onClick={resetMap}><RefreshCw size={14}/>Reset</Button></>}/>
    <div className="gis-source-banner"><span><MapPin size={16}/></span><div><strong>OpenStreetMap · API-connected map data</strong><small>Prototype locations are labeled synthetic. Suspected contamination is an unverified report category, not a water-quality finding. Results load for the visible map area.</small></div><StatusBadge>{loading?'Loading map':`${features.length} features`}</StatusBadge></div>
    {response?.truncated&&<div className="notice-banner"><span><AlertTriangle size={17}/></span><div><strong>Viewport result limit reached</strong><small>Some features are not shown. Zoom in to inspect a smaller area.</small></div></div>}
    <div className="gis-stat-strip"><div><span className="gis-stat-icon incident"><AlertTriangle size={16}/></span><span>Incidents<strong>{response?.statistics.total_incidents??'—'}</strong></span></div><div><span className="gis-stat-icon open"><Activity size={16}/></span><span>Open reports<strong>{response?.statistics.open_incidents??'—'}</strong></span></div><div><span className="gis-stat-icon assets"><Layers3 size={16}/></span><span>Infrastructure assets<strong>{response?.statistics.assets??'—'}</strong></span></div><div><span className="gis-stat-icon maintenance"><Wrench size={16}/></span><span>Maintenance locations<strong>{response?.statistics.maintenance_locations??'—'}</strong></span></div></div>
    <div className="gis-main-layout">
      <section className="gis-map-panel" aria-label="Interactive water infrastructure map">
        <div className="gis-map-topline"><span><i className="gis-live-dot"/>Interactive map</span><span>{loading?'Refreshing…':`${issueFeatures.length} incidents in view`}</span></div>
        <MapContainer center={[28.6139,77.2090]} zoom={11} scrollWheelZoom zoomControl className="leaflet-map">
          <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
          <ViewportWatcher onBounds={setBounds}/><MapFocus feature={selectedFeature} version={focusVersion}/><SearchFit features={features} version={searchVersion}/>
          {visibleFeatures.map(feature=><Marker key={`${feature.kind}-${feature.id}`} position={[feature.latitude,feature.longitude]} icon={iconFor(feature)} eventHandlers={{click:()=>setSelected(feature)}}>
            <Popup className="gis-leaflet-popup"><div className="gis-popup-content"><div className="gis-popup-kind"><span style={{background:colors[feature.kind==='asset'?feature.category:feature.kind==='maintenance'?'maintenance':feature.category]||'#14868a'}}/>{feature.kind==='incident'?'Water service report':feature.kind==='asset'?'Infrastructure asset':'Maintenance record'}{feature.is_synthetic&&<em>Synthetic</em>}</div><strong>{feature.title}</strong><span className="gis-popup-category">{titleCategory(feature.category)}{feature.priority?` · ${feature.priority} priority`:''}</span><span><MapPin size={12}/>{feature.address}</span><span><strong>Status:</strong> {statusLabel(feature.status)}</span>{feature.public_id&&<span className="gis-popup-id">{feature.public_id}</span>}{feature.reported_at&&<span className="gis-popup-date">{new Date(feature.reported_at).toLocaleString('en-IN')}</span>}{feature.detail&&<p>{feature.detail}</p>}{feature.category==='suspected_contamination'&&<div className="gis-suspected-note">Reported concern only. Map data cannot verify contamination; laboratory testing is required.</div>}</div></Popup>
          </Marker>)}
        </MapContainer>
        {error&&<div className="gis-map-error"><AlertTriangle size={15}/>{error}</div>}
        {loading&&<div className="gis-map-loading"><span className="spin-dot"/>Updating map data</div>}
        <div className="gis-map-legend"><strong>MAP LEGEND</strong><span><i style={{background:colors.leakage}}/>Leakage</span><span><i style={{background:colors.damaged_pipeline}}/>Pipeline damage</span><span><i style={{background:colors.broken_public_tap}}/>Broken tap</span><span><i style={{background:colors.waterlogging}}/>Waterlogging</span><span><i style={{background:colors.suspected_contamination}}/>Suspected contamination</span><span><i style={{background:colors.pipeline}}/>Assets</span><span><i style={{background:colors.maintenance}}/>Maintenance</span></div>
      </section>
      <aside className="gis-sidebar">
        <div className="gis-sidebar-section"><div className="gis-sidebar-title"><span><Filter size={15}/>Map filters</span><button onClick={()=>{setStatuses(statusFilters.map(s=>s.value));setCategories(categoryFilters)}}>All</button></div><strong className="gis-filter-label">COMPLAINT STATUS</strong><div className="gis-filter-grid">{statusFilters.map(item=><label key={item.value}><input type="checkbox" checked={statuses.includes(item.value)} onChange={()=>toggle(statuses,setStatuses,item.value)}/>{item.label}</label>)}</div><strong className="gis-filter-label">ISSUE CATEGORY</strong><div className="gis-filter-grid">{categoryFilters.map(category=><label key={category}><input type="checkbox" checked={categories.includes(category)} onChange={()=>toggle(categories,setCategories,category)}/>{titleCategory(category)}</label>)}</div></div>
        <div className="gis-sidebar-section"><div className="gis-sidebar-title"><span><Layers3 size={15}/>Visible layers</span></div><div className="gis-layer-list">{[{value:'incidents',label:'Water reports'},{value:'assets',label:'Infrastructure assets'},{value:'maintenance',label:'Maintenance locations'}].map(item=><label key={item.value}><input type="checkbox" checked={layers.includes(item.value)} onChange={()=>toggle(layers,setLayers,item.value)}/>{item.label}</label>)}</div></div>
        <div className="gis-sidebar-section gis-area-section"><div className="gis-sidebar-title"><span><Activity size={15}/>Incidents by area</span><span className="gis-areas-count">{response?.statistics.by_area.length||0} areas</span></div>{response?.statistics.by_area.length?response.statistics.by_area.slice(0,8).map(area=><button className="gis-area-row" key={area.name} onClick={()=>{setSearch(area.name);setActiveSearch(area.name);setSearchVersion(version=>version+1)}}><span>{area.name}</span><strong>{area.count}</strong><i><b style={{width:`${Math.max(8,area.count/Math.max(...response.statistics.by_area.map(item=>item.count))*100)}%`}}/></i></button>):<p className="gis-area-empty">No located reports match the current filters.</p>}</div>
        <div className="gis-sidebar-section gis-feature-section"><div className="gis-sidebar-title"><span><LocateFixed size={15}/>Map features</span><span className="gis-areas-count">{visibleFeatures.length}</span></div><div className="gis-feature-list">{visibleFeatures.length?visibleFeatures.slice(0,30).map(feature=><button key={`${feature.kind}-${feature.id}`} className={`gis-feature-row ${selected?.id===feature.id?'selected':''}`} onClick={()=>selectFeature(feature)}><span className="gis-feature-dot" style={{background:colors[feature.kind==='asset'?feature.category:feature.kind==='maintenance'?'maintenance':feature.category]||'#14868a'}}/><span><strong>{feature.title}</strong><small>{titleCategory(feature.category)} · {feature.area}{feature.is_synthetic?' · Synthetic':''}</small></span><MapPin size={13}/></button>):<div className="gis-empty"><MapPin size={19}/><strong>No map features found</strong><small>Adjust filters, search terms, or zoom out.</small></div>}</div></div>
      </aside>
    </div>
    <div className="synthetic-note"><CheckCircle2 size={14}/>Map markers and area statistics are retrieved from the backend. Seeded prototype records carry a synthetic label; all map categories describe reports or assets, not verified field diagnoses.</div>
  </div>
}
