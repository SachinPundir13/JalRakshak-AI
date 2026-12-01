import { useMemo, useState } from 'react'
import { MapContainer, Marker, TileLayer, useMapEvents } from 'react-leaflet'
import { divIcon, type LeafletMouseEvent, type LeafletEventHandlerFnMap } from 'leaflet'
import { LocateFixed, MapPin } from 'lucide-react'
import 'leaflet/dist/leaflet.css'

export type Coordinates = { latitude: number; longitude: number }

function ClickToSelect({onSelect}: {onSelect:(point:Coordinates)=>void}) {
  useMapEvents({click:(event:LeafletMouseEvent)=>onSelect({latitude:event.latlng.lat,longitude:event.latlng.lng})})
  return null
}

export function ComplaintLocationPicker({value,onChange}: {value:Coordinates|null;onChange:(point:Coordinates|null)=>void}) {
  const [message,setMessage]=useState('')
  const markerIcon=useMemo(()=>divIcon({className:'complaint-location-marker',html:'<span></span>',iconSize:[24,24],iconAnchor:[12,12]}),[])
  const locate=()=>{
    setMessage('')
    if(!navigator.geolocation){setMessage('Browser geolocation is not supported. Select the location by clicking the map.');return}
    navigator.geolocation.getCurrentPosition(
      position=>{onChange({latitude:position.coords.latitude,longitude:position.coords.longitude});setMessage('Location added. Drag the marker or click the map to adjust it.')},
      error=>{const reason=error.code===error.PERMISSION_DENIED?'Location permission was denied. You can still select a point on the map.':error.code===error.TIMEOUT?'Location lookup timed out. Try again or select a point on the map.':'Current location is unavailable. Select a point on the map.';setMessage(reason)},
      {enableHighAccuracy:true,timeout:12000,maximumAge:30000},
    )
  }
  const handlers:LeafletEventHandlerFnMap={dragend:event=>{const marker=event.target;const point=marker.getLatLng();onChange({latitude:point.lat,longitude:point.lng})}}
  return <div className="location-picker">
    <div className="location-picker-head"><span><MapPin size={16}/>Optional report location</span><button type="button" className="btn btn-outline btn-sm" onClick={locate}><LocateFixed size={14}/>Use my location</button></div>
    <p>Location helps the water authority find the issue. Your browser will ask permission only after you select “Use my location”. You can also click the map or drag the marker. The report is routed using your account’s authorized service area; boundary polygons are not configured to route by pin.</p>
    <MapContainer center={[28.6139,77.2090]} zoom={11} scrollWheelZoom className="complaint-location-map"><TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"/><ClickToSelect onSelect={onChange}/>{value&&<Marker position={[value.latitude,value.longitude]} icon={markerIcon} draggable eventHandlers={handlers}/>}</MapContainer>
    {value?<div className="location-coordinates" aria-live="polite">Selected: {value.latitude.toFixed(6)}, {value.longitude.toFixed(6)} <button type="button" onClick={()=>onChange(null)}>Remove location</button></div>:<div className="location-coordinates">No coordinates selected. The complaint can be submitted without a map location.</div>}
    {message&&<div className="location-message" role="status">{message}</div>}
  </div>
}
