import { Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ApiFacade } from '../../core/api.facade';
import { I18nService } from '../../core/i18n.service';
import { fcfa } from '../../core/money';
import { Produit } from '../../core/models';
import { DishArtComponent } from '../../shared/dish-art.component';

@Component({
  selector: 'app-catalog-page',
  imports: [RouterLink, FormsModule, DishArtComponent],
  template: `
    <main class="page">
      <div class="page-head">
        <p class="kicker">Carte</p>
        <h1>{{ i18n.t('catalog') }}</h1>
        <p class="muted">Plats cuisinés et feuilles conditionnées, préparés à Polytechnique.</p>
      </div>
      <div class="field" style="margin:20px 0 8px; max-width:420px">
        <label for="q">{{ i18n.t('search') }}</label>
        <input id="q" [ngModel]="query()" (ngModelChange)="query.set($event)" placeholder="Okok, feuilles…" />
      </div>
      <div class="filters">
        <button class="btn-ghost" type="button" [class.btn]="cat() === ''" (click)="setCat('')">Tous</button>
        <button class="btn-ghost" type="button" [class.btn]="cat() === 'PLAT_CUISINE'" (click)="setCat('PLAT_CUISINE')">Plats</button>
        <button class="btn-ghost" type="button" [class.btn]="cat() === 'FEUILLES_CONDITIONNEES'" (click)="setCat('FEUILLES_CONDITIONNEES')">Feuilles</button>
      </div>
      @if (loading()) {
        <div class="skeleton"></div>
      } @else if (!filtered().length) {
        <div class="empty">{{ i18n.t('empty') }}</div>
      } @else {
        <div class="menu-grid">
          @for (p of filtered(); track p.id_produit) {
            <a class="dish" [routerLink]="['/produits', p.id_produit]">
                  <div class="dish-photo"><app-dish-art [kind]="p.nom" [label]="p.nom" /></div>
              <div class="between">
                <h3>{{ p.nom }}</h3>
                <span class="chip" [class.warn]="p.statut_publication !== 'PUBLIE'">{{ p.statut_publication === 'PUBLIE' ? 'Disponible' : i18n.t('unavailable') }}</span>
              </div>
              <p class="muted">{{ p.composition }}</p>
              <strong>{{ fcfa(p.prix_fcfa) }}</strong>
            </a>
          }
        </div>
      }
    </main>
  `,
})
export class CatalogPage {
  readonly i18n = inject(I18nService);
  private readonly api = inject(ApiFacade);
  readonly loading = signal(true);
  readonly produits = signal<Produit[]>([]);
  readonly cat = signal('');
  readonly query = signal('');
  readonly fcfa = fcfa;
  readonly filtered = computed(() => {
    const q = this.query().trim().toLowerCase();
    return this.produits().filter((p) => !q || p.nom.toLowerCase().includes(q));
  });

  constructor() {
    void this.load();
  }

  setCat(cat: string): void {
    this.cat.set(cat);
    void this.load();
  }

  private async load(): Promise<void> {
    this.loading.set(true);
    try {
      const page = await this.api.produits(this.cat() || undefined);
      this.produits.set(page.data);
    } finally {
      this.loading.set(false);
    }
  }
}
