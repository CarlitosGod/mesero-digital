from django.db import migrations, models


def marcar_cancelados_por_cocina(apps, schema_editor):
    # Hasta ahora solo la cocina podía cancelar: los pedidos cancelados que ya existen son suyos.
    Pedido = apps.get_model("restaurante", "Pedido")
    Pedido.objects.filter(estado="cancelado", cancelado_por="").update(cancelado_por="cocina")


class Migration(migrations.Migration):

    dependencies = [
        ("restaurante", "0002_motivo_cancelacion"),
    ]

    operations = [
        # Ahora también guarda el texto libre que escribe el cliente, por eso crece y pierde los choices.
        migrations.AlterField(
            model_name="pedido",
            name="motivo_cancelacion",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="pedido",
            name="cancelado_por",
            field=models.CharField(
                blank=True, choices=[("cliente", "Cliente"), ("cocina", "Cocina")], max_length=10
            ),
        ),
        migrations.RunPython(marcar_cancelados_por_cocina, migrations.RunPython.noop),
    ]
