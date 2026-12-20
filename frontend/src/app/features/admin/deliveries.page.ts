import { Component, inject, signal } from '@angular/core';
import { ApiFacade } from '../../core/api.facade';
import { fcfa } from '../../core/money';
import { Livraison } from '../../core/models';

@Component({
  selector: 'app-admin-deliveries-page',
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Logistique</p>
        <h1>Livraisons</h1>
        <p class="muted">Courses ouvertes, en tournée et déjà remises.</p>
      </div>
      <div class="grid-3" style="margin-bottom:16px">
        <article class="card kpi"><span class="tiny">Total</span><strong>{{ items().length }}</strong></article>
        <article class="card kpi"><span class="tiny">Disponibles</span><strong>{{ count('DISPONIBLE') }}</strong></article>
        <article class="card kpi"><span class="tiny">Livrées</span><strong>{{ count('LIVREE') }}</strong></article>
      </div>
      <div class="card">
        <table class="table">
          <thead><tr><th>Commande</th><th>Destinataire</th><th>Quartier</th><th>Statut</th><th>Livreur</th><th>Frais</th></tr></thead>
          <tbody>
            @for (l of items(); track l.id_livraison) {
              <tr>
                <td>{{ l.reference_commande }}</td>
                <td>{{ l.nom_destinataire }}</td>
                <td>{{ l.quartier || l.zone }}</td>
                <td>{{ l.statut_livraison }}</td>
                <td>{{ l.livreur || '—' }}</td>
                <td>{{ fcfa(l.frais_livraison) }}</td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    </main>
  `,
})
export class AdminDeliveriesPage {
  private readonly api = inject(ApiFacade);
  readonly items = signal<Livraison[]>([]);
  readonly fcfa = fcfa;

  count(statut: string): number {
    return this.items().filter((l) => l.statut_livraison === statut).length;
  }

  constructor() {
    void this.api.livraisons().then((page) => this.items.set(page.data));
  }
}
