-- ==============================================================================
-- OkokTinent v4.1 — Vues PostgreSQL en lecture seule sans PII pour ia_readonly
-- À exécuter après les migrations initiales de Boutique et Livraison.
-- ==============================================================================

CREATE OR REPLACE VIEW schema_ia_ro.vue_ia_catalogue AS
SELECT
    p.id_produit AS id_produit_ref,
    p.nom AS nom_produit,
    m.categorie,
    p.prix_fcfa,
    p.poids_net_g,
    p.allergenes,
    (p.stock_disponible > 0 AND p.statut_publication = 'PUBLIE') AS disponible,
    p.statut_publication,
    COALESCE(STRING_AGG(DISTINCT a.nom, ', ' ORDER BY a.nom), '') AS accompagnements
FROM schema_boutique.produit p
JOIN schema_boutique.menu m ON m.id_menu = p.id_menu
LEFT JOIN schema_boutique.menu_accompagnement ma ON ma.id_menu = m.id_menu
LEFT JOIN schema_boutique.accompagnement a ON a.id_accompagnement = ma.id_accompagnement AND a.actif = TRUE
GROUP BY
    p.id_produit,
    p.nom,
    m.categorie,
    p.prix_fcfa,
    p.poids_net_g,
    p.allergenes,
    p.stock_disponible,
    p.statut_publication;

CREATE OR REPLACE VIEW schema_ia_ro.vue_ia_ventes_anonymes AS
SELECT
    lc.id_ligne_commande AS id_ligne_commande_ref,
    lc.id_produit AS id_produit_ref,
    c.id_creneau_ref,
    c.id_zone_ref,
    lc.quantite,
    lc.sous_total AS montant_ligne_fcfa,
    c.statut_commande,
    c.canal_vente,
    c.date_commande
FROM schema_boutique.ligne_commande lc
JOIN schema_boutique.commande c ON c.id_commande = lc.id_commande;

CREATE OR REPLACE VIEW schema_ia_ro.vue_ia_avis_produits AS
SELECT
    a.id_avis AS id_avis_ref,
    a.id_produit AS id_produit_ref,
    a.note,
    a.commentaire AS commentaire_anonymise,
    a.date_publication
FROM schema_boutique.avis a
WHERE a.statut_moderation = 'APPROUVE';

CREATE OR REPLACE VIEW schema_ia_ro.vue_ia_creneaux_zones AS
SELECT
    cr.id_creneau AS id_creneau_ref,
    z.id_zone AS id_zone_ref,
    z.nom_zone,
    cr.jour_semaine,
    cr.heure_debut,
    cr.heure_fin,
    cr.capacite_max,
    cr.reservations_actuelles
FROM schema_livraison.creneau_horaire cr
CROSS JOIN schema_livraison.zone_livraison z
WHERE cr.statut_creneau = 'ACTIF' AND z.active = TRUE;

-- Permissions strictes : lecture seule uniquement sur ces 4 vues
REVOKE ALL ON ALL TABLES IN SCHEMA schema_ia_ro FROM PUBLIC;
GRANT SELECT ON schema_ia_ro.vue_ia_catalogue TO ia_readonly;
GRANT SELECT ON schema_ia_ro.vue_ia_ventes_anonymes TO ia_readonly;
GRANT SELECT ON schema_ia_ro.vue_ia_avis_produits TO ia_readonly;
GRANT SELECT ON schema_ia_ro.vue_ia_creneaux_zones TO ia_readonly;
