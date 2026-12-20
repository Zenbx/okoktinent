# Guide complet de Déploiement sur AWS Elastic Beanstalk — OkokTinent

Ce guide vous permet de déployer **toute l'infrastructure OkokTinent en une seule fois** (PostgreSQL 16 + 2 Redis 7 + 5 microservices Django + Celery + Nginx) sur **AWS Elastic Beanstalk**, puis de la tester immédiatement.

---

## 1. Ce qui est déjà automatisé pour vous dans le dépôt

Tout est prêt dans [okoktinent/](okoktinent/) :
* Un fichier [docker-compose.yml](okoktinent/docker-compose.yml) adapté pour écouter sur le **port `80`** (redirection HTTPS + santé `/healthz`) et le **port `443` (HTTPS TLS 1.2/1.3)** sur AWS, tout en restant sur `8080`/`8443` sur votre PC.
* Un script Nginx d'entrée ([entrypoint.sh](okoktinent/infra/nginx/entrypoint.sh)) qui génère un certificat TLS auto-signé au premier démarrage (`TLS_MODE=selfsigned`), configure **CORS** pour toute IP frontend, et vérifie la clé applicative **`X-App-Key`** via `auth_request`.
* Un script `predeploy` ([01_prepare_env_and_keys.sh](okoktinent/.platform/hooks/predeploy/01_prepare_env_and_keys.sh)) qui **génère tout seul** sur l'EC2 les secrets `.env`, les clés JWT RS256, le compte `ADMIN` initial (`SEED_ADMIN_PASSWORD`) et la clé applicative initiale (`BOOTSTRAP_APP_KEY`).
* Un script `postdeploy` ([01_migrate_and_views.sh](okoktinent/.platform/hooks/postdeploy/01_migrate_and_views.sh)) qui lance les migrations Django, exécute `seed_admin` et `seed_bootstrap_app_key`, puis crée les 4 vues PostgreSQL de l'IA.
* Une configuration [.ebextensions/](okoktinent/.ebextensions/) qui ajoute **2 Go de swap**, règle le disque racine à **30 Go (`gp3`)** et ouvre le **port TCP `443`** dans le Security Group EC2 ([03_https_security_group.config](okoktinent/.ebextensions/03_https_security_group.config)).

---

## 2. Préparation sur AWS (à faire une seule fois)

### Étape A — Créer un compte AWS
1. Créez un compte sur [aws.amazon.com](https://aws.amazon.com) (une carte bancaire est demandée pour valider le compte).
2. Connectez-vous à la console AWS, cliquez sur votre nom en haut à droite → **Security credentials** → activez le **MFA** (double authentification).

### Étape B — Créer vos identifiants de déploiement (uniquement utile si vous utilisez GitHub Actions ou le terminal)
> *Astuce : si vous passez uniquement par la console Web AWS (upload du fichier `.zip` à la main), vous pouvez sauter l'étape B.*

1. Dans la barre de recherche AWS en haut, tapez **`IAM`** et ouvrez le service **IAM**.
2. À gauche, cliquez sur **Users** → **Create user**, nommez-le `okoktinent-deployer` → **Next**.
3. Choisissez **Attach policies directly**, cochez **`AdministratorAccess-AWSElasticBeanstalk`** (ou `AWSElasticBeanstalkFullAccess` + `AmazonS3FullAccess`), puis **Next** → **Create user**.
4. Ouvrez l'utilisateur `okoktinent-deployer` → onglet **Security credentials** → **Create access key** → choisissez **Command Line Interface (CLI)** → validez.
5. Copiez et gardez précieusement :
   * **`AWS_ACCESS_KEY_ID`** (commence par `AKIA...`)
   * **`AWS_SECRET_ACCESS_KEY`** (affiché une seule fois)
6. Notez votre région AWS (ex. **`eu-west-3`** pour Paris — visible en haut à droite dans la console).

---

### Étape C — Créer les 2 "permissions internes" (Rôles IAM) nécessaires à Elastic Beanstalk

**Pourquoi cette étape ?** Elastic Beanstalk a besoin de deux autorisations internes AWS distinctes :
1. **Le rôle de service (`aws-elasticbeanstalk-service-role`)** : permet au panneau de contrôle Elastic Beanstalk de créer la machine EC2 et surveiller sa santé. *(Bonne nouvelle : l'assistant Elastic Beanstalk peut le créer tout seul en 1 clic !)*
2. **Le profil d'instance EC2 (`aws-elasticbeanstalk-ec2-role`)** : donne à la machine virtuelle EC2 qui héberge vos conteneurs Docker le droit de télécharger votre `.zip` et d'envoyer ses logs à AWS. *(Sur un compte AWS tout neuf, ce rôle n'existe pas encore — il faut le créer une seule fois dans IAM comme ci-dessous.)*

#### Comment créer `aws-elasticbeanstalk-ec2-role` pas à pas (2 minutes) :
1. Dans la barre de recherche AWS en haut, ouvrez **IAM**.
2. Dans le menu de gauche, cliquez sur **Roles** → bouton orange **Create role**.
3. **Étape 1 (Select trusted entity)** :
   * Type : **AWS service**
   * Use case / Service : sélectionnez **EC2** (le premier choix en haut) → cliquez **Next**.
4. **Étape 2 (Add permissions)** :
   * Dans la barre de recherche des permissions, cochez une par une ces **3 cases exactes** :
     1. `AWSElasticBeanstalkWebTier`
     2. `AWSElasticBeanstalkWorkerTier`
     3. `AWSElasticBeanstalkMulticontainerDocker`
   * Cliquez **Next**.
5. **Étape 3 (Name, review, and create)** :
   * **Role name** : tapez exactement `aws-elasticbeanstalk-ec2-role`
   * Cliquez **Create role**.

C'est terminé pour les rôles IAM ! Vous n'aurez plus jamais à refaire l'étape C.

---

## 3. Faut-il configurer des variables d'environnement ?

> **Pour déployer et tester : NON, vous n'avez rien à saisir !**
> Lorsque le serveur démarre, notre script automatique `01_prepare_env_and_keys.sh` détecte l'absence de variables et **crée tout seul** :
> * tous les mots de passe aléatoires PostgreSQL, Redis et Django,
> * les clés de chiffrement JWT RSA 2048,
> * `PAYMENT_MODE=SANDBOX` (paiements simulés sans vrai débit FCFA),
> * `SMS_PROVIDER=CONSOLE` (les codes OTP s'affichent dans les logs Docker sans payer d'opérateur SMS).

*(Si plus tard vous voulez brancher de vrais comptes MTN MoMo, Orange Money ou un fournisseur SMS payant, reportez-vous à l'[Annexe — Liste des variables optionnelles](#annexe--référence-des-variables-denvironnement) en bas de page.)*

---

## 4. Déployer toute l'infra en une fois (Méthode simple par Console Web AWS)

### Étape 1 — Fabriquer le fichier `.zip` sur votre ordinateur
Ouvrez un terminal dans le dossier du projet et lancez :
```bash
cd /home/mayega/Documents/ecommerce/okoktinent
make package-eb
```
Cette commande fabrique un fichier propre : **`okoktinent/okoktinent-eb-bundle.zip`** (~150 Ko).

### Étape 2 — Envoyer ce `.zip` sur Elastic Beanstalk
1. Dans la console AWS (barre de recherche en haut), tapez **`Elastic Beanstalk`** et ouvrez le service.
2. Cliquez sur **Create application** :
   * **Step 1 — Configure environment** :
     * *Environment tier* : laissez **Web server environment**.
     * *Application name* : tapez `okoktinent`
     * *Environment name* : laissez `Okoktinent-env` (ou tapez `okoktinent-test`).
     * *Platform* → **Platform** : choisissez **Docker** → **Platform branch** : **`Docker running on 64bit Amazon Linux 2023`**.
     * *Application code* : cochez **Upload your code**, mettez *Version label* = `v1` → **Choose file** → sélectionnez **`okoktinent/okoktinent-eb-bundle.zip`**.
     * *Presets* : cochez **Single instance (free tier eligible)** *(idéal pour tester : 1 seule machine EC2, sans Load Balancer payant en plus)*.
     * Cliquez **Next**.
   * **Step 2 — Configure service access** *(c'est ici que sert votre rôle de l'Étape C)* :
     * *Service role* : laissez l'option par défaut (*"Your environment will automatically be given permission to access other services"*) **sans** cliquer sur `customize` — **à condition de décocher *Managed platform updates* à l'Étape 5** (sinon cliquez `customize` → *Create and use new service role*).
     * *EC2 key pair* : laissez vide (ou choisissez une clé SSH si vous en avez déjà une).
     * *EC2 instance profile* : dans le menu déroulant, sélectionnez **`aws-elasticbeanstalk-ec2-role`** que vous venez de créer à l'étape C.
     * Cliquez **Next**.
   * **Step 3 — Set up networking, database, and tags** :
     * Ne créez **PAS** de base de données RDS ici (PostgreSQL 16 est déjà dans notre `docker-compose.yml`). Cliquez **Next**.
   * **Step 4 — Configure instance traffic and scaling** :
     * Descendez jusqu'à **Instance types** :
       * **Si votre compte AWS est récent ("Free Plan")** : choisissez **`m7i-flex.large`** (2 vCPU, 8 Go RAM) ou **`c7i-flex.large`** (2 vCPU, 4 Go RAM) — les deux portent la mention *Free tier eligible* dans le nouveau AWS Free Plan. Sinon, utilisez **`t3.small`** (2 Go RAM + 2 Go de swap configurés automatiquement). *(Retirez `t3.micro` : 1 Go RAM est trop juste pour lancer les 10 conteneurs Docker).*
       * **Si votre compte est en Paid Plan (ou hors blocage Free Tier)** : **`t3.medium`** (2 vCPU, 4 Go RAM) fonctionne très bien aussi.
     * *Root volume* : sélectionnez **General Purpose 3 (SSD)** / **`30 GB`**.
     * Cliquez **Next**.
   * **Step 5 — Configure updates, monitoring, and logging** :
     * **Managed platform updates** : **décochez** la case **Activated** *(obligatoire si vous avez laissé le Service role par défaut à l'Étape 2, sinon AWS bloque avec l'erreur `AWSServiceRoleForElasticBeanstalk`)*.
     * *Environment properties* : rien à ajouter pour tester (tout est auto-généré).
     * Cliquez **Next**, puis **Step 6 — Submit** !

### Étape 3 — Attendre la mise en ligne (5 à 8 minutes)
AWS crée la machine EC2, construit les images Docker, démarre les 10 conteneurs, lance les migrations Django et crée les vues PostgreSQL IA automatiquement.
Quand le voyant passe à **Health: Ok (vert)**, cliquez sur l'URL **Domain** affichée en haut (ex. `http://okoktinent-test.eba-xxxxxxx.eu-west-3.elasticbeanstalk.com`). Vous verrez :
```json
{"service":"okoktinent-api-gateway","version":"v1","status":"ready"}
```

---

## 5. Tester l'infrastructure HTTPS, Swagger et créer la Clé d'Application

### 1. Récupérer vos identifiants Admin & `BOOTSTRAP_APP_KEY` (affichés une seule fois au 1er déploiement)
Dans la console AWS Elastic Beanstalk :
* Menu gauche **Logs → Request Logs → Last 100 Lines** (ou via CLI / SSH dans `/var/log/eb-engine.log`).
* Cherchez le bloc `===== SEED CREDENTIALS (keep these - shown only once) =====` contenant :
  * `SEED_ADMIN_TELEPHONE` (`+237600000000`)
  * `SEED_ADMIN_PASSWORD`
  * `BOOTSTRAP_APP_KEY` (`ok_app_...`)

### 2. Générer la vraie clé Frontend sur Swagger (`/docs`)
1. Ouvrez `https://<VOTRE_URL_EB>/docs` *(acceptez l'avertissement de certificat auto-signé lors des tests ; `/healthz` reste accessible sur HTTP `:80`)*.
2. Cliquez sur **Authorize** et renseignez `AppKeyAuth` = `<BOOTSTRAP_APP_KEY>`.
3. Exécutez `POST /api/v1/auth/login` avec `SEED_ADMIN_TELEPHONE` et `SEED_ADMIN_PASSWORD`, puis copiez `accessToken` dans **Authorize → `BearerAuth`**.
4. Exécutez `POST /api/v1/admin/app-keys` avec `{"nom": "front-angular"}` : copiez la clé retournée **une seule fois** et transmettez-la à l'équipe Frontend.
5. Révoquez la clé temporaire `bootstrap` via `GET /api/v1/admin/app-keys` puis `DELETE /api/v1/admin/app-keys/{id_bootstrap}`.

### 3. Test automatique de bout en bout (`smoke_test.sh`)
Depuis votre terminal (passez votre `X-App-Key` en 2e argument pour tester aussi les routes protégées) :
```bash
cd /home/mayega/Documents/ecommerce/okoktinent
./infra/scripts/smoke_test.sh https://<VOTRE_URL_EB> <VOTRE_X_APP_KEY>
```
Le script teste : `/healthz`, `/`, Swagger `/docs` + les 5 schémas OpenAPI, le preflight CORS `OPTIONS -> 204`, le blocage `401 RFC 7807` sans `X-App-Key`, l'exemption webhooks, et les endpoints catalogue/inscription avec `X-App-Key`.

### 4. Passer en certificat HTTPS officiel en Production (avec un nom de domaine)
* **Option AWS ALB + ACM (recommandée)** : liez votre nom de domaine (ex. `api.okoktinent.cm`) en CNAME vers l'ALB, demandez un certificat public gratuit dans **AWS Certificate Manager (ACM)** sur l'écouteur `443` de l'ALB, et définissez `TLS_MODE=alb` et `CORS_ALLOW_ORIGIN=https://votre-frontend.com` dans Elastic Beanstalk.
* **Option Let's Encrypt / Certbot sur Single Instance** : pointez votre domaine vers l'IP EC2, montez `/etc/letsencrypt` vers `/etc/nginx/certs` et passez `TLS_MODE=certbot`.

### 5. Voir les codes OTP SMS dans les logs (`SMS_PROVIDER=CONSOLE`)
Les codes OTP d'inscription s'affichent dans les logs Docker (`Logs → Request Logs → Last 100 Lines`).

---

## 6. Automatiser les prochains déploiements avec GitHub Actions (optionnel)

Une fois l'environnement créé (Section 4), vous pouvez automatiser les redéploiements futurs grâce au workflow [.github/workflows/deploy-eb.yml](.github/workflows/deploy-eb.yml) :
1. Sur GitHub : **Settings → Secrets and variables → Actions → New repository secret**.
2. Ajoutez ces **5 secrets** (avec les clés de l'Étape B) :
   * `AWS_ACCESS_KEY_ID`
   * `AWS_SECRET_ACCESS_KEY`
   * `AWS_REGION` (ex. `eu-west-3`)
   * `EB_APP_NAME` (`okoktinent`)
   * `EB_ENV_NAME` (le nom exact de votre environnement, ex. `Okoktinent-env`)
3. Allez dans l'onglet **Actions** de GitHub → **Deploy Okoktinent to AWS Elastic Beanstalk** → **Run workflow**.

---

## 7. Stopper les frais AWS après vos tests

* Une instance de test en *Single instance* consomme soit vos crédits d'essai (Free Plan), soit environ **0,02 à 0,09 $/heure** selon le type choisi tant qu'elle tourne.
* Quand vos tests sont finis : dans la console Elastic Beanstalk, cliquez sur **Actions → Terminate environment**. La machine est supprimée et la facturation s'arrête immédiatement (vous pourrez recréer l'environnement plus tard avec le même `.zip`).

---

## Annexe — Référence des variables d'environnement (avancé / production)

Toutes ces variables sont **auto-générées si absentes** lors du premier déploiement. Pour passer en production réelle (MTN MoMo / Orange Money réel + SMS réel), surchargez-les dans **Elastic Beanstalk → Configuration → Updates, monitoring, and logging → Environment properties** :

| Variable | Valeur par défaut sur EB | Où l'obtenir en production réelle |
|---|---|---|
| `NGINX_HOST_PORT` / `NGINX_HTTPS_PORT` | `80` / `443` | Toujours `80` / `443` sur Elastic Beanstalk (`8080` / `8443` en local) |
| `HTTPS_ENABLED` / `TLS_MODE` | `true` / `selfsigned` | Passer `TLS_MODE=alb` avec ALB+ACM ou `certbot` avec domaine Let's Encrypt |
| `CORS_ALLOW_ORIGIN` | `*` | En prod stricte, fixer l'URL du frontend (ex. `https://app.okoktinent.cm`) |
| `APP_KEY_PEPPER`, `BOOTSTRAP_APP_KEY`, `SEED_ADMIN_PASSWORD` | Auto-générés au 1er déploiement | Affichés une seule fois dans `eb-engine.log` lors du premier boot |
| `SEED_ADMIN_TELEPHONE` | `+237600000000` | Numéro de l'administrateur initial seedé par `manage.py seed_admin` |
| `APP_KEY_REQUIRED_ON_LOGIN` | `true` | Mettre `false` uniquement si `/auth/login` doit rester ouvert sans `X-App-Key` |
| `DJANGO_ENV` | `production` | Toujours `production` |
| `DJANGO_ALLOWED_HOSTS` | `.elasticbeanstalk.com,.elb.amazonaws.com,...` | Ajouter votre domaine personnalisé (ex. `api.okoktinent.cm`) |
| `POSTGRES_PASSWORD`, `SVC_*_DB_PASS`, `REDIS_*_PASSWORD`, `DJANGO_SECRET_KEY_*`, `INTERNAL_SERVICE_TOKEN` | Aléatoire 48 car. (`secrets.token_hex(24)`) | Optionnel : `openssl rand -hex 24` dans un terminal |
| `PAYMENT_MODE` | `SANDBOX` | Passer à `LIVE` après validation opérateurs |
| `MOMO_WEBHOOK_SECRET` | Aléatoire (test) | Portail développeur **MTN MoMo API** (clé HMAC webhook) |
| `OM_WEBHOOK_SECRET` | Aléatoire (test) | Portail développeur **Orange Money API** (clé HMAC webhook) |
| `SMS_PROVIDER` | `CONSOLE` | Nom de votre passerelle SMS (ex. `TWILIO`, `NEXAH`) |
| `SMS_API_KEY` | *(vide)* | Fournie par votre compte Twilio / Africa's Talking / Nexah |
