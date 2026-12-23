import { Component, OnDestroy, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { ApiFacade } from '../../core/api.facade';
import { detailOf } from '../../core/errors';
import { fcfa } from '../../core/money';
import { Commande, Paiement } from '../../core/models';
import { ToastService } from '../../core/toast.service';
import { LabelPipe } from '../../shared/label.pipe';
import { environment } from '../../../environments/environment';

const POLL_WINDOW_MS = 3 * 60 * 1000;

@Component({
  selector: 'app-payment-page',
  imports: [FormsModule, LabelPipe],
  template: `
    <main class="page">
      <div class="page-head">
        <p class="kicker">Caisse</p>
        <h1>Paiement</h1>
        <p class="muted">MoMo, Orange Money ou espèces à la remise.</p>
      </div>
      @if (commande(); as cmd) {
        <div class="stack form-narrow" style="margin-top:18px">
          <div class="card">
            <div class="between"><span>{{ cmd.reference }}</span><strong>{{ fcfa(cmd.montant_total) }}</strong></div>
            <p class="tiny">{{ cmd.nom_destinataire || cmd.nom_visiteur }} · {{ cmd.mode_remise | label }} · {{ cmd.lignes?.[0]?.nom_produit_snapshot }}</p>
          </div>
          <p class="tiny">Réservation jusqu’à {{ remain() }}</p>
          @if (!paiement()) {
            <div class="field">
              <label>Opérateur</label>
              <select [(ngModel)]="operateur">
                <option value="MTN_MOMO">MTN MoMo</option>
                <option value="ORANGE_MONEY">Orange Money</option>
                @if (sandbox) {
                  <option value="SANDBOX">Sandbox (test)</option>
                }
                <option value="ESPECES">Espèces à la remise</option>
              </select>
            </div>
            <div class="field"><label>Téléphone payeur</label><input [(ngModel)]="tel" /></div>
            <button class="btn" type="button" [disabled]="busy()" (click)="pay()">Payer</button>
          } @else {
            <p>Statut : <strong>{{ paiement()!.statut_paiement | label }}</strong></p>
            @if (paiement()!.statut_paiement === 'EN_ATTENTE' && operateur !== 'ESPECES') {
              @if (waiting()) {
                <p class="muted">Validez le débit USSD sur votre téléphone. Vérification automatique en cours.</p>
              } @else {
                <p class="muted">Aucune confirmation de l’opérateur pour l’instant. Validez le débit sur votre téléphone, puis vérifiez.</p>
                <button class="btn" type="button" [disabled]="busy()" (click)="checkAgain()">Vérifier le paiement</button>
              }
            }
            @if (paiement()!.statut_paiement === 'ECHOUE') {
              <p class="chip bad">{{ paiement()!.motif_echec || 'Paiement échoué' }}</p>
              <button class="btn" type="button" (click)="paiement.set(null)">Réessayer</button>
            }
          }
        </div>
      }
    </main>
  `,
})
export class PaymentPage implements OnDestroy {
  private readonly api = inject(ApiFacade);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly toast = inject(ToastService);
  readonly commande = signal<Commande | null>(null);
  readonly paiement = signal<Paiement | null>(null);
  readonly busy = signal(false);
  readonly remain = signal('15:00');
  readonly fcfa = fcfa;
  readonly waiting = signal(false);
  readonly sandbox = !environment.production || environment.demoMode;
  operateur = 'MTN_MOMO';
  tel = sessionStorage.getItem('okok_last_tel') || '';
  private poll?: ReturnType<typeof setInterval>;
  private pollUntil = 0;
  private tick?: ReturnType<typeof setInterval>;

  constructor() {
    void this.load();
  }

  ngOnDestroy(): void {
    if (this.poll) clearInterval(this.poll);
    if (this.tick) clearInterval(this.tick);
  }

  private async load(): Promise<void> {
    const id = this.route.snapshot.paramMap.get('id') || sessionStorage.getItem('okok_last_commande') || '';
    try {
      const cmd = await this.api.commande(id, this.tel);
      this.commande.set(cmd);
      if (!this.tel) this.tel = cmd.tel_destinataire || cmd.tel_visiteur || '';
      this.startCountdown(cmd.expire_reservation_a);
      if (cmd.statut_commande !== 'EN_ATTENTE_PAIEMENT') {
        await this.router.navigate(['/confirmation', cmd.id_commande]);
      }
    } catch (err) {
      this.toast.show(detailOf(err));
    }
  }

  async pay(): Promise<void> {
    const cmd = this.commande();
    if (!cmd) return;
    this.busy.set(true);
    try {
      const paiement = await this.api.payer({
        idCommande: cmd.id_commande,
        montantFcfa: Number(cmd.montant_total),
        operateur: this.operateur,
        telPayeur: this.tel,
      });
      this.paiement.set(paiement);
      if (this.operateur === 'ESPECES' || paiement.statut_paiement === 'PAYE') {
        await this.router.navigate(['/confirmation', cmd.id_commande]);
        return;
      }
      this.startPolling(paiement.id_paiement);
    } catch (err) {
      this.toast.show(detailOf(err));
    } finally {
      this.busy.set(false);
    }
  }

  async checkAgain(): Promise<void> {
    const pay = this.paiement();
    if (!pay) return;
    this.busy.set(true);
    try {
      await this.refreshPay(pay.id_paiement);
      if (this.paiement()?.statut_paiement === 'EN_ATTENTE') this.startPolling(pay.id_paiement);
    } finally {
      this.busy.set(false);
    }
  }

  private startPolling(id: string): void {
    this.stopPolling();
    this.pollUntil = Date.now() + POLL_WINDOW_MS;
    this.waiting.set(true);
    this.poll = setInterval(() => {
      if (Date.now() > this.pollUntil) {
        this.stopPolling();
        return;
      }
      void this.refreshPay(id);
    }, 4000);
  }

  private stopPolling(): void {
    if (this.poll) clearInterval(this.poll);
    this.poll = undefined;
    this.waiting.set(false);
  }

  private async refreshPay(id: string): Promise<void> {
    try {
      const paiement = await this.api.paiement(id, this.tel);
      this.paiement.set(paiement);
      if (paiement.statut_paiement === 'PAYE') {
        this.stopPolling();
        await this.router.navigate(['/confirmation', paiement.id_commande_ref]);
      }
      if (paiement.statut_paiement === 'ECHOUE') this.stopPolling();
    } catch (err) {
      this.stopPolling();
      this.toast.show(detailOf(err));
    }
  }

  private startCountdown(iso: string): void {
    const update = () => {
      const ms = Math.max(0, new Date(iso).getTime() - Date.now());
      const m = Math.floor(ms / 60000);
      const s = Math.floor((ms % 60000) / 1000);
      this.remain.set(`${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`);
    };
    update();
    this.tick = setInterval(update, 1000);
  }
}
