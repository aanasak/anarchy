const BASE = '/api'

export async function getNetwork() {
  const r = await fetch(`${BASE}/network`)
  if (!r.ok) throw new Error('network fetch failed')
  return r.json()
}

export async function simulate(n_trips, w) {
  const r = await fetch(`${BASE}/simulate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ n_trips, w }),
  })
  if (!r.ok) throw new Error('simulate failed')
  return r.json()
}

export async function planRoute(o, d, n_trips, w) {
  const r = await fetch(`${BASE}/route`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      o_lon: o[0], o_lat: o[1], d_lon: d[0], d_lat: d[1], n_trips, w,
    }),
  })
  if (!r.ok) throw new Error('route failed')
  return r.json()
}

// Map a V/C ratio to a congestion colour (green -> red).
export function vcColor(vc) {
  if (vc < 0.4) return '#22c55e'
  if (vc < 0.7) return '#a3e635'
  if (vc < 0.9) return '#eab308'
  if (vc < 1.1) return '#f97316'
  if (vc < 1.5) return '#ef4444'
  return '#b91c1c'
}
