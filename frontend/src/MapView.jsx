import { useEffect, useRef } from 'react'
import { MapContainer, TileLayer, useMap, useMapEvents } from 'react-leaflet'
import L from 'leaflet'
import { vcColor } from './api'

// Draws the road network as coloured polylines keyed on congestion. Uses the
// SVG renderer (DOM paths) which renders reliably regardless of when the flex
// container settles its size.
function NetworkLayer({ network, loads }) {
  const map = useMap()
  const layerRef = useRef(null)

  useEffect(() => {
    if (!network) return

    if (layerRef.current) { layerRef.current.remove(); layerRef.current = null }
    const group = L.layerGroup().addTo(map)
    layerRef.current = group

    const vcById = new Map()
    if (loads) for (const l of loads) vcById.set(l.id, l.vc)

    for (const f of network.features) {
      const id = f.properties.id
      const coords = f.geometry.coordinates.map(([lon, lat]) => [lat, lon])
      const vc = vcById.get(id)
      const active = vc !== undefined
      L.polyline(coords, {
        color: active ? vcColor(vc) : '#2a2a38',
        weight: active ? Math.min(1.4 + vc * 2.2, 7) : 0.8,
        opacity: active ? 0.95 : 0.7,
        interactive: false, // let clicks pass through to the map for the planner
      }).addTo(group)
    }
    return () => { group.remove() }
  }, [network, loads, map])

  return null
}

function RouteLayer({ result }) {
  const map = useMap()
  const ref = useRef(null)

  useEffect(() => {
    if (ref.current) ref.current.remove()
    if (!result) return
    const group = L.layerGroup().addTo(map)
    ref.current = group

    const draw = (r, color, weight, dash) => {
      if (!r || !r.found) return
      const latlngs = r.coords.map(([lon, lat]) => [lat, lon])
      L.polyline(latlngs, { color, weight, opacity: 0.95, dashArray: dash, interactive: false }).addTo(group)
    }
    // Selfish route (what maps do today) in red, ours in green.
    draw(result.selfish, '#f43f5e', 5, '6 6')
    draw(result.ours, '#34d399', 5)

    if (result.origin) {
      const [lon, lat] = result.origin
      L.circleMarker([lat, lon], { radius: 7, color: '#fff', fillColor: '#3b82f6', fillOpacity: 1, weight: 2 })
        .addTo(group).bindTooltip('Start')
    }
    if (result.dest) {
      const [lon, lat] = result.dest
      L.circleMarker([lat, lon], { radius: 7, color: '#fff', fillColor: '#a855f7', fillOpacity: 1, weight: 2 })
        .addTo(group).bindTooltip('End')
    }
    return () => group.remove()
  }, [result, map])

  return null
}

function ClickHandler({ enabled, onPick }) {
  useMapEvents({
    click(e) {
      if (enabled) onPick([e.latlng.lng, e.latlng.lat])
    },
  })
  return null
}

function FitBounds({ network }) {
  const map = useMap()

  // Leaflet often initialises before a flexbox parent has its final size, so
  // the first vector draw lands on a zero-size canvas. Force a resize sync on
  // mount (and on window resize) so the network actually paints.
  useEffect(() => {
    const sync = () => map.invalidateSize(false)
    const t = setTimeout(sync, 0)
    window.addEventListener('resize', sync)
    return () => { clearTimeout(t); window.removeEventListener('resize', sync) }
  }, [map])

  useEffect(() => {
    if (!network?.bbox) return
    map.invalidateSize(false)
    const [minx, miny, maxx, maxy] = network.bbox
    map.fitBounds([[miny, minx], [maxy, maxx]], { padding: [20, 20] })
  }, [network, map])
  return null
}

export default function MapView({ network, loads, route, planning, onPick }) {
  return (
    <MapContainer
      center={[40.78, -73.97]}
      zoom={12}
      zoomControl={false}
      style={{ height: '100%', width: '100%' }}
    >
      <TileLayer
        url="https://{s}.basemaps.cartocdn.com/dark_nolabels/{z}/{x}/{y}{r}.png"
        attribution="&copy; OpenStreetMap &copy; CARTO"
      />
      <FitBounds network={network} />
      <NetworkLayer network={network} loads={loads} />
      <RouteLayer result={route} />
      <ClickHandler enabled={planning} onPick={onPick} />
    </MapContainer>
  )
}
