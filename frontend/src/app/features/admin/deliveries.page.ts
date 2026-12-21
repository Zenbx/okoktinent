import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiFacade } from '../../core/api.facade';
import { detailOf } from '../../core/errors';
import { fcfa } from '../../core/money';
import { Incident, Livraison } from '../../core/models';
import { ToastService } from '../../core/toast.service';
import { LabelPipe } from '../../shared/label.pipe';

@Component({
  selector: 'app-admin-deliveries-page',
  imports: [FormsModule, LabelPipe],
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Logistique</p>
        <h1>Livraisons</h1>
        <p class="muted">Courses ouvertes, en tournée, déjà remises et incidents.</p>
      </div>
      <div class="grid-4" style="margin-bottom:16px">
        <article class="card kpi"><span class="kpi-label">Total</span><strong>{{ items().length }}</strong></article>
        <article class="card kpi"><span class="kpi-label">Disponibles</span><strong>{{ count('DISPONIBLE') }}</strong></article>
        <article class="card kpi"><span class="kpi-label">En cours</span><strong>{{ count('EN_COURS') + count('ASSIGNEE') }}</strong></article>
        <article class="card kpi"><span class="kpi-label">Incidents</span><strong>{{ incidents().length }}</strong></article>
      </div>
      <div class="card">
        <table class="table">
          <thead><tr><th>Commande</th><th>Destinataire</th><th>Zone</th><th>Statut</th><th>Livreur</th><th>Frais</th></tr></thead>
          <tbody>
            @for (l of items(); track l.id_livraison) {
              <tr>
                <td>{{ l.reference_commande }}</td>
                <td>{{ l.nom_destinataire }} · {{ l.tel_destinataire || '—' }}</td>
                <td>{{ l.nom_zone || l.quartier || l.zone }}</td>
                <td>{{ l.statut_livraison | label }}</td>
                <td>{{ l.livreur || '—' }}</td>
                <td>{{ fcfa(l.frais_livraison) }}</td>
              </tr>
            }
          </tbody>
        </table>
      </div>
      <section class="stack" style="margin-top:16px">
        <h2>Incidents</h2>
        @if (!incidents().length) { <div class="card empty">Aucun incident signalé.</div> }
        @for (inc of incidents(); track inc.id_incident) {
          <article class="card stack">
            <div class="between"><strong>{{ inc.reference_commande }}</strong><span class="chip">{{ inc.decision_admin | label }}</span></div>
            <p class="tiny">{{ inc.type_incident | label }} · {{ inc.date_signalement.slice(0, 16).replace('T', ' ') }}</p>
            <p>{{ inc.description }}</p>
            <div class="grid-2">
              <div class="field">
                <label>Décision</label>
                <select [(ngModel)]="decisions[inc.id_incident]">
                  <option value="EN_ANALYSE">En analyse</option>
                  <option value="REMPLACEMENT">Remplacement</option>
                  <option value="REMBOURSEMENT">Remboursement</option>
                  <option value="AVOIR">Avoir</option>
                  <option value="CLOTURE">Clôture</option>
                  <option value="SANS_SUITE">Sans suite</option>
                </select>
              </div>
              <div class="field"><label>Commentaire</label><input [(ngModel)]="comments[inc.id_incident]" /></div>
            </div>
            <button class="btn" type="button" (click)="decide(inc)">Enregistrer la décision</button>
          </article>
        }
      </section>
    </main>
  `,
})
export class AdminDeliveriesPage {
  private readonly api = inject(ApiFacade);
  private readonly toast = inject(ToastService);
  readonly items = signal<Livraison[]>([]);
  readonly incidents = signal<Incident[]>([]);
  readonly fcfa = fcfa;
  decisions: Record<string, string> = {};
  comments: Record<string, string> = {};

  count(statut: string): number {
    return this.items().filter((l) => l.statut_livraison === statut).length;
  }

  constructor() {
    void this.load();
  }

  private async load(): Promise<void> {
    const [livraisons, incidents] = await Promise.all([this.api.livraisons(), this.api.incidents()]);
    this.items.set(livraisons.data);
    this.incidents.set(incidents.data);
    for (const inc of incidents.data) {
      this.decisions[inc.id_incident] = inc.decision_admin || 'EN_ANALYSE';
      this.comments[inc.id_incident] = inc.commentaire_admin || '';
    }
  }

  async decide(inc: Incident): Promise<void> {
    try {
      await this.api.deciderIncident(inc.id_incident, this.decisions[inc.id_incident], this.comments[inc.id_incident]);
      this.toast.show('Décision enregistrée.');
      await this.load();
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }
}
