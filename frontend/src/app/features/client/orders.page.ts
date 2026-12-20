import { Component, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { dishPhoto } from '../../core/dish';
import { ApiFacade } from '../../core/api.facade';
import { AuthService } from '../../core/auth.service';
import { detailOf } from '../../core/errors';
import { fcfa } from '../../core/money';
import { Commande } from '../../core/models';
import { ToastService } from '../../core/toast.service';

@Component({
  selector: 'app-orders-page',
  imports: [RouterLink],
  template: `
    <main class="page">
      <div class="page-head">
        <p class="kicker">Suivi</p>
        <h1>Commandes</h1>
        <p class="muted">Historique client, ou dernière commande de la session visiteur.</p>
      </div>
      @if (auth.isLoggedIn()) {
        <div class="grid-3" style="margin-bottom:16px">
          <article class="card kpi"><span class="tiny">Total</span><strong>{{ commandes().length }}</strong></article>
          <article class="card kpi"><span class="tiny">En cours</span><strong>{{ enCours() }}</strong></article>
          <article class="card kpi"><span class="tiny">Livrées</span><strong>{{ livrees() }}</strong></article>
        </div>
      }
      @if (!auth.isLoggedIn()) {
        <div class="card stack">
          <p class="muted">Connectez-vous pour retrouver l’historique. Hors connexion, ouvrez la dernière commande de cette session.</p>
          <a routerLink="/connexion" class="btn">Se connecter</a>
          @if (last) {
            <a class="btn-ghost btn" [routerLink]="['/commandes', last]">Dernière commande</a>
          }
        </div>
      } @else if (loading()) {
        <div class="skeleton"></div>
      } @else if (!commandes().length) {
        <div class="card empty">Aucune commande pour le moment. <a routerLink="/catalogue">Voir le menu</a></div>
      } @else {
        <div class="stack">
          @for (c of commandes(); track c.id_commande) {
            <a class="card" [routerLink]="['/commandes', c.id_commande]">
              <div class="between"><strong>{{ c.reference }}</strong><span class="chip">{{ c.statut_commande }}</span></div>
              <div class="order-line">
                <img [src]="dishPhoto(c.lignes?.[0]?.nom_produit_snapshot || 'okok')" [alt]="c.reference" />
                <div>
                  <strong>{{ c.lignes?.[0]?.nom_produit_snapshot || 'Commande campus' }}</strong>
                  <p class="tiny">{{ c.date_commande.slice(0, 16).replace('T', ' ') }} · {{ c.mode_remise }}</p>
                </div>
                <span>{{ fcfa(c.montant_total) }}</span>
              </div>
            </a>
          }
        </div>
      }
    </main>
  `,
})
export class OrdersPage {
  readonly auth = inject(AuthService);
  private readonly api = inject(ApiFacade);
  private readonly toast = inject(ToastService);
  readonly loading = signal(true);
  readonly commandes = signal<Commande[]>([]);
  readonly fcfa = fcfa;
  readonly dishPhoto = dishPhoto;
  readonly last = sessionStorage.getItem('okok_last_commande');

  enCours(): number {
    return this.commandes().filter((c) => !['LIVREE', 'ANNULEE'].includes(c.statut_commande)).length;
  }

  livrees(): number {
    return this.commandes().filter((c) => c.statut_commande === 'LIVREE').length;
  }

  constructor() {
    if (this.auth.isLoggedIn()) void this.load();
    else this.loading.set(false);
  }

  private async load(): Promise<void> {
    try {
      this.commandes.set((await this.api.commandes()).data);
    } catch (err) {
      this.toast.show(detailOf(err));
    } finally {
      this.loading.set(false);
    }
  }
}
