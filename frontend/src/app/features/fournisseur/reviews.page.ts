import { Component, inject, signal } from '@angular/core';
import { environment } from '../../../environments/environment';
import { dishPhoto } from '../../core/dish';
import { ApiFacade } from '../../core/api.facade';
import { Avis, Produit } from '../../core/models';

@Component({
  selector: 'app-fourn-reviews-page',
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Retours</p>
        <h1>Avis clients</h1>
        <p class="muted">Notes publiées après la remise, plat par plat.</p>
      </div>
      @if (!demo) { <p class="muted">La liste des avis n’est pas encore exposée par l’API. Elle reste visible en mode démo.</p> }
      <div class="grid-3" style="margin-bottom:16px">
        <article class="card kpi"><span class="tiny">Avis</span><strong>{{ avis().length }}</strong></article>
        <article class="card kpi"><span class="tiny">Moyenne</span><strong>{{ moyenne() }}</strong></article>
        <article class="card kpi"><span class="tiny">En attente</span><strong>{{ attente() }}</strong></article>
      </div>
      @if (!avis().length) {
        <div class="card empty">Aucun avis.</div>
      } @else {
        <div class="stack">
          @for (a of avis(); track a.id_avis) {
            <article class="card">
              <div class="media-row">
                <img [src]="photoOf(a.produit)" [alt]="nomOf(a.produit)" />
                <div>
                  <div class="between"><strong>{{ a.auteur || 'Client' }}</strong><span>{{ a.note }}/5</span></div>
                  <p class="tiny">{{ nomOf(a.produit) }} · {{ a.statut_moderation }} · {{ a.date_publication.slice(0, 10) }}</p>
                  <p>{{ a.commentaire }}</p>
                </div>
              </div>
            </article>
          }
        </div>
      }
    </main>
  `,
})
export class FournisseurReviewsPage {
  private readonly api = inject(ApiFacade);
  readonly demo = environment.demoMode;
  readonly avis = signal<Avis[]>([]);
  readonly produits = signal<Produit[]>([]);

  moyenne(): string {
    if (!this.avis().length) return '—';
    const n = this.avis().reduce((s, a) => s + a.note, 0) / this.avis().length;
    return n.toFixed(1);
  }

  attente(): number {
    return this.avis().filter((a) => a.statut_moderation === 'EN_ATTENTE').length;
  }

  nomOf(id: string): string {
    return this.produits().find((p) => p.id_produit === id)?.nom || 'Plat';
  }

  photoOf(id: string): string {
    return dishPhoto(this.nomOf(id));
  }

  constructor() {
    void Promise.all([this.api.avis(), this.api.produits()]).then(([avis, produits]) => {
      this.avis.set(avis);
      this.produits.set(produits.data);
    });
  }
}
