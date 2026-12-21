"""Commande consume_events : l'attente Redis doit rester sous le socket_timeout du client (module separe)."""
from unittest.mock import patch

from django.core.management import call_command
from django.test import SimpleTestCase


class _Arret(Exception):
    pass


class ConsumeEventsTests(SimpleTestCase):
    @patch("notifications.management.commands.consume_events.consume_events_stream", side_effect=_Arret)
    def test_attente_plus_courte_que_le_timeout_redis(self, mock_stream):
        with self.assertRaises(_Arret):
            call_command("consume_events", "--inline")
        block_ms = mock_stream.call_args.kwargs["block_ms"]
        # build_redis_client fixe socket_timeout=1,5 s (okok_common/settings_helper.py).
        self.assertLess(block_ms, 1500)
        self.assertGreater(block_ms, 0)
