## Description
<!-- Décrivez clairement ce que fait cette PR et quel problème/issue elle résout -->

Closes #

## Microservice / Périmètre impacté
- [ ] `auth` (Service Authentification & Profils)
- [ ] `boutique` (Service Catalogue, Promotions & Commandes)
- [ ] `paiement` (Service Paiement & Remboursements)
- [ ] `livraison` (Service Livraison & Tracking GPS)
- [ ] `notification` (Service Notifications Push/SMS/Email)
- [ ] `shared` (`okok_common`)
- [ ] `infra` (Docker, Nginx, PostgreSQL, Redis)
- [ ] `frontend` (Angular)
- [ ] `docs` / `plantuml` (Cahier d'architecture, schémas PlantUML)

## Type de changement
- [ ] `feat` (Nouvelle fonctionnalité)
- [ ] `fix` (Correction de bug)
- [ ] `refactor` (Refactoring sans changement fonctionnel)
- [ ] `docs` (Documentation / Diagrammes)
- [ ] `test` (Ajout ou correction de tests)
- [ ] `chore` / `ci` (Outillage, CI/CD, config)

## Comment tester
1. Commandes exécutées localement (ex. `make test-all` dans `okoktinent/`)
2. Vérification de la conformité avec `dossier_architecture_infra.pdf` / `cahier_developpement.md`

## Branche cible
- [ ] `develop` (intégration des fonctionnalités / correctifs des squads)
- [ ] `master` (uniquement depuis `release/*`, `hotfix/*` ou jalon validé)

## Checklist avant merge
- [ ] Titre de PR et commits conformes à Conventional Commits
- [ ] Aucun secret, `.env`, clé `.pem` ou token hardcodé
- [ ] Tests unitaires / d'intégration passent localement
- [ ] Migrations Django générées (`makemigrations`) si modification de `models.py`
- [ ] Aucune dépendance croisée entre schémas PostgreSQL (`auth_schema`, `boutique_schema`, etc.)
- [ ] Documentation / schémas PlantUML mis à jour si le contrat d'API change
