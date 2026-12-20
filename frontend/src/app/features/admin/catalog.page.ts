import { Component, inject, signal } from '@angular/core';
import { dishPhoto } from '../../core/dish';
import { ApiFacade } from '../../core/api.facade';
import { fcfa } from '../../core/money';
import { Produit } from '../../core/models';

@Component({
  selector: 'app-admin-catalog-page',
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Boutique</p>
        <h1>Catalogue</h1>
        <p class="muted">Plats publiés, stocks et prix de vente.</p>
      </div>
      <div class="grid-3" style="margin-bottom:16px">
        <article class="card kpi"><span class="tiny">Produits</span><strong>{{ produits().length }}</strong></article>
        <article class="card kpi"><span class="tiny">Publiés</span><strong>{{ publies() }}</strong></article>
        <article class="card kpi"><span class="tiny">Stock bas</span><strong>{{ bas() }}</strong></article>
      </div>
      <div class="card">
        <table class="table">
          <thead><tr><th>Produit</th><th>Catégorie</th><th>Prix</th><th>Stock</th><th>Statut</th></tr></thead>
          <tbody>
            @for (p of produits(); track p.id_produit) {
              <tr>
                <td>
                  <div class="media-row">
                    <img [src]="dishPhoto(p.nom)" [alt]="p.nom" />
                    <span>{{ p.nom }}</span>
                  </div>
                </td>
                <td>{{ p.categorie }}</td>
                <td>{{ fcfa(p.prix_fcfa) }}</td>
                <td>{{ p.stock_disponible }}</td>
                <td>{{ p.statut_publication }}</td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    </main>
  `,
})
export class AdminCatalogPage {
  private readonly api = inject(ApiFacade);
  readonly produits = signal<Produit[]>([]);
  readonly fcfa = fcfa;
  readonly dishPhoto = dishPhoto;

  publies(): number {
    return this.produits().filter((p) => p.statut_publication === 'PUBLIE').length;
  }

  bas(): number {
    return this.produits().filter((p) => p.stock_disponible <= p.stock_seuil_critique).length;
  }

  constructor() {
    void this.api.produits().then((page) => this.produits.set(page.data));
  }
}
