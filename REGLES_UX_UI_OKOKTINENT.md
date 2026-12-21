# Règles UX, UI et métier — OkokTinent

Document de référence. À relire et à valider **avant** tout nouveau code d’interface.

Statut : **validé**.  
Décisions : cards desk **8 px** ; photos par sélecteur local **et** ajout de fichier.

Ordre prévu après validation :

1. Vérifier ce que le site actuel respecte déjà.
2. Mettre en place ce qui manque.
3. Respecter le backend existant. Si une règle exige une API absente, on le note, on ne l’invente pas.

---

## 0. Demandes déjà posées, à traiter dans la même suite

Ces points font partie du travail, une fois ce fichier validé.

| ID | Demande | Note |
|---|---|---|
| D-01 | Retirer toutes les images Eru Fufu et Kongo Ikok, y compris les versions sans fond. | Photos actuelles à bannir : `eru-fufu*`, `kongo-ikok*`. |
| D-02 | La hero ne doit pas être un simple fond vert. | Il faut une composition de restaurant : plat réel, texte lisible, action claire. |
| D-03 | Nettoyer le code landing, trop empilé. | Une seule structure de hero, styles regroupés, plus de couches successives. |
| D-04 | Arrondir un peu les cards Fournisseur et Admin. | **8 px** sur les cards desk, sans ombre. |
| D-05 | Là où il faut une photo, ne plus demander une URL. | Sélecteur de photos locales **et** ajout de fichier. Le backend stocke toujours `imageUrl` (texte, 255 caractères). L’ajout de fichier passe par `POST /api/v1/medias`, qui renvoie un chemin court. En mode démo, le fichier est compressé et conservé côté navigateur. |
| D-06 | Garder les contraintes visuelles déjà posées. | Pas d’ombre. Boutons à la largeur du texte. Icônes Lucide uniquement. Crème, vert pin. Photos réelles d’okok. Pas de 3D. |

---

## 1. Règles UX

Sources principales : Nielsen Norman Group, Baymard Institute, Laws of UX, GOV.UK.

### 1.1 Les 10 heuristiques de Nielsen

| ID | Règle | Application OkokTinent |
|---|---|---|
| UX-01 | **Visibilité de l’état.** L’utilisateur doit toujours savoir ce qui se passe. | Chargement, panier mis à jour, commande envoyée, paiement en cours, plat publié : un retour immédiat et lisible. |
| UX-02 | **Langage du monde réel.** Pas de jargon interne. | Afficher « En attente », jamais `EN_ATTENTE`. Dire « créneau », « zone », « retrait », « MoMo ». |
| UX-03 | **Contrôle et liberté.** On doit pouvoir revenir, annuler, corriger. | Retour navigateur sûr. Annuler une action. Modifier le panier. Quitter un formulaire sans perdre le fil. |
| UX-04 | **Cohérence.** Même mot, même action, même endroit. | « Commander », « Panier », « Suivre » gardent le même sens partout. |
| UX-05 | **Prévention des erreurs.** Empêcher l’erreur avant le message. | Désactiver un envoi incomplet. Empêcher un double paiement. Confirmer une suppression. |
| UX-06 | **Reconnaître plutôt que se souvenir.** | Prix, stock, créneau, total et photo visibles. Pas besoin de mémoriser une URL ou un code d’état. |
| UX-07 | **Efficacité.** Les habitués vont plus vite, sans bloquer les nouveaux. | Recherche catalogue. Réédition d’un plat déjà commandé si le backend le permet. Raccourcis desk pour Admin / Fournisseur. |
| UX-08 | **Design utile, pas décoratif.** | Chaque bloc sert une décision : choisir, payer, suivre, préparer, livrer. |
| UX-09 | **Erreurs claires.** Dire ce qui s’est passé et quoi faire. | Message en français, près du champ, avec la correction. Pas de code technique. |
| UX-10 | **Aide au bon moment.** | Aide courte dans le contexte : PIN de remise, créneau, zone, paiement espèces. |

### 1.2 Lois d’usage

| ID | Règle | Application |
|---|---|---|
| UX-11 | **Loi de Fitts.** Une cible utile doit être assez grande et proche de l’action. | Boutons principaux faciles à toucher. Quantité + / − assez grands. |
| UX-12 | **Loi de Hick.** Trop de choix ralentit. | Peu d’actions principales par écran. Options secondaires moins visibles. |
| UX-13 | **Loi de Jakob.** Le site doit marcher comme les sites que les gens connaissent déjà. | Panier en haut. Catalogue filtrable. Checkout linéaire. Suivi de commande lisible. |
| UX-14 | **Loi de Miller.** La mémoire de travail est courte. | Grouper les infos. Ne pas afficher 15 filtres d’un coup. |
| UX-15 | **Règle peak-end.** On retient le moment fort et la fin. | Confirmation de commande claire. Suivi rassurant. Erreur de paiement récupérable. |

### 1.3 Parcours commande, d’après Baymard

| ID | Règle | Application |
|---|---|---|
| UX-16 | La page d’accueil doit montrer tout de suite ce qu’on vend. | Okok réel, prix ou accès carte, horaires, action Commander. |
| UX-17 | Les options d’un plat doivent être visibles, pas cachées dans une liste obscure. | Accompagnement et suppléments en choix visibles. |
| UX-18 | Le total doit apparaître **avant** l’ajout au panier. | Prix du plat + options + total, près du bouton Ajouter. |
| UX-19 | Le bouton principal d’ajout doit être unique et évident. | Un seul bouton principal sur la fiche plat. |
| UX-20 | Le panier doit permettre de modifier quantité et options sans tout recommencer. | Éditer une ligne. Pas seulement supprimer. |
| UX-21 | Le checkout doit être linéaire. | Créneau → zone / retrait → paiement → confirmation. Pas de page répétée. |
| UX-22 | La commande visiteur doit rester possible. | Pas de compte obligatoire pour commander. |
| UX-23 | Les frais doivent être visibles avant le paiement. | Prix plats, livraison de zone, promo, total. |
| UX-24 | Le bouton final doit dire l’action réelle. | « Payer », « Confirmer la commande », pas un « Continuer » vague. |
| UX-25 | Après commande, on doit savoir où en est le plat. | Statut en français, créneau, zone, PIN si besoin. |
| UX-26 | Les consignes de remise doivent être visibles. | Retrait campus ou livraison, contact, code PIN. |
| UX-27 | Le bouton Retour ne doit pas vider le panier. | Navigation sûre. |
| UX-28 | Un plat indisponible reste visible, grisé, avec la raison. | Stock 0 ou hors créneau : on le voit, on ne peut pas l’ajouter. |

### 1.4 Formulaires, d’après GOV.UK

| ID | Règle | Application |
|---|---|---|
| UX-29 | Chaque champ a un libellé visible. | Jamais un placeholder à la place du label. |
| UX-30 | On ne vide pas le formulaire après une erreur. | Les saisies restent. |
| UX-31 | L’erreur dit quoi corriger. | « Entre un numéro de téléphone », pas « champ invalide ». |
| UX-32 | On valide à l’envoi, pas à chaque frappe, sauf compteur utile. | Moins d’interruptions. |
| UX-33 | Une photo se choisit, elle ne se tape pas. | Sélecteur local, aperçu, possibilité de changer. |

---

## 2. Règles UI

Sources principales : WCAG 2.2, GOV.UK, Material / usages mobiles, checklists restaurant.

### 2.1 Lisibilité et contraste

| ID | Règle | Application |
|---|---|---|
| UI-01 | Texte courant : contraste minimum 4,5:1. | Texte crème sur vert pin, texte encre sur crème. |
| UI-02 | Grand titre : contraste minimum 3:1. | Titres hero et pages. |
| UI-03 | Un bouton foncé n’a jamais un texte foncé. | Texte clair sur vert, texte vert sur bouton crème. |
| UI-04 | La couleur seule ne porte pas l’info. | Un statut a un mot, pas seulement une pastille. |
| UI-05 | Le texte se lit sans zoomer sur téléphone. | Carte, prix, horaires, boutons. |

### 2.2 Cibles, rythme, structure

| ID | Règle | Application |
|---|---|---|
| UI-06 | Cible tactile au moins 44 × 44 px pour les actions principales. | WCAG AA minimum 24 px ; on vise 44 px sur mobile. |
| UI-07 | Espacement suffisant entre boutons et champs. | Plus de champs collés, surtout Fournisseur et Admin. |
| UI-08 | Les boutons restent à la largeur du texte. | Pas de bouton étiré sur toute la largeur, sauf contrainte mobile justifiée. |
| UI-09 | Hiérarchie claire : un titre, un texte, une action principale. | Pas trois boutons de même poids. |
| UI-10 | Navigation stable. | Header public. Sidebar desk fixe. Contenu qui défile. Déconnexion visible. |
| UI-11 | Cards desk un peu plus arrondies. | Fournisseur et Admin : 8 px. Le reste de l’app peut rester plus net si on le décide. |
| UI-12 | Pas d’ombre. | Élévation par fond, bordure légère, espacement. |
| UI-13 | Pas de bordure noire épaisse. | Bordure légère, alpha faible. |
| UI-14 | Icônes Lucide seulement. | Pas d’emoji, pas d’icône texte. |

### 2.3 États d’interface

| ID | Règle | Application |
|---|---|---|
| UI-15 | Chaque liste a un état chargement. | Squelette ou message, pas une page blanche. |
| UI-16 | Chaque liste a un état vide utile. | Dire quoi faire : « Aucun plat publié. Propose un produit. » |
| UI-17 | Un filtre sans résultat n’est pas un vrai vide. | « Aucun résultat pour ce filtre » + effacer. |
| UI-18 | Une erreur de chargement propose de réessayer. | Message + bouton. |
| UI-19 | Un succès est visible. | Toast ou message de confirmation. |
| UI-20 | Les images ont un texte alternatif. | Nom du plat, pas « image ». |

### 2.4 Formulaires et photos

| ID | Règle | Application |
|---|---|---|
| UI-21 | Label au-dessus du champ. | Fournisseur, Admin, checkout, compte. |
| UI-22 | Photo : sélecteur visuel local et ajout de fichier. | Grille de photos `/photos/…`, bouton pour ajouter un fichier image, aperçu, choix unique. Plus de champ « URL photo ». |
| UI-23 | Le sélecteur montre la photo actuellement enregistrée. | Reconnaissance plutôt que souvenir. |
| UI-24 | Si aucune photo n’est choisie, une photo d’okok par défaut s’affiche. | Jamais Kongo Ikok, jamais Eru Fufu. |

### 2.5 Hero et landing

| ID | Règle | Application |
|---|---|---|
| UI-25 | La première vue dit : quoi, où, quand, comment commander. | Okok campus ENSPY, mardi / jeudi, 12h–14h, Commander. |
| UI-26 | La hero n’est pas un aplat de couleur avec du texte. | Photo réelle de plat, composition, contraste, action. |
| UI-27 | Header transparent seulement tant qu’on est sur la hero. | Ensuite header papier lisible. |
| UI-28 | Pas d’espace vide après le footer. | |
| UI-29 | Téléphone et bureau ont chacun une vraie composition. | Pas une version bureau simplement écrasée. |

---

## 3. Règles métier : ce qu’un site de ce type doit contenir

OkokTinent est à la fois :

- un site de restaurant / commande de repas ;
- une boutique campus avec créneaux ;
- un outil Fournisseur, Livreur et Admin.

Sources : checklists restaurant, Baymard food delivery, parcours déjà présents dans l’app.

### 3.1 Visiteur et client

| ID | Le site doit permettre de… |
|---|---|
| M-01 | Comprendre en quelques secondes qu’on vend de l’okok à l’ENSPY. |
| M-02 | Voir les horaires : mardi et jeudi, 12h–14h. |
| M-03 | Voir les zones : Melen, Mvan, Ngoa-Ekelle, et le retrait campus. |
| M-04 | Ouvrir une carte lisible, avec nom, composition, prix, photo réelle. |
| M-05 | Filtrer ou chercher un plat. |
| M-06 | Ouvrir une fiche plat, choisir accompagnement et suppléments, voir le total. |
| M-07 | Ajouter au panier sans compte. |
| M-08 | Modifier le panier. |
| M-09 | Choisir créneau, mode de remise, zone. |
| M-10 | Payer par MoMo, Orange Money ou espèces, selon le backend. |
| M-11 | Recevoir une confirmation avec le numéro de commande. |
| M-12 | Suivre la commande en langage clair. |
| M-13 | Voir le PIN de remise quand il existe. |
| M-14 | Retrouver ses commandes si l’on a un compte. |
| M-15 | Laisser un avis après une commande livrée, si le backend le permet. |
| M-16 | Voir une promo active, avec sa règle et sa date de fin. |

### 3.2 Contenu obligatoire d’un site de restauration

| ID | Contenu | Où |
|---|---|---|
| M-17 | Nom et promesse du lieu | Accueil, header, footer |
| M-18 | Carte en vrai texte, pas en PDF | Catalogue |
| M-19 | Prix visibles | Catalogue, fiche, panier |
| M-20 | Horaires visibles dès l’accueil | Hero ou bandeau, footer |
| M-21 | Lieu / campus / zones | Accueil, checkout, footer |
| M-22 | Action Commander visible | Header, hero, fiche plat |
| M-23 | Photos de vrais plats d’okok | Accueil, carte, fiche |
| M-24 | Infos de paiement et de remise | Checkout, confirmation, suivi |
| M-25 | Page de suivi accessible | Lien Suivre |

### 3.3 Fournisseur

| ID | Le site doit permettre de… |
|---|---|
| M-26 | Voir le tableau de bord du jour : commandes, stocks, alertes. |
| M-27 | Voir ses produits, prix, stocks, statut de publication. |
| M-28 | Proposer un produit avec photo choisie localement. |
| M-29 | Modifier prix et stock. |
| M-30 | Voir les commandes à préparer. |
| M-31 | Voir les avis reçus. |
| M-32 | Gérer son compte et se déconnecter. |

### 3.4 Livreur

| ID | Le site doit permettre de… |
|---|---|
| M-33 | Voir les courses disponibles. |
| M-34 | Prendre une course et voir l’adresse / zone. |
| M-35 | Voir la course en cours. |
| M-36 | Valider la remise, avec PIN si le backend l’exige. |
| M-37 | Signaler un incident. |
| M-38 | Voir tournée et historique. |

### 3.5 Admin

| ID | Le site doit permettre de… |
|---|---|
| M-39 | Voir les indicateurs utiles, avec des titres lisibles. |
| M-40 | Gérer catalogue, menus, stocks, publication. |
| M-41 | Gérer commandes, livraisons, paiements, ventes. |
| M-42 | Gérer utilisateurs, avis, promos, paramètres, zones, créneaux. |
| M-43 | Choisir une photo de menu ou de plat via le sélecteur local. |
| M-44 | Distinguer liste vide, filtre vide, erreur, chargement. |

### 3.6 Photos autorisées

| ID | Règle |
|---|---|
| M-45 | Les plats montrés sont de vrais plats d’okok. |
| M-46 | Eru Fufu et Kongo Ikok sont exclus, partout. |
| M-47 | Une photo de plat sert à reconnaître le plat, pas à décorer au hasard. |
| M-48 | Les portraits générés, s’ils restent, ne remplacent pas la photo du plat. |

---

## 4. Contraintes backend à respecter

Le frontend ne doit pas inventer d’API.

| ID | Contrainte actuelle | Conséquence UI |
|---|---|---|
| B-01 | `imageUrl` est un texte de 255 caractères. | Photo locale → chemin `/photos/...`. Fichier ajouté → `POST /api/v1/medias` puis chemin `/media/plats/...`. |
| B-02 | Les statuts arrivent en codes (`EN_ATTENTE`, etc.). | L’UI traduit toujours en français. |
| B-03 | Commande visiteur, créneaux, zones, paiements existent déjà. | On s’appuie dessus, on ne crée pas un second flux. |
| B-04 | Rôles : visiteur, client, livreur, fournisseur, admin / superviseur. | Chaque règle métier s’applique au bon rôle. |
| B-05 | Si une règle UX demande une donnée absente, on la marque « bloqué backend ». | On ne simule pas une donnée fausse hors mode démo. |

---

## 5. Ce qui sera vérifié après validation

Pour chaque règle : **déjà fait**, **partiel**, **manquant**, ou **bloqué backend**.

Ordre de contrôle :

1. Landing et hero
2. Catalogue, fiche plat, panier
3. Checkout, paiement, confirmation, suivi
4. Compte client
5. Fournisseur
6. Livreur
7. Admin
8. Photos, cards, formulaires

Ensuite seulement : corrections, en commençant par ce qui casse le parcours de commande.

---

## 6. Sources consultées

- Nielsen Norman Group — [10 Usability Heuristics](https://www.nngroup.com/articles/ten-usability-heuristics/)
- Baymard Institute — [Ecommerce UX best practices](https://baymard.com/blog/ecommerce-ux-best-practices)
- Baymard Institute — [Product page UX](https://baymard.com/research-articles/current-state-ecommerce-product-page-ux)
- Baymard Institute — [Checkout UX](https://baymard.com/blog/checkout-flow-ux-optimization)
- Baymard Institute — [Food delivery and takeout UX](https://baymard.com/research-articles/food-delivery-takeout-launch)
- W3C — [WCAG 2.2](https://www.w3.org/TR/WCAG22/)
- GOV.UK Design System — [Text input](https://design-system.service.gov.uk/components/text-input/), [Error message](https://design-system.service.gov.uk/components/error-message/), [Validation](https://design-system.service.gov.uk/patterns/validation/)
- Laws of UX — [Fitts](https://lawsofux.com/fittss-law/), [Hick](https://lawsofux.com/hicks-law/), [Jakob](https://lawsofux.com/jakobs-law/), [Peak-End](https://lawsofux.com/peak-end-rule/)
- Muntin Digital — [Restaurant website checklist](https://muntin.digital/learn/checklists/restaurant-website-checklist/)
- JWD Web Design — [Restaurant website design](https://jwdwebdesign.com/blog/restaurant-website-design-menu-ux-reservations-local-seo-online-ordering)
- Guides food delivery — [écran par écran](https://www.tithimondal.in/blog/food-delivery-app-ui-ux-design), [inventaire d’écrans](https://www.floow.design/blog/design-a-food-delivery-app-restaurant-ui-kit)

---

## 7. Décisions validées

1. Cards desk : **8 px**.
2. Photos : sélecteur local **et** ajout de fichier.
3. Ensuite : audit, puis corrections.

---

## 8. Audit du site actuel

Légende : **déjà fait** · **partiel** · **manquant** · **bloqué backend**.

### Demandes D-01 à D-06

| ID | État | Constat |
|---|---|---|
| D-01 | manquant | Hero et campus utilisent encore `eru-fufu`. Le plat brun retombe sur `kongo-ikok.jpg`. |
| D-02 | manquant | Hero = fond vert + plats détourés. |
| D-03 | manquant | Styles hero empilés dans `styles.scss`, sélecteur `.hero-stage`. |
| D-04 | manquant | Cards encore à 4 px. |
| D-05 | manquant | Page Proposer : champ « URL photo ». Menus admin sans choix de photo. |
| D-06 | partiel | Pas d’ombre, Lucide, crème / pin. Hero encore trop plate. |

### UX

| ID | État | Constat |
|---|---|---|
| UX-01 | partiel | Toasts et skeletons présents. Plusieurs listes n’ont pas d’erreur + réessayer. |
| UX-02 | déjà fait | Pipe `label` traduit les statuts. |
| UX-03 | partiel | Panier modifiable en quantité. Options d’une ligne non rééditables (`PATCH` panier = quantité seule). |
| UX-04 | déjà fait | Commander, panier, suivre. |
| UX-05 | partiel | Ajout bloqué si stock insuffisant. Catalogue ne grise pas un plat épuisé. |
| UX-06 | partiel | Prix et photos visibles. Photo produit encore demandée en URL. |
| UX-07 | déjà fait | Recherche catalogue. |
| UX-08 | partiel | Landing utile, hero trop décorative / trop plate. |
| UX-09 | partiel | Erreurs en toast. Peu de messages près des champs. |
| UX-10 | partiel | Aide créneau / PIN inégale. PIN non renvoyé par `GET` commande. |
| UX-11 à UX-15 | partiel | Parcours connu, confirmation encore mince. |
| UX-16 | partiel | Accueil dit okok campus, hero ne montre pas assez le plat. |
| UX-17 | déjà fait | Accompagnements et suppléments visibles. |
| UX-18 | déjà fait | Total avant panier sur la fiche. |
| UX-19 | déjà fait | Un bouton Ajouter. |
| UX-20 | partiel | Quantité oui. Options : bloqué par `PATCH` quantité seule. Contournement possible : retirer puis rajouter. |
| UX-21 | déjà fait | Checkout linéaire. |
| UX-22 | déjà fait | Commande visiteur. |
| UX-23 | manquant | Checkout sans récap plats + frais de zone avant paiement. Paiement montre le total trop tard. |
| UX-24 | partiel | Bouton checkout dit « Confirmer », paiement dit « Payer ». |
| UX-25 | déjà fait | Suivi et détail en français. |
| UX-26 | partiel | Mode de remise visible. PIN absent de l’UI client. |
| UX-27 | déjà fait | Panier côté serveur / démo, le retour ne le vide pas. |
| UX-28 | manquant | Stock 0 peu visible sur la carte. |
| UX-29 | déjà fait | Labels visibles. |
| UX-30 | déjà fait | Formulaires gardent les saisies. |
| UX-31 | partiel | Messages backend parfois bruts. |
| UX-32 | déjà fait | Validation à l’envoi. |
| UX-33 | manquant | Photo tapée en URL. |

### UI

| ID | État | Constat |
|---|---|---|
| UI-01 à UI-05 | partiel | Contraste global correct. Hero actuelle : texte crème sur vert, lisible, mais composition pauvre. |
| UI-06 à UI-10 | partiel | Sidebar desk fixe, déconnexion présente. Quelques champs encore serrés. |
| UI-11 | manquant | Cards desk à 4 px. |
| UI-12 à UI-14 | déjà fait | Pas d’ombre, Lucide. |
| UI-15 | déjà fait | Skeletons sur les listes principales. |
| UI-16 | partiel | Panier vide utile. Catalogue vide trop générique. Produits fournisseur sans vide. |
| UI-17 | manquant | Filtre catalogue sans résultat = même message que vide. |
| UI-18 | manquant | Peu de boutons Réessayer. |
| UI-19 | déjà fait | Toasts. |
| UI-20 | déjà fait | `alt` = nom du plat. |
| UI-21 | déjà fait | Labels au-dessus. |
| UI-22 à UI-24 | manquant | Pas de sélecteur photo. Défaut brun = Kongo Ikok. |
| UI-25 | déjà fait | Horaires, campus, commander. |
| UI-26 | manquant | Hero verte. |
| UI-27 | déjà fait | Header transparent sur la hero. |
| UI-28 | déjà fait | Footer collé. |
| UI-29 | partiel | Hero mobile = même composition réduite. |

### Métier

| ID | État | Constat |
|---|---|---|
| M-01 à M-14 | déjà fait / partiel | Parcours visiteur complet. Checkout sans détail des frais. PIN client bloqué backend. |
| M-15 | déjà fait | Avis après livraison. |
| M-16 | déjà fait | Promo sur l’accueil si active. |
| M-17 à M-25 | déjà fait | Carte HTML, prix, horaires, zones, photos. |
| M-26 à M-32 | partiel | Desk fournisseur présent. Photo en URL. Cards trop carrées. |
| M-33 à M-38 | déjà fait | Pages livreur présentes. |
| M-39 à M-42 | déjà fait | Pages admin présentes. |
| M-43 | manquant | Pas de sélecteur photo admin. |
| M-44 | partiel | KPI lisibles. Vides / erreurs incomplets. |
| M-45 | partiel | Vraies photos d’okok, plus Eru Fufu et Kongo. |
| M-46 | manquant | Encore utilisées. |
| M-47 | partiel | Photos catalogue OK. Hero trop détourée. |
| M-48 | déjà fait | Portraits en soutien, plats en photo réelle. |

### Bloqué backend, à ne pas inventer

- PIN de remise : hashé, envoyé par notification, absent de `GET /commandes/{id}`.
- Réédition accompagnement / suppléments d’une ligne : `PATCH` panier ne prend que `quantite`.
- Upload fichier : absent aujourd’hui. À ajouter (`POST /medias`) pour tenir la décision « ajout de fichier », sans changer le champ `imageUrl`.

---

## 9. Après corrections

| ID | État |
|---|---|
| D-01 | fait — Eru Fufu et Kongo Ikok retirés |
| D-02 | fait — hero photo pleine, plus d’aplat vert |
| D-03 | fait — une structure `.hero` |
| D-04 | fait — cards desk à 8 px |
| D-05 | fait — sélecteur local + ajout de fichier |
| UX-23 | fait — récap checkout avant paiement |
| UX-28 / UI-17 | fait — épuisé visible, filtre vide distinct |
| M-46 | fait |
| UX-20 options panier | encore partiel — `PATCH` quantité seule |
| M-13 PIN client | encore bloqué backend |
