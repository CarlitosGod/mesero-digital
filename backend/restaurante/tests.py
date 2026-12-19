from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .models import Categoria, Llamado, Mesa, Pedido, Plato


class BaseTest(APITestCase):
    def setUp(self):
        self.mesa = Mesa.objects.create(numero=1)
        cat = Categoria.objects.create(nombre="Fuertes")
        self.plato = Plato.objects.create(categoria=cat, nombre="Ajiaco", precio=Decimal("30000"))
        self.agotado = Plato.objects.create(categoria=cat, nombre="Lechona", precio=Decimal("25000"), disponible=False)
        self.url_mesa = f"/api/mesas/{self.mesa.token}"
        self.admin = get_user_model().objects.create_superuser("admin", "a@a.com", "x")
        # Como el celular: todas las peticiones del cliente llevan el código de la visita actual
        self.usar_cuenta(self.mesa)

    def usar_cuenta(self, mesa):
        mesa.refresh_from_db()
        self.client.credentials(HTTP_X_CUENTA=str(mesa.cuenta_actual))

    def como_cliente(self):
        """Deja de ser personal. force_authenticate(None) también borra el encabezado X-Cuenta."""
        self.client.force_authenticate(None)
        self.usar_cuenta(self.mesa)

    def pedir(self, items):
        return self.client.post(f"{self.url_mesa}/pedidos/", {"items": items}, format="json")


class ClienteTests(BaseTest):
    def test_menu_oculta_platos_no_disponibles(self):
        res = self.client.get("/api/menu/")
        nombres = [p["nombre"] for c in res.data for p in c["platos"]]
        self.assertEqual(nombres, ["Ajiaco"])

    def test_crear_pedido_guarda_precio_y_total(self):
        res = self.pedir([{"plato": self.plato.id, "cantidad": 2}])
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Decimal(res.data["total"]), Decimal("60000"))

        # Si después cambia el precio en la carta, el pedido conserva el original
        self.plato.precio = Decimal("99999")
        self.plato.save()
        cuenta = self.client.get(f"{self.url_mesa}/pedidos/")
        self.assertEqual(cuenta.data["total"], "60000.00")

    def test_no_se_puede_pedir_plato_agotado(self):
        res = self.pedir([{"plato": self.agotado.id, "cantidad": 1}])
        self.assertEqual(res.status_code, 400)

    def test_pedido_vacio_es_rechazado(self):
        self.assertEqual(self.pedir([]).status_code, 400)

    def test_token_invalido_da_404(self):
        res = self.client.get("/api/mesas/00000000-0000-0000-0000-000000000000/")
        self.assertEqual(res.status_code, 404)

    def test_llamado_repetido_no_se_duplica(self):
        self.client.post(f"{self.url_mesa}/llamar/", {"tipo": "mesero"}, format="json")
        res = self.client.post(f"{self.url_mesa}/llamar/", {"tipo": "mesero"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(Llamado.objects.count(), 1)

    def test_cliente_no_entra_a_vistas_del_personal(self):
        self.assertIn(self.client.get("/api/staff/pedidos/").status_code, (401, 403))
        res = self.client.patch(f"/api/staff/platos/{self.plato.id}/", {"disponible": False}, format="json")
        self.assertIn(res.status_code, (401, 403))


class PersonalTests(BaseTest):
    def setUp(self):
        super().setUp()
        self.client.force_authenticate(self.admin)

    def test_flujo_completo_hasta_cobrar(self):
        pedido_id = self.pedir([{"plato": self.plato.id, "cantidad": 1}]).data["id"]

        # No se puede cobrar con el pedido aún en cocina
        self.assertEqual(self.client.post(f"/api/staff/mesas/{self.mesa.id}/cerrar/").status_code, 400)

        for esperado in ["en_preparacion", "listo", "entregado"]:
            res = self.client.post(f"/api/staff/pedidos/{pedido_id}/avanzar/")
            self.assertEqual(res.data["estado"], esperado)
        self.assertEqual(self.client.post(f"/api/staff/pedidos/{pedido_id}/avanzar/").status_code, 400)

        res = self.client.post(f"/api/staff/mesas/{self.mesa.id}/cerrar/")
        self.assertEqual(res.data["pedidos_pagados"], 1)
        self.assertTrue(Pedido.objects.get(pk=pedido_id).pagado)

    def test_cocina_ve_tambien_los_platos_agotados(self):
        res = self.client.get("/api/staff/platos/")
        self.assertEqual({p["nombre"]: p["disponible"] for p in res.data}, {"Ajiaco": True, "Lechona": False})

    def test_cocina_agota_un_plato_y_desaparece_de_la_carta(self):
        res = self.client.patch(f"/api/staff/platos/{self.plato.id}/", {"disponible": False}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data["disponible"])

        self.como_cliente()
        self.assertEqual(self.client.get("/api/menu/").data, [])
        self.assertEqual(self.pedir([{"plato": self.plato.id, "cantidad": 1}]).status_code, 400)

    def test_cocina_vuelve_a_ofrecer_un_plato(self):
        self.client.patch(f"/api/staff/platos/{self.agotado.id}/", {"disponible": True}, format="json")
        self.agotado.refresh_from_db()
        self.assertTrue(self.agotado.disponible)

    def test_cocina_solo_puede_cambiar_la_disponibilidad(self):
        self.client.patch(f"/api/staff/platos/{self.plato.id}/", {"nombre": "Otro"}, format="json")
        self.plato.refresh_from_db()
        self.assertEqual(self.plato.nombre, "Ajiaco")

    def test_cancelar_exige_motivo(self):
        pedido_id = self.pedir([{"plato": self.plato.id, "cantidad": 1}]).data["id"]
        self.assertEqual(self.client.post(f"/api/staff/pedidos/{pedido_id}/cancelar/").status_code, 400)
        res = self.client.post(f"/api/staff/pedidos/{pedido_id}/cancelar/", {"motivo": "inventado"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(Pedido.objects.get(pk=pedido_id).estado, "recibido")

    def test_cocina_no_cancela_un_pedido_listo(self):
        pedido_id = self.pedir([{"plato": self.plato.id, "cantidad": 1}]).data["id"]
        Pedido.objects.filter(pk=pedido_id).update(estado="listo")
        res = self.client.post(f"/api/staff/pedidos/{pedido_id}/cancelar/", {"motivo": "duplicado"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(Pedido.objects.get(pk=pedido_id).estado, "listo")

    def test_cancelacion_de_la_cocina_queda_a_su_nombre(self):
        pedido_id = self.pedir([{"plato": self.plato.id, "cantidad": 1}]).data["id"]
        Pedido.objects.filter(pk=pedido_id).update(estado="en_preparacion")
        res = self.client.post(f"/api/staff/pedidos/{pedido_id}/cancelar/", {"motivo": "duplicado"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(Pedido.objects.get(pk=pedido_id).cancelado_por, "cocina")

    def test_mesa_ve_el_pedido_cancelado_con_su_motivo_sin_cobrarlo(self):
        cancelado = self.pedir([{"plato": self.plato.id, "cantidad": 1}]).data["id"]
        self.pedir([{"plato": self.plato.id, "cantidad": 2}])
        self.client.post(f"/api/staff/pedidos/{cancelado}/cancelar/", {"motivo": "sin_ingredientes"}, format="json")

        cuenta = self.client.get(f"{self.url_mesa}/pedidos/").data
        pedido = next(p for p in cuenta["pedidos"] if p["id"] == cancelado)
        self.assertEqual(pedido["estado"], "cancelado")
        self.assertEqual(pedido["motivo_cancelacion_display"], "Se nos acabaron los ingredientes de algún plato")
        self.assertEqual(cuenta["total"], "60000.00")  # solo el pedido que sigue vivo

    def test_al_cobrar_la_mesa_los_cancelados_ya_no_aparecen(self):
        pedido_id = self.pedir([{"plato": self.plato.id, "cantidad": 1}]).data["id"]
        self.client.post(f"/api/staff/pedidos/{pedido_id}/cancelar/", {"motivo": "duplicado"}, format="json")
        self.client.post(f"/api/staff/mesas/{self.mesa.id}/cerrar/")
        self.usar_cuenta(self.mesa)  # el siguiente cliente, con el código nuevo
        self.assertEqual(self.client.get(f"{self.url_mesa}/pedidos/").data["pedidos"], [])

    def test_llamado_pendiente_aparece_en_la_cuenta_hasta_que_se_atiende(self):
        llamado_id = self.client.post(f"{self.url_mesa}/llamar/", {"tipo": "cuenta"}, format="json").data["id"]
        self.assertEqual(self.client.get(f"{self.url_mesa}/pedidos/").data["llamados_pendientes"], ["cuenta"])

        res = self.client.post(f"/api/staff/llamados/{llamado_id}/atender/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.client.get(f"{self.url_mesa}/pedidos/").data["llamados_pendientes"], [])

    def test_login_devuelve_token(self):
        self.como_cliente()
        self.admin.set_password("clave")
        self.admin.save()
        res = self.client.post("/api/auth/login/", {"username": "admin", "password": "clave"})
        self.assertIn("token", res.data)


class CancelacionClienteTests(BaseTest):
    """El cliente cancela su propio pedido desde el celular."""

    def setUp(self):
        super().setUp()
        self.pedido_id = self.pedir([{"plato": self.plato.id, "cantidad": 1}]).data["id"]

    def cancelar(self, motivo="Me equivoqué de plato", pedido_id=None, url_mesa=None):
        url = f"{url_mesa or self.url_mesa}/pedidos/{pedido_id or self.pedido_id}/cancelar/"
        datos = {} if motivo is None else {"motivo": motivo}
        return self.client.post(url, datos, format="json")

    def poner_estado(self, estado):
        Pedido.objects.filter(pk=self.pedido_id).update(estado=estado)

    def test_cliente_cancela_pedido_recibido(self):
        res = self.cancelar("Me equivoqué de plato")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["cancelado_por"], "cliente")
        self.assertEqual(res.data["motivo_cancelacion_display"], "Me equivoqué de plato")

        pedido = Pedido.objects.get(pk=self.pedido_id)
        self.assertEqual(pedido.estado, "cancelado")
        self.assertEqual(pedido.motivo_cancelacion, "Me equivoqué de plato")
        self.assertEqual(pedido.cancelado_por, "cliente")
        # Y ya no suma a la cuenta de la mesa
        self.assertEqual(self.client.get(f"{self.url_mesa}/pedidos/").data["total"], "0.00")

    def test_no_se_cancela_si_la_cocina_ya_lo_empezo(self):
        for estado in ("en_preparacion", "listo", "entregado"):
            with self.subTest(estado=estado):
                self.poner_estado(estado)
                res = self.cancelar()
                self.assertEqual(res.status_code, 400)
                self.assertIn("La cocina ya empezó a preparar tu pedido", res.data["detail"])
                self.assertEqual(res.data["pedido"]["estado"], estado)  # para que el celular se actualice
                self.assertEqual(Pedido.objects.get(pk=self.pedido_id).estado, estado)

    def test_motivo_obligatorio_y_de_al_menos_3_caracteres(self):
        for motivo in (None, "", "   ", "no", "x" * 256):
            with self.subTest(motivo=motivo):
                self.assertEqual(self.cancelar(motivo).status_code, 400)
        self.assertEqual(Pedido.objects.get(pk=self.pedido_id).estado, "recibido")

    def test_no_se_cancela_un_pedido_de_otra_mesa(self):
        otra = Mesa.objects.create(numero=2)
        self.usar_cuenta(otra)
        res = self.cancelar(url_mesa=f"/api/mesas/{otra.token}")
        self.assertEqual(res.status_code, 404)
        self.assertEqual(Pedido.objects.get(pk=self.pedido_id).estado, "recibido")

    def test_si_el_cliente_cancela_primero_la_cocina_no_lo_puede_avanzar(self):
        self.cancelar()
        self.client.force_authenticate(self.admin)
        res = self.client.post(f"/api/staff/pedidos/{self.pedido_id}/avanzar/")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["detail"], "La mesa 1 canceló este pedido.")
        self.assertEqual(Pedido.objects.get(pk=self.pedido_id).estado, "cancelado")

    def test_la_cocina_ve_las_cancelaciones_recientes_del_cliente(self):
        otro = self.pedir([{"plato": self.plato.id, "cantidad": 1}]).data["id"]
        self.cancelar()
        self.client.force_authenticate(self.admin)
        self.client.post(f"/api/staff/pedidos/{otro}/cancelar/", {"motivo": "duplicado"}, format="json")

        res = self.client.get("/api/staff/pedidos/", {"cancelados_cliente": 1})
        self.assertEqual([p["id"] for p in res.data], [self.pedido_id])  # el que canceló la cocina no
        self.assertEqual(res.data[0]["motivo_cancelacion"], "Me equivoqué de plato")


class VisitasDeLaMesaTests(BaseTest):
    """Cada cobro abre una visita nueva: el cliente anterior no ve los pedidos de los siguientes."""

    def setUp(self):
        super().setUp()
        self.codigo_viejo = str(self.mesa.cuenta_actual)
        pedido_id = self.pedir([{"plato": self.plato.id, "cantidad": 1}]).data["id"]
        Pedido.objects.filter(pk=pedido_id).update(estado="entregado")
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post(f"/api/staff/mesas/{self.mesa.id}/cerrar/").status_code, 200)
        self.como_cliente()

    def test_la_mesa_entrega_el_codigo_de_la_visita_actual(self):
        res = self.client.get(f"{self.url_mesa}/")
        self.mesa.refresh_from_db()
        self.assertEqual(res.data["cuenta_actual"], str(self.mesa.cuenta_actual))
        self.assertNotEqual(res.data["cuenta_actual"], self.codigo_viejo)

    def test_con_el_codigo_viejo_la_cuenta_responde_409_sin_pedidos(self):
        self.client.credentials(HTTP_X_CUENTA=self.codigo_viejo)
        res = self.client.get(f"{self.url_mesa}/pedidos/")
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.data, {"detail": "cuenta_cerrada"})

    def test_sin_codigo_tambien_responde_409(self):
        self.client.credentials()
        self.assertEqual(self.client.get(f"{self.url_mesa}/pedidos/").status_code, 409)

    def test_con_el_codigo_nuevo_la_cuenta_sale_vacia_y_se_pide_normal(self):
        self.usar_cuenta(self.mesa)
        cuenta = self.client.get(f"{self.url_mesa}/pedidos/").data
        self.assertEqual(cuenta["pedidos"], [])
        self.assertEqual(cuenta["total"], "0.00")

        self.assertEqual(self.pedir([{"plato": self.plato.id, "cantidad": 2}]).status_code, 201)
        self.assertEqual(self.client.get(f"{self.url_mesa}/pedidos/").data["total"], "60000.00")

    def test_pedir_llamar_o_cancelar_con_el_codigo_viejo_responde_409(self):
        # Un pedido de la visita nueva, que el celular viejo no debe poder tocar
        self.usar_cuenta(self.mesa)
        nuevo = self.pedir([{"plato": self.plato.id, "cantidad": 1}]).data["id"]

        self.client.credentials(HTTP_X_CUENTA=self.codigo_viejo)
        self.assertEqual(self.pedir([{"plato": self.plato.id, "cantidad": 1}]).status_code, 409)
        res = self.client.post(f"{self.url_mesa}/llamar/", {"tipo": "mesero"}, format="json")
        self.assertEqual(res.status_code, 409)
        res = self.client.post(f"{self.url_mesa}/pedidos/{nuevo}/cancelar/", {"motivo": "No era mío"}, format="json")
        self.assertEqual(res.status_code, 409)

        self.assertEqual(Pedido.objects.filter(mesa=self.mesa, pagado=False).count(), 1)
        self.assertEqual(Llamado.objects.count(), 0)
        self.assertEqual(Pedido.objects.get(pk=nuevo).estado, "recibido")


class ComandosDemoTests(BaseTest):
    def test_cargar_demo_crea_personal_sin_superusuario(self):
        from io import StringIO
        from unittest.mock import patch

        from django.core.management import call_command

        superusuarios = get_user_model().objects.filter(is_superuser=True).count()
        with patch.dict("os.environ", {"DEMO_PASSWORD": "clave-del-demo"}):
            call_command("cargar_demo", stdout=StringIO())
        demo = get_user_model().objects.get(username="demo")
        self.assertTrue(demo.is_staff)
        self.assertFalse(demo.is_superuser)
        self.assertTrue(demo.check_password("clave-del-demo"))
        # No crea ningún superusuario: ese lo crea cada quien con createsuperuser
        self.assertEqual(get_user_model().objects.filter(is_superuser=True).count(), superusuarios)

    def test_reiniciar_demo_borra_pedidos_y_llamados(self):
        from io import StringIO

        from django.core.management import call_command

        self.pedir([{"plato": self.plato.id, "cantidad": 1}])
        self.client.post(f"{self.url_mesa}/llamar/", {"tipo": "cuenta"}, format="json")
        codigo_antes = self.mesa.cuenta_actual
        call_command("reiniciar_demo", stdout=StringIO())
        self.assertEqual(Pedido.objects.count(), 0)
        self.mesa.refresh_from_db()
        self.assertNotEqual(self.mesa.cuenta_actual, codigo_antes)  # los celulares abiertos ven la cuenta cerrada
        self.assertEqual(Llamado.objects.count(), 0)
        self.assertTrue(Mesa.objects.filter(pk=self.mesa.pk).exists())  # la mesa y su QR se quedan


class QRTests(BaseTest):
    def test_qr_usa_la_direccion_del_servidor_si_no_hay_frontend_url(self):
        from unittest.mock import patch

        with self.settings(FRONTEND_URL="", ALLOWED_HOSTS=["*"]), patch("restaurante.views.qrcode.make") as make:
            make.return_value.to_string.return_value = b"<svg/>"
            self.client.get(f"{self.url_mesa}/qr.svg", HTTP_HOST="192.168.1.20:8000")
        self.assertEqual(make.call_args.args[0], f"http://192.168.1.20:8000/mesa/{self.mesa.token}")
