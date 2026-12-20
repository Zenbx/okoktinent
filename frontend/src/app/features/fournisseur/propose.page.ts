import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { dishPhoto } from '../../core/dish';
import { ApiFacade } from '../../core/api.facade';
import { detailOf } from '../../core/errors';
import { fcfa } from '../../core/money';
import { Menu, Produit } from '../../core/models';
import { ToastService } from '../../core/toast.service';

@Component({
  selector: 'app-propose-page',
  imports: [FormsModule],
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Carte</p>
        <h1>Proposer un produit</h1>
        <p class="muted">Le plat rejoint la carte campus après publication.</p>
      </div>
      <div class="split-desk">
        <form class="card stack" (ngSubmit)="submit()">
          <div class="field">
            <label>Menu</label>
            <select name="menu" [(ngModel)]="idMenu">
              @for (m of menus(); track m.id_menu) {
                <option [value]="m.id_menu">{{ m.nom }}</option>
              }
            </select>
          </div>
          <div class="field"><label>Nom</label><input name="nom" [(ngModel)]="nom" required /></div>
          <div class="grid-2">
            <div class="field"><label>Prix FCFA</label><input name="prix" type="number" [(ngModel)]="prix" /></div>
            <div class="field"><label>Stock</label><input name="stock" type="number" [(ngModel)]="stock" /></div>
          </div>
          <div class="field"><label>Composition</label><textarea name="comp" [(ngModel)]="composition"></textarea></div>
          <button class="btn" type="submit">Publier</button>
        </form>
        <section class="card">
          <h2>Déjà en carte</h2>
          @for (p of produits(); track p.id_produit) {
            <div class="media-row" style="margin-top:10px">
              <img [src]="dishPhoto(p.nom)" [alt]="p.nom" />
              <div>
                <strong>{{ p.nom }}</strong>
                <p class="tiny">{{ fcfa(p.prix_fcfa) }} · stock {{ p.stock_disponible }}</p>
              </div>
            </div>
          }
        </section>
      </div>
    </main>
  `,
})
export class ProposePage {
  private readonly api = inject(ApiFacade);
  private readonly router = inject(Router);
  private readonly toast = inject(ToastService);
  readonly menus = signal<Menu[]>([]);
  readonly produits = signal<Produit[]>([]);
  readonly fcfa = fcfa;
  readonly dishPhoto = dishPhoto;
  idMenu = '';
  nom = '';
  prix = 1500;
  stock = 10;
  composition = 'Feuilles de gnetum, noix de palme.';

  constructor() {
    void Promise.all([this.api.menus(), this.api.produits()]).then(([menus, produits]) => {
      this.menus.set(menus.data);
      this.produits.set(produits.data);
      this.idMenu = menus.data[0]?.id_menu || '';
    });
  }

  async submit(): Promise<void> {
    try {
      await this.api.sauverProduit({
        idMenu: this.idMenu,
        nom: this.nom,
        prix_fcfa: String(this.prix),
        stock_disponible: this.stock,
        composition: this.composition,
      });
      this.toast.show('Produit proposé.');
      await this.router.navigateByUrl('/fournisseur/produits');
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }
}
