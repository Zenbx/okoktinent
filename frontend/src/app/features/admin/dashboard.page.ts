import { Component, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { ApiFacade } from '../../core/api.facade';
import { fcfa } from '../../core/money';
import { Avis, Commande, Livraison, Produit } from '../../core/models';

@Component({
  selector: 'app-admin-dash-page',
  imports: [RouterLink],
  template: `
    <main class="page-desk">
      <div class="page-head">
        <p class="kicker">Administration</p>
        <h1>Pilotage</h1>
        <p class="muted">Créneau campus, stocks, courses et ventes du jour.</p>
      </div>
      <div class="grid-4" style="margin:18px 0">
        <article class="card kpi"><span class="tiny">Commandes</span><strong>{{ commandes().length }}</strong></article>
        <article class="card kpi"><span class="tiny">CA du jour</span><strong>{{ fcfa(ca()) }}</strong></article>
        <article class="card kpi"><span class="tiny">Courses ouvertes</span><strong>{{ courses().length }}</strong></article>
        <article class="card kpi"><span class="tiny">Stock bas</span><strong>{{ bas().length }}</strong></article>
      </div>
      <div class="split-desk">
        <section class="card">
          <div class="between"><h2>Commandes</h2><a routerLink="/admin/ventes" class="tiny">Vente directe</a></div>
          <table class="table">
            <thead><tr><th>Réf.</th><th>Client</th><th>Statut</th><th>Total</th></tr></thead>
            <tbody>
              @for (c of commandes(); track c.id_commande) {
                <tr>
                  <td><a [routerLink]="['/admin/commandes', c.id_commande]">{{ c.reference }}</a></td>
                  <td>{{ c.nom_visiteur || 'Client' }}</td>
                  <td>{{ c.statut_commande }}</td>
                  <td>{{ fcfa(c.montant_total) }}</td>
                </tr>
              }
            </tbody>
          </table>
        </section>
        <div class="stack">
          <section class="card">
            <h2>Courses</h2>
            @for (l of livraisons().slice(0, 5); track l.id_livraison) {
              <div class="between" style="padding:10px 0; border-bottom:1px solid var(--line)">
                <div>
                  <strong>{{ l.reference_commande }}</strong>
                  <p class="tiny">{{ l.quartier }} · {{ l.statut_livraison }}</p>
                </div>
                <span class="tiny">{{ l.livreur || 'À assigner' }}</span>
              </div>
            }
            <a routerLink="/admin/livraisons" class="btn-ghost" style="margin-top:12px">Toutes les livraisons</a>
          </section>
          <section class="card">
            <h2>Stock bas</h2>
            @if (!bas().length) { <p class="muted">Aucun seuil critique.</p> }
            @for (p of bas(); track p.id_produit) {
              <p>{{ p.nom }} · {{ p.stock_disponible }} restant(s)</p>
            }
          </section>
          <section class="card">
            <div class="between"><h2>Avis</h2><a routerLink="/admin/avis" class="tiny">Modérer</a></div>
            @for (a of avis().slice(0, 3); track a.id_avis) {
              <p style="margin:8px 0"><strong>{{ a.auteur }} · {{ a.note }}/5</strong><br /><span class="tiny">{{ a.commentaire }}</span></p>
            }
          </section>
        </div>
      </div>
    </main>
  `,
})
export class AdminDashboardPage {
  private readonly api = inject(ApiFacade);
  readonly commandes = signal<Commande[]>([]);
  readonly courses = signal<Livraison[]>([]);
  readonly livraisons = signal<Livraison[]>([]);
  readonly bas = signal<Produit[]>([]);
  readonly avis = signal<Avis[]>([]);
  readonly ca = signal(0);
  readonly fcfa = fcfa;

  constructor() {
    void this.load();
  }

  private async load(): Promise<void> {
    const [commandes, courses, livraisons, produits, avis] = await Promise.all([
      this.api.commandes(),
      this.api.coursesDisponibles(),
      this.api.livraisons(),
      this.api.produits(),
      this.api.avis(),
    ]);
    this.commandes.set(commandes.data);
    this.courses.set(courses.data);
    this.livraisons.set(livraisons.data);
    this.avis.set(avis);
    this.bas.set(produits.data.filter((p: Produit) => p.stock_disponible <= p.stock_seuil_critique));
    this.ca.set(commandes.data.reduce((s, c) => s + Number(c.montant_total), 0));
  }
}
