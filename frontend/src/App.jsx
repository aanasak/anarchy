import { useEffect, useMemo, useState } from 'react'
import MapView from './MapView'
import { getNetwork, simulate, planRoute, vcColor } from './api'

function regimeLabel(w) {
  if (w < 0.15) return { name: 'Selfish — today’s maps', color: '#f43f5e' }
  if (w < 0.9) return { name: 'Becoming congestion-aware', color: '#f59e0b' }
  if (w < 1.15) return { name: 'Selfish equilibrium (Waze-like)', color: '#eab308' }
  if (w < 1.9) return { name: 'Coordinated — spreading load', color: '#34d399' }
  return { name: 'System optimum', color: '#22d3ee' }
}

function Stat({ label, value, unit, accent }) {
  return (
    <div className="rounded-lg bg-white/5 px-3 py-2 border border-white/10">
      <div className="text-[10px] uppercase tracking-wider text-gray-400">{label}</div>
      <div className="text-lg font-semibold" style={{ color: accent || '#e5e7eb' }}>
        {value}<span className="text-xs font-normal text-gray-400 ml-1">{unit}</span>
      </div>
    </div>
  )
}

function RegimeRow({ name, s, color }) {
  if (!s) return null
  return (
    <tr className="border-t border-white/5">
      <td className="py-1 pr-2" style={{ color }}>{name}</td>
      <td className="py-1 px-2 text-right tabular-nums">{s.avg_time_min}</td>
      <td className="py-1 pl-2 text-right tabular-nums text-gray-400">{s.max_vc}</td>
    </tr>
  )
}

export default function App() {
  const [network, setNetwork] = useState(null)
  const [nTrips, setNTrips] = useState(30000)
  const [wPct, setWPct] = useState(65) // 0..100 -> w 0..2
  const [sim, setSim] = useState(null)
  const [route, setRoute] = useState(null)
  const [planning, setPlanning] = useState(false)
  const [pick, setPick] = useState([]) // [origin, dest]
  const [loading, setLoading] = useState(false)
  const [status, setStatus] = useState('loading network…')

  const w = useMemo(() => (wPct / 100) * 2, [wPct])
  const regime = regimeLabel(w)

  useEffect(() => {
    getNetwork()
      .then((n) => { setNetwork(n); setStatus(`${n.n_edges.toLocaleString()} roads loaded`) })
      .catch(() => setStatus('backend not reachable — is it running on :8077?'))
  }, [])

  async function runSim() {
    setLoading(true); setStatus('solving traffic assignment…')
    try {
      const r = await simulate(nTrips, w)
      setSim(r); setRoute(null)
      setStatus(`solved — ${r.ours.iterations} Frank-Wolfe iterations`)
    } catch { setStatus('simulation failed') }
    setLoading(false)
  }

  async function onPick(lonlat) {
    const next = pick.length >= 2 ? [lonlat] : [...pick, lonlat]
    setPick(next)
    if (next.length === 2) {
      setLoading(true); setStatus('planning routes…')
      try {
        const r = await planRoute(next[0], next[1], nTrips, w)
        setRoute(r); setStatus('route planned')
      } catch { setStatus('route failed') }
      setLoading(false)
    } else {
      setStatus('now click the destination')
    }
  }

  function togglePlanning() {
    const np = !planning
    setPlanning(np); setPick([]); setRoute(null)
    setStatus(np ? 'click a start point on the map' : 'congestion view')
  }

  return (
    <div className="flex h-screen w-screen overflow-hidden">
      {/* Sidebar */}
      <aside className="w-[380px] shrink-0 h-full overflow-y-auto bg-[#0d0d14] border-r border-white/10 p-5 space-y-5">
        <header>
          <h1 className="text-2xl font-bold tracking-tight">
            <span className="text-emerald-400">ANARCHY</span> routing
          </h1>
          <p className="text-xs text-gray-400 mt-1 leading-relaxed">
            Selfish shortest-path routing (Dijkstra / A*) sends everyone down the
            same fastest road. We spread traffic onto the parallel streets it
            ignores — cutting everyone’s travel time. Network: Manhattan (live
            OpenStreetMap).
          </p>
        </header>

        {/* Demand */}
        <div>
          <div className="flex justify-between text-xs mb-1">
            <span className="text-gray-300">Travel demand</span>
            <span className="tabular-nums text-emerald-400">{nTrips.toLocaleString()} veh/h</span>
          </div>
          <input type="range" min={5000} max={60000} step={1000}
            value={nTrips} onChange={(e) => setNTrips(+e.target.value)}
            className="w-full" />
        </div>

        {/* Coordination knob */}
        <div>
          <div className="flex justify-between text-xs mb-1">
            <span className="text-gray-300">Coordination (the “anarchy knob”)</span>
            <span className="tabular-nums text-gray-400">w = {w.toFixed(2)}</span>
          </div>
          <input type="range" min={0} max={100} step={1}
            value={wPct} onChange={(e) => setWPct(+e.target.value)}
            className="w-full" />
          <div className="flex justify-between text-[9px] text-gray-500 mt-0.5">
            <span>selfish</span><span>equilibrium</span><span>optimum</span>
          </div>
          <div className="text-xs mt-1 font-medium" style={{ color: regime.color }}>
            {regime.name}
          </div>
        </div>

        <div className="flex gap-2">
          <button onClick={runSim} disabled={loading || !network}
            className="flex-1 rounded-lg bg-emerald-500 hover:bg-emerald-400 disabled:opacity-40 text-black font-semibold py-2 text-sm transition">
            {loading ? 'solving…' : 'Run simulation'}
          </button>
          <button onClick={togglePlanning} disabled={!network}
            className={`rounded-lg px-3 py-2 text-sm font-medium border transition ${
              planning ? 'bg-blue-500 text-black border-blue-400' : 'bg-white/5 text-gray-200 border-white/10 hover:bg-white/10'}`}>
            {planning ? 'planning' : 'Plan a route'}
          </button>
        </div>

        <div className="text-[11px] text-gray-500 italic min-h-[16px]">{status}</div>

        {/* Headline metrics */}
        {sim && !planning && (
          <div className="space-y-3">
            <div className="rounded-xl bg-emerald-500/10 border border-emerald-500/30 p-4 text-center">
              <div className="text-4xl font-bold text-emerald-400 tabular-nums">
                {sim.improvement.avg_time_pct > 0 ? '−' : ''}
                {Math.abs(sim.improvement.avg_time_pct)}%
              </div>
              <div className="text-xs text-gray-300 mt-1">
                average travel time vs naive “same route for everyone” routing
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <Stat label="Naive avg trip" value={sim.naive.avg_time_min} unit="min" accent="#f43f5e" />
              <Stat label="Our avg trip" value={sim.ours.avg_time_min} unit="min" accent="#34d399" />
              <Stat label="Price of Anarchy" value={sim.price_of_anarchy} unit="× (UE/SO)" />
              <Stat label="Naive penalty" value={sim.naive_penalty} unit="× optimum" />
            </div>

            <div className="rounded-lg bg-white/5 border border-white/10 p-3">
              <div className="text-[10px] uppercase tracking-wider text-gray-400 mb-1">
                avg trip time (min) · peak V/C by strategy
              </div>
              <table className="w-full text-xs">
                <tbody>
                  <RegimeRow name="Naive (today’s maps)" s={sim.naive} color="#f43f5e" />
                  <RegimeRow name="Selfish equilibrium" s={sim.selfish} color="#eab308" />
                  <RegimeRow name={`Ours (w=${w.toFixed(2)})`} s={sim.ours} color="#34d399" />
                  <RegimeRow name="System optimum" s={sim.system_optimum} color="#22d3ee" />
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Route comparison */}
        {route && planning && (
          <div className="rounded-lg bg-white/5 border border-white/10 p-3 space-y-2">
            <div className="text-[10px] uppercase tracking-wider text-gray-400">Route comparison</div>
            {route.selfish?.found && (
              <div className="flex justify-between text-sm">
                <span className="text-rose-400">Selfish (maps)</span>
                <span className="tabular-nums">{(route.selfish.time_sec / 60).toFixed(1)} min · {(route.selfish.distance_m / 1000).toFixed(1)} km</span>
              </div>
            )}
            {route.ours?.found && (
              <div className="flex justify-between text-sm">
                <span className="text-emerald-400">Ours (spread)</span>
                <span className="tabular-nums">{(route.ours.time_sec / 60).toFixed(1)} min · {(route.ours.distance_m / 1000).toFixed(1)} km</span>
              </div>
            )}
            {(() => {
              const same = route.selfish?.found && route.ours?.found &&
                JSON.stringify(route.selfish.coords) === JSON.stringify(route.ours.coords)
              return (
                <p className="text-[11px] text-gray-500">
                  {same
                    ? 'Both routes match here — this corridor isn’t congested enough to reroute. Raise demand or push the coordination knob higher to see traffic spread onto parallel streets.'
                    : 'Same start & end. Our route side-steps the corridor everyone else is told to take — often shorter as well as faster once congestion is priced in.'}
                </p>
              )
            })()}
          </div>
        )}

        {/* Legend */}
        <div className="pt-2 border-t border-white/10">
          <div className="text-[10px] uppercase tracking-wider text-gray-400 mb-1">Congestion (volume / capacity)</div>
          <div className="flex items-center gap-1 text-[9px] text-gray-400">
            {[0.2, 0.55, 0.8, 1.0, 1.3, 1.6].map((v) => (
              <div key={v} className="flex-1 text-center">
                <div className="h-2 rounded" style={{ background: vcColor(v) }} />
                <div className="mt-0.5">{v < 1 ? v : `${v}+`}</div>
              </div>
            ))}
          </div>
        </div>
      </aside>

      {/* Map */}
      <main className="flex-1 h-full relative">
        <MapView network={network} loads={sim?.loads} route={route}
          planning={planning} onPick={onPick} />
        {!network && (
          <div className="absolute inset-0 flex items-center justify-center text-gray-500 text-sm pointer-events-none">
            loading Manhattan road network…
          </div>
        )}
      </main>
    </div>
  )
}
