from django.contrib import admin
from django.utils.html import format_html

from .models import Categoria, ItemPedido, Llamado, Mesa, Pedido, Plato


@admin.register(Mesa)
class MesaAdmin(admin.ModelAdmin):
    list_display = ["numero", "capacidad", "activa", "ver_qr"]
    readonly_fields = ["token", "ver_qr"]

    @admin.display(description="QR")
    def ver_qr(self, obj):
        if not obj.pk:
            return "-"
        return format_html('<a href="/api/mesas/{}/qr.svg" target="_blank">Abrir QR</a>', obj.token)


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ["nombre", "orden"]
    list_editable = ["orden"]


@admin.register(Plato)
class PlatoAdmin(admin.ModelAdmin):
    list_display = ["nombre", "categoria", "precio", "disponible"]
    list_filter = ["categoria", "disponible"]
    list_editable = ["precio", "disponible"]
    search_fields = ["nombre"]


class ItemPedidoInline(admin.TabularInline):
    model = ItemPedido
    extra = 0


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    list_display = ["id", "mesa", "estado", "cancelado_por", "motivo_cancelacion", "pagado", "creado"]
    list_filter = ["estado", "cancelado_por", "pagado"]
    inlines = [ItemPedidoInline]


@admin.register(Llamado)
class LlamadoAdmin(admin.ModelAdmin):
    list_display = ["mesa", "tipo", "atendido", "creado"]
    list_filter = ["tipo", "atendido"]
