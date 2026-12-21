import { AfterViewInit, Component, ElementRef, OnDestroy, effect, input, viewChild } from '@angular/core';
import * as L from 'leaflet';

export interface MapPoint {
  lat: number;
  lon: number;
  label?: string;
}

@Component({
  selector: 'app-map',
  template: `<div #host class="map" [class.map-desk]="desk()"></div>`,
})
export class MapComponent implements AfterViewInit, OnDestroy {
  readonly lat = input(3.8667);
  readonly lon = input(11.5167);
  readonly points = input<MapPoint[] | null>(null);
  readonly desk = input(false);
  private readonly host = viewChild.required<ElementRef<HTMLDivElement>>('host');
  private map?: L.Map;
  private layer?: L.LayerGroup;

  constructor() {
    effect(() => {
      this.lat();
      this.lon();
      this.points();
      this.sync();
    });
  }

  ngAfterViewInit(): void {
    const el = this.host().nativeElement;
    this.map = L.map(el, { zoomControl: true, attributionControl: true }).setView([this.lat(), this.lon()], 14);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap',
    }).addTo(this.map);
    this.layer = L.layerGroup().addTo(this.map);
    this.sync();
    setTimeout(() => this.map?.invalidateSize(), 80);
  }

  ngOnDestroy(): void {
    this.map?.remove();
  }

  private sync(): void {
    if (!this.map || !this.layer) return;
    this.layer.clearLayers();
    const markers = this.resolvedPoints();
    for (const point of markers) {
      const marker = L.circleMarker([point.lat, point.lon], {
        radius: 9,
        color: '#1F6B45',
        fillColor: '#1F6B45',
        fillOpacity: 0.9,
        weight: 2,
      });
      if (point.label) marker.bindTooltip(point.label, { direction: 'top', offset: [0, -8] });
      marker.addTo(this.layer);
    }
    if (markers.length > 1) {
      this.map.fitBounds(
        L.latLngBounds(markers.map((point) => [point.lat, point.lon] as [number, number])),
        { padding: [28, 28], maxZoom: 15 },
      );
    } else if (markers.length === 1) {
      this.map.setView([markers[0].lat, markers[0].lon], 14);
    } else {
      this.map.setView([this.lat(), this.lon()], 13);
    }
  }

  private resolvedPoints(): MapPoint[] {
    const listed = this.points();
    if (listed) {
      return listed.filter((point) => Number.isFinite(point.lat) && Number.isFinite(point.lon));
    }
    return [{ lat: this.lat(), lon: this.lon() }];
  }
}
