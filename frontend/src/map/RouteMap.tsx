import {
  GeoJSONSource,
  LngLatBounds,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
  type MapMouseEvent,
} from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { Plan } from '../api/types'
import { CheckpointPopup } from '../components/CheckpointPopup'
import { routeName, type Selection } from '../components/RouteDetails'
import type { View } from '../heatmap/field'
import type { Timeline } from '../heatmap/timeline'
import { truckPosition } from '../heatmap/truck'
import { HeatmapLayer } from './HeatmapLayer'
import { placeLabels } from './labels'
import {
  BASE_STYLE,
  CHECKPOINT_LAYERS,
  checkpointFeatures,
  CHECKPOINTS,
  layerFilters,
  LOWEST_ROUTE_LAYER,
  ROUTE_HIT,
  routeFeatures,
  ROUTES,
  TRIP_LAYERS,
} from './layers'

// Without this, the map stays blank in the production build.
setWorkerUrl(workerUrl)

const UNITED_STATES = new LngLatBounds([-125, 24.5], [-66.5, 49.5])
const CLICK_REACH_PX = 8
/** Leaves room for the legend above and the forecast bar below. */
const FIT_PADDING = { top: 96, right: 48, bottom: 168, left: 48 }

const TRUCK_ICON = `<svg viewBox="0 0 24 24" role="img" aria-label="Truck">
  <path d="M2 6h12v10H2zM15 9h4l3 4v3h-7z" /><circle cx="7" cy="17" r="2.2" /><circle cx="18" cy="17" r="2.2" />
</svg>`

interface Props {
  plan: Plan | null
  selection: Selection | null
  onSelect: (selection: Selection) => void
  timeline: Timeline
  view: View
}

export default function RouteMap({ plan, selection, onSelect, timeline, view }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const [map, setMap] = useState<MapLibreMap | null>(null)
  const [popupContent] = useState(() => document.createElement('div'))
  const [isSupported] = useState(hasWebGl)

  const handleClick = useEffectEvent((event: MapMouseEvent) => {
    const hit = findFeature(event)
    if (!hit) return
    const { routeId, index } = hit as { routeId: string; index?: number }
    onSelect({ routeId, checkpoint: index ?? null })
  })
  const closePopup = useEffectEvent(() => {
    if (selection) onSelect({ ...selection, checkpoint: null })
  })
  const selectRoute = useEffectEvent((routeId: string) => onSelect({ routeId, checkpoint: null }))

  // Create the map once, and remove it with the component.
  useEffect(() => {
    if (!container.current) return
    const created = new MapLibreMap({
      container: container.current,
      style: BASE_STYLE,
      bounds: UNITED_STATES,
      attributionControl: { compact: false },
      dragRotate: false,
      pitchWithRotate: false,
    })
    created.touchZoomRotate.disableRotation()
    created.addControl(new NavigationControl({ showCompass: false }), 'top-right')
    created.on('style.load', () => {
      const empty = { type: 'FeatureCollection' as const, features: [] }
      created.addSource(ROUTES, { type: 'geojson', data: empty })
      created.addSource(CHECKPOINTS, { type: 'geojson', data: empty })
      for (const layer of TRIP_LAYERS) created.addLayer(layer)
      setMap(created)
    })
    created.on('click', (event) => handleClick(event))
    created.on('mousemove', (event) => {
      created.getCanvas().style.cursor = findFeature(event) ? 'pointer' : ''
    })
    return () => {
      setMap(null)
      created.remove()
    }
  }, [])

  // Draw a new plan and move the map to fit it.
  useEffect(() => {
    if (!map || !plan) return
    map.getSource<GeoJSONSource>(ROUTES)?.setData(routeFeatures(plan))
    map.getSource<GeoJSONSource>(CHECKPOINTS)?.setData(checkpointFeatures(plan))

    const bounds = new LngLatBounds()
    for (const route of plan.routes) for (const [lon, lat] of route.line) bounds.extend([lon, lat])
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    map.fitBounds(bounds, { padding: FIT_PADDING, duration: reducedMotion ? 0 : 600 })
  }, [map, plan])

  const routeId = selection?.routeId
  useEffect(() => {
    if (!map || !routeId) return
    for (const [layer, filter] of Object.entries(layerFilters(routeId))) map.setFilter(layer, filter)
  }, [map, routeId])

  // The heatmap follows the slider directly, without drawing the page again.
  const heatmap = useRef<HeatmapLayer | null>(null)
  useEffect(() => {
    if (!map || !plan) return
    const layer = new HeatmapLayer(map, plan, LOWEST_ROUTE_LAYER)
    heatmap.current = layer
    return () => {
      heatmap.current = null
      layer.remove()
    }
  }, [map, plan])
  // Runs after the effect above, so a new plan is drawn as soon as its layer exists.
  useEffect(() => {
    const draw = () => heatmap.current?.draw(view, timeline.get())
    draw()
    return timeline.subscribe(draw)
  }, [map, plan, view, timeline])

  const selectedRoute = plan?.routes.find((route) => route.id === routeId)
  const departure = plan?.departure
  useEffect(() => {
    if (!map || !selectedRoute || !departure) return
    const element = document.createElement('div')
    element.className = 'truck'
    element.innerHTML = TRUCK_ICON
    const marker = new Marker({ element })
    const move = () => {
      const { lon, lat } = truckPosition(selectedRoute, departure, timeline.get())
      marker.setLngLat([lon, lat])
    }
    move()
    marker.addTo(map)
    const unsubscribe = timeline.subscribe(move)
    return () => {
      unsubscribe()
      marker.remove()
    }
  }, [map, selectedRoute, departure, timeline])

  // A name on each route, so colour is never the only way to tell them apart.
  useEffect(() => {
    if (!map || !plan) return
    const placements = placeLabels(plan.routes)
    const markers = plan.routes.map((route, index) => {
      const label = document.createElement('button')
      label.type = 'button'
      label.className = route.id === routeId ? 'route-label is-selected' : 'route-label'
      label.textContent = routeName(index)
      label.addEventListener('click', (event) => {
        event.stopPropagation()
        selectRoute(route.id)
      })
      const { position, isBelow } = placements[index] ?? { position: [0, 0], isBelow: false }
      const side = isBelow
        ? { anchor: 'top' as const, offset: [0, 10] as [number, number] }
        : { anchor: 'bottom' as const, offset: [0, -10] as [number, number] }
      return new Marker({ element: label, ...side })
        .setLngLat(position)
        .addTo(map)
    })
    return () => markers.forEach((marker) => marker.remove())
  }, [map, plan, routeId])

  const routeIndex = plan?.routes.findIndex((route) => route.id === routeId) ?? -1
  const checkpoint = plan?.routes[routeIndex]?.checkpoints[selection?.checkpoint ?? -1]
  useEffect(() => {
    if (!map || !checkpoint) return
    const position: [number, number] = [checkpoint.lon, checkpoint.lat]
    const popup = new Popup({ closeOnClick: false, focusAfterOpen: false, maxWidth: '260px', offset: 10 })
      .setLngLat(position)
      .setDOMContent(popupContent)
      .addTo(map)
    const handleClose = () => closePopup()
    popup.on('close', handleClose)
    if (!map.getBounds().contains(position)) map.panTo(position)
    return () => {
      // Closing it from here is not the driver's choice, so don't report it.
      popup.off('close', handleClose)
      popup.remove()
    }
  }, [map, checkpoint, popupContent])

  if (!isSupported) {
    return (
      <p className="map-message">
        This browser cannot show the map. The routes, checkpoints and recommendation still work.
      </p>
    )
  }
  return (
    <>
      <div ref={container} className="map" role="region" aria-label="Route map" />
      {checkpoint &&
        createPortal(
          <CheckpointPopup checkpoint={checkpoint} routeName={routeName(routeIndex)} />,
          popupContent,
        )}
    </>
  )
}

/** The map cannot start without WebGL, which some browsers and remote desktops lack. */
function hasWebGl(): boolean {
  return document.createElement('canvas').getContext('webgl2') !== null
}

/** The checkpoint nearest a pointer, or else the route under it. */
function findFeature({ target: map, point }: MapMouseEvent) {
  if (!map.getLayer(ROUTE_HIT)) return null
  const near: [[number, number], [number, number]] = [
    [point.x - CLICK_REACH_PX, point.y - CLICK_REACH_PX],
    [point.x + CLICK_REACH_PX, point.y + CLICK_REACH_PX],
  ]
  const [checkpoint] = map.queryRenderedFeatures(near, { layers: [...CHECKPOINT_LAYERS].reverse() })
  const [route] = map.queryRenderedFeatures(point, { layers: [ROUTE_HIT] })
  return (checkpoint ?? route)?.properties ?? null
}
