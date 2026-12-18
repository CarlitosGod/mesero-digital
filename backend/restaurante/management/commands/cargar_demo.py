import os
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from restaurante.models import Categoria, Mesa, Plato

CARTA = {
    "Entradas": [
        ("Empanadas de pipián", "Tres empanadas con ají de la casa", "12000", 10),
        ("Patacones con hogao", "Patacón pisao con hogao y queso costeño", "14000", 12),
        ("Ceviche de camarón", "Camarón, limón, cebolla morada y galletas", "22000", 10),
    ],
    "Platos fuertes": [
        ("Bandeja paisa", "Frijoles, arroz, chicharrón, carne molida, huevo, arepa y aguacate", "38000", 25),
        ("Ajiaco santafereño", "Con pollo, mazorca, alcaparras y crema", "32000", 20),
        ("Sobrebarriga en salsa", "Con papa salada y arroz blanco", "36000", 25),
        ("Mojarra frita", "Con patacón, arroz con coco y ensalada", "40000", 30),
    ],
    "Bebidas": [
        ("Limonada de coco", "", "9000", 5),
        ("Jugo de lulo en agua", "", "7000", 5),
        ("Gaseosa", "350 ml", "5000", 1),
        ("Cerveza nacional", "", "8000", 1),
    ],
    "Postres": [
        ("Postre de natas", "", "11000", 5),
        ("Brevas con arequipe", "Con queso campesino", "10000", 5),
    ],
}


class Command(BaseCommand):
    help = "Crea mesas, carta y el usuario de personal 'demo' (clave en la variable DEMO_PASSWORD)."

    def handle(self, *args, **options):
        for numero in range(1, 9):
            Mesa.objects.get_or_create(numero=numero, defaults={"capacidad": 2 if numero <= 2 else 4})

        for orden, (nombre_cat, platos) in enumerate(CARTA.items()):
            categoria, _ = Categoria.objects.get_or_create(nombre=nombre_cat, defaults={"orden": orden})
            for nombre, descripcion, precio, minutos in platos:
                Plato.objects.get_or_create(
                    nombre=nombre,
                    defaults={
                        "categoria": categoria,
                        "descripcion": descripcion,
                        "precio": Decimal(precio),
                        "tiempo_preparacion": minutos,
                    },
                )

        # Usuario para entrar a cocina y salón. Es personal (is_staff) pero no superusuario:
        # no puede tocar nada en el admin de Django. El superusuario real se crea con createsuperuser.
        clave = os.environ.get("DEMO_PASSWORD")
        if not clave:
            clave = "demo1234"
            self.stdout.write(self.style.WARNING(
                "DEMO_PASSWORD no está definida: el usuario demo queda con la clave 'demo1234'."
            ))
        User = get_user_model()
        demo, creado = User.objects.get_or_create(username="demo")
        demo.is_staff = True
        demo.is_superuser = False
        demo.set_password(clave)
        demo.save()
        self.stdout.write(f"Usuario de personal {'creado' if creado else 'actualizado'}: demo")

        self.stdout.write(self.style.SUCCESS("Datos de demo listos. Tokens de las mesas:"))
        for mesa in Mesa.objects.all():
            self.stdout.write(f"  Mesa {mesa.numero}: {settings.FRONTEND_URL or 'http://<IP-del-servidor>:8000'}/mesa/{mesa.token}")
