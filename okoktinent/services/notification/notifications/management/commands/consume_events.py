from django.core.management.base import BaseCommand

from notifications.services import consume_events_stream


class Command(BaseCommand):
    help = "Consume domain events from Redis Stream events:notification into Notification + Celery."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Process one batch and exit.")
        parser.add_argument("--inline", action="store_true", help="Process events inline instead of Celery .delay().")

    def handle(self, *args, **options):
        once = options["once"]
        dispatch_celery = not options["inline"]
        if once:
            count = consume_events_stream(dispatch_celery=dispatch_celery)
            self.stdout.write(self.style.SUCCESS(f"Processed {count} event(s)."))
            return
        self.stdout.write("Listening to Redis stream events:notification...")
        while True:
            # Attente bloquante plus courte que socket_timeout du client Redis (1,5 s, settings_helper),
            # sinon redis-py coupe la lecture et la commande s'arrete sur TimeoutError.
            consume_events_stream(block_ms=1000, dispatch_celery=dispatch_celery)
