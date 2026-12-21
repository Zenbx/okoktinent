"""Libelle de creneau pour les evenements IA (ex. jeudi-12h)."""
import os
import uuid
from datetime import date, time
from unittest.mock import patch

from rest_framework.test import APITestCase

from delivery.models import CreneauHoraire


@patch.dict(os.environ, {"INTERNAL_SERVICE_TOKEN": "test-s2s-secret"})
class InternalCreneauDetailTests(APITestCase):
    def _get(self, id_creneau, token="test-s2s-secret"):
        return self.client.get(f"/internal/creneaux/{id_creneau}", HTTP_X_INTERNAL_SERVICE_TOKEN=token)

    def test_recurring_and_specific_date_labels(self):
        jeudi = CreneauHoraire.objects.create(jour_semaine=3, heure_debut=time(12, 0), heure_fin=time(14, 0))
        r = self._get(jeudi.id_creneau)
        self.assertEqual((r.status_code, r.data["libelleIa"], r.data["heureDebut"]), (200, "jeudi-12h", "12:00"))
        # Date precise : le jour vient de la date (2026-12-22 est un mardi), heure sur 2 chiffres, minutes ignorees.
        ponctuel = CreneauHoraire.objects.create(date_specifique=date(2026, 12, 22), heure_debut=time(9, 30), heure_fin=time(11, 0), statut_creneau="INACTIF")
        self.assertEqual(self._get(ponctuel.id_creneau).data["libelleIa"], "mardi-09h")

    def test_unknown_slot_and_missing_token(self):
        self.assertEqual(self._get(uuid.uuid4()).status_code, 404)
        cr = CreneauHoraire.objects.create(jour_semaine=1, heure_debut=time(12, 0), heure_fin=time(14, 0))
        self.assertIn(self._get(cr.id_creneau, token="faux").status_code, (401, 403))
