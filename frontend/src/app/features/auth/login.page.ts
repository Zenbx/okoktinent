import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { environment } from '../../../environments/environment';
import { AuthService } from '../../core/auth.service';
import { detailOf } from '../../core/errors';
import { ToastService } from '../../core/toast.service';
import { LogoComponent } from '../../shared/logo.component';

@Component({
  selector: 'app-login-page',
  imports: [FormsModule, RouterLink, LogoComponent],
  template: `
    <main class="auth-shell">
      <section class="auth-brand">
        <app-logo subtitle="Espace client & staff" [onDark]="true" />
        <h1>Revenir à table.</h1>
        <p>Le visiteur commande sans compte. La connexion sert à retrouver l’historique, les courses et le back-office.</p>
      </section>
      <section class="auth-panel">
        <form (ngSubmit)="submit()">
          <p class="kicker">Connexion</p>
          <h2>Téléphone et mot de passe</h2>
          <div class="field">
            <label for="tel">Téléphone</label>
            <input id="tel" name="tel" [(ngModel)]="telephone" placeholder="+2376…" required />
          </div>
          <div class="field">
            <label for="mdp">Mot de passe</label>
            <input id="mdp" name="mdp" type="password" [(ngModel)]="motDePasse" required />
          </div>
          @if (demo) {
            <p class="tiny">Démo : +237690000111 / Demo1234!</p>
          }
          <button class="btn" type="submit" [disabled]="busy()">Se connecter</button>
          <a routerLink="/inscription">Créer un compte client</a>
        </form>
      </section>
    </main>
  `,
})
export class LoginPage {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private readonly toast = inject(ToastService);
  readonly demo = environment.demoMode;
  readonly busy = signal(false);
  telephone = environment.demoMode ? '+237690000111' : '';
  motDePasse = environment.demoMode ? 'Demo1234!' : '';

  async submit(): Promise<void> {
    this.busy.set(true);
    try {
      const tokens = await this.auth.login(this.telephone.trim(), this.motDePasse);
      if (tokens.doitChangerMdp) {
        await this.router.navigateByUrl('/changer-mot-de-passe');
        return;
      }
      await this.router.navigateByUrl(this.auth.homeForRole(tokens.role));
    } catch (err) {
      this.toast.show(detailOf(err));
    } finally {
      this.busy.set(false);
    }
  }
}
