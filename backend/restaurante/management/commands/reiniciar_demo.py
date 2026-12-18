from django.core.management.base import BaseCommand
from django.db import transaction

from restaurante.models import Llamado, Pedido


class Command(BaseCommand):
    help = "Deja el demo limpio: borra todos los pedidos y llamados, y las mesas quedan libres."

    def handle(self, *args, **options):
        # Una mesa está ocupada mientras tenga pedidos sin pagar o llamados sin atender,
        # así que al borrarlos todas quedan libres. La carta, las mesas y sus QR no se tocan.
        with transaction.atomic():
            llamados, _ = Llamado.objects.all().delete()
            pedidos = Pedido.objects.count()
            Pedido.objects.all().delete()  # sus platos (ItemPedido) se borran en cascada
        self.stdout.write(self.style.SUCCESS(
            f"Demo reiniciado: {pedidos} pedidos y {llamados} llamados borrados. Todas las mesas quedan libres."
        ))
