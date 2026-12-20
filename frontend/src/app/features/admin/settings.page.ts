import { Component, inject, signal } from '@angular/core';
import { ApiFacade } from '../../core/api.facade';
import { I18nService } from '../../core/i18n.service';
import { Creneau, Zone } from '../../core/models';

@Component({
  selector: 'app-admin-settings-page',
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Campus</p>
        <h1>Paramètres</h1>
        <p class="muted">Langue, zones de livraison et créneaux mardi / jeudi.</p>
      </div>
      <div class="grid-3" style="margin-bottom:16px">
        <article class="card kpi"><span class="tiny">Zones</span><strong>{{ zones().length }}</strong></article>
        <article class="card kpi"><span class="tiny">Créneaux</span><strong>{{ creneaux().length }}</strong></article>
        <article class="card kpi"><span class="tiny">Places restantes</span><strong>{{ places() }}</strong></article>
      </div>
      <div class="card between" style="margin-bottom:16px">
        <div>
          <strong>Langue de l’interface</strong>
          <p class="tiny">Français par défaut, anglais disponible.</p>
        </div>
        <button class="btn-ghost btn" type="button" (click)="toggle()">{{ i18n.lang() === 'fr' ? 'English' : 'Français' }}</button>
      </div>
      <div class="split-desk">
        <section class="card">
          <h2>Zones</h2>
          @for (z of zones(); track z.id_zone) {
            <div class="between" style="padding:12px 0; border-bottom:1px solid var(--line)">
              <div>
                <strong>{{ z.nom_zone }}</strong>
                <p class="tiny">{{ z.duree_max_min }} min · {{ z.max_arrets_autorises }} arrêt(s) max</p>
              </div>
              <span>{{ z.tarif_fcfa }} FCFA</span>
            </div>
          }
        </section>
        <section class="card">
          <h2>Créneaux</h2>
          @for (c of creneaux(); track c.id_creneau) {
            <div class="between" style="padding:12px 0; border-bottom:1px solid var(--line)">
              <div>
                <strong>{{ jour(c) }} {{ c.heure_debut.slice(0,5) }}–{{ c.heure_fin.slice(0,5) }}</strong>
                <p class="tiny">{{ c.reservations_actuelles }} / {{ c.capacite_max }} réservées</p>
              </div>
              <span>{{ c.places_restantes }} places</span>
            </div>
          }
        </section>
      </div>
    </main>
  `,
})
export class AdminSettingsPage {
  readonly i18n = inject(I18nService);
  private readonly api = inject(ApiFacade);
  readonly zones = signal<Zone[]>([]);
  readonly creneaux = signal<Creneau[]>([]);

  places(): number {
    return this.creneaux().reduce((s, c) => s + c.places_restantes, 0);
  }

  jour(c: Creneau): string {
    if (c.jour_semaine === 3) return 'Jeudi';
    if (c.jour_semaine === 1) return 'Mardi';
    return 'Créneau';
  }

  constructor() {
    void Promise.all([this.api.zones(), this.api.creneaux()]).then(([z, c]) => {
      this.zones.set(z.data);
      this.creneaux.set(c.data);
    });
  }

  toggle(): void {
    this.i18n.setLang(this.i18n.lang() === 'fr' ? 'en' : 'fr');
  }
}
