import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { dishPhoto } from '../../core/dish';
import { ApiFacade } from '../../core/api.facade';
import { detailOf } from '../../core/errors';
import { fcfa } from '../../core/money';
import { Commande, Produit } from '../../core/models';
import { ToastService } from '../../core/toast.service';
import { LabelPipe } from '../../shared/label.pipe';

@Component({
  selector: 'app-admin-sales-page',
  imports: [FormsModule, LabelPipe],
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Comptoir</p>
        <h1>Vente directe</h1>
        <p class="muted">Enregistrer une vente au comptoir ENSPY, sans course.</p>
      </div>
      <div class="grid-3" style="margin-bottom:16px">
        <article class="card kpi"><span class="kpi-label">Ventes comptoir</span><strong>{{ ventes().length }}</strong></article>
        <article class="card kpi"><span class="kpi-label">CA comptoir</span><strong>{{ fcfa(ca()) }}</strong></article>
        <article class="card kpi"><span class="kpi-label">Plats en carte</span><strong>{{ produits().length }}</strong></article>
      </div>
      <div class="split-desk">
        <form class="card stack" (ngSubmit)="sell()">
          <h2>Nouvelle vente</h2>
          <div class="field">
            <label>Produit</label>
            <select name="p" [(ngModel)]="idProduit">
              @for (p of produits(); track p.id_produit) {
                <option [value]="p.id_produit">{{ p.nom }} · {{ fcfa(p.prix_fcfa) }}</option>
              }
            </select>
          </div>
          <div class="grid-2">
            <div class="field"><label>Quantité</label><input name="q" type="number" [(ngModel)]="quantite" min="1" /></div>
            <div class="field"><label>Client</label><input name="n" [(ngModel)]="nom" /></div>
          </div>
          <button class="btn" type="submit">Enregistrer la vente</button>
        </form>
        <div class="stack">
          <section class="card">
            <h2>Carte</h2>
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
          <section class="card">
            <h2>Dernières ventes</h2>
            @if (!ventes().length) { <p class="muted">Aucune vente directe pour le moment.</p> }
            @for (c of ventes(); track c.id_commande) {
              <div class="between" style="padding:10px 0; border-bottom:1px solid var(--line)">
                <div>
                  <strong>{{ c.reference }}</strong>
                  <p class="tiny">{{ c.nom_destinataire || c.nom_visiteur }} · {{ c.statut_commande | label }}</p>
                </div>
                <span>{{ fcfa(c.montant_total) }}</span>
              </div>
            }
          </section>
        </div>
      </div>
    </main>
  `,
})
export class AdminSalesPage {
  private readonly api = inject(ApiFacade);
  private readonly toast = inject(ToastService);
  readonly produits = signal<Produit[]>([]);
  readonly commandes = signal<Commande[]>([]);
  readonly fcfa = fcfa;
  readonly dishPhoto = dishPhoto;
  idProduit = '';
  quantite = 1;
  nom = 'Client comptoir';

  ventes(): Commande[] {
    return this.commandes().filter((c) => c.canal_vente === 'VENTE_DIRECTE');
  }

  ca(): number {
    return this.ventes().reduce((s, c) => s + Number(c.montant_total), 0);
  }

  constructor() {
    void this.load();
  }

  private async load(): Promise<void> {
    const [produits, commandes] = await Promise.all([this.api.produits(), this.api.commandes()]);
    this.produits.set(produits.data);
    this.commandes.set(commandes.data);
    this.idProduit = this.idProduit || produits.data[0]?.id_produit || '';
  }

  async sell(): Promise<void> {
    try {
      const creneaux = await this.api.creneaux();
      await this.api.addPanier({ idProduit: this.idProduit, quantite: this.quantite });
      const cmd = await this.api.creerCommande({
        modeRemise: 'RETRAIT',
        idCreneau: creneaux.data[0]?.id_creneau,
        nomVisiteur: this.nom,
        canalVente: 'VENTE_DIRECTE',
      });
      this.toast.show(`Vente ${cmd.reference} enregistrée.`);
      await this.load();
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }
}
