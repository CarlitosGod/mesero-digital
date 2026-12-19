import uuid

from django.core.management.base import BaseCommand
from django.db import transaction

from restaurante.models import Llamado, Mesa, Pedido


class Command(BaseCommand):
    help = (
        "Deja el demo limpio: borra los pedidos y llamados abiertos, y las mesas quedan libres. "
        "No toca el historial de generar_historial_demo ni los pedidos ya cobrados."
    )

    def handle(self, *args, **options):
        # Una mesa está ocupada mientras tenga pedidos sin pagar o llamados sin atender,
        # así que al borrarlos todas quedan libres. La carta, las mesas y sus QR no se tocan.
        # Lo ya cobrado (y el historial de demo) se queda: de ahí salen las estadísticas.
        with transaction.atomic():
            llamados, _ = Llamado.objects.filter(atendido=False).delete()
            abiertos = Pedido.objects.filter(pagado=False, es_historial=False)
            pedidos = abiertos.count()
            abiertos.delete()  # sus platos (ItemPedido) se borran en cascada
            # Cada mesa empieza una visita nueva, como si se hubiera cobrado
            for mesa in Mesa.objects.all():
                mesa.cuenta_actual = uuid.uuid4()
                mesa.save(update_fields=["cuenta_actual"])
        self.stdout.write(self.style.SUCCESS(
            f"Demo reiniciado: {pedidos} pedidos y {llamados} llamados abiertos borrados. Todas las mesas quedan libres."
        ))
