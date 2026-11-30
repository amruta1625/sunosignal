import { useEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

const names = { staging: 'Relief staging point', school: 'Government School junction',
  market: 'Market junction', hospital: 'Lotus Hospital (fictional)' }
const colors = { blocked: '#b24f2d', conflicting: '#9c5b21', uncertain: '#9c5b21', clear: '#3a7059', unflagged: '#58776b' }

function popup(label) {
  const div = document.createElement('div')
  div.textContent = label
  return div
}

export default function Map({ impact, reports, selected, onSelect }) {
  const container = useRef(null)
  const map = useRef(null)
  const network = useRef(null)
  const selection = useRef(onSelect)
  selection.current = onSelect

  useEffect(() => {
    const view = L.map(container.current, { scrollWheelZoom: false }).setView([13.054, 80.274], 14)
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(view)
    map.current = view
    network.current = L.layerGroup().addTo(view)
    const observer = new ResizeObserver(() => view.invalidateSize())
    observer.observe(container.current)
    return () => { observer.disconnect(); view.remove() }
  }, [])

  useEffect(() => {
    const layer = network.current
    layer.clearLayers()
    for (const road of Object.values(impact.roads)) {
      L.polyline(road.points, { color: colors[road.state], weight: 5, dashArray: ['uncertain', 'conflicting'].includes(road.state) ? '8 7' : undefined })
        .bindPopup(popup(`${road.label} · ${road.state}`)).addTo(layer)
    }
    for (const [key, coordinates] of Object.entries(impact.points)) {
      L.circleMarker(coordinates, { radius: 5, color: '#fff', fillColor: '#173e35', weight: 2, fillOpacity: 1 })
        .bindTooltip(names[key], { direction: 'right' }).addTo(layer)
    }
    const clusters = new globalThis.Map()
    for (const report of reports) {
      const { latitude, longitude, location_confirmed } = report.fields
      if (latitude == null || longitude == null) continue
      const key = `${latitude},${longitude}`
      if (!clusters.has(key)) clusters.set(key, { latitude, longitude, reports: [] })
      clusters.get(key).reports.push({ report, location_confirmed })
    }
    for (const cluster of clusters.values()) {
      const selectedHere = cluster.reports.some(({ report }) => report.id === selected)
      const details = document.createElement('div')
      for (const { report, location_confirmed } of cluster.reports) {
        const button = document.createElement('button')
        button.type = 'button'
        button.className = 'map-case'
        button.textContent = `${report.id} · ${report.fields.category || 'Unknown'}${location_confirmed ? '' : ' · unconfirmed'}`
        button.onclick = () => selection.current(report.id)
        details.append(button)
      }
      L.circleMarker([cluster.latitude, cluster.longitude], {
        radius: selectedHere ? 12 : 9, fillColor: selectedHere ? '#173e35' : '#618971',
        color: '#fff', fillOpacity: 0.85, weight: 2,
      }).bindPopup(details).addTo(layer)
    }
  }, [impact, reports, selected])

  return <div className="map" ref={container} aria-label="Map of the fictional exercise road network" />
}
