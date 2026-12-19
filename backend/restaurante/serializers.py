from django.db import transaction
from rest_framework import serializers

from .models import Categoria, ItemPedido, Llamado, Mesa, Pedido, Plato


class PlatoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Plato
        fields = ["id", "nombre", "descripcion", "precio", "imagen_url", "tiempo_preparacion"]


class PlatoStaffSerializer(serializers.ModelSerializer):
    """Para la cocina: incluye los platos agotados y solo deja cambiar `disponible`."""

    categoria = serializers.CharField(source="categoria.nombre", read_only=True)

    class Meta:
        model = Plato
        fields = ["id", "nombre", "categoria", "disponible"]
        read_only_fields = ["nombre"]


class CategoriaSerializer(serializers.ModelSerializer):
    # Solo se muestran los platos disponibles en la carta del cliente.
    platos = serializers.SerializerMethodField()

    class Meta:
        model = Categoria
        fields = ["id", "nombre", "platos"]

    def get_platos(self, obj):
        platos = [p for p in obj.platos.all() if p.disponible]
        return PlatoSerializer(platos, many=True).data


class MesaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Mesa
        fields = ["id", "numero", "capacidad", "token", "cuenta_actual"]


class ItemPedidoSerializer(serializers.ModelSerializer):
    plato_nombre = serializers.CharField(source="plato.nombre", read_only=True)
    subtotal = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = ItemPedido
        fields = ["id", "plato", "plato_nombre", "cantidad", "precio_unitario", "comentario", "subtotal"]
        read_only_fields = ["precio_unitario"]


class PedidoSerializer(serializers.ModelSerializer):
    items = ItemPedidoSerializer(many=True, read_only=True)
    mesa_numero = serializers.IntegerField(source="mesa.numero", read_only=True)
    estado_display = serializers.CharField(source="get_estado_display", read_only=True)
    total = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    # Lo que lee el cliente: el texto del motivo de la cocina, o lo que escribió el cliente
    motivo_cancelacion_display = serializers.CharField(source="motivo_para_cliente", read_only=True)

    class Meta:
        model = Pedido
        fields = [
            "id", "mesa_numero", "estado", "estado_display", "nota",
            "motivo_cancelacion", "motivo_cancelacion_display", "cancelado_por",
            "pagado", "creado", "actualizado", "items", "total",
        ]


class ItemNuevoSerializer(serializers.Serializer):
    plato = serializers.PrimaryKeyRelatedField(queryset=Plato.objects.all())
    cantidad = serializers.IntegerField(min_value=1, max_value=20)
    comentario = serializers.CharField(max_length=200, required=False, allow_blank=True)

    def validate_plato(self, plato):
        if not plato.disponible:
            raise serializers.ValidationError(f"{plato.nombre} ya no está disponible.")
        return plato


class PedidoNuevoSerializer(serializers.Serializer):
    """Lo que manda el cliente desde el celular al confirmar el carrito."""

    nota = serializers.CharField(max_length=255, required=False, allow_blank=True)
    items = ItemNuevoSerializer(many=True)

    def validate_items(self, items):
        if not items:
            raise serializers.ValidationError("El pedido no tiene platos.")
        return items

    @transaction.atomic
    def create(self, validated_data):
        mesa = self.context["mesa"]
        pedido = Pedido.objects.create(mesa=mesa, nota=validated_data.get("nota", ""))
        ItemPedido.objects.bulk_create([
            ItemPedido(
                pedido=pedido,
                plato=item["plato"],
                cantidad=item["cantidad"],
                precio_unitario=item["plato"].precio,
                comentario=item.get("comentario", ""),
            )
            for item in validated_data["items"]
        ])
        return pedido


class CancelacionClienteSerializer(serializers.Serializer):
    """Motivo que escribe el cliente al cancelar su pedido."""

    motivo = serializers.CharField(
        min_length=3,
        max_length=255,
        error_messages={
            "required": "Cuéntanos por qué cancelas el pedido.",
            "blank": "Cuéntanos por qué cancelas el pedido.",
            "min_length": "El motivo debe tener al menos 3 caracteres.",
            "max_length": "El motivo puede tener máximo 255 caracteres.",
        },
    )


class LlamadoSerializer(serializers.ModelSerializer):
    mesa_numero = serializers.IntegerField(source="mesa.numero", read_only=True)
    tipo_display = serializers.CharField(source="get_tipo_display", read_only=True)

    class Meta:
        model = Llamado
        fields = ["id", "mesa_numero", "tipo", "tipo_display", "atendido", "creado"]
        read_only_fields = ["atendido"]
