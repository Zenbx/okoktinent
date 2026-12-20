import { Component, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { dishPhoto } from '../../core/dish';
import { ApiFacade } from '../../core/api.facade';
import { fcfa } from '../../core/money';
import { Commande, NotificationItem, Produit } from '../../core/models';

@Component({
  selector: 'app-fourn-dash-page',
  imports: [RouterLink],
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Cuisine Pichelle</p>
        <h1>Tableau de bord</h1>
        <p class="muted">Stocks, commandes à préparer et alertes du jour.</p>
      </div>
      <div class="grid-3" style="margin:18px 0">
        <article class="card kpi"><span class="tiny">Produits publiés</span><strong>{{ publies() }}</strong></article>
        <article class="card kpi"><span class="tiny">Stock bas</span><strong>{{ bas() }}</strong></article>
        <article class="card kpi"><span class="tiny">Commandes</span><strong>{{ commandes().length }}</strong></article>
      </div>
      <div class="row wrap">
        <a routerLink="/fournisseur/produits" class="btn">Gérer les produits</a>
        <a routerLink="/fournisseur/commandes" class="btn-ghost">Préparer les commandes</a>
      </div>
      <div class="split-desk" style="margin-top:16px">
        <section class="card">
          <h2>À préparer</h2>
          @for (c of aPreparer(); track c.id_commande) {
            <div class="between" style="padding:10px 0; border-bottom:1px solid var(--line)">
              <div>
                <strong>{{ c.reference }}</strong>
                <p class="tiny">{{ c.nom_visiteur }} · {{ c.statut_commande }}</p>
              </div>
              <span>{{ fcfa(c.montant_total) }}</span>
            </div>
          }
        </section>
        <section class="card">
          <h2>Carte</h2>
          @for (p of produits(); track p.id_produit) {
            <div class="media-row" style="margin-top:10px">
              <img [src]="dishPhoto(p.nom)" [alt]="p.nom" />
              <div>
                <strong>{{ p.nom }}</strong>
                <p class="tiny">{{ fcfa(p.prix_fcfa) }} · stock {{ p.stock_disponible }}</p>
              </div>
            </div>
          }
        </section>
      </div>
      <section class="stack" style="margin-top:16px">
        <h2>Alertes</h2>
        @for (n of notifs(); track n.id_notification) {
          <article class="card">{{ n.contenu_rendu }}</article>
        }
      </section>
    </main>
  `,
})
export class FournisseurDashboardPage {
  private readonly api = inject(ApiFacade);
  readonly produits = signal<Produit[]>([]);
  readonly commandes = signal<Commande[]>([]);
  readonly notifs = signal<NotificationItem[]>([]);
  readonly publies = signal(0);
  readonly bas = signal(0);
  readonly fcfa = fcfa;
  readonly dishPhoto = dishPhoto;

  aPreparer(): Commande[] {
    return this.commandes().filter((c) => ['CONFIRMEE', 'EN_PREPARATION', 'PRETE'].includes(c.statut_commande));
  }

  constructor() {
    void this.load();
  }

  private async load(): Promise<void> {
    const [produits, commandes, notifs] = await Promise.all([
      this.api.produits(),
      this.api.commandes(),
      this.api.notifications(),
    ]);
    this.produits.set(produits.data);
    this.commandes.set(commandes.data);
    this.notifs.set(notifs.data);
    this.publies.set(produits.data.filter((p) => p.statut_publication === 'PUBLIE').length);
    this.bas.set(produits.data.filter((p) => p.stock_disponible <= p.stock_seuil_critique).length);
  }
}
