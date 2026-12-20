import { Component, inject, signal } from '@angular/core';
import { ApiFacade } from '../../core/api.facade';
import { environment } from '../../../environments/environment';
import { fcfa } from '../../core/money';
import { Livraison } from '../../core/models';

@Component({
  selector: 'app-history-page',
  template: `
    <main class="page">
      <div class="page-head">
        <p class="kicker">Tournées passées</p>
        <h1>Historique</h1>
        <p class="muted">Courses livrées ou annulées sur le campus.</p>
      </div>
      @if (!demo) {
        <p class="muted">L’API actuelle n’expose pas encore l’historique livreur. Les courses terminées de cette session restent visibles en démo.</p>
      }
      <div class="grid-3" style="margin-bottom:16px">
        <article class="card kpi"><span class="tiny">Courses</span><strong>{{ items().length }}</strong></article>
        <article class="card kpi"><span class="tiny">Livrées</span><strong>{{ livrees() }}</strong></article>
        <article class="card kpi"><span class="tiny">Frais</span><strong>{{ fcfa(gains()) }}</strong></article>
      </div>
      @if (!items().length) {
        <div class="card empty">Aucune course terminée. Les remises PIN apparaîtront ici.</div>
      } @else {
        <div class="stack">
          @for (c of items(); track c.id_livraison) {
            <article class="card between">
              <div>
                <strong>{{ c.reference_commande }}</strong>
                <p class="tiny">{{ c.statut_livraison }} · {{ c.nom_destinataire }} · {{ c.adresse }}</p>
                <p class="tiny">Remise {{ c.heure_remise || '—' }}</p>
              </div>
              <span>{{ fcfa(c.frais_livraison) }}</span>
            </article>
          }
        </div>
      }
    </main>
  `,
})
export class HistoryPage {
  private readonly api = inject(ApiFacade);
  readonly demo = environment.demoMode;
  readonly items = signal<Livraison[]>([]);
  readonly fcfa = fcfa;

  livrees(): number {
    return this.items().filter((c) => c.statut_livraison === 'LIVREE').length;
  }

  gains(): number {
    return this.items().reduce((s, c) => s + Number(c.frais_livraison), 0);
  }

  constructor() {
    void this.api.historiqueCourses().then((items) => this.items.set(items));
  }
}
