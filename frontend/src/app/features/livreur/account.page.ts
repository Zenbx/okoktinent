import { Component, inject, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { ApiFacade } from '../../core/api.facade';
import { AuthService } from '../../core/auth.service';
import { fcfa } from '../../core/money';
import { Livraison } from '../../core/models';
import { IconComponent } from '../../shared/icon.component';

@Component({
  selector: 'app-livreur-account-page',
  imports: [RouterLink, IconComponent],
  template: `
    <main class="page">
      <div class="page-head">
        <p class="kicker">Coursier campus</p>
        <h1>Compte livreur</h1>
        <p class="muted">Identité, tournée du jour et courses déjà remises.</p>
      </div>
      <section class="card profile-head">
        <div class="avatar">{{ initials() }}</div>
        <div>
          <strong>{{ auth.profile()?.prenom }} {{ auth.profile()?.nom }}</strong>
          <p class="muted">{{ auth.profile()?.telephone }} · {{ auth.profile()?.adresse }}</p>
          <p class="tiny">Une course active à la fois · PIN de remise à 4 chiffres</p>
        </div>
        <button class="btn" type="button" (click)="logout()">Se déconnecter</button>
      </section>
      <div class="grid-3" style="margin-top:16px">
        <article class="card kpi"><span class="tiny">Courses ouvertes</span><strong>{{ ouvertes().length }}</strong></article>
        <article class="card kpi"><span class="tiny">Livrées</span><strong>{{ hist().length }}</strong></article>
        <article class="card kpi"><span class="tiny">Gains courses</span><strong>{{ fcfa(gains()) }}</strong></article>
      </div>
      <div class="tiles" style="margin-top:16px">
        <a class="tile" routerLink="/livreur/courses"><app-icon name="bike" /><strong>Courses</strong><span>Prendre une livraison</span></a>
        <a class="tile" routerLink="/livreur/course"><app-icon name="map" /><strong>En cours</strong><span>Carte et remise</span></a>
        <a class="tile" routerLink="/livreur/historique"><app-icon name="list" /><strong>Historique</strong><span>Courses terminées</span></a>
        <a class="tile" routerLink="/changer-mot-de-passe"><app-icon name="user" /><strong>Mot de passe</strong><span>Sécurité</span></a>
      </div>
      <div class="split-desk" style="margin-top:16px">
        <section class="card">
          <div class="between"><h2>À prendre</h2><a routerLink="/livreur/courses" class="tiny">Tout voir</a></div>
          @if (!ouvertes().length) { <p class="muted">Aucune course ouverte.</p> }
          @for (c of ouvertes(); track c.id_livraison) {
            <div class="between" style="padding:10px 0; border-bottom:1px solid var(--line)">
              <div>
                <strong>{{ c.reference_commande }}</strong>
                <p class="tiny">{{ c.nom_destinataire }} · {{ c.quartier }} · {{ c.tel_destinataire }}</p>
              </div>
              <span>{{ fcfa(c.frais_livraison) }}</span>
            </div>
          }
        </section>
        <section class="card">
          <div class="between"><h2>Dernières remises</h2><a routerLink="/livreur/historique" class="tiny">Historique</a></div>
          @if (!hist().length) { <p class="muted">Pas encore de course terminée.</p> }
          @for (c of hist(); track c.id_livraison) {
            <div class="between" style="padding:10px 0; border-bottom:1px solid var(--line)">
              <div>
                <strong>{{ c.reference_commande }}</strong>
                <p class="tiny">{{ c.nom_destinataire }} · {{ c.statut_livraison }}</p>
              </div>
              <span>{{ fcfa(c.frais_livraison) }}</span>
            </div>
          }
        </section>
      </div>
    </main>
  `,
})
export class LivreurAccountPage {
  readonly auth = inject(AuthService);
  private readonly api = inject(ApiFacade);
  private readonly router = inject(Router);
  readonly ouvertes = signal<Livraison[]>([]);
  readonly hist = signal<Livraison[]>([]);
  readonly fcfa = fcfa;

  constructor() {
    void this.load();
  }

  initials(): string {
    const p = this.auth.profile();
    return `${p?.prenom?.[0] || ''}${p?.nom?.[0] || ''}`.toUpperCase() || 'L';
  }

  gains(): number {
    return this.hist().reduce((s: number, c: Livraison) => s + Number(c.frais_livraison), 0);
  }

  private async load(): Promise<void> {
    const [ouvertes, hist] = await Promise.all([this.api.coursesDisponibles(), this.api.historiqueCourses()]);
    this.ouvertes.set(ouvertes.data);
    this.hist.set(hist);
  }

  async logout(): Promise<void> {
    await this.auth.logout();
    await this.router.navigateByUrl('/connexion');
  }
}
