import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiFacade } from '../../core/api.facade';
import { detailOf } from '../../core/errors';
import { UserProfile, UserRole } from '../../core/models';
import { ToastService } from '../../core/toast.service';
import { LabelPipe } from '../../shared/label.pipe';

@Component({
  selector: 'app-admin-users-page',
  imports: [FormsModule, LabelPipe],
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Équipe</p>
        <h1>Utilisateurs</h1>
        <p class="muted">Clients, livreurs, cuisine et administration.</p>
      </div>
      <div class="grid-4" style="margin-bottom:16px">
        <article class="card kpi"><span class="kpi-label">Comptes</span><strong>{{ users().length }}</strong></article>
        <article class="card kpi"><span class="kpi-label">Clients</span><strong>{{ count('CLIENT') }}</strong></article>
        <article class="card kpi"><span class="kpi-label">Livreurs</span><strong>{{ count('LIVREUR') }}</strong></article>
        <article class="card kpi"><span class="kpi-label">Actifs</span><strong>{{ actifs() }}</strong></article>
      </div>
      <div class="card stack" style="margin-bottom:16px">
        <div class="grid-3">
          <div class="field"><label>Recherche</label><input [(ngModel)]="q" (ngModelChange)="load()" /></div>
          <div class="field">
            <label>Rôle</label>
            <select [(ngModel)]="filtreRole" (ngModelChange)="load()">
              <option value="">Tous</option>
              <option value="CLIENT">Client</option>
              <option value="LIVREUR">Livreur</option>
              <option value="FOURNISSEUR">Fournisseur</option>
              <option value="ADMIN">Admin</option>
            </select>
          </div>
          <div class="field">
            <label>Statut</label>
            <select [(ngModel)]="filtreStatut" (ngModelChange)="load()">
              <option value="">Tous</option>
              <option value="ACTIF">Actif</option>
              <option value="SUSPENDU">Suspendu</option>
              <option value="NON_ACTIVE">Non activé</option>
            </select>
          </div>
        </div>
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
                <td><strong>{{ u.prenom }} {{ u.nom }}</strong></td>
                <td>{{ u.role | label }}</td>
                <td>{{ u.telephone }}</td>
                <td>{{ u.adresse || '—' }}</td>
                <td><span class="chip">{{ u.statut_compte | label }}</span></td>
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
  q = '';
  filtreRole = '';
  filtreStatut = '';

  count(role: UserRole): number {
    return this.users().filter((u) => u.role === role).length;
  }

  actifs(): number {
    return this.users().filter((u) => u.statut_compte === 'ACTIF').length;
  }

  constructor() {
    void this.load();
  }

  async load(): Promise<void> {
    this.users.set((await this.api.users(this.filtreRole || undefined, this.q || undefined, this.filtreStatut || undefined)).data);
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
