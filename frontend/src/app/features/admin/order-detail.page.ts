import { Component, inject, signal } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { dishPhoto } from '../../core/dish';
import { ApiFacade } from '../../core/api.facade';
import { fcfa } from '../../core/money';
import { Commande } from '../../core/models';

@Component({
  selector: 'app-admin-order-page',
  imports: [RouterLink],
  template: `
    <main class="page-desk">
      @if (commande(); as cmd) {
        <div class="page-head">
          <p class="kicker">Commande</p>
          <h1>{{ cmd.reference }}</h1>
          <p class="muted">{{ cmd.nom_visiteur }} · {{ cmd.tel_visiteur }} · {{ cmd.canal_vente }}</p>
        </div>
        <p class="chip">{{ cmd.statut_commande }}</p>
        <div class="split-desk" style="margin-top:16px">
          <section class="card">
            <h2>Lignes</h2>
            @for (l of cmd.lignes || []; track l.id_ligne_commande) {
              <div class="order-line">
                <img [src]="dishPhoto(l.nom_produit_snapshot)" [alt]="l.nom_produit_snapshot" />
                <div>
                  <strong>{{ l.nom_produit_snapshot }} × {{ l.quantite }}</strong>
                  <p class="tiny">{{ l.nom_accomp_snapshot || 'Sans accompagnement' }}</p>
                </div>
                <span>{{ fcfa(l.sous_total) }}</span>
              </div>
            }
          </section>
          <div class="stack">
            <section class="card stack">
              <div class="between"><span>Mode</span><span>{{ cmd.mode_remise }}</span></div>
              <div class="between"><span>Produits</span><span>{{ fcfa(cmd.montant_produits) }}</span></div>
              <div class="between"><span>Livraison</span><span>{{ fcfa(cmd.frais_livraison) }}</span></div>
              <div class="between"><strong>Total</strong><strong>{{ fcfa(cmd.montant_total) }}</strong></div>
            </section>
            <section class="card">
              <h2>Historique</h2>
              @for (h of cmd.historiques || []; track h.horodatage) {
                <p class="tiny">{{ h.horodatage.slice(0, 16).replace('T', ' ') }} · {{ h.ancien_statut || '—' }} → {{ h.nouveau_statut }}</p>
              }
            </section>
            <a routerLink="/admin" class="btn-ghost">Retour au pilotage</a>
          </div>
        </div>
      }
    </main>
  `,
})
export class AdminOrderDetailPage {
  private readonly api = inject(ApiFacade);
  private readonly route = inject(ActivatedRoute);
  readonly commande = signal<Commande | null>(null);
  readonly fcfa = fcfa;
  readonly dishPhoto = dishPhoto;

  constructor() {
    void this.api.commande(this.route.snapshot.paramMap.get('id') || '').then((c) => this.commande.set(c));
  }
}
