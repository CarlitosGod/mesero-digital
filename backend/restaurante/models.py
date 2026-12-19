import uuid
from decimal import Decimal

from django.db import models


class Mesa(models.Model):
    """Mesa física del restaurante. El token va dentro del QR que se pega en la mesa."""

    numero = models.PositiveIntegerField(unique=True)
    capacidad = models.PositiveSmallIntegerField(default=4)
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    activa = models.BooleanField(default=True)
    # Identifica la visita actual. Cambia cada vez que se cobra la mesa: el celular del cliente
    # anterior se queda con el código viejo y ya no ve los pedidos de quienes se sientan después.
    cuenta_actual = models.UUIDField(default=uuid.uuid4, editable=False)

    class Meta:
        ordering = ["numero"]

    def __str__(self):
        return f"Mesa {self.numero}"


class Categoria(models.Model):
    nombre = models.CharField(max_length=80)
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["orden", "nombre"]
        verbose_name_plural = "categorías"

    def __str__(self):
        return self.nombre


class Plato(models.Model):
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name="platos")
    nombre = models.CharField(max_length=120)
    descripcion = models.TextField(blank=True)
    precio = models.DecimalField(max_digits=10, decimal_places=2)
    imagen_url = models.URLField(blank=True)
    disponible = models.BooleanField(default=True)
    tiempo_preparacion = models.PositiveSmallIntegerField(default=15, help_text="Minutos aproximados")

    class Meta:
        ordering = ["categoria__orden", "nombre"]

    def __str__(self):
        return self.nombre


class Pedido(models.Model):
    class Estado(models.TextChoices):
        RECIBIDO = "recibido", "Recibido"
        EN_PREPARACION = "en_preparacion", "En preparación"
        LISTO = "listo", "Listo para servir"
        ENTREGADO = "entregado", "Entregado"
        CANCELADO = "cancelado", "Cancelado"

    class MotivoCancelacion(models.TextChoices):
        # Motivos que elige la cocina. El texto es lo que lee el cliente en su celular, por eso va dirigido a él.
        SIN_INGREDIENTES = "sin_ingredientes", "Se nos acabaron los ingredientes de algún plato"
        COCINA_SATURADA = "cocina_saturada", "La cocina no puede atender el pedido en este momento"
        DUPLICADO = "duplicado", "El pedido llegó repetido"
        SOLICITUD_CLIENTE = "solicitud_cliente", "Lo cancelamos porque nos lo pediste"
        OTRO = "otro", "Tuvimos un problema con el pedido"

    class CanceladoPor(models.TextChoices):
        CLIENTE = "cliente", "Cliente"
        COCINA = "cocina", "Cocina"

    # Orden en que avanza un pedido. Cancelado queda por fuera.
    FLUJO = [Estado.RECIBIDO, Estado.EN_PREPARACION, Estado.LISTO, Estado.ENTREGADO]

    mesa = models.ForeignKey(Mesa, on_delete=models.PROTECT, related_name="pedidos")
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.RECIBIDO)
    nota = models.CharField(max_length=255, blank=True)
    # Si cancela la cocina guarda uno de los códigos de MotivoCancelacion; si cancela el cliente,
    # el texto que escribió. Por eso no lleva choices: se valida en cada endpoint.
    motivo_cancelacion = models.CharField(max_length=255, blank=True)
    cancelado_por = models.CharField(max_length=10, choices=CanceladoPor.choices, blank=True)
    # Pagado = la cuenta de la mesa ya se cerró. Un pedido cancelado también se "cierra" al cobrar
    # la mesa (para que no le aparezca al siguiente cliente), pero nunca suma al total.
    pagado = models.BooleanField(default=False)
    # Pedidos falsos que crea generar_historial_demo para que las estadísticas tengan datos.
    # Ese comando borra y vuelve a crear solo estos; reiniciar_demo no los toca.
    es_historial = models.BooleanField(default=False, editable=False)
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["creado"]

    def __str__(self):
        return f"Pedido #{self.pk} - {self.mesa}"

    @property
    def total(self) -> Decimal:
        return sum((item.subtotal for item in self.items.all()), Decimal("0"))

    @property
    def motivo_para_cliente(self) -> str:
        """Texto del motivo que se le muestra al cliente."""
        if self.cancelado_por == self.CanceladoPor.CLIENTE:
            return self.motivo_cancelacion
        return dict(self.MotivoCancelacion.choices).get(self.motivo_cancelacion, self.motivo_cancelacion)

    def siguiente_estado(self):
        """Devuelve el estado que sigue en el flujo, o None si ya terminó."""
        if self.estado not in self.FLUJO:
            return None
        i = self.FLUJO.index(self.estado)
        return self.FLUJO[i + 1] if i + 1 < len(self.FLUJO) else None


class ItemPedido(models.Model):
    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name="items")
    plato = models.ForeignKey(Plato, on_delete=models.PROTECT)
    cantidad = models.PositiveSmallIntegerField(default=1)
    # Se guarda el precio del momento para que el pedido no cambie si después se edita la carta.
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    comentario = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return f"{self.cantidad} x {self.plato}"

    @property
    def subtotal(self) -> Decimal:
        return self.precio_unitario * self.cantidad


class Llamado(models.Model):
    """Cuando el cliente necesita a una persona: llamar al mesero o pedir la cuenta."""

    class Tipo(models.TextChoices):
        MESERO = "mesero", "Llamar al mesero"
        CUENTA = "cuenta", "Pedir la cuenta"

    mesa = models.ForeignKey(Mesa, on_delete=models.CASCADE, related_name="llamados")
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    atendido = models.BooleanField(default=False)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["creado"]

    def __str__(self):
        return f"{self.get_tipo_display()} - {self.mesa}"
