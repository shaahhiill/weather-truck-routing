import type { CanvasSource, Map as MapLibreMap } from 'maplibre-gl'
import type { Plan } from '../api/types'
import { createField, drawField, type Field, type View } from '../heatmap/field'

const ID = 'heatmap'
const HOUR_MS = 3_600_000

/** Draws the weather onto a small canvas and keeps it on the map as an image. */
export class HeatmapLayer {
  private readonly canvas = document.createElement('canvas')
  private readonly context: CanvasRenderingContext2D
  private readonly image: ImageData
  private readonly pixels: Uint32Array
  private readonly field: Field
  /** Hours between the start of the forecast, a whole hour, and departure. */
  private readonly departureOffset: number
  private readonly map: MapLibreMap
  private readonly loadLb: number

  constructor(map: MapLibreMap, plan: Plan, beforeLayer: string) {
    this.map = map
    this.loadLb = plan.load_lb
    this.departureOffset = (Date.parse(plan.departure) - Date.parse(plan.heatmap.start)) / HOUR_MS
    this.field = createField(plan.heatmap, plan.routes)

    this.canvas.width = this.field.width
    this.canvas.height = this.field.height
    const context = this.canvas.getContext('2d')
    if (!context) throw new Error('This browser cannot draw the heatmap.')
    this.context = context
    this.image = context.createImageData(this.field.width, this.field.height)
    this.pixels = new Uint32Array(this.image.data.buffer)

    map.addSource(ID, {
      type: 'canvas',
      canvas: this.canvas,
      coordinates: this.field.corners,
      animate: false,
    })
    const paint = { 'raster-fade-duration': 0 }
    map.addLayer({ id: ID, type: 'raster', source: ID, paint }, beforeLayer)
  }

  /** Show the weather a number of hours after departure. */
  draw(view: View, hours: number): void {
    drawField(this.field, view, this.loadLb, hours + this.departureOffset, this.pixels)
    this.context.putImageData(this.image, 0, 0)
    // A paused canvas is not read again by itself. Playing and pausing it reads it
    // once, so the map only repaints when the picture changes.
    const source = this.map.getSource<CanvasSource>(ID)
    source?.play()
    source?.pause()
  }

  remove(): void {
    this.map.removeLayer(ID)
    this.map.removeSource(ID)
  }
}
