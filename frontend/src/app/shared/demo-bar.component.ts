import { Component, inject } from '@angular/core';
import { Router } from '@angular/router';
import { environment } from '../../environments/environment';
import { AuthService } from '../core/auth.service';
import { I18nService } from '../core/i18n.service';
import { UserRole } from '../core/models';

@Component({
  selector: 'app-demo-bar',
  template: `
    @if (demo) {
      <div class="demo-bar">
        <strong>{{ i18n.t('demo') }}</strong>
        <span class="demo-note">Sans backend · Demo1234!</span>
        @for (role of roles; track role.id) {
          <button type="button" [class.on]="current() === role.id" (click)="switchRole(role.id)">{{ role.label }}</button>
        }
      </div>
    }
  `,
})
export class DemoBarComponent {
  readonly demo = environment.demoMode;
  readonly auth = inject(AuthService);
  readonly i18n = inject(I18nService);
  private readonly router = inject(Router);
  readonly roles: Array<{ id: UserRole | 'VISITEUR'; label: string }> = [
    { id: 'VISITEUR', label: 'Visiteur' },
    { id: 'CLIENT', label: 'Client' },
    { id: 'LIVREUR', label: 'Livreur' },
    { id: 'FOURNISSEUR', label: 'Fournisseur' },
    { id: 'ADMIN', label: 'Admin' },
  ];

  current(): string {
    return this.auth.role() ?? 'VISITEUR';
  }

  async switchRole(role: UserRole | 'VISITEUR'): Promise<void> {
    await this.auth.loginDemoRole(role);
    await this.router.navigateByUrl(role === 'VISITEUR' ? '/' : this.auth.homeForRole(role));
  }
}
