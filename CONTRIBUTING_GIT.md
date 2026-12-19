# Guide de collaboration Git & GitHub — Projet Okoktinent

Ce guide définit l'organisation du travail multi-développeurs sur le dépôt `https://github.com/mayega-git/okoktinant-dev.git`, avec **`master`** comme branche principale protégée et déployable.

---

## 1. Modèle de travail retenu : GitHub Flow centré sur `master`

- **`master` est l'unique branche permanente et protégée.** Elle doit rester verte (tests CI passants) et déployable à tout moment.
- **Aucun push direct sur `master`** n'est autorisé pour le développement courant : tout changement passe par une branche dédiée et une **Pull Request (PR)** revue.
- Toute branche de travail part de `master` à jour et y revient par PR une fois validée.

---

## 2. Répartition par Squads & Convention de nommage des branches

Chaque équipe travaille sur son périmètre isolé pour limiter les conflits :

| Squad / Périmètre | Dossiers propriétaires | Préfixes de branches |
|---|---|---|
| **Auth** (JWT RS256, OTP, profils, RBAC) | `okoktinent/services/auth/` | `feature/auth-*`, `fix/auth-*` |
| **Boutique** (Catalogue, promos, horaires, commandes) | `okoktinent/services/boutique/` | `feature/boutique-*`, `fix/boutique-*` |
| **Paiement** (Mobile Money, Stripe, remboursements) | `okoktinent/services/paiement/` | `feature/paiement-*`, `fix/paiement-*` |
| **Livraison** (Tournées, GPS temps réel, codes QR) | `okoktinent/services/livraison/` | `feature/livraison-*`, `fix/livraison-*` |
| **Notification** (Celery, Push/SMS/Email, DLQ) | `okoktinent/services/notification/` | `feature/notif-*`, `fix/notif-*` |
| **Noyau & Infra** (`okok_common`, Nginx, Postgres, Docker) | `okoktinent/shared/`, `okoktinent/infra/` | `feature/infra-*`, `fix/shared-*` |
| **Frontend Angular** (à démarrer) | `frontend/` (futur répertoire) | `feature/frontend-*`, `fix/frontend-*` |
| **IA & Analytics** (requêtes SQL RO sur `ia_readonly`) | `ia/` ou vues SQL | `feature/ia-*` |
| **Documentation & PlantUML** | `dossier_architecture_infra.tex`, `plantuml/`, `diagrams/` | `docs/*` |
| **Correctifs urgents prod/test EC2** | tout périmètre | `hotfix/*` |

Exemples valides :
- `feature/boutique-promo-horaires`
- `fix/paiement-webhook-idempotency`
- `feature/frontend-catalogue-angular`
- `docs/ajout-sequence-remboursement`

---

## 3. Configuration initiale pour chaque développeur

Après `git clone https://github.com/mayega-git/okoktinant-dev.git`, chaque développeur active immédiatement le modèle de commit et les hooks locaux du dépôt :

```bash
git clone https://github.com/mayega-git/okoktinant-dev.git
cd okoktinant-dev
git config commit.template .gitmessage
git config core.hooksPath .githooks
```

Vérifier son identité locale :
```bash
git config user.name "Prénom Nom"
git config user.email "email@domaine.com"
```

---

## 4. Convention de commits (Conventional Commits)

Format obligatoire :
```text
<type>(<scope>): <résumé impératif court <= 72 caractères>
```

- **Types autorisés** : `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`, `perf`, `ci`, `revert`.
- **Scopes recommandés** : `auth`, `boutique`, `paiement`, `livraison`, `notification`, `shared`, `infra`, `frontend`, `ia`, `docs`, `plantuml`, `git`.

Exemples :
- `feat(auth): ajouter rotation refresh token Redis`
- `fix(livraison): valider transitions statut GPS`
- `test(boutique): couvrir fenetre horaire de commande`
- `docs(plantuml): mettre a jour diagramme sequence paiement`

---

## 5. Cycle quotidien d'un développeur (pas-à-pas)

### a) Démarrer une tâche
```bash
git checkout master
git pull origin master
git checkout -b feature/boutique-filtres-categorie
```

### b) Développer par commits atomiques
- Un commit = une modification logique cohérente (ne pas mélanger refactoring `shared/` + nouvelle route `boutique/` + doc dans un seul commit).
- Le hook `.githooks/pre-commit` bloque automatiquement tout `.env`, clé `.pem`/`.key`, token détecté dans le diff, et vérifie `python3 -m py_compile` sur les `.py` modifiés.

### c) Synchroniser sa branche avant d'ouvrir la PR
Avant de pousser ou si `master` a avancé pendant le développement :
```bash
git fetch origin
git rebase origin/master
```
> **Règle d'or** : On ne rebase **jamais** `master`. On rebase uniquement sa propre branche `feature/*` locale avant le merge final, puis on pousse avec :
> ```bash
> git push --force-with-lease origin feature/boutique-filtres-categorie
> ```
> (Jamais `git push --force` sans `--force-with-lease`.)

### d) Ouvrir la Pull Request vers `master`
- Renseigner le template [`.github/pull_request_template.md`](.github/pull_request_template.md) (`Closes #numero-issue`, cases testées).
- Les **Code Owners** (`.github/CODEOWNERS`) assignent automatiquement les reviewers selon le microservice touché.
- Attendre le feu vert de la CI (`.github/workflows/backend-ci.yml`) :
  - `infra-and-security-guard` (zéro secret tracké, `docker compose config --quiet`, parité `plantuml/*.puml` vs `diagrams/*.png`)
  - `backend-service-tests` (matrice sur les 5 services Django).
- Stratégie de merge recommandée sur GitHub : **Squash and merge** (pour les petites branches à commits brouillons) ou **Merge commit (`--no-ff`)** si les commits de la branche sont déjà atomiques et propres. Supprimer la branche distante après merge.

---

## 6. Coordination inter-microservices & fichiers sensibles

1. **Isolation des schémas PostgreSQL** : une squad `boutique` ne doit jamais requêter `auth_schema` en SQL direct. Toute donnée partagée passe par contrat HTTP Nginx ou événement Redis/Celery.
2. **Modifications dans `okoktinent/shared/` ou `infra/`** : toute PR touchant `okok_common`, `nginx.conf`, `init.sql` ou `docker-compose.yml` doit être relue par le mainteneur principal avant merge, car elle impacte les 5 services.
3. **Migrations Django (`000X_*.py`)** : si deux PR créent simultanément une migration sur le même service, la seconde doit rebaser sur `master` et régénérer une migration de fusion (`python manage.py makemigrations --merge`).
4. **Secrets** : aucun fichier `.env` ou `*.pem` ne doit entrer dans l'historique. Utiliser `okoktinent/.env.example` comme référence et `./infra/scripts/gen_keys.sh` localement.

---

## 7. Protection recommandée de la branche `master` sur GitHub

Dans **GitHub → Settings → Branches → Branch protection rules** pour `master`, activer :
1. **Require a pull request before merging** (au moins **1 approval**, cocher *Dismiss stale pull request approvals when new commits are pushed* et *Require review from Code Owners*).
2. **Require status checks to pass before merging** : sélectionner `infra-and-security-guard` et les jobs `Django Tests (...)`.
3. **Require branches to be up to date before merging**.
4. **Do not allow bypassing the above settings** (ou limiter au mainteneur) et **désactiver les force-pushes** et **suppressions** sur `master`.

---

## 8. Tags SemVer & passation pour tests / déploiement EC2

Lorsqu'un jalon sur `master` est prêt pour la personne chargée des tests et du déploiement EC2 :

```bash
git checkout master
git pull origin master
git tag -a v0.2.0-backend -m "Jalon backend prêt pour validation EC2"
git push origin v0.2.0-backend
```

- `MAJOR.MINOR.PATCH` :
  - `v0.1.0-backend` : socle Docker/Nginx/Postgres/Redis + 5 microservices Django implémentés.
  - `v0.2.0` : ajout frontend Angular ou premier lot intégré.
  - `v1.0.0` : version complète validée en recette EC2.
