import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpHeaders } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
import { environment } from '../../environments/environment';
import { DemoApi } from '../demo/demo-api';
import { AuthService } from './auth.service';
import {
  Avis,
  Commande,
  Creneau,
  CursorPage,
  Livraison,
  Menu,
  NotificationItem,
  Paiement,
  Panier,
  Produit,
  Promotion,
  SuiviLivraison,
  UserProfile,
  UserRole,
  Zone,
} from './models';

@Injectable({ providedIn: 'root' })
export class ApiFacade {
  private readonly http = inject(HttpClient);
  private readonly demo = inject(DemoApi);
  private readonly auth = inject(AuthService);
  private readonly base = environment.apiBase;

  menus(): Promise<CursorPage<Menu>> {
    return this.demoOr(() => this.demo.listMenus(), () => this.get('/menus'));
  }

  produits(categorie?: string): Promise<CursorPage<Produit>> {
    const q = categorie ? `?categorie=${encodeURIComponent(categorie)}` : '';
    return this.demoOr(() => this.demo.listProduits(categorie), () => this.get(`/produits${q}`));
  }

  async produit(id: string): Promise<Produit> {
    if (environment.demoMode) return this.demo.getProduit(id);
    const page = await this.produits();
    const found = page.data.find((p) => p.id_produit === id);
    if (!found) throw { status: 404, detail: 'Produit introuvable.' };
    return found;
  }

  promotions(): Promise<CursorPage<Promotion>> {
    return this.demoOr(() => this.demo.listPromos(), () => this.get('/promotions'));
  }

  async panier(): Promise<Panier> {
    if (environment.demoMode) return this.demo.getPanier();
    const panier = await this.get<Panier>('/panier/lignes');
    if (panier.jeton_visiteur) localStorage.setItem('okok_visitor_token', panier.jeton_visiteur);
    return panier;
  }

  async addPanier(body: { idProduit: string; quantite: number; idAccomp?: string; supplements?: Array<{ id_supplement: string; quantite: number }> }): Promise<Panier> {
    if (environment.demoMode) return this.demo.addLigne(body.idProduit, body.quantite, body.idAccomp, body.supplements);
    const panier = await this.post<Panier>('/panier/lignes', {
      idProduit: body.idProduit,
      idAccomp: body.idAccomp,
      quantite: body.quantite,
      supplements: body.supplements ?? [],
    });
    if (panier.jeton_visiteur) localStorage.setItem('okok_visitor_token', panier.jeton_visiteur);
    return panier;
  }

  async setQuantite(ligne: Panier['lignes'][number], quantite: number): Promise<Panier> {
    if (environment.demoMode) return this.demo.setQuantite(ligne.id_ligne_panier, quantite);
    await this.delete(`/panier/lignes/${ligne.id_ligne_panier}`);
    if (quantite <= 0) return this.panier();
    return this.addPanier({
      idProduit: ligne.produit,
      quantite,
      idAccomp: ligne.accompagnement || undefined,
      supplements: ligne.supplements_json,
    });
  }

  async removeLigne(id: string): Promise<Panier> {
    if (environment.demoMode) return this.demo.removeLigne(id);
    await this.delete(`/panier/lignes/${id}`);
    return this.panier();
  }

  zones(): Promise<CursorPage<Zone>> {
    return this.demoOr(() => this.demo.listZones(), () => this.get('/zones'));
  }

  creneaux(): Promise<CursorPage<Creneau>> {
    return this.demoOr(() => this.demo.listCreneaux(), () => this.get('/creneaux'));
  }

  creerCommande(body: Record<string, unknown>): Promise<Commande> {
    if (environment.demoMode) return Promise.resolve(this.demo.createCommande(body as never));
    return this.post('/commandes', body, this.idemp());
  }

  commandes(): Promise<CursorPage<Commande>> {
    return this.demoOr(() => this.demo.listCommandes(this.auth.role()), () => this.get('/commandes'));
  }

  commande(id: string): Promise<Commande> {
    return this.demoOr(() => this.demo.getCommande(id), () => this.get(`/commandes/${id}`));
  }

  annulerCommande(id: string, motifAnnulation: string): Promise<Commande> {
    return this.demoOr(() => this.demo.cancelCommande(id, motifAnnulation), () => this.post(`/commandes/${id}/annuler`, { motifAnnulation }));
  }

  preparerCommande(id: string, statut: 'EN_PREPARATION' | 'PRETE'): Promise<Commande> {
    return this.demoOr(() => this.demo.prepareCommande(id, statut), () => this.patch(`/commandes/${id}/preparation`, { statut }));
  }

  payer(body: Record<string, unknown>): Promise<Paiement> {
    if (environment.demoMode) return Promise.resolve(this.demo.pay(String(body['idCommande']), String(body['operateur'])));
    return this.post('/paiements', body, this.idemp());
  }

  paiement(id: string): Promise<Paiement> {
    return this.demoOr(() => this.demo.getPaiement(id), () => this.get(`/paiements/${id}`));
  }

  coursesDisponibles(): Promise<CursorPage<Livraison>> {
    return this.demoOr(() => this.demo.disponibles(), () => this.get('/livraisons/disponibles'));
  }

  livraisons(): Promise<CursorPage<Livraison>> {
    return this.demoOr(() => this.demo.toutesLivraisons(), () => this.get('/livraisons/disponibles'));
  }

  async courseActive(): Promise<Livraison | null> {
    if (environment.demoMode) return this.demo.activeLivraison();
    const raw = sessionStorage.getItem('okok_course_active');
    return raw ? (JSON.parse(raw) as Livraison) : null;
  }

  historiqueCourses(): Promise<Livraison[]> {
    if (environment.demoMode) return Promise.resolve(this.demo.historiqueLivraisons());
    return Promise.resolve([]);
  }

  async accepterCourse(id: string): Promise<Livraison> {
    const liv = environment.demoMode
      ? this.demo.acceptLivraison(id)
      : await this.post<Livraison>(`/livraisons/${id}/accepter`, {});
    sessionStorage.setItem('okok_course_active', JSON.stringify(liv));
    return liv;
  }

  async demarrerCourse(id: string): Promise<void> {
    if (environment.demoMode) {
      this.demo.startLivraison(id);
      return;
    }
    await this.envoyerPosition(id, 3.866667, 11.516667);
  }

  async envoyerPosition(id: string, latitude: number, longitude: number): Promise<void> {
    if (environment.demoMode) return;
    await this.post(`/livraisons/${id}/position`, { latitude, longitude });
  }

  terminerCourse(id: string, codeRemise: string, tempArriveeC: number, integriteScelle: boolean): Promise<Livraison> {
    if (environment.demoMode) return Promise.resolve(this.demo.finishLivraison(id, codeRemise, tempArriveeC, integriteScelle));
    return this.post(`/livraisons/${id}/terminer`, { codeRemise, tempArriveeC, integriteScelle });
  }

  signalerIncident(id: string, typeIncident: string, description: string): Promise<unknown> {
    if (environment.demoMode) {
      this.demo.incident(id, typeIncident, description);
      return Promise.resolve({ ok: true });
    }
    return this.post(`/livraisons/${id}/incidents`, { typeIncident, description, repasIsole: false });
  }

  suivi(id: string): Promise<SuiviLivraison> {
    return this.demoOr(() => this.demo.suivi(id), () => this.get(`/livraisons/${id}/suivi`));
  }

  avis(produitId?: string): Promise<Avis[]> {
    if (environment.demoMode) return Promise.resolve(this.demo.listAvis(produitId));
    return Promise.resolve([]);
  }

  deposerAvis(produitId: string, idCommande: string, note: number, commentaire: string): Promise<unknown> {
    if (environment.demoMode) return Promise.resolve(this.demo.addAvis(produitId, idCommande, note, commentaire));
    return this.post(`/produits/${produitId}/avis`, { idCommande, note, commentaire });
  }

  supprimerAvis(produitId: string, idAvis: string): Promise<unknown> {
    if (environment.demoMode) {
      this.demo.deleteAvis(idAvis);
      return Promise.resolve({ ok: true });
    }
    return this.delete(`/produits/${produitId}/avis?idAvis=${idAvis}`);
  }

  notifications(): Promise<CursorPage<NotificationItem>> {
    return this.demoOr(() => this.demo.listNotifs(), () => this.get('/notifications'));
  }

  lireNotification(id: string): Promise<unknown> {
    if (environment.demoMode) {
      this.demo.readNotif(id);
      return Promise.resolve({ ok: true });
    }
    return this.patch(`/notifications/${id}/lire`, {});
  }

  sauverProduit(payload: Record<string, unknown>, id?: string): Promise<Produit> {
    if (environment.demoMode) return Promise.resolve(this.demo.saveProduit(payload as never));
    if (id) return this.patch(`/produits/${id}`, payload);
    return this.post('/produits', payload);
  }

  retirerProduit(id: string): Promise<unknown> {
    if (environment.demoMode) {
      this.demo.deleteProduit(id);
      return Promise.resolve({ ok: true });
    }
    return this.delete(`/produits/${id}`);
  }

  staff(role?: string): Promise<CursorPage<UserProfile>> {
    if (environment.demoMode) {
      const data = this.demo.users.filter((u) => !role || u.role === role);
      return Promise.resolve({ data, pagination: { next_cursor: null, has_more: false } });
    }
    return this.get(`/users/staff${role ? `?role=${role}` : ''}`);
  }

  creerStaff(body: Record<string, unknown>): Promise<UserProfile> {
    if (environment.demoMode) return Promise.resolve(this.demo.createStaff(body['role'] as UserRole, String(body['nom']), String(body['telephone'])));
    return this.post('/users/staff', body);
  }

  statutCompte(id: string, action: 'SUSPENDRE' | 'REACTIVER'): Promise<UserProfile> {
    if (environment.demoMode) return Promise.resolve(this.demo.setStatut(id, action));
    return this.post(`/users/${id}/statut`, { action });
  }

  creerMenu(body: Record<string, unknown>): Promise<Menu> {
    if (environment.demoMode) return Promise.resolve(this.demo.createMenu(String(body['nom']), String(body['categorie']), String(body['description'] || '')));
    return this.post('/menus', body);
  }

  creerPromo(body: Record<string, unknown>): Promise<Promotion> {
    if (environment.demoMode) return Promise.resolve(this.demo.createPromo(String(body['nom']), String(body['valeur'])));
    return this.post('/promotions', body);
  }

  annulerPromo(id: string): Promise<unknown> {
    if (environment.demoMode) {
      this.demo.cancelPromo(id);
      return Promise.resolve({ ok: true });
    }
    return this.delete(`/promotions/${id}`);
  }

  optionsMenus(): Promise<{ accompagnements: unknown[]; supplements: unknown[] }> {
    if (environment.demoMode) {
      return Promise.resolve({
        accompagnements: this.demo.menus[0]?.accompagnements ?? [],
        supplements: this.demo.menus[0]?.supplements ?? [],
      });
    }
    return this.get('/menus/options');
  }

  private demoOr<T>(demoFn: () => T, liveFn: () => Promise<T>): Promise<T> {
    return environment.demoMode ? Promise.resolve(demoFn()) : liveFn();
  }

  private idemp(): HttpHeaders {
    return new HttpHeaders({ 'Idempotency-Key': crypto.randomUUID() });
  }

  private get<T>(path: string): Promise<T> {
    return firstValueFrom(this.http.get<T>(`${this.base}${path}`));
  }
  private post<T>(path: string, body: unknown, headers?: HttpHeaders): Promise<T> {
    return firstValueFrom(this.http.post<T>(`${this.base}${path}`, body, { headers }));
  }
  private patch<T>(path: string, body: unknown): Promise<T> {
    return firstValueFrom(this.http.patch<T>(`${this.base}${path}`, body));
  }
  private delete<T>(path: string): Promise<T> {
    return firstValueFrom(this.http.delete<T>(`${this.base}${path}`));
  }
}
