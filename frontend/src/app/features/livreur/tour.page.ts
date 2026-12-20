import { Component, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { ApiFacade } from '../../core/api.facade';
import { Livraison } from '../../core/models';
import { MapComponent } from '../../shared/map.component';

@Component({
  selector: 'app-tour-page',
  imports: [MapComponent, RouterLink],
  template: `
    <main class="page">
      <div class="page-head">
        <p class="kicker">Itinéraire</p>
        <h1>Tournée</h1>
        <p class="muted">Un arrêt, une adresse, la carte campus.</p>
      </div>
      @if (course(); as c) {
        <div class="grid-3" style="margin-bottom:16px">
          <article class="card kpi"><span class="tiny">Quartier</span><strong>{{ c.quartier || 'Campus' }}</strong></article>
          <article class="card kpi"><span class="tiny">Distance</span><strong>{{ c.distance_km || '—' }} km</strong></article>
          <article class="card kpi"><span class="tiny">Plats</span><strong>{{ c.nb_plats || 1 }}</strong></article>
        </div>
        <div class="card stack">
          <p><strong>{{ c.reference_commande }}</strong> · {{ c.nom_destinataire }}</p>
          <p class="muted">{{ c.adresse }} · {{ c.tel_destinataire }}</p>
          <app-map />
          <div class="row wrap">
            <a routerLink="/livreur/course" class="btn">Retour course</a>
            <a routerLink="/livreur/remise" class="btn-ghost">Remise</a>
          </div>
        </div>
      } @else {
        <section class="card">
          <h2>Pas de tournée active</h2>
          <p class="muted">Acceptez une course pour afficher l’itinéraire.</p>
          <a routerLink="/livreur/courses" class="btn" style="margin-top:12px">Voir les courses</a>
        </section>
      }
    </main>
  `,
})
export class TourPage {
  private readonly api = inject(ApiFacade);
  readonly course = signal<Livraison | null>(null);

  constructor() {
    void this.api.courseActive().then((c) => this.course.set(c));
  }
}
