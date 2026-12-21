# Conventions des diagrammes par endpoint

Ces diagrammes sont la source de la documentation d'architecture (`dossier_architecture_infra.tex`). Ils sont générés à partir du code : `endpoints.json` liste les 86 opérations publiques des 5 microservices (produit par `extract_endpoints.py` depuis les schémas OpenAPI).

## Fichiers

* Source : `plantuml/<NN_service>/{sequences,activites}/<id>_<methode>_<ressource>_<type>.puml` (le contrôle de la CI compte ces sources et les PNG de `diagrams/`)
* Image : `diagrams/<même nom>.png` (générée par `build.sh`, versionnée)
* `<id>` est l'identifiant de `endpoints.json` (ex. `auth_06`). `<methode>_<ressource>` se déduit du chemin : `/api/v1/auth/login` en `POST` donne `post_auth_login` ; une variable `{id}` devient `id`.
* `<type>` vaut `seq` (séquence technique) ou `act` (activité). Chaque endpoint a exactement les deux.
* Exemple : `auth_06_post_auth_login_seq.puml`. Le nom exact est calculé par `slug()` dans `check_diagrams.py`, qui est la référence.

## Contenu d'une séquence technique

Acteurs, de gauche à droite : l'appelant (Client, Administrateur...), `Nginx` (passerelle), le microservice, puis seulement les composants réellement sollicités par le code : `schema_<service>` (PostgreSQL), `Redis`, un autre service via `/internal`.

* Montrer la vérification de `X-App-Key` par Nginx (`auth_request`) pour les routes concernées, et la vérification du jeton JWT RS256 pour les routes authentifiées.
* Chaque message est un appel réel lu dans la vue et le `services.py` correspondant, avec ses paramètres typés comme dans le style existant (ex. `verifierDelaiRenvoiOtp(tel: String): Boolean`).
* Les cas d'erreur sont des blocs `alt` avec leur code HTTP (401, 403, 404, 409, 422, 429) issus du code, jamais devinés.
* Titre : `Séquence : <MÉTHODE> <chemin> (<intitulé en français>)`.

## Contenu d'un diagramme d'activité

Étapes de validation, règles métier, effets (écriture en base, événement publié), erreurs au format RFC 7807. Texte en français clair.

## Règles

* Aucun code interne (`UC-`, `B-`, `EF-`, `ENF-`) dans les textes. Le contrôle échoue sinon.
* Un comportement qui n'existe pas dans le code n'est pas dessiné. Une fonction non implémentée est signalée par une note `note right : non implémenté`.
* Pas de secret, d'adresse IP ni de valeur réelle.
* Ne jamais modifier un PNG à la main : modifier le `.puml` puis relancer `build.sh`.

## Commandes

```bash
python docs/diagrams/extract_endpoints.py        # régénère endpoints.json depuis le code
PLANTUML_JAR=/chemin/plantuml.jar docs/diagrams/build.sh
python docs/diagrams/check_diagrams.py [service]  # présence des 2 diagrammes par endpoint
```
