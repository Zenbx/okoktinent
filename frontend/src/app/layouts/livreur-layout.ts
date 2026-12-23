import { Component } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { IconComponent } from '../shared/icon.component';
import { LogoComponent } from '../shared/logo.component';

@Component({
  selector: 'app-livreur-layout',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, LogoComponent, IconComponent],
  template: `
    <div class="app-shell">
      <header class="page topbar">
        <app-logo subtitle="Espace livreur" />
        <a routerLink="/livreur/course" class="btn">Course</a>
      </header>
      <router-outlet />
      <nav class="bottom-nav">
        <a routerLink="/livreur/courses" routerLinkActive="active"><app-icon name="bike" /> Courses</a>
        <a routerLink="/livreur/course" routerLinkActive="active"><app-icon name="map" /> En cours</a>
        <a routerLink="/livreur/historique" routerLinkActive="active"><app-icon name="list" /> Historique</a>
        <a routerLink="/livreur/compte" routerLinkActive="active"><app-icon name="user" /> Compte</a>
      </nav>
    </div>
  `,
})
export class LivreurLayout {}
