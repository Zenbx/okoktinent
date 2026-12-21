import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { dishPhoto } from '../../core/dish';
import { ApiFacade } from '../../core/api.facade';
import { detailOf } from '../../core/errors';
import { Menu } from '../../core/models';
import { ToastService } from '../../core/toast.service';
import { LabelPipe } from '../../shared/label.pipe';
import { PhotoPickComponent } from '../../shared/photo-pick.component';

@Component({
  selector: 'app-admin-menus-page',
  imports: [FormsModule, LabelPipe, PhotoPickComponent],
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Carte</p>
        <h1>Menus</h1>
        <p class="muted">Familles de plats, accompagnements et suppléments du campus.</p>
      </div>
      <div class="grid-3" style="margin-bottom:16px">
        <article class="card kpi"><span class="kpi-label">Menus</span><strong>{{ menus().length }}</strong></article>
        <article class="card kpi"><span class="kpi-label">Plats</span><strong>{{ count('PLAT_CUISINE') }}</strong></article>
        <article class="card kpi"><span class="kpi-label">Feuilles</span><strong>{{ count('FEUILLES_CONDITIONNEES') }}</strong></article>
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
          <app-photo-pick label="Photo du menu" [value]="imageUrl" [fallback]="nom || 'okok'" (valueChange)="imageUrl = $event" />
          <button class="btn" type="submit">Créer le menu</button>
        </form>
        <div class="stack">
          @for (m of menus(); track m.id_menu) {
            <article class="card stack">
              <div class="media-row">
                <img [src]="dishPhoto(m.nom, m.image_url)" [alt]="m.nom" />
                <div>
                  <strong>{{ m.nom }}</strong>
                  <p class="tiny">{{ m.categorie | label }} · {{ m.statut | label }}</p>
                  <p class="tiny">{{ m.description }}</p>
                  <p class="tiny">{{ m.accompagnements.length }} accompagnement(s) · {{ m.supplements.length }} supplément(s)</p>
                </div>
              </div>
              <div class="grid-2">
                <div class="field"><label>Nom</label><input [(ngModel)]="m.nom" /></div>
                <div class="field">
                  <label>Statut</label>
                  <select [(ngModel)]="m.statut">
                    <option value="ACTIF">Actif</option>
                    <option value="INACTIF">Inactif</option>
                    <option value="RETIRE">Retiré</option>
                  </select>
                </div>
              </div>
              <div class="field"><label>Description</label><input [(ngModel)]="m.description" /></div>
              <app-photo-pick label="Photo du menu" [value]="m.image_url" [fallback]="m.nom" (valueChange)="m.image_url = $event" />
              <div class="row wrap">
                <button class="btn" type="button" (click)="save(m)">Enregistrer</button>
                <button class="btn-danger" type="button" (click)="remove(m.id_menu)">Retirer</button>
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
  imageUrl = '';

  count(cat: string): number {
    return this.menus().filter((m) => m.categorie === cat).length;
  }

  constructor() {
    void this.load();
  }

  private async load(): Promise<void> {
    this.menus.set((await this.api.menus(true)).data);
  }

  async create(): Promise<void> {
    try {
      await this.api.creerMenu({ nom: this.nom, categorie: this.categorie, description: this.description, imageUrl: this.imageUrl });
      this.nom = '';
      this.imageUrl = '';
      await this.load();
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }

  async save(menu: Menu): Promise<void> {
    try {
      await this.api.sauverMenu(menu.id_menu, {
        nom: menu.nom,
        description: menu.description,
        statut: menu.statut,
        imageUrl: menu.image_url,
      });
      this.toast.show('Menu mis à jour.');
      await this.load();
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }

  async remove(id: string): Promise<void> {
    try {
      await this.api.retirerMenu(id);
      this.toast.show('Menu retiré.');
      await this.load();
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }
}
