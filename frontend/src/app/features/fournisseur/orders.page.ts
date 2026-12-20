import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { environment } from '../../../environments/environment';
import { dishPhoto } from '../../core/dish';
import { ApiFacade } from '../../core/api.facade';
import { detailOf } from '../../core/errors';
import { fcfa } from '../../core/money';
import { Commande } from '../../core/models';
import { ToastService } from '../../core/toast.service';

@Component({
  selector: 'app-fourn-orders-page',
  imports: [FormsModule],
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Cuisine</p>
        <h1>Commandes</h1>
        <p class="muted">Préparer, marquer prête, puis laisser partir en course ou au retrait.</p>
      </div>
      <div class="grid-3" style="margin-bottom:16px">
        <article class="card kpi"><span class="tiny">À préparer</span><strong>{{ count('CONFIRMEE') + count('EN_PREPARATION') }}</strong></article>
        <article class="card kpi"><span class="tiny">Prêtes</span><strong>{{ count('PRETE') }}</strong></article>
        <article class="card kpi"><span class="tiny">Total</span><strong>{{ commandes().length }}</strong></article>
      </div>
      @if (!demo) {
        <div class="card stack">
          <p class="muted">L’API actuelle ne liste pas les commandes fournisseur. Saisissez l’identifiant connu pour préparer.</p>
          <div class="field"><label>Id commande</label><input [(ngModel)]="lookup" /></div>
          <button class="btn-ghost btn" type="button" (click)="open()">Ouvrir</button>
        </div>
      }
      <div class="stack" style="margin-top:16px">
        @for (c of commandes(); track c.id_commande) {
          <article class="card">
            <div class="between"><strong>{{ c.reference }}</strong><span class="chip">{{ c.statut_commande }}</span></div>
            <p class="tiny">{{ c.nom_visiteur }} · {{ c.tel_visiteur }} · {{ c.mode_remise }} · {{ fcfa(c.montant_total) }}</p>
            @for (l of c.lignes || []; track l.id_ligne_commande) {
              <div class="order-line">
                <img [src]="dishPhoto(l.nom_produit_snapshot)" [alt]="l.nom_produit_snapshot" />
                <div>
                  <strong>{{ l.nom_produit_snapshot }} × {{ l.quantite }}</strong>
                  <p class="tiny">{{ l.nom_accomp_snapshot || 'Sans accompagnement' }}</p>
                </div>
                <span>{{ fcfa(l.sous_total) }}</span>
              </div>
            }
            <div class="row wrap" style="margin-top:12px">
              <button class="btn-ghost btn" type="button" (click)="prep(c.id_commande, 'EN_PREPARATION')">En préparation</button>
              <button class="btn" type="button" (click)="prep(c.id_commande, 'PRETE')">Prête</button>
            </div>
          </article>
        }
      </div>
    </main>
  `,
})
export class FournisseurOrdersPage {
  private readonly api = inject(ApiFacade);
  private readonly toast = inject(ToastService);
  readonly demo = environment.demoMode;
  readonly commandes = signal<Commande[]>([]);
  readonly fcfa = fcfa;
  readonly dishPhoto = dishPhoto;
  lookup = '';

  count(statut: string): number {
    return this.commandes().filter((c) => c.statut_commande === statut).length;
  }

  constructor() {
    if (this.demo) void this.load();
  }

  private async load(): Promise<void> {
    this.commandes.set((await this.api.commandes()).data);
  }

  async open(): Promise<void> {
    try {
      this.commandes.set([await this.api.commande(this.lookup)]);
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }

  async prep(id: string, statut: 'EN_PREPARATION' | 'PRETE'): Promise<void> {
    try {
      await this.api.preparerCommande(id, statut);
      this.toast.show('Statut mis à jour.');
      if (this.demo) await this.load();
      else await this.open();
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }
}
