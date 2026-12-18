import qrcode
import qrcode.image.svg
from django.conf import settings
from django.db.models import Prefetch
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response
from rest_framework.mixins import ListModelMixin, UpdateModelMixin
from rest_framework.viewsets import GenericViewSet, ReadOnlyModelViewSet

from .models import Categoria, Llamado, Mesa, Pedido, Plato
from .serializers import (
    CategoriaSerializer,
    LlamadoSerializer,
    MesaSerializer,
    PedidoNuevoSerializer,
    PedidoSerializer,
    PlatoStaffSerializer,
)

# ---------------------------------------------------------------------------
# Vistas públicas: las usa el cliente desde el celular después de escanear el QR
# ---------------------------------------------------------------------------


def _mesa_activa(token):
    return get_object_or_404(Mesa, token=token, activa=True)


def _pedidos_con_items():
    return Pedido.objects.select_related("mesa").prefetch_related("items__plato")


@api_view(["GET"])
@permission_classes([AllowAny])
def menu(request):
    categorias = Categoria.objects.prefetch_related(
        Prefetch("platos", queryset=Plato.objects.order_by("nombre"))
    )
    data = [c for c in CategoriaSerializer(categorias, many=True).data if c["platos"]]
    return Response(data)


@api_view(["GET"])
@permission_classes([AllowAny])
def mesa_detalle(request, token):
    return Response(MesaSerializer(_mesa_activa(token)).data)


@api_view(["GET", "POST"])
@permission_classes([AllowAny])
def mesa_pedidos(request, token):
    mesa = _mesa_activa(token)

    if request.method == "POST":
        serializer = PedidoNuevoSerializer(data=request.data, context={"mesa": mesa})
        serializer.is_valid(raise_exception=True)
        pedido = serializer.save()
        pedido = _pedidos_con_items().get(pk=pedido.pk)
        return Response(PedidoSerializer(pedido).data, status=status.HTTP_201_CREATED)

    # La "cuenta abierta" de la mesa: todo lo que no se ha pagado. Los cancelados se muestran
    # (para que el cliente sepa qué pasó y por qué) pero no suman al total.
    pedidos = _pedidos_con_items().filter(mesa=mesa, pagado=False)
    data = PedidoSerializer(pedidos, many=True).data
    total = sum(p.total for p in pedidos if p.estado != Pedido.Estado.CANCELADO)
    # Llamados que el personal aún no atiende: el cliente los usa para saber si su aviso sigue en pie.
    llamados = sorted(set(mesa.llamados.filter(atendido=False).values_list("tipo", flat=True)))
    return Response({"pedidos": data, "total": f"{total:.2f}", "llamados_pendientes": llamados})


@api_view(["POST"])
@permission_classes([AllowAny])
def mesa_llamar(request, token):
    mesa = _mesa_activa(token)
    tipo = request.data.get("tipo")
    if tipo not in Llamado.Tipo.values:
        return Response({"tipo": "Debe ser 'mesero' o 'cuenta'."}, status=status.HTTP_400_BAD_REQUEST)

    # Si ya hay un llamado igual sin atender no se crea otro (evita que el cliente lo spamee).
    llamado, creado = Llamado.objects.get_or_create(mesa=mesa, tipo=tipo, atendido=False)
    return Response(
        LlamadoSerializer(llamado).data,
        status=status.HTTP_201_CREATED if creado else status.HTTP_200_OK,
    )


def mesa_qr(request, token):
    """Imagen SVG del QR que lleva a la página de la mesa en el frontend."""
    mesa = _mesa_activa(token)
    base = settings.FRONTEND_URL or request.build_absolute_uri("/").rstrip("/")
    url = f"{base}/mesa/{mesa.token}"
    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=12)
    return HttpResponse(img.to_string(), content_type="image/svg+xml")


# ---------------------------------------------------------------------------
# Vistas del personal (cocina, meseros, caja). Requieren usuario staff con token.
# ---------------------------------------------------------------------------


class PedidoStaffViewSet(ReadOnlyModelViewSet):
    serializer_class = PedidoSerializer
    permission_classes = [IsAdminUser]

    def get_queryset(self):
        qs = _pedidos_con_items()
        # ?activos=1 -> lo que la cocina todavía tiene que mover
        if self.request.query_params.get("activos"):
            qs = qs.filter(
                estado__in=[Pedido.Estado.RECIBIDO, Pedido.Estado.EN_PREPARACION, Pedido.Estado.LISTO]
            )
        return qs

    @action(detail=True, methods=["post"])
    def avanzar(self, request, pk=None):
        pedido = self.get_object()
        siguiente = pedido.siguiente_estado()
        if siguiente is None:
            return Response({"detail": "Este pedido ya no puede avanzar."}, status=status.HTTP_400_BAD_REQUEST)
        pedido.estado = siguiente
        pedido.save(update_fields=["estado", "actualizado"])
        return Response(PedidoSerializer(pedido).data)

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        pedido = self.get_object()
        if pedido.estado in (Pedido.Estado.ENTREGADO, Pedido.Estado.CANCELADO):
            return Response({"detail": "Este pedido ya no se puede cancelar."}, status=status.HTTP_400_BAD_REQUEST)
        motivo = request.data.get("motivo")
        if motivo not in Pedido.MotivoCancelacion.values:
            return Response({"motivo": "Elige por qué se cancela el pedido."}, status=status.HTTP_400_BAD_REQUEST)
        pedido.estado = Pedido.Estado.CANCELADO
        pedido.motivo_cancelacion = motivo
        pedido.save(update_fields=["estado", "motivo_cancelacion", "actualizado"])
        return Response(PedidoSerializer(pedido).data)


class PlatoStaffViewSet(ListModelMixin, UpdateModelMixin, GenericViewSet):
    """La cocina marca platos como agotados (por falta de ingredientes) o los vuelve a ofrecer.

    GET   /staff/platos/      -> todos los platos, también los agotados
    PATCH /staff/platos/<id>/ -> {"disponible": false}
    """

    serializer_class = PlatoStaffSerializer
    permission_classes = [IsAdminUser]
    queryset = Plato.objects.select_related("categoria")
    http_method_names = ["get", "patch"]


class LlamadoStaffViewSet(ReadOnlyModelViewSet):
    serializer_class = LlamadoSerializer
    permission_classes = [IsAdminUser]

    def get_queryset(self):
        return Llamado.objects.select_related("mesa").filter(atendido=False)

    @action(detail=True, methods=["post"])
    def atender(self, request, pk=None):
        llamado = self.get_object()
        llamado.atendido = True
        llamado.save(update_fields=["atendido"])
        return Response(LlamadoSerializer(llamado).data)


class MesaStaffViewSet(ReadOnlyModelViewSet):
    """Resumen de cada mesa para la vista de meseros / caja."""

    permission_classes = [IsAdminUser]
    queryset = Mesa.objects.filter(activa=True)

    def list(self, request):
        pedidos_abiertos = _pedidos_con_items().filter(pagado=False).exclude(estado=Pedido.Estado.CANCELADO)
        llamados = Llamado.objects.filter(atendido=False)
        resultado = []
        for mesa in self.get_queryset():
            pedidos = [p for p in pedidos_abiertos if p.mesa_id == mesa.id]
            resultado.append({
                **MesaSerializer(mesa).data,
                "pedidos_abiertos": len(pedidos),
                "total": f"{sum(p.total for p in pedidos):.2f}",
                "llamados": [l.tipo for l in llamados if l.mesa_id == mesa.id],
            })
        return Response(resultado)

    @action(detail=True, methods=["post"])
    def cerrar(self, request, pk=None):
        """Cobra la mesa: marca sus pedidos como pagados y atiende los llamados pendientes."""
        mesa = self.get_object()
        pendientes = mesa.pedidos.filter(
            pagado=False, estado__in=[Pedido.Estado.RECIBIDO, Pedido.Estado.EN_PREPARACION, Pedido.Estado.LISTO]
        )
        if pendientes.exists():
            return Response(
                {"detail": "Hay pedidos sin entregar. Entrégalos o cancélalos antes de cobrar."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        pagados = mesa.pedidos.filter(pagado=False, estado=Pedido.Estado.ENTREGADO).update(pagado=True)
        # Los cancelados se cierran con la cuenta para que no le aparezcan al siguiente cliente.
        mesa.pedidos.filter(pagado=False, estado=Pedido.Estado.CANCELADO).update(pagado=True)
        mesa.llamados.filter(atendido=False).update(atendido=True)
        return Response({"pedidos_pagados": pagados})


@api_view(["GET"])
@permission_classes([IsAdminUser])
def yo(request):
    return Response({"username": request.user.username})
