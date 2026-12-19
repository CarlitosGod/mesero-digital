import random
from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from restaurante.estadisticas import ZONA, hoy_en_bogota
from restaurante.models import ItemPedido, Mesa, Pedido, Plato

# Pedidos promedio por día de la semana (lunes = 0). Viernes y sábado son los días fuertes.
PEDIDOS_POR_DIA = [9, 8, 10, 12, 22, 26, 15]
# Peso de cada hora en que abre el restaurante: almuerzo (12-14) y cena (19-21) concentran el movimiento.
PESO_HORA = {11: 3, 12: 10, 13: 12, 14: 7, 15: 2, 16: 1, 17: 2, 18: 4, 19: 9, 20: 11, 21: 7, 22: 2}
PROPORCION_CANCELADOS = 0.06
MOTIVOS_CLIENTE = [
    "Nos tocó irnos antes",
    "Pedí el plato equivocado",
    "Se demoraba mucho",
    "Ya no tenemos hambre",
]


class Command(BaseCommand):
    help = (
        "Crea pedidos falsos pagados de los últimos días para las estadísticas de Gestión. "
        "Se puede correr varias veces: antes borra el historial que creó (no toca los pedidos reales)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--dias", type=int, default=60, help="Cuántos días hacia atrás (60 por defecto).")
        parser.add_argument("--semilla", type=int, default=None, help="Para generar siempre los mismos datos.")

    @transaction.atomic
    def handle(self, *args, **options):
        mesas = list(Mesa.objects.filter(activa=True))
        platos = list(Plato.objects.all())
        if not mesas or not platos:
            raise CommandError("Faltan mesas o platos. Corre primero: python manage.py cargar_demo")

        borrados = Pedido.objects.filter(es_historial=True).count()
        Pedido.objects.filter(es_historial=True).delete()  # sus platos se borran en cascada

        azar = random.Random(options["semilla"])
        horas, pesos = list(PESO_HORA), list(PESO_HORA.values())
        hoy = hoy_en_bogota()

        # 1. Los pedidos con su hora. creado tiene auto_now_add, así que bulk_create le pone "ahora":
        #    la fecha real se le asigna después con bulk_update, que no pasa por auto_now.
        pedidos, fechas = [], []
        for atras in range(options["dias"], 0, -1):
            dia = hoy - timedelta(days=atras)
            cantidad = max(1, round(PEDIDOS_POR_DIA[dia.weekday()] * azar.uniform(0.7, 1.3)))
            for _ in range(cantidad):
                momento = datetime.combine(dia, time(azar.choices(horas, pesos)[0], azar.randrange(60)), tzinfo=ZONA)
                cancelado = azar.random() < PROPORCION_CANCELADOS
                pedido = Pedido(mesa=azar.choice(mesas), estado=Pedido.Estado.ENTREGADO, pagado=True, es_historial=True)
                if cancelado:
                    pedido.estado = Pedido.Estado.CANCELADO
                    if azar.random() < 0.5:
                        pedido.cancelado_por = Pedido.CanceladoPor.CLIENTE
                        pedido.motivo_cancelacion = azar.choice(MOTIVOS_CLIENTE)
                    else:
                        pedido.cancelado_por = Pedido.CanceladoPor.COCINA
                        pedido.motivo_cancelacion = azar.choice(Pedido.MotivoCancelacion.values)
                pedidos.append(pedido)
                fechas.append(momento)

        Pedido.objects.bulk_create(pedidos)
        for pedido, momento in zip(pedidos, fechas):
            pedido.creado = momento
            pedido.actualizado = momento + timedelta(minutes=azar.randint(20, 70))
        Pedido.objects.bulk_update(pedidos, ["creado", "actualizado"], batch_size=500)

        # 2. Los platos de cada pedido, con el precio actual de la carta
        items = []
        for pedido in pedidos:
            for plato in azar.sample(platos, k=min(len(platos), azar.randint(1, 4))):
                items.append(
                    ItemPedido(pedido=pedido, plato=plato, cantidad=azar.choice([1, 1, 1, 2, 2, 3]), precio_unitario=plato.precio)
                )
        ItemPedido.objects.bulk_create(items, batch_size=500)

        cancelados = sum(p.estado == Pedido.Estado.CANCELADO for p in pedidos)
        self.stdout.write(self.style.SUCCESS(
            f"Historial listo: {len(pedidos)} pedidos de los últimos {options['dias']} días "
            f"({cancelados} cancelados). Se borraron {borrados} del historial anterior."
        ))
