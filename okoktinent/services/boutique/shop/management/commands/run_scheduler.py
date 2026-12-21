"""Boucle des taches periodiques de Boutique (conteneur boutique-scheduler).

- expiration des commandes non payees apres le TTL de 15 min (libere stock et creneau) ;
- nouvelle tentative des appels inter-services rates (outbox).

Plusieurs instances peuvent tourner sans doublon : les lignes sont verrouillees en skip_locked.
"""
from __future__ import annotations

import logging
import signal
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from shop import ia
from shop.services import BoutiqueService

logger = logging.getLogger("okok.boutique.scheduler")


class Command(BaseCommand):
    help = "Expire les commandes non payees et rejoue l'outbox, en boucle."

    def add_arguments(self, parser):
        parser.add_argument("--interval", type=int, default=30, help="Secondes entre deux passages (defaut 30).")
        parser.add_argument("--once", action="store_true", help="Un seul passage puis sortie.")

    def handle(self, *args, **options):
        self._stop = False
        signal.signal(signal.SIGTERM, self._request_stop)
        signal.signal(signal.SIGINT, self._request_stop)
        interval = max(5, options["interval"])
        logger.info("Scheduler Boutique demarre (intervalle %ss).", interval)

        while not self._stop:
            self.run_once()
            if options["once"]:
                break
            for _ in range(interval):
                if self._stop:
                    break
                time.sleep(1)
        logger.info("Scheduler Boutique arrete.")

    def run_once(self) -> None:
        close_old_connections()
        try:
            expirees = BoutiqueService.expire_unpaid_orders()
            rejouees = BoutiqueService.replay_outbox()
            envoyes_ia = ia.push_ia_events()
            if expirees or rejouees or envoyes_ia:
                logger.info(
                    "Commandes expirees : %s, appels rejoues avec succes : %s, evenements envoyes a l'IA : %s",
                    expirees, rejouees, envoyes_ia,
                )
        except Exception:
            # Une erreur (base indisponible...) ne doit pas tuer la boucle : on retente au passage suivant.
            logger.exception("Passage du scheduler Boutique en echec.")
        finally:
            close_old_connections()

    def _request_stop(self, *_):
        self._stop = True
