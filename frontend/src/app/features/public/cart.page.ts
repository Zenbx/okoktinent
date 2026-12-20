import { Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { dishPhoto } from '../../core/dish';
import { ApiFacade } from '../../core/api.facade';
import { detailOf } from '../../core/errors';
import { fcfa } from '../../core/money';
import { Menu, Panier, Supplement } from '../../core/models';
import { ToastService } from '../../core/toast.service';

@Component({
  selector: 'app-cart-page',
  imports: [RouterLink],
  template: `
    <main class="page">
      <div class="page-head">
        <p class="kicker">Commande</p>
        <h1>Panier</h1>
        <p class="muted">Vérifiez les plats, puis choisissez le créneau.</p>
      </div>
      @if (loading()) {
        <div class="skeleton"></div>
      } @else if (!panier()?.lignes?.length) {
        <div class="card empty">Votre panier est vide. <a routerLink="/catalogue">Voir le menu</a></div>
      } @else {
        <div class="stack" style="margin-top:18px">
          @for (ligne of panier()!.lignes; track ligne.id_ligne_panier) {
            <article class="panel">
              <div class="order-line">
                <img [src]="dishPhoto(ligne.nom_produit)" [alt]="ligne.nom_produit" />
                <div>
                  <strong>{{ ligne.nom_produit }}</strong>
                  <p class="tiny">{{ ligne.nom_accompagnement || 'Sans accompagnement' }}</p>
                  @for (s of ligne.supplements_json; track s.id_supplement) {
                    <p class="tiny">{{ suppName(s.id_supplement) }} × {{ s.quantite }} · {{ fcfa(suppPrice(s.id_supplement) * s.quantite) }}</p>
                  }
                </div>
                <span>{{ fcfa(lineTotal(ligne)) }}</span>
              </div>
              <div class="between">
                <div class="qty">
                  <button type="button" (click)="change(ligne, ligne.quantite - 1)">−</button>
                  <strong>{{ ligne.quantite }}</strong>
                  <button type="button" (click)="change(ligne, ligne.quantite + 1)">+</button>
                </div>
                <button class="btn-danger" type="button" (click)="remove(ligne.id_ligne_panier)">Retirer</button>
              </div>
            </article>
          }
          <div class="panel between">
            <span>Sous-total</span>
            <strong>{{ fcfa(total()) }}</strong>
          </div>
          <a routerLink="/checkout" class="btn">Passer la commande</a>
        </div>
      }
    </main>
  `,
})
export class CartPage {
  private readonly api = inject(ApiFacade);
  private readonly toast = inject(ToastService);
  readonly loading = signal(true);
  readonly panier = signal<Panier | null>(null);
  readonly menus = signal<Menu[]>([]);
  readonly fcfa = fcfa;
  readonly dishPhoto = dishPhoto;
  readonly total = computed(() => (this.panier()?.lignes || []).reduce((sum, l) => sum + this.lineTotal(l), 0));

  constructor() {
    void this.load();
  }

  suppOf(id: string): Supplement | undefined {
    return this.menus().flatMap((m) => m.supplements).find((s) => s.id_supplement === id);
  }

  suppName(id: string): string {
    return this.suppOf(id)?.nom || 'Supplément';
  }

  suppPrice(id: string): number {
    return Number(this.suppOf(id)?.prix_fcfa || 0);
  }

  lineTotal(ligne: Panier['lignes'][number]): number {
    const extras = (ligne.supplements_json || []).reduce((sum, s) => sum + this.suppPrice(s.id_supplement) * s.quantite, 0);
    return Number(ligne.prix_fcfa) * ligne.quantite + extras;
  }

  private async load(): Promise<void> {
    try {
      const [panier, menus] = await Promise.all([this.api.panier(), this.api.menus()]);
      this.panier.set(panier);
      this.menus.set(menus.data);
    } catch (err) {
      this.toast.show(detailOf(err));
    } finally {
      this.loading.set(false);
    }
  }

  async change(ligne: Panier['lignes'][number], quantite: number): Promise<void> {
    try {
      this.panier.set(await this.api.setQuantite(ligne, quantite));
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }

  async remove(id: string): Promise<void> {
    try {
      this.panier.set(await this.api.removeLigne(id));
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }
}
