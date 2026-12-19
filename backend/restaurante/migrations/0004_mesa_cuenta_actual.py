import uuid

from django.db import migrations, models


def codigo_propio_por_mesa(apps, schema_editor):
    # AddField pone el mismo valor a todas las mesas que ya existen; se le da uno distinto a cada una.
    Mesa = apps.get_model("restaurante", "Mesa")
    for mesa in Mesa.objects.all():
        mesa.cuenta_actual = uuid.uuid4()
        mesa.save(update_fields=["cuenta_actual"])


class Migration(migrations.Migration):

    dependencies = [
        ("restaurante", "0003_cancelado_por"),
    ]

    operations = [
        migrations.AddField(
            model_name="mesa",
            name="cuenta_actual",
            field=models.UUIDField(default=uuid.uuid4, editable=False),
        ),
        migrations.RunPython(codigo_propio_por_mesa, migrations.RunPython.noop),
    ]
