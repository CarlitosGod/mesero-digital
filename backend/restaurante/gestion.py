"""API de Gestión (/api/gestion/): carta, mesas y estadísticas para el administrador.

Todo el personal puede leer; crear, editar y borrar es solo para el administrador (permisos.py).
"""

from decimal import Decimal

from django.db.models import Count, Exists, OuterRef, ProtectedError
from rest_framework import mixins, serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.validators import UniqueValidator
from rest_framework.viewsets import GenericViewSet, ModelViewSet

from . import estadisticas
from .models import Categoria, ItemPedido, Mesa, Pedido, Plato
from .permisos import GestionPermiso

# ---------------------------------------------------------------------------
# Serializers
# ---------------------------------------------------------------------------


class CategoriaGestionSerializer(serializers.ModelSerializer):
    nombre = serializers.CharField(
        max_length=80,
        error_messages={"blank": "Escribe el nombre de la categoría.", "required": "Escribe el nombre de la categoría."},
    )
    cantidad_platos = serializers.IntegerField(read_only=True)

    class Meta:
        model = Categoria
        fields = ["id", "nombre", "orden", "cantidad_platos"]


class PlatoGestionSerializer(serializers.ModelSerializer):
    nombre = serializers.CharField(
        max_length=120,
        error_messages={"blank": "Escribe el nombre del plato.", "required": "Escribe el nombre del plato."},
    )
    precio = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        error_messages={"required": "Escribe el precio.", "invalid": "El precio debe ser un número."},
    )
    tiempo_preparacion = serializers.IntegerField(
        required=False,
        error_messages={"invalid": "El tiempo de preparación debe ser un número de minutos."},
    )
    categoria = serializers.PrimaryKeyRelatedField(
        queryset=Categoria.objects.all(),
        error_messages={
            "required": "Elige una categoría.",
            "null": "Elige una categoría.",
            "does_not_exist": "Esa categoría no existe.",
        },
    )
    imagen_url = serializers.URLField(
        required=False, allow_blank=True, error_messages={"invalid": "La imagen debe ser una dirección web válida."}
    )
    categoria_nombre = serializers.CharField(source="categoria.nombre", read_only=True)
    # Un plato que ya se pidió no se puede borrar (ItemPedido lo protege): solo marcarlo no disponible
    fue_pedido = serializers.BooleanField(read_only=True)

    class Meta:
        model = Plato
        fields = [
            "id", "categoria", "categoria_nombre", "nombre", "descripcion", "precio",
            "tiempo_preparacion", "imagen_url", "disponible", "fue_pedido",
        ]

    def validate_precio(self, precio):
        if precio <= Decimal("0"):
            raise serializers.ValidationError("El precio debe ser mayor que 0.")
        return precio

    def validate_tiempo_preparacion(self, minutos):
        if not 1 <= minutos <= 180:
            raise serializers.ValidationError("El tiempo de preparación debe estar entre 1 y 180 minutos.")
        return minutos


class MesaGestionSerializer(serializers.ModelSerializer):
    numero = serializers.IntegerField(
        min_value=1,
        validators=[UniqueValidator(queryset=Mesa.objects.all(), message="Ya existe una mesa con ese número.")],
        error_messages={
            "required": "Escribe el número de la mesa.",
            "invalid": "El número de la mesa debe ser un número entero.",
            "min_value": "El número de la mesa debe ser mayor que 0.",
        },
    )
    capacidad = serializers.IntegerField(
        min_value=1,
        max_value=50,
        required=False,
        error_messages={
            "invalid": "La capacidad debe ser un número de puestos.",
            "min_value": "La mesa debe tener al menos 1 puesto.",
            "max_value": "La capacidad puede ser máximo 50 puestos.",
        },
    )

    class Meta:
        model = Mesa
        fields = ["id", "numero", "capacidad", "activa", "token"]
        read_only_fields = ["token"]


# ---------------------------------------------------------------------------
# Vistas
# ---------------------------------------------------------------------------


class CategoriaGestionViewSet(ModelViewSet):
    serializer_class = CategoriaGestionSerializer
    permission_classes = [GestionPermiso]
    pagination_class = None

    def get_queryset(self):
        return Categoria.objects.annotate(cantidad_platos=Count("platos"))

    def destroy(self, request, *args, **kwargs):
        categoria = self.get_object()
        if categoria.platos.exists():
            return Response(
                {"detail": "Esta categoría tiene platos. Muévelos a otra categoría o bórralos primero."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)


class PlatoGestionViewSet(ModelViewSet):
    serializer_class = PlatoGestionSerializer
    permission_classes = [GestionPermiso]
    pagination_class = None

    def get_queryset(self):
        # Todos los platos, también los no disponibles
        return Plato.objects.select_related("categoria").annotate(
            fue_pedido=Exists(ItemPedido.objects.filter(plato=OuterRef("pk")))
        )

    def _respuesta(self, plato, codigo):
        # Se relee para que la respuesta traiga fue_pedido y categoria_nombre al día
        return Response(self.get_serializer(self.get_queryset().get(pk=plato.pk)).data, status=codigo)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self._respuesta(serializer.save(), status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=kwargs.pop("partial", False))
        serializer.is_valid(raise_exception=True)
        return self._respuesta(serializer.save(), status.HTTP_200_OK)

    def destroy(self, request, *args, **kwargs):
        plato = self.get_object()
        mensaje = "Este plato ya aparece en pedidos y no se puede borrar. Puedes marcarlo como no disponible."
        if plato.fue_pedido:
            return Response({"detail": mensaje}, status=status.HTTP_400_BAD_REQUEST)
        try:
            plato.delete()
        except ProtectedError:  # alguien lo pidió justo ahora
            return Response({"detail": mensaje}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MesaGestionViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    GenericViewSet,
):
    """Mesas: listar, crear, activar o desactivar (PATCH {"activa": false}) y borrar.

    Solo se borra una mesa que nunca tuvo pedidos: los pedidos la protegen (on_delete=PROTECT)
    para no perder el historial ni las estadísticas. Si ya tuvo, se desactiva.
    """

    serializer_class = MesaGestionSerializer
    permission_classes = [GestionPermiso]
    queryset = Mesa.objects.all()
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def destroy(self, request, *args, **kwargs):
        mesa = self.get_object()
        mensaje = "Esta mesa ya tuvo pedidos y no se puede borrar. Puedes desactivarla."
        if mesa.pedidos.exists():
            return Response({"detail": mensaje}, status=status.HTTP_400_BAD_REQUEST)
        try:
            mesa.delete()  # sus llamados se borran con ella
        except ProtectedError:  # alguien pidió justo ahora
            return Response({"detail": mensaje}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def partial_update(self, request, *args, **kwargs):
        mesa = self.get_object()
        quiere_desactivar = str(request.data.get("activa", "")).lower() in ("false", "0")
        cuenta_abierta = (
            mesa.pedidos.filter(pagado=False).exclude(estado=Pedido.Estado.CANCELADO).exists()
        )
        if mesa.activa and quiere_desactivar and cuenta_abierta:
            return Response(
                {"detail": "La mesa tiene una cuenta abierta. Cóbrala antes de desactivarla."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().partial_update(request, *args, **kwargs)


@api_view(["GET"])
@permission_classes([GestionPermiso])
def estadisticas_view(request):
    """GET /api/gestion/estadisticas/?desde=AAAA-MM-DD&hasta=AAAA-MM-DD (por defecto, los últimos 30 días)."""
    try:
        desde, hasta = estadisticas.leer_rango(request.query_params.get("desde"), request.query_params.get("hasta"))
    except estadisticas.RangoInvalido as e:
        return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(estadisticas.calcular(desde, hasta))
