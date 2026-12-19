from django.db import migrations, models

GRUPO_ADMINISTRADORES = "Administradores"


def crear_grupo(apps, schema_editor):
    # Los miembros de este grupo administran la carta y las mesas desde Gestión (ver permisos.py)
    Group = apps.get_model("auth", "Group")
    Group.objects.get_or_create(name=GRUPO_ADMINISTRADORES)


def borrar_grupo(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name=GRUPO_ADMINISTRADORES).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("restaurante", "0004_mesa_cuenta_actual"),
    ]

    operations = [
        migrations.AddField(
            model_name="pedido",
            name="es_historial",
            field=models.BooleanField(default=False, editable=False),
        ),
        migrations.RunPython(crear_grupo, borrar_grupo),
    ]
