import { Component, ElementRef, ViewChild, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { NgmMotionDirective, type Transition } from '@scripttype/ng-motion';
import { environment } from '../../../environments/environment';
import { AuthService } from '../../core/auth.service';
import { detailOf } from '../../core/errors';
import { AuthTokens } from '../../core/models';
import { cleanPhone, normalizePhone } from '../../core/phone';
import { ToastService } from '../../core/toast.service';
import { IconComponent } from '../../shared/icon.component';
import { LogoComponent } from '../../shared/logo.component';

@Component({
  selector: 'app-login-page',
  imports: [FormsModule, RouterLink, LogoComponent, IconComponent, NgmMotionDirective],
  template: `
    <main class="auth-page">
      <section
        class="auth-visual"
        ngmMotion
        [initial]="{ opacity: 0, x: -18 }"
        [animate]="{ opacity: 1, x: 0 }"
        [transition]="ease"
      >
        <a routerLink="/"><app-logo subtitle="Okok du campus · ENSPY" [onDark]="true" /></a>
        <h1>Revenir à table.</h1>
        <p class="lead">Le visiteur commande sans compte. La connexion sert à retrouver l’historique, les courses et le back-office.</p>
        <a routerLink="/catalogue" class="btn-ghost">Voir la carte</a>
      </section>
      <section
        class="auth-form-side"
        ngmMotion
        [initial]="{ opacity: 0, y: 16 }"
        [animate]="{ opacity: 1, y: 0 }"
        [transition]="ease"
      >
        <form (ngSubmit)="submit()">
          <p class="kicker">Connexion</p>
          <h2>Téléphone et mot de passe</h2>
          <div class="field">
            <label for="tel">Téléphone</label>
            <input #telInput id="tel" name="tel" [(ngModel)]="telephone" placeholder="+2376…" autocomplete="tel" inputmode="tel" required />
          </div>
          <div class="field">
            <label for="mdp">Mot de passe</label>
            <div class="auth-pass">
              <input
                #mdpInput
                id="mdp"
                name="mdp"
                [type]="showPass() ? 'text' : 'password'"
                [(ngModel)]="motDePasse"
                autocomplete="current-password"
                required
              />
              <button
                class="icon-btn"
                type="button"
                [attr.aria-label]="showPass() ? 'Masquer le mot de passe' : 'Afficher le mot de passe'"
                (click)="showPass.set(!showPass())"
              >
                <app-icon [name]="showPass() ? 'eye-off' : 'eye'" [size]="18" />
              </button>
            </div>
          </div>
          @if (demo) {
            <p class="tiny">Démo : +237690000111 / Demo1234!</p>
          }
          <button class="btn" type="submit" [disabled]="busy()">Se connecter</button>
          <div class="auth-links">
            <a routerLink="/inscription">Créer un compte client</a>
            <a routerLink="/catalogue">Continuer sans compte</a>
          </div>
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
  readonly showPass = signal(false);
  readonly ease: Transition = { duration: 0.46, ease: [0.22, 1, 0.36, 1] };
  @ViewChild('telInput') private telInput?: ElementRef<HTMLInputElement>;
  @ViewChild('mdpInput') private mdpInput?: ElementRef<HTMLInputElement>;
  telephone = environment.demoMode ? '+237690000111' : '';
  motDePasse = environment.demoMode ? 'Demo1234!' : '';

  async submit(): Promise<void> {
    // Le remplissage automatique du navigateur ne met pas toujours ngModel à jour.
    const typed = cleanPhone(this.telInput?.nativeElement.value || this.telephone);
    const motDePasse = this.mdpInput?.nativeElement.value || this.motDePasse;
    if (!typed || !motDePasse) {
      this.toast.show('Saisissez votre téléphone et votre mot de passe.');
      return;
    }
    this.busy.set(true);
    try {
      const tokens = await this.loginWithVariants(typed, motDePasse);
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

  /** Essaie le format international, puis le numéro tel que saisi (comptes créés sans +237). */
  private async loginWithVariants(typed: string, motDePasse: string): Promise<AuthTokens> {
    const normalized = normalizePhone(typed);
    try {
      return await this.auth.login(normalized, motDePasse);
    } catch (err) {
      if (normalized === typed || (err as { status?: number }).status !== 401) throw err;
      return this.auth.login(typed, motDePasse);
    }
  }
}
