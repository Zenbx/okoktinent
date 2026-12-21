# Demande courte — branchement du frontend

**Projet :** OkokTinent  
**Destinataire :** équipe Backend  
**Émetteur :** équipe Frontend  
**Date :** 21 décembre 2026

Nous avons lu `HANDOVER_DEV.md` et le `FRONTEND_GUIDE.md` à jour. Les points suivants sont déjà clairs :

- API : `https://13.61.200.36/api/v1`
- en-tête obligatoire : `X-App-Key`
- Swagger : `https://13.61.200.36/docs`
- Jenkins actuel : `http://16.192.16.233:8080`
- OTP en mode console, paiement en sandbox
- CORS ouvert pour le moment

Il reste seulement ceci.

## À confirmer

1. La clé `Angular-okoktinent` déjà fournie est-elle valide sur `https://13.61.200.36` ?
2. Merci d’envoyer, par canal privé, un compte de test pour chaque rôle : `CLIENT`, `FOURNISSEUR`, `LIVREUR`, `ADMIN`.
3. Pour une inscription de test, comment récupérer le code OTP écrit dans les journaux ?
4. Le catalogue, les créneaux du mardi et du jeudi, et les zones sont-ils déjà créés sur AWS ?
5. Les photos produits sont-elles servies sous `https://13.61.200.36/media/` ?
6. Où le frontend Angular doit-il être hébergé, et quelle URL publique est prévue ?
7. Le compte Jenkins `Jeff` sert-il encore, ou faut-il utiliser un autre compte ?

Dès les points 1 à 4, le frontend peut quitter le mode démo et tester contre l’API réelle.
