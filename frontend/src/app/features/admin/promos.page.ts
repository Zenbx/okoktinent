import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiFacade } from '../../core/api.facade';
import { detailOf } from '../../core/errors';
import { Promotion } from '../../core/models';
import { ToastService } from '../../core/toast.service';
import { LabelPipe } from '../../shared/label.pipe';

@Component({
  selector: 'app-admin-promos-page',
  imports: [FormsModule, LabelPipe],
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Offres</p>
        <h1>Promotions</h1>
        <p class="muted">Réductions campus, actives ou déjà annulées.</p>
      </div>
      <div class="grid-3" style="margin-bottom:16px">
        <article class="card kpi"><span class="kpi-label">Offres</span><strong>{{ promos().length }}</strong></article>
        <article class="card kpi"><span class="kpi-label">Actives</span><strong>{{ actives() }}</strong></article>
        <article class="card kpi"><span class="kpi-label">Annulées</span><strong>{{ promos().length - actives() }}</strong></article>
      </div>
      <div class="split-desk">
        <form class="card stack" (ngSubmit)="create()">
          <h2>Nouvelle offre</h2>
          <div class="field"><label>Nom</label><input name="nom" [(ngModel)]="nom" required /></div>
          <div class="field"><label>Valeur</label><input name="val" [(ngModel)]="valeur" required /></div>
          <button class="btn" type="submit">Créer</button>
        </form>
        <div class="stack">
          @for (p of promos(); track p.id_offre) {
            <article class="card between">
              <div>
                <strong>{{ p.nom }}</strong>
                <p class="tiny">{{ p.valeur }} · {{ p.type_reduction | label }} · {{ p.statut | label }}</p>
                <p class="tiny">{{ p.date_debut.slice(0, 10) }} → {{ p.date_fin.slice(0, 10) }}</p>
              </div>
              @if (p.statut === 'ACTIVE') {
                <button class="btn-danger" type="button" (click)="cancel(p.id_offre)">Annuler</button>
              }
            </article>
          }
        </div>
      </div>
    </main>
  `,
})
export class AdminPromosPage {
  private readonly api = inject(ApiFacade);
  private readonly toast = inject(ToastService);
  readonly promos = signal<Promotion[]>([]);
  nom = '';
  valeur = '10';

  actives(): number {
    return this.promos().filter((p) => p.statut === 'ACTIVE').length;
  }

  constructor() {
    void this.load();
  }

  private async load(): Promise<void> {
    this.promos.set((await this.api.promotions()).data);
  }

  async create(): Promise<void> {
    try {
      await this.api.creerPromo({ nom: this.nom, valeur: this.valeur, typeReduction: 'POURCENTAGE' });
      this.nom = '';
      await this.load();
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }

  async cancel(id: string): Promise<void> {
    try {
      await this.api.annulerPromo(id);
      await this.load();
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }
}
