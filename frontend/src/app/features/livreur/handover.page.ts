import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { environment } from '../../../environments/environment';
import { ApiFacade } from '../../core/api.facade';
import { detailOf } from '../../core/errors';
import { Livraison } from '../../core/models';
import { ToastService } from '../../core/toast.service';

@Component({
  selector: 'app-handover-page',
  imports: [FormsModule, RouterLink],
  template: `
    <main class="page">
      <div class="page-head">
        <p class="kicker">Chaîne du chaud</p>
        <h1>Remise</h1>
        <p class="muted">PIN client, température et scellé avant de clôturer la course.</p>
      </div>
      <div class="split-desk">
        <form class="card stack" (ngSubmit)="submit()">
          <div class="field"><label>Code PIN client</label><input name="pin" [(ngModel)]="code" required /></div>
          <div class="field"><label>Température à l’arrivée (°C)</label><input name="temp" type="number" [(ngModel)]="temp" required /></div>
          <label class="row"><input type="checkbox" [(ngModel)]="scelle" name="scelle" /> Scellé intact</label>
          @if (demo) { <p class="tiny">Démo : PIN 4821, température ≥ 60 °C.</p> }
          <button class="btn" type="submit" [disabled]="busy()">Confirmer la remise</button>
        </form>
        <section class="card">
          <h2>Course</h2>
          @if (course(); as c) {
            <p><strong>{{ c.reference_commande }}</strong></p>
            <p>{{ c.nom_destinataire }}</p>
            <p class="tiny">{{ c.adresse }} · {{ c.tel_destinataire }}</p>
            <p class="tiny">{{ c.nb_plats || 1 }} plat(s) · {{ c.quartier }}</p>
          } @else {
            <p class="muted">Aucune course active. Acceptez une livraison avant la remise.</p>
            <a routerLink="/livreur/courses" class="btn" style="margin-top:12px">Voir les courses</a>
          }
        </section>
      </div>
    </main>
  `,
})
export class HandoverPage {
  private readonly api = inject(ApiFacade);
  private readonly router = inject(Router);
  private readonly toast = inject(ToastService);
  readonly demo = environment.demoMode;
  readonly busy = signal(false);
  readonly course = signal<Livraison | null>(null);
  code = '';
  temp = 65;
  scelle = true;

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
      await this.api.terminerCourse(course.id_livraison, this.code, Number(this.temp), this.scelle);
      sessionStorage.removeItem('okok_course_active');
      this.toast.show('Livraison confirmée.');
      await this.router.navigateByUrl('/livreur/historique');
    } catch (err) {
      this.toast.show(detailOf(err));
    } finally {
      this.busy.set(false);
    }
  }
}
