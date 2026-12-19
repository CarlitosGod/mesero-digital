import os
import secrets
import string

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand

from restaurante.permisos import GRUPO_ADMINISTRADORES

USUARIO = "gerente"
LARGO_CLAVE = 16


def clave_aleatoria() -> str:
    alfabeto = string.ascii_letters + string.digits
    return "".join(secrets.choice(alfabeto) for _ in range(LARGO_CLAVE))


class Command(BaseCommand):
    help = (
        "Crea o actualiza el usuario 'gerente', administrador de Gestión (grupo Administradores, sin ser "
        "superusuario). La clave sale de GERENTE_PASSWORD; si no está, se genera una y se muestra una sola vez."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--nueva-clave",
            action="store_true",
            help="Genera una clave nueva aunque el usuario ya exista (si no hay GERENTE_PASSWORD).",
        )

    def handle(self, *args, **options):
        User = get_user_model()
        grupo, _ = Group.objects.get_or_create(name=GRUPO_ADMINISTRADORES)
        gerente, creado = User.objects.get_or_create(username=USUARIO)
        gerente.is_staff = True
        gerente.is_superuser = False
        gerente.is_active = True

        clave_env = os.environ.get("GERENTE_PASSWORD")
        generada = None
        if clave_env:
            gerente.set_password(clave_env)
        elif creado or options["nueva_clave"]:
            generada = clave_aleatoria()
            gerente.set_password(generada)
        gerente.save()
        gerente.groups.add(grupo)

        if creado:
            self.stdout.write(self.style.SUCCESS(f"Usuario '{USUARIO}' creado en el grupo {GRUPO_ADMINISTRADORES}."))
        else:
            self.stdout.write(f"El usuario '{USUARIO}' ya existía; quedó en el grupo {GRUPO_ADMINISTRADORES}.")

        if clave_env:
            self.stdout.write("Clave tomada de GERENTE_PASSWORD.")
        elif generada:
            # Se muestra solo aquí: no se guarda en ningún archivo
            self.stdout.write(self.style.WARNING(
                f"Clave generada: {generada}\n"
                "Guárdala ahora en un lugar seguro: no se vuelve a mostrar. "
                "Si la pierdes, corre el comando con --nueva-clave."
            ))
        else:
            self.stdout.write("No se cambió la clave. Usa --nueva-clave para generar otra.")
