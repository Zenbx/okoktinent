import { AfterViewInit, Component, ElementRef, OnDestroy, input, viewChild } from '@angular/core';
import * as L from 'leaflet';

@Component({
  selector: 'app-map',
  template: `<div #host class="map"></div>`,
})
export class MapComponent implements AfterViewInit, OnDestroy {
  readonly lat = input(3.8667);
  readonly lon = input(11.5167);
  private readonly host = viewChild.required<ElementRef<HTMLDivElement>>('host');
  private map?: L.Map;

  ngAfterViewInit(): void {
    const el = this.host().nativeElement;
    this.map = L.map(el, { zoomControl: false, attributionControl: false }).setView([this.lat(), this.lon()], 14);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19 }).addTo(this.map);
    L.circleMarker([this.lat(), this.lon()], { radius: 9, color: '#1F6B45', fillColor: '#1F6B45', fillOpacity: 0.9 }).addTo(this.map);
    setTimeout(() => this.map?.invalidateSize(), 80);
  }

  ngOnDestroy(): void {
    this.map?.remove();
  }
}
