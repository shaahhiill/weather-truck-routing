import type { FeatureCollection } from 'geojson'
import type {
  ExpressionSpecification,
  FilterSpecification,
  LayerSpecification,
  StyleSpecification,
} from 'maplibre-gl'
import type { Plan } from '../api/types'
import { levelColor } from '../lib/risk'

export const ROUTES = 'routes'
export const CHECKPOINTS = 'checkpoints'

/** Layers that respond to clicks, as a finger-sized area around thin lines. */
export const ROUTE_HIT = 'route-hit'
export const CHECKPOINT_LAYERS = ['checkpoint-other', 'checkpoint-selected']

const INK = '#17212b'
const PAPER = '#ffffff'

/** OpenStreetMap tiles, muted so the routes are the strongest thing on the map. */
export const BASE_STYLE: StyleSpecification = {
  version: 8,
  sources: {
    osm: {
      type: 'raster',
      tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
      tileSize: 256,
      maxzoom: 19,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    },
  },
  layers: [
    {
      id: 'osm',
      type: 'raster',
      source: 'osm',
      paint: { 'raster-saturation': -0.7, 'raster-contrast': -0.15, 'raster-brightness-min': 0.12 },
    },
  ],
}

const isSelected = (routeId: string): FilterSpecification => ['==', ['get', 'routeId'], routeId]
const isOther = (routeId: string): FilterSpecification => ['!=', ['get', 'routeId'], routeId]

/** Small when zoomed out, so 100 checkpoints don't hide the line they sit on. */
const growWithZoom = (small: number, large: number): ExpressionSpecification => [
  'interpolate',
  ['linear'],
  ['zoom'],
  4,
  small,
  9,
  large,
]

const roundLine = { 'line-cap': 'round', 'line-join': 'round' } as const

/** The heatmap goes under this layer, so routes stay on top of the weather. */
export const LOWEST_ROUTE_LAYER = 'route-other-edge'

/** Drawn from the bottom up: other routes, then the selected route, then checkpoints. */
export const TRIP_LAYERS: LayerSpecification[] = [
  {
    id: LOWEST_ROUTE_LAYER,
    type: 'line',
    source: ROUTES,
    layout: roundLine,
    paint: { 'line-color': PAPER, 'line-width': 6 },
  },
  {
    id: 'route-other',
    type: 'line',
    source: ROUTES,
    layout: roundLine,
    paint: { 'line-color': ['get', 'color'], 'line-width': 3, 'line-opacity': 0.85 },
  },
  {
    id: 'route-selected-edge',
    type: 'line',
    source: ROUTES,
    layout: roundLine,
    paint: { 'line-color': INK, 'line-width': 10 },
  },
  {
    id: 'route-selected',
    type: 'line',
    source: ROUTES,
    layout: roundLine,
    paint: { 'line-color': ['get', 'color'], 'line-width': 6 },
  },
  {
    id: ROUTE_HIT,
    type: 'line',
    source: ROUTES,
    paint: { 'line-color': INK, 'line-opacity': 0, 'line-width': 20 },
  },
  {
    id: 'checkpoint-other',
    type: 'circle',
    source: CHECKPOINTS,
    paint: {
      'circle-color': ['get', 'color'],
      'circle-radius': growWithZoom(0.5, 4),
      'circle-stroke-color': PAPER,
      'circle-stroke-width': growWithZoom(0.75, 1.5),
    },
  },
  {
    id: 'checkpoint-selected',
    type: 'circle',
    source: CHECKPOINTS,
    paint: {
      'circle-color': ['get', 'color'],
      'circle-radius': growWithZoom(1, 6),
      'circle-stroke-color': PAPER,
      'circle-stroke-width': growWithZoom(1, 2.5),
    },
  },
]

/** Which features each layer shows when a route is selected. */
export function layerFilters(selectedRouteId: string): Record<string, FilterSpecification> {
  const selected = isSelected(selectedRouteId)
  const other = isOther(selectedRouteId)
  return {
    [LOWEST_ROUTE_LAYER]: other,
    'route-other': other,
    'route-selected-edge': selected,
    'route-selected': selected,
    'checkpoint-other': other,
    'checkpoint-selected': selected,
  }
}

/** One line for each checkpoint's stretch of road, coloured by its level. */
export function routeFeatures(plan: Plan): FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: plan.routes.flatMap((route) =>
      route.segments.map(([first, last], index) => ({
        type: 'Feature' as const,
        properties: {
          routeId: route.id,
          color: levelColor(route.checkpoints[index]?.level ?? null),
        },
        geometry: {
          type: 'LineString' as const,
          coordinates: route.line.slice(first, last + 1).map(([lon, lat]) => [lon, lat]),
        },
      })),
    ),
  }
}

export function checkpointFeatures(plan: Plan): FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: plan.routes.flatMap((route) =>
      route.checkpoints.map((checkpoint, index) => ({
        type: 'Feature' as const,
        properties: { routeId: route.id, index, color: levelColor(checkpoint.level) },
        geometry: { type: 'Point' as const, coordinates: [checkpoint.lon, checkpoint.lat] },
      })),
    ),
  }
}
