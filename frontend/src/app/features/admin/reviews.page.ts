import { Component, inject, signal } from '@angular/core';
import { environment } from '../../../environments/environment';
import { dishPhoto } from '../../core/dish';
import { ApiFacade } from '../../core/api.facade';
import { detailOf } from '../../core/errors';
import { Avis, Produit } from '../../core/models';
import { ToastService } from '../../core/toast.service';

@Component({
  selector: 'app-admin-reviews-page',
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Modération</p>
        <h1>Avis et litiges</h1>
        <p class="muted">Notes clients, commentaires et retraits.</p>
      </div>
      @if (!demo) { <p class="muted">La liste des avis n’est pas fournie par l’API actuelle. La suppression reste possible si l’identifiant est connu.</p> }
      <div class="grid-3" style="margin-bottom:16px">
        <article class="card kpi"><span class="tiny">Avis</span><strong>{{ avis().length }}</strong></article>
        <article class="card kpi"><span class="tiny">Moyenne</span><strong>{{ moyenne() }}</strong></article>
        <article class="card kpi"><span class="tiny">En attente</span><strong>{{ attente() }}</strong></article>
      </div>
      <div class="stack">
        @for (a of avis(); track a.id_avis) {
          <article class="card between">
            <div class="media-row" style="flex:1">
              <img [src]="photoOf(a.produit)" [alt]="nomOf(a.produit)" />
              <div>
                <strong>{{ a.auteur || 'Client' }} · {{ a.note }}/5</strong>
                <p class="tiny">{{ nomOf(a.produit) }} · {{ a.statut_moderation }} · {{ a.date_publication.slice(0, 10) }}</p>
                <p>{{ a.commentaire }}</p>
              </div>
            </div>
            <button class="btn-danger" type="button" (click)="remove(a)">Supprimer</button>
          </article>
        }
      </div>
    </main>
  `,
})
export class AdminReviewsPage {
  private readonly api = inject(ApiFacade);
  private readonly toast = inject(ToastService);
  readonly demo = environment.demoMode;
  readonly avis = signal<Avis[]>([]);
  readonly produits = signal<Produit[]>([]);

  moyenne(): string {
    if (!this.avis().length) return '—';
    return (this.avis().reduce((s, a) => s + a.note, 0) / this.avis().length).toFixed(1);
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
    void this.load();
  }

  private async load(): Promise<void> {
    const [avis, produits] = await Promise.all([this.api.avis(), this.api.produits()]);
    this.avis.set(avis);
    this.produits.set(produits.data);
  }

  async remove(a: Avis): Promise<void> {
    try {
      await this.api.supprimerAvis(a.produit, a.id_avis);
      await this.load();
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }
}
