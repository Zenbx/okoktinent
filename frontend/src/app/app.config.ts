import { ApplicationConfig, provideBrowserGlobalErrorListeners } from '@angular/core';
import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { provideAnimations } from '@angular/platform-browser/animations';
import { provideRouter } from '@angular/router';
import { provideMotionConfig } from '@scripttype/ng-motion';
import { appKeyInterceptor, authInterceptor, visitorInterceptor } from './core/interceptors';
import { routes } from './app.routes';

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideRouter(routes),
    provideHttpClient(withInterceptors([appKeyInterceptor, authInterceptor, visitorInterceptor])),
    provideAnimations(),
    provideMotionConfig({
      reducedMotion: 'user',
      transition: { duration: 0.42, ease: [0.22, 1, 0.36, 1] },
    }),
  ],
};
