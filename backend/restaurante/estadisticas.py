"""Estadísticas de ventas para la pestaña Estadísticas de Gestión.

Todas las fechas se agrupan en la hora de Colombia (America/Bogota), y las ventas cuentan solo
pedidos no cancelados. Los ingresos salen de los platos de cada pedido (cantidad × precio del momento).
"""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import ExtractHour, ExtractIsoWeekDay, TruncDate

from .models import ItemPedido, Pedido

ZONA = ZoneInfo("America/Bogota")
DIAS_SEMANA = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
DIAS_POR_DEFECTO = 30
DIAS_MAXIMOS = 366
CANCELACIONES_RECIENTES = 10

def _subtotal():
    """cantidad × precio del momento. Una expresión nueva en cada consulta: Django las modifica al usarlas."""
    return ExpressionWrapper(F("cantidad") * F("precio_unitario"), output_field=DecimalField(max_digits=12, decimal_places=2))


class RangoInvalido(ValueError):
    """El rango de fechas pedido no sirve; el mensaje se le muestra al usuario."""


def hoy_en_bogota() -> date:
    return datetime.now(ZONA).date()


def leer_rango(desde_txt: str | None, hasta_txt: str | None) -> tuple[date, date]:
    """Convierte ?desde=AAAA-MM-DD&hasta=AAAA-MM-DD en fechas. Por defecto, los últimos 30 días."""

    def leer(texto, nombre):
        try:
            return date.fromisoformat(texto)
        except ValueError:
            raise RangoInvalido(f"La fecha '{nombre}' debe tener el formato AAAA-MM-DD.") from None

    hasta = leer(hasta_txt, "hasta") if hasta_txt else hoy_en_bogota()
    desde = leer(desde_txt, "desde") if desde_txt else hasta - timedelta(days=DIAS_POR_DEFECTO - 1)
    if desde > hasta:
        raise RangoInvalido("La fecha 'desde' no puede ser posterior a 'hasta'.")
    if (hasta - desde).days + 1 > DIAS_MAXIMOS:
        raise RangoInvalido(f"El rango puede tener máximo {DIAS_MAXIMOS} días.")
    return desde, hasta


def _dinero(valor) -> str:
    return f"{(valor or Decimal('0')):.2f}"


def calcular(desde: date, hasta: date) -> dict:
    inicio = datetime.combine(desde, time.min, tzinfo=ZONA)
    fin = datetime.combine(hasta + timedelta(days=1), time.min, tzinfo=ZONA)
    en_rango = Pedido.objects.filter(creado__gte=inicio, creado__lt=fin)
    vendidos = en_rango.exclude(estado=Pedido.Estado.CANCELADO)
    items = ItemPedido.objects.filter(pedido__in=vendidos)

    # --- Por día (todos los días del rango, también los que no tuvieron pedidos) ---
    pedidos_dia = dict(
        vendidos.annotate(dia=TruncDate("creado", tzinfo=ZONA)).values("dia").annotate(n=Count("id")).values_list("dia", "n")
    )
    ingresos_dia = dict(
        items.annotate(dia=TruncDate("pedido__creado", tzinfo=ZONA))
        .values("dia")
        .annotate(total=Sum(_subtotal()))
        .values_list("dia", "total")
    )
    por_dia = []
    dia = desde
    while dia <= hasta:
        por_dia.append({"fecha": dia.isoformat(), "pedidos": pedidos_dia.get(dia, 0), "ingresos": _dinero(ingresos_dia.get(dia))})
        dia += timedelta(days=1)

    # --- Por día de la semana (1 = lunes ... 7 = domingo) ---
    por_semana = dict(
        vendidos.annotate(d=ExtractIsoWeekDay("creado", tzinfo=ZONA)).values("d").annotate(n=Count("id")).values_list("d", "n")
    )
    dia_semana = [{"dia": nombre, "pedidos": por_semana.get(i, 0)} for i, nombre in enumerate(DIAS_SEMANA, start=1)]

    # --- Por hora del día (0 a 23) ---
    por_hora_dict = dict(
        vendidos.annotate(h=ExtractHour("creado", tzinfo=ZONA)).values("h").annotate(n=Count("id")).values_list("h", "n")
    )
    por_hora = [{"hora": h, "pedidos": por_hora_dict.get(h, 0)} for h in range(24)]

    # --- Platos más pedidos ---
    top = (
        items.values("plato_id", "plato__nombre")
        # "unidades" y no "cantidad": con ese nombre la anotación taparía el campo que usa el subtotal
        .annotate(unidades=Sum("cantidad"), ingresos=Sum(_subtotal()))
        .order_by("-unidades", "-ingresos", "plato__nombre")[:10]
    )
    platos = [
        {"plato": t["plato_id"], "nombre": t["plato__nombre"], "cantidad": t["unidades"], "ingresos": _dinero(t["ingresos"])}
        for t in top
    ]

    # --- Resumen ---
    total = items.aggregate(t=Sum(_subtotal()))["t"] or Decimal("0")
    n_pedidos = vendidos.count()
    ticket = (total / n_pedidos) if n_pedidos else Decimal("0")

    # --- Cancelaciones ---
    cancelados = en_rango.filter(estado=Pedido.Estado.CANCELADO).select_related("mesa").order_by("-creado")
    recientes = [
        {
            "id": p.id,
            "mesa_numero": p.mesa.numero,
            "fecha": p.creado.astimezone(ZONA).isoformat(),
            "cancelado_por": p.cancelado_por,
            "motivo": p.motivo_para_cliente,
        }
        for p in cancelados[:CANCELACIONES_RECIENTES]
    ]

    return {
        "desde": desde.isoformat(),
        "hasta": hasta.isoformat(),
        "resumen": {"total": _dinero(total), "pedidos": n_pedidos, "ticket_promedio": _dinero(ticket)},
        "por_dia": por_dia,
        "por_dia_semana": dia_semana,
        "por_hora": por_hora,
        "platos_mas_pedidos": platos,
        "cancelaciones": {"cantidad": cancelados.count(), "recientes": recientes},
    }
