import { Component, inject, signal } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { ApiFacade } from '../../core/api.facade';
import { fcfa } from '../../core/money';
import { Commande } from '../../core/models';
import { IconComponent } from '../../shared/icon.component';

@Component({
  selector: 'app-confirm-page',
  imports: [RouterLink, IconComponent],
  template: `
    <main class="page">
      @if (commande(); as cmd) {
        <div class="stack">
          <p class="kicker">Confirmée</p>
          <app-icon name="check" [size]="28" />
          <h1>Commande {{ cmd.reference }}</h1>
          <p class="muted">Statut {{ cmd.statut_commande }} · {{ fcfa(cmd.montant_total) }}</p>
          <section class="card" style="width:100%">
            <p>{{ cmd.nom_visiteur }} · {{ cmd.mode_remise }}</p>
            @for (l of cmd.lignes || []; track l.id_ligne_commande) {
              <p class="tiny">{{ l.nom_produit_snapshot }} × {{ l.quantite }} · {{ l.nom_accomp_snapshot }}</p>
            }
          </section>
          <div class="actions">
            <a class="btn" [routerLink]="['/commandes', cmd.id_commande]">Voir le détail</a>
            <a class="btn-ghost" [routerLink]="['/suivi', cmd.id_commande]">Suivre</a>
          </div>
        </div>
      } @else {
        <div class="empty">Confirmation indisponible. Conservez la référence de commande.</div>
      }
    </main>
  `,
})
export class ConfirmPage {
  private readonly api = inject(ApiFacade);
  private readonly route = inject(ActivatedRoute);
  readonly commande = signal<Commande | null>(null);
  readonly fcfa = fcfa;

  constructor() {
    void this.load();
  }

  private async load(): Promise<void> {
    const id = this.route.snapshot.paramMap.get('id') || '';
    try {
      this.commande.set(await this.api.commande(id));
    } catch {
      this.commande.set(null);
    }
  }
}
