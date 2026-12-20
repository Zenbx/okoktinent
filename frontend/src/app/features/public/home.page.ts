import { Component, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { dishPhoto } from '../../core/dish';
import { ApiFacade } from '../../core/api.facade';
import { I18nService } from '../../core/i18n.service';
import { fcfa } from '../../core/money';
import { Produit, Promotion } from '../../core/models';
import { DishArtComponent } from '../../shared/dish-art.component';
import { LogoComponent } from '../../shared/logo.component';

@Component({
  selector: 'app-home-page',
  imports: [RouterLink, DishArtComponent, LogoComponent],
  template: `
    <div class="landing">
      <header class="site-header">
        <a routerLink="/"><app-logo subtitle="Okok du campus · ENSPY" /></a>
        <nav class="site-nav">
          <a routerLink="/catalogue">Menu</a>
          <a href="#fonctionnement">Fonctionnement</a>
          <a href="#campus">Campus</a>
          <a routerLink="/panier">Panier</a>
          <a routerLink="/catalogue" class="btn">Commander</a>
        </nav>
        <a routerLink="/catalogue" class="btn">Menu</a>
      </header>

      <section class="hero">
        <div class="hero-copy">
          <p class="kicker">Polytechnique Yaoundé · Mardi & jeudi</p>
          <h1>L’okok chaud, servi sur le campus.</h1>
          <p class="hero-lead">Feuilles conditionnées et plats cuisinés à l’ENSPY. Commandez sans compte, choisissez un créneau, retirez ou faites-vous livrer en zone.</p>
          <div class="actions">
            <a routerLink="/catalogue" class="btn">Voir le menu</a>
            <a routerLink="/panier" class="btn-ghost">Ouvrir le panier</a>
          </div>
        </div>
        <div class="hero-photo">
          <img src="/photos/okok-naturel.jpg" alt="Okok servi avec bâtons de manioc" />
        </div>
      </section>

      <section class="band sage" id="fonctionnement">
        <div class="band-inner">
          <p class="kicker">Visiteur ou client</p>
          <h2>Trois gestes, puis le créneau.</h2>
          <div class="steps">
            <article class="step"><span>01</span><strong>Choisir le plat</strong><p class="muted">Sucre blanc, sucre brun, plantain, nature ou feuilles. Accompagnement obligatoire sur les plats.</p></article>
            <article class="step"><span>02</span><strong>Réserver le créneau</strong><p class="muted">Mardi et jeudi, 12h–14h. Le panier visiteur fonctionne sans inscription.</p></article>
            <article class="step"><span>03</span><strong>Payer puis suivre</strong><p class="muted">MoMo, Orange Money ou espèces. Le suivi s’ouvre dès que la course est prête.</p></article>
          </div>
        </div>
      </section>

      <section class="band">
        <div class="band-inner">
          <div class="between">
            <div>
              <p class="kicker">Carte du jour</p>
              <h2>Le menu</h2>
            </div>
            <a routerLink="/catalogue" class="btn-ghost">Tout le catalogue</a>
          </div>
          @if (loading()) {
            <div class="skeleton"></div>
          } @else {
            <div class="menu-grid" style="margin-top:28px">
              @for (p of produits(); track p.id_produit) {
                <a class="dish" [routerLink]="['/produits', p.id_produit]">
                  <div class="dish-photo"><app-dish-art [kind]="p.nom" [label]="p.nom" /></div>
                  <h3>{{ p.nom }}</h3>
                  <p class="muted">{{ p.composition }}</p>
                  <strong>{{ fcfa(p.prix_fcfa) }}</strong>
                </a>
              }
            </div>
          }
        </div>
      </section>

      @if (promos().length) {
        <section class="band wheat">
          <div class="band-inner split">
            <div>
              <p class="kicker">Offre</p>
              <h2>{{ promos()[0].nom }}</h2>
              <p class="muted">{{ promos()[0].valeur }} {{ promos()[0].type_reduction === 'POURCENTAGE' ? '%' : 'FCFA' }} jusqu’au {{ promos()[0].date_fin.slice(0, 10) }}.</p>
              <a routerLink="/catalogue" class="btn">Profiter de l’offre</a>
            </div>
            <div class="split-photo">
              <img src="/photos/plantain.jpg" alt="Plantain mûr, accompagnement du campus" />
            </div>
          </div>
        </section>
      }

      <section class="band pine" id="campus">
        <div class="band-inner split">
          <div>
            <p class="kicker" style="color:#d8e5d6">Zones</p>
            <h2>Melen, Mvan, Ngoa-Ekelle.</h2>
            <p>Livraison campus ou retrait à Polytechnique. Une course, un créneau, chaîne du chaud contrôlée à la remise.</p>
          </div>
          <div class="stack">
            <p>Zone A · Melen · 500 FCFA</p>
            <p>Zone B · Mvan · 700 FCFA</p>
            <p>Zone C · Ngoa-Ekelle · 400 FCFA</p>
            <a routerLink="/catalogue" class="btn-orange">Commencer une commande</a>
          </div>
        </div>
      </section>

      <section class="band">
        <div class="band-inner split">
          <div class="split-photo">
            <img src="/photos/okok-feuilles.jpg" alt="Feuilles de Gnetum africanum" />
          </div>
          <div>
            <p class="kicker">Matière</p>
            <h2>Gnetum, noix de palme, manioc.</h2>
            <p class="muted">Les feuilles sont coupées puis cuisinées à Polytechnique. Les bâtons de manioc partent avec le plat, encore chauds.</p>
            <a routerLink="/catalogue" class="btn">Commander en visiteur</a>
          </div>
        </div>
      </section>

      <footer class="site-footer">
        <div class="band-inner">
          <app-logo subtitle="Boutique OkokTinent" />
          <p class="credit">ENSPY · Yaoundé · commande visiteur ouverte. Photos : Minette Lontsie, Charly Neros, Wiki Loves Africa / Wikimedia Commons, CC BY-SA.</p>
        </div>
      </footer>
    </div>
  `,
})
export class HomePage {
  readonly i18n = inject(I18nService);
  private readonly api = inject(ApiFacade);
  readonly loading = signal(true);
  readonly produits = signal<Produit[]>([]);
  readonly promos = signal<Promotion[]>([]);
  readonly fcfa = fcfa;
  readonly dishPhoto = dishPhoto;

  constructor() {
    void this.load();
  }

  private async load(): Promise<void> {
    try {
      const [produits, promos] = await Promise.all([this.api.produits(), this.api.promotions()]);
      this.produits.set(produits.data);
      this.promos.set(promos.data.filter((p) => p.statut === 'ACTIVE'));
    } finally {
      this.loading.set(false);
    }
  }
}
