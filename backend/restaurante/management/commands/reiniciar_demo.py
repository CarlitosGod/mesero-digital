import uuid

from django.core.management.base import BaseCommand
from django.db import transaction

from restaurante.models import Llamado, Mesa, Pedido


class Command(BaseCommand):
    help = "Deja el demo limpio: borra todos los pedidos y llamados, y las mesas quedan libres."

    def handle(self, *args, **options):
        # Una mesa está ocupada mientras tenga pedidos sin pagar o llamados sin atender,
        # así que al borrarlos todas quedan libres. La carta, las mesas y sus QR no se tocan.
        with transaction.atomic():
            llamados, _ = Llamado.objects.all().delete()
            pedidos = Pedido.objects.count()
            Pedido.objects.all().delete()  # sus platos (ItemPedido) se borran en cascada
            # Cada mesa empieza una visita nueva, como si se hubiera cobrado
            for mesa in Mesa.objects.all():
                mesa.cuenta_actual = uuid.uuid4()
                mesa.save(update_fields=["cuenta_actual"])
        self.stdout.write(self.style.SUCCESS(
            f"Demo reiniciado: {pedidos} pedidos y {llamados} llamados borrados. Todas las mesas quedan libres."
        ))
