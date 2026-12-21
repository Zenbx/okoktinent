import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { ApiFacade } from '../../core/api.facade';
import { detailOf } from '../../core/errors';
import { Livraison } from '../../core/models';
import { ToastService } from '../../core/toast.service';
import { LabelPipe } from '../../shared/label.pipe';

@Component({
  selector: 'app-incident-page',
  imports: [FormsModule, RouterLink, LabelPipe],
  template: `
    <main class="page">
      <div class="page-head">
        <p class="kicker">Tournée</p>
        <h1>Signaler un incident</h1>
        <p class="muted">Chaîne du chaud, client absent, panne. Le superviseur est prévenu.</p>
      </div>
      <div class="split-desk">
        <form class="card stack" (ngSubmit)="submit()">
          <div class="field">
            <label>Type</label>
            <select name="type" [(ngModel)]="type">
              <option value="CHAINE_CHAUD">Chaîne du chaud</option>
              <option value="CLIENT_ABSENT">Client absent</option>
              <option value="ACCIDENT">Accident / panne</option>
              <option value="AUTRE">Autre</option>
            </select>
          </div>
          <div class="field"><label>Description</label><textarea name="d" [(ngModel)]="description" required></textarea></div>
          <button class="btn-danger" type="submit" [disabled]="busy()">Envoyer</button>
        </form>
        <section class="card">
          <h2>Course concernée</h2>
          @if (course(); as c) {
            <p><strong>{{ c.reference_commande }}</strong> · {{ c.statut_livraison | label }}</p>
            <p>{{ c.nom_destinataire }} · {{ c.tel_destinataire }}</p>
            <p class="tiny">{{ c.adresse }}</p>
          } @else {
            <p class="muted">Aucune course active.</p>
            <a routerLink="/livreur/courses" class="btn" style="margin-top:12px">Voir les courses</a>
          }
          <p class="tiny" style="margin-top:12px">Gardez le repas isolé si la température baisse sous 60 °C.</p>
        </section>
      </div>
    </main>
  `,
})
export class IncidentPage {
  private readonly api = inject(ApiFacade);
  private readonly router = inject(Router);
  private readonly toast = inject(ToastService);
  readonly busy = signal(false);
  readonly course = signal<Livraison | null>(null);
  type = 'CHAINE_CHAUD';
  description = '';

  constructor() {
    void this.api.courseActive().then((c) => this.course.set(c));
  }

  async submit(): Promise<void> {
    const course = this.course();
    if (!course) {
      this.toast.show('Aucune course active.');
      return;
    }
    this.busy.set(true);
    try {
      await this.api.signalerIncident(course.id_livraison, this.type, this.description);
      this.toast.show('Incident transmis.');
      await this.router.navigateByUrl('/livreur/course');
    } catch (err) {
      this.toast.show(detailOf(err));
    } finally {
      this.busy.set(false);
    }
  }
}
