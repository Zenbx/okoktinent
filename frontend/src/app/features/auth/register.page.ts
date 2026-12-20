import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { AuthService } from '../../core/auth.service';
import { detailOf } from '../../core/errors';
import { ToastService } from '../../core/toast.service';
import { LogoComponent } from '../../shared/logo.component';

@Component({
  selector: 'app-register-page',
  imports: [FormsModule, RouterLink, LogoComponent],
  template: `
    <main class="auth-shell">
      <section class="auth-brand">
        <app-logo subtitle="Nouveau compte client" [onDark]="true" />
        <h1>Garder ses commandes.</h1>
        <p>Le compte n’est pas obligatoire pour commander. Il sert à retrouver l’historique et les avis.</p>
      </section>
      <section class="auth-panel">
        <form (ngSubmit)="submit()">
          <p class="kicker">Inscription</p>
          <h2>Créer un compte</h2>
          <div class="grid-2">
            <div class="field"><label>Prénom</label><input name="prenom" [(ngModel)]="prenom" required /></div>
            <div class="field"><label>Nom</label><input name="nom" [(ngModel)]="nom" required /></div>
          </div>
          <div class="field"><label>Téléphone</label><input name="tel" [(ngModel)]="telephone" required /></div>
          <div class="field"><label>Adresse</label><input name="adresse" [(ngModel)]="adresse" /></div>
          <div class="field"><label>Mot de passe</label><input name="mdp" type="password" [(ngModel)]="motDePasse" required /></div>
          <button class="btn" type="submit" [disabled]="busy()">Recevoir le code OTP</button>
          <a routerLink="/connexion">J’ai déjà un compte</a>
        </form>
      </section>
    </main>
  `,
})
export class RegisterPage {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private readonly toast = inject(ToastService);
  readonly busy = signal(false);
  prenom = '';
  nom = '';
  telephone = '';
  adresse = '';
  motDePasse = '';

  async submit(): Promise<void> {
    this.busy.set(true);
    try {
      await this.auth.register({
        prenom: this.prenom,
        nom: this.nom,
        telephone: this.telephone,
        adresse: this.adresse,
        motDePasse: this.motDePasse,
      });
      await this.router.navigate(['/otp'], { queryParams: { telephone: this.telephone } });
    } catch (err) {
      this.toast.show(detailOf(err));
    } finally {
      this.busy.set(false);
    }
  }
}
