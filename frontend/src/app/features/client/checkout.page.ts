import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { ApiFacade } from '../../core/api.facade';
import { AuthService } from '../../core/auth.service';
import { detailOf } from '../../core/errors';
import { Creneau, Zone } from '../../core/models';
import { ToastService } from '../../core/toast.service';

@Component({
  selector: 'app-checkout-page',
  imports: [FormsModule],
  template: `
    <main class="page">
      <div class="page-head">
        <p class="kicker">Visiteur ou client</p>
        <h1>Finaliser</h1>
        <p class="muted">Créneau, zone et coordonnées avant le paiement.</p>
      </div>
      <form class="stack form-narrow" style="margin-top:18px" (ngSubmit)="submit()">
        <div class="field">
          <label>Mode de remise</label>
          <select name="mode" [(ngModel)]="mode">
            <option value="LIVRAISON">Livraison</option>
            <option value="RETRAIT">Retrait au campus</option>
          </select>
        </div>
        <div class="field">
          <label>Créneau</label>
          <select name="creneau" [(ngModel)]="idCreneau" required>
            @for (c of creneaux(); track c.id_creneau) {
              <option [value]="c.id_creneau">{{ labelCreneau(c) }} · {{ c.places_restantes }} places</option>
            }
          </select>
        </div>
        @if (mode === 'LIVRAISON') {
          <div class="field">
            <label>Zone</label>
            <select name="zone" [(ngModel)]="idZone">
              @for (z of zones(); track z.id_zone) {
                <option [value]="z.id_zone">{{ z.nom_zone }} · {{ z.tarif_fcfa }} FCFA</option>
              }
            </select>
          </div>
        }
        @if (!auth.isLoggedIn()) {
          <div class="field"><label>Nom</label><input name="nom" [(ngModel)]="nom" required /></div>
          <div class="field"><label>Téléphone</label><input name="tel" [(ngModel)]="tel" required /></div>
        }
        @if (!creneaux().length) {
          <p class="chip warn">Aucun créneau ouvert pour le moment.</p>
        }
        <button class="btn" type="submit" [disabled]="busy() || !idCreneau">Confirmer</button>
      </form>
    </main>
  `,
})
export class CheckoutPage {
  readonly auth = inject(AuthService);
  private readonly api = inject(ApiFacade);
  private readonly router = inject(Router);
  private readonly toast = inject(ToastService);
  readonly zones = signal<Zone[]>([]);
  readonly creneaux = signal<Creneau[]>([]);
  readonly busy = signal(false);
  mode: 'LIVRAISON' | 'RETRAIT' = 'LIVRAISON';
  idCreneau = '';
  idZone = '';
  nom = '';
  tel = '';

  constructor() {
    void this.load();
  }

  labelCreneau(c: Creneau): string {
    const jours = ['Dim', 'Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam'];
    const jour = c.date_specifique || (c.jour_semaine != null ? jours[c.jour_semaine] : '');
    return `${jour} ${c.heure_debut.slice(0, 5)}–${c.heure_fin.slice(0, 5)}`;
  }

  private async load(): Promise<void> {
    try {
      const [zones, creneaux] = await Promise.all([this.api.zones(), this.api.creneaux()]);
      this.zones.set(zones.data.filter((z) => z.active));
      this.creneaux.set(creneaux.data.filter((c) => c.places_restantes > 0));
      this.idCreneau = this.creneaux()[0]?.id_creneau || '';
      this.idZone = this.zones()[0]?.id_zone || '';
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }

  async submit(): Promise<void> {
    this.busy.set(true);
    try {
      const commande = await this.api.creerCommande({
        modeRemise: this.mode,
        idCreneau: this.idCreneau,
        idZone: this.mode === 'LIVRAISON' ? this.idZone : undefined,
        nomVisiteur: this.nom || this.auth.profile()?.prenom,
        telVisiteur: this.tel || this.auth.profile()?.telephone,
        canalVente: 'EN_LIGNE',
      });
      sessionStorage.setItem('okok_last_commande', commande.id_commande);
      await this.router.navigate(['/paiement', commande.id_commande]);
    } catch (err) {
      this.toast.show(detailOf(err));
    } finally {
      this.busy.set(false);
    }
  }
}
