import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { environment } from '../../../environments/environment';
import { AuthService } from '../../core/auth.service';
import { detailOf } from '../../core/errors';
import { ToastService } from '../../core/toast.service';
import { LogoComponent } from '../../shared/logo.component';

@Component({
  selector: 'app-otp-page',
  imports: [FormsModule, LogoComponent],
  template: `
    <main class="auth-shell">
      <section class="auth-brand">
        <app-logo subtitle="Activation du compte" [onDark]="true" />
        <h1>Le code SMS.</h1>
        <p>Saisissez le code reçu au {{ telephone }}.</p>
      </section>
      <section class="auth-panel">
        <form (ngSubmit)="submit()">
          <p class="kicker">Vérification</p>
          <h2>Code à 6 chiffres</h2>
          <div class="field">
            <label>Code OTP</label>
            <input name="otp" [(ngModel)]="code" maxlength="6" required />
          </div>
          @if (demo) { <p class="tiny">En démo, le code est 123456.</p> }
          <button class="btn" type="submit" [disabled]="busy()">Valider</button>
          <button class="btn-ghost" type="button" (click)="resend()">Renvoyer le code</button>
        </form>
      </section>
    </main>
  `,
})
export class OtpPage {
  private readonly auth = inject(AuthService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly toast = inject(ToastService);
  readonly demo = environment.demoMode;
  readonly busy = signal(false);
  telephone = this.route.snapshot.queryParamMap.get('telephone') || '';
  code = '';

  async submit(): Promise<void> {
    this.busy.set(true);
    try {
      await this.auth.verifyOtp(this.telephone, this.code);
      this.toast.show('Compte activé. Connectez-vous.');
      await this.router.navigateByUrl('/connexion');
    } catch (err) {
      this.toast.show(detailOf(err));
    } finally {
      this.busy.set(false);
    }
  }

  async resend(): Promise<void> {
    try {
      await this.auth.resendOtp(this.telephone);
      this.toast.show('Code renvoyé.');
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }
}
