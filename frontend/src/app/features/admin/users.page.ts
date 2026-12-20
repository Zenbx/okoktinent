import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiFacade } from '../../core/api.facade';
import { detailOf } from '../../core/errors';
import { UserProfile, UserRole } from '../../core/models';
import { ToastService } from '../../core/toast.service';

@Component({
  selector: 'app-admin-users-page',
  imports: [FormsModule],
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Équipe</p>
        <h1>Utilisateurs</h1>
        <p class="muted">Clients, livreurs, cuisine et administration.</p>
      </div>
      <div class="grid-4" style="margin-bottom:16px">
        <article class="card kpi"><span class="tiny">Comptes</span><strong>{{ users().length }}</strong></article>
        <article class="card kpi"><span class="tiny">Clients</span><strong>{{ count('CLIENT') }}</strong></article>
        <article class="card kpi"><span class="tiny">Livreurs</span><strong>{{ count('LIVREUR') }}</strong></article>
        <article class="card kpi"><span class="tiny">Actifs</span><strong>{{ actifs() }}</strong></article>
      </div>
      <form class="card stack" (ngSubmit)="create()">
        <h2>Créer un compte staff</h2>
        <div class="grid-3">
          <div class="field"><label>Nom</label><input name="nom" [(ngModel)]="nom" required /></div>
          <div class="field"><label>Téléphone</label><input name="tel" [(ngModel)]="telephone" required /></div>
          <div class="field">
            <label>Rôle</label>
            <select name="role" [(ngModel)]="role">
              <option value="LIVREUR">Livreur</option>
              <option value="FOURNISSEUR">Fournisseur</option>
              <option value="SUPERVISEUR">Superviseur</option>
            </select>
          </div>
        </div>
        <button class="btn" type="submit">Créer le compte staff</button>
      </form>
      <div class="card" style="margin-top:16px">
        <table class="table">
          <thead><tr><th>Nom</th><th>Rôle</th><th>Téléphone</th><th>Adresse</th><th>Statut</th><th></th></tr></thead>
          <tbody>
            @for (u of users(); track u.id_utilisateur) {
              <tr>
                <td>{{ u.prenom }} {{ u.nom }}</td>
                <td>{{ u.role }}</td>
                <td>{{ u.telephone }}</td>
                <td>{{ u.adresse || '—' }}</td>
                <td>{{ u.statut_compte }}</td>
                <td>
                  @if (u.statut_compte === 'ACTIF') {
                    <button class="btn-danger" type="button" (click)="statut(u.id_utilisateur, 'SUSPENDRE')">Suspendre</button>
                  } @else {
                    <button class="btn-ghost btn" type="button" (click)="statut(u.id_utilisateur, 'REACTIVER')">Réactiver</button>
                  }
                </td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    </main>
  `,
})
export class AdminUsersPage {
  private readonly api = inject(ApiFacade);
  private readonly toast = inject(ToastService);
  readonly users = signal<UserProfile[]>([]);
  nom = '';
  telephone = '';
  role: UserRole = 'LIVREUR';

  count(role: UserRole): number {
    return this.users().filter((u) => u.role === role).length;
  }

  actifs(): number {
    return this.users().filter((u) => u.statut_compte === 'ACTIF').length;
  }

  constructor() {
    void this.load();
  }

  private async load(): Promise<void> {
    this.users.set((await this.api.staff()).data);
  }

  async create(): Promise<void> {
    try {
      await this.api.creerStaff({ nom: this.nom, telephone: this.telephone, role: this.role, prenom: '' });
      this.nom = '';
      this.telephone = '';
      await this.load();
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }

  async statut(id: string, action: 'SUSPENDRE' | 'REACTIVER'): Promise<void> {
    try {
      await this.api.statutCompte(id, action);
      await this.load();
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }
}
