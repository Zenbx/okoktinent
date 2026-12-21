import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from './auth.service';
import { UserRole } from './models';

export const authGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  if (auth.isLoggedIn()) return true;
  return router.parseUrl('/connexion');
};

export const passwordGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  if (auth.tokens()?.doitChangerMdp || auth.profile()?.doit_changer_mdp) {
    return router.parseUrl('/changer-mot-de-passe');
  }
  return true;
};

export function roleGuard(...roles: UserRole[]): CanActivateFn {
  return () => {
    const auth = inject(AuthService);
    const router = inject(Router);
    const role = auth.role();
    if (auth.tokens()?.doitChangerMdp || auth.profile()?.doit_changer_mdp) {
      return router.parseUrl('/changer-mot-de-passe');
    }
    if (role && roles.includes(role)) return true;
    if (!auth.isLoggedIn()) return router.parseUrl('/connexion');
    return router.parseUrl(auth.homeForRole(role));
  };
}
