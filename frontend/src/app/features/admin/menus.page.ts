import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { dishPhoto } from '../../core/dish';
import { ApiFacade } from '../../core/api.facade';
import { detailOf } from '../../core/errors';
import { Menu } from '../../core/models';
import { ToastService } from '../../core/toast.service';

@Component({
  selector: 'app-admin-menus-page',
  imports: [FormsModule],
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Carte</p>
        <h1>Menus</h1>
        <p class="muted">Familles de plats, accompagnements et suppléments du campus.</p>
      </div>
      <div class="grid-3" style="margin-bottom:16px">
        <article class="card kpi"><span class="tiny">Menus</span><strong>{{ menus().length }}</strong></article>
        <article class="card kpi"><span class="tiny">Plats</span><strong>{{ count('PLAT_CUISINE') }}</strong></article>
        <article class="card kpi"><span class="tiny">Feuilles</span><strong>{{ count('FEUILLES_CONDITIONNEES') }}</strong></article>
      </div>
      <div class="split-desk">
        <form class="card stack" (ngSubmit)="create()">
          <h2>Nouveau menu</h2>
          <div class="grid-2">
            <div class="field"><label>Nom</label><input name="nom" [(ngModel)]="nom" required /></div>
            <div class="field">
              <label>Catégorie</label>
              <select name="cat" [(ngModel)]="categorie">
                <option value="PLAT_CUISINE">Plat cuisiné</option>
                <option value="FEUILLES_CONDITIONNEES">Feuilles</option>
              </select>
            </div>
          </div>
          <div class="field"><label>Description</label><input name="desc" [(ngModel)]="description" /></div>
          <button class="btn" type="submit">Créer le menu</button>
        </form>
        <div class="stack">
          @for (m of menus(); track m.id_menu) {
            <article class="card">
              <div class="media-row">
                <img [src]="dishPhoto(m.nom)" [alt]="m.nom" />
                <div>
                  <strong>{{ m.nom }}</strong>
                  <p class="tiny">{{ m.categorie }} · {{ m.statut }}</p>
                  <p class="tiny">{{ m.description }}</p>
                  <p class="tiny">{{ m.accompagnements.length }} accompagnement(s) · {{ m.supplements.length }} supplément(s)</p>
                </div>
              </div>
            </article>
          }
        </div>
      </div>
    </main>
  `,
})
export class AdminMenusPage {
  private readonly api = inject(ApiFacade);
  private readonly toast = inject(ToastService);
  readonly menus = signal<Menu[]>([]);
  readonly dishPhoto = dishPhoto;
  nom = '';
  categorie = 'PLAT_CUISINE';
  description = '';

  count(cat: string): number {
    return this.menus().filter((m) => m.categorie === cat).length;
  }

  constructor() {
    void this.load();
  }

  private async load(): Promise<void> {
    this.menus.set((await this.api.menus()).data);
  }

  async create(): Promise<void> {
    try {
      await this.api.creerMenu({ nom: this.nom, categorie: this.categorie, description: this.description });
      this.nom = '';
      await this.load();
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }
}
