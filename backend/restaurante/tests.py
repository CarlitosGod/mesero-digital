from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .models import Categoria, ItemPedido, Llamado, Mesa, Pedido, Plato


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


class GestionTests(BaseTest):
    """Gestión: el administrador cambia la carta y las mesas; el personal normal solo mira."""

    def setUp(self):
        super().setUp()
        from django.contrib.auth.models import Group

        User = get_user_model()
        self.demo = User.objects.create_user("demo", password="x", is_staff=True)
        self.gerente = User.objects.create_user("gerente", password="x", is_staff=True)
        self.gerente.groups.add(Group.objects.get(name="Administradores"))  # lo crea la migración 0005
        self.categoria = self.plato.categoria

    def plato_nuevo(self, **cambios):
        datos = {
            "categoria": self.categoria.id, "nombre": "Arepa de huevo", "descripcion": "",
            "precio": "8000", "tiempo_preparacion": 10,
        }
        datos.update(cambios)
        return self.client.post("/api/gestion/platos/", datos, format="json")

    def test_yo_dice_quien_es_administrador(self):
        for usuario, esperado in ((self.demo, False), (self.gerente, True), (self.admin, True)):
            self.client.force_authenticate(usuario)
            self.assertEqual(self.client.get("/api/auth/yo/").data["es_administrador"], esperado)

    def test_personal_normal_lee_pero_no_cambia_nada(self):
        self.client.force_authenticate(self.demo)
        for url in ("/api/gestion/platos/", "/api/gestion/categorias/", "/api/gestion/mesas/", "/api/gestion/estadisticas/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        # Ve también los platos no disponibles
        self.assertIn("Lechona", [p["nombre"] for p in self.client.get("/api/gestion/platos/").data])

        self.assertEqual(self.plato_nuevo().status_code, 403)
        url_plato = f"/api/gestion/platos/{self.plato.id}/"
        self.assertEqual(self.client.patch(url_plato, {"precio": "1"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(url_plato).status_code, 403)
        self.assertEqual(self.client.post("/api/gestion/categorias/", {"nombre": "Sopas"}, format="json").status_code, 403)
        res = self.client.patch(f"/api/gestion/mesas/{self.mesa.id}/", {"activa": False}, format="json")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(self.client.post("/api/gestion/mesas/", {"numero": 9}, format="json").status_code, 403)

        self.plato.refresh_from_db()
        self.assertEqual(self.plato.precio, Decimal("30000"))
        self.assertTrue(Mesa.objects.get(pk=self.mesa.id).activa)

    def test_el_cliente_no_entra_a_gestion(self):
        self.assertIn(self.client.get("/api/gestion/platos/").status_code, (401, 403))

    def test_gerente_puede_crear_un_plato_y_demo_no(self):
        self.client.force_authenticate(self.demo)
        self.assertEqual(self.plato_nuevo().status_code, 403)
        self.client.force_authenticate(self.gerente)
        res = self.plato_nuevo()
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["categoria_nombre"], "Fuertes")
        self.assertTrue(Plato.objects.filter(nombre="Arepa de huevo").exists())

    def test_administrador_crea_edita_y_marca_no_disponible(self):
        self.client.force_authenticate(self.gerente)
        plato_id = self.plato_nuevo().data["id"]
        url = f"/api/gestion/platos/{plato_id}/"

        res = self.client.patch(url, {"precio": "9500", "nombre": "Arepa de huevo costeña"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["precio"], "9500.00")

        self.assertEqual(self.client.patch(url, {"disponible": False}, format="json").status_code, 200)
        self.assertFalse(Plato.objects.get(pk=plato_id).disponible)
        # Y el cliente ya no lo ve en la carta
        self.client.force_authenticate(None)
        nombres = [p["nombre"] for c in self.client.get("/api/menu/").data for p in c["platos"]]
        self.assertNotIn("Arepa de huevo costeña", nombres)

    def test_no_se_borra_un_plato_que_ya_se_pidio(self):
        self.pedir([{"plato": self.plato.id, "cantidad": 1}])
        self.client.force_authenticate(self.gerente)
        res = self.client.delete(f"/api/gestion/platos/{self.plato.id}/")
        self.assertEqual(res.status_code, 400)
        self.assertIn("no disponible", res.data["detail"])
        self.assertTrue(Plato.objects.filter(pk=self.plato.id).exists())
        # Uno que nunca se pidió sí se borra
        self.assertEqual(self.client.delete(f"/api/gestion/platos/{self.agotado.id}/").status_code, 204)

    def test_validaciones_de_precio_y_tiempo(self):
        self.client.force_authenticate(self.gerente)
        for cambios, campo in (
            ({"precio": "0"}, "precio"),
            ({"precio": "-500"}, "precio"),
            ({"tiempo_preparacion": 0}, "tiempo_preparacion"),
            ({"tiempo_preparacion": 181}, "tiempo_preparacion"),
            ({"nombre": ""}, "nombre"),
        ):
            with self.subTest(cambios=cambios):
                res = self.plato_nuevo(**cambios)
                self.assertEqual(res.status_code, 400)
                self.assertIn(campo, res.data)
        self.assertIn("mayor que 0", str(self.plato_nuevo(precio="0").data["precio"]))
        self.assertEqual(self.plato_nuevo(tiempo_preparacion=180).status_code, 201)

    def test_numero_de_mesa_unico(self):
        self.client.force_authenticate(self.gerente)
        res = self.client.post("/api/gestion/mesas/", {"numero": self.mesa.numero, "capacidad": 4}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(str(res.data["numero"][0]), "Ya existe una mesa con ese número.")
        self.assertEqual(self.client.post("/api/gestion/mesas/", {"numero": 7, "capacidad": 2}, format="json").status_code, 201)

    def test_categoria_con_platos_no_se_borra(self):
        self.client.force_authenticate(self.gerente)
        self.assertEqual(self.client.delete(f"/api/gestion/categorias/{self.categoria.id}/").status_code, 400)
        vacia = self.client.post("/api/gestion/categorias/", {"nombre": "Sopas", "orden": 3}, format="json").data
        self.assertEqual(self.client.delete(f"/api/gestion/categorias/{vacia['id']}/").status_code, 204)

    def test_borrar_mesa_solo_si_nunca_tuvo_pedidos(self):
        vacia = Mesa.objects.create(numero=6)
        Llamado.objects.create(mesa=vacia, tipo="mesero")
        self.pedir([{"plato": self.plato.id, "cantidad": 1}])  # la mesa 1 ya tiene un pedido

        self.client.force_authenticate(self.demo)
        self.assertEqual(self.client.delete(f"/api/gestion/mesas/{vacia.id}/").status_code, 403)

        self.client.force_authenticate(self.gerente)
        res = self.client.delete(f"/api/gestion/mesas/{self.mesa.id}/")
        self.assertEqual(res.status_code, 400)
        self.assertIn("desactivarla", res.data["detail"])
        self.assertTrue(Mesa.objects.filter(pk=self.mesa.id).exists())

        self.assertEqual(self.client.delete(f"/api/gestion/mesas/{vacia.id}/").status_code, 204)
        self.assertFalse(Mesa.objects.filter(pk=vacia.id).exists())

    def test_mesa_con_cuenta_abierta_no_se_desactiva(self):
        self.pedir([{"plato": self.plato.id, "cantidad": 1}])
        self.client.force_authenticate(self.gerente)
        res = self.client.patch(f"/api/gestion/mesas/{self.mesa.id}/", {"activa": False}, format="json")
        self.assertEqual(res.status_code, 400)
        otra = Mesa.objects.create(numero=5)
        res = self.client.patch(f"/api/gestion/mesas/{otra.id}/", {"activa": False}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data["activa"])

    def test_estadisticas_excluyen_cancelados_y_cuentan_los_platos(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo

        bogota = ZoneInfo("America/Bogota")
        jugo = Plato.objects.create(categoria=self.categoria, nombre="Jugo", precio=Decimal("5000"))

        def pedido(momento, platos, estado="entregado"):
            p = Pedido.objects.create(mesa=self.mesa, estado=estado, pagado=True)
            Pedido.objects.filter(pk=p.pk).update(creado=momento)
            for plato, cantidad in platos:
                ItemPedido.objects.create(pedido=p, plato=plato, cantidad=cantidad, precio_unitario=plato.precio)

        # Viernes 4 de diciembre, 11:30 p. m. en Bogotá (ya es sábado en UTC): debe contar el viernes
        pedido(datetime(2026, 12, 4, 23, 30, tzinfo=bogota), [(self.plato, 2), (jugo, 1)])
        pedido(datetime(2026, 12, 5, 13, 0, tzinfo=bogota), [(jugo, 3)])
        pedido(datetime(2026, 12, 5, 13, 15, tzinfo=bogota), [(self.plato, 5)], estado="cancelado")

        self.client.force_authenticate(self.demo)
        res = self.client.get("/api/gestion/estadisticas/", {"desde": "2026-12-01", "hasta": "2026-12-07"})
        self.assertEqual(res.status_code, 200)
        d = res.data

        self.assertEqual(d["resumen"], {"total": "80000.00", "pedidos": 2, "ticket_promedio": "40000.00"})
        top = {p["nombre"]: (p["cantidad"], p["ingresos"]) for p in d["platos_mas_pedidos"]}
        self.assertEqual(top, {"Jugo": (4, "20000.00"), "Ajiaco": (2, "60000.00")})  # el cancelado no suma
        self.assertEqual(d["platos_mas_pedidos"][0]["nombre"], "Jugo")

        por_dia = {x["fecha"]: (x["pedidos"], x["ingresos"]) for x in d["por_dia"]}
        self.assertEqual(len(d["por_dia"]), 7)
        self.assertEqual(por_dia["2026-12-04"], (1, "65000.00"))
        self.assertEqual(por_dia["2026-12-05"], (1, "15000.00"))
        semana = {x["dia"]: x["pedidos"] for x in d["por_dia_semana"]}
        self.assertEqual((semana["Viernes"], semana["Sábado"]), (1, 1))
        horas = {x["hora"]: x["pedidos"] for x in d["por_hora"]}
        self.assertEqual((horas[23], horas[13]), (1, 1))
        self.assertEqual(d["cancelaciones"]["cantidad"], 1)

    def test_rango_de_fechas_invalido(self):
        self.client.force_authenticate(self.demo)
        res = self.client.get("/api/gestion/estadisticas/", {"desde": "2026-12-10", "hasta": "2026-12-01"})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(self.client.get("/api/gestion/estadisticas/", {"desde": "ayer"}).status_code, 400)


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

    def test_crear_gerente_genera_clave_y_no_la_cambia_si_ya_existe(self):
        from io import StringIO
        from unittest.mock import patch

        from django.core.management import call_command

        with patch.dict("os.environ", {}, clear=False) as entorno:
            entorno.pop("GERENTE_PASSWORD", None)
            salida = StringIO()
            call_command("crear_gerente", stdout=salida)
            clave = salida.getvalue().split("Clave generada: ")[1].split()[0]
            self.assertEqual(len(clave), 16)
            gerente = get_user_model().objects.get(username="gerente")
            self.assertTrue(gerente.check_password(clave))
            self.assertTrue(gerente.is_staff)
            self.assertFalse(gerente.is_superuser)
            self.assertTrue(gerente.groups.filter(name="Administradores").exists())

            salida = StringIO()
            call_command("crear_gerente", stdout=salida)  # ya existe: misma clave
            self.assertIn("ya existía", salida.getvalue())
            gerente.refresh_from_db()
            self.assertTrue(gerente.check_password(clave))

            call_command("crear_gerente", "--nueva-clave", stdout=StringIO())
            gerente.refresh_from_db()
            self.assertFalse(gerente.check_password(clave))

        with patch.dict("os.environ", {"GERENTE_PASSWORD": "clave-del-entorno"}):
            call_command("crear_gerente", stdout=StringIO())
        gerente.refresh_from_db()
        self.assertTrue(gerente.check_password("clave-del-entorno"))

    def test_historial_demo_no_se_duplica_y_reiniciar_no_lo_borra(self):
        from io import StringIO

        from django.core.management import call_command

        call_command("generar_historial_demo", "--dias", "14", "--semilla", "1", stdout=StringIO())
        primera = Pedido.objects.filter(es_historial=True).count()
        self.assertGreater(primera, 14)
        self.assertFalse(Pedido.objects.filter(es_historial=True, pagado=False).exists())
        self.assertTrue(Pedido.objects.filter(es_historial=True, estado="cancelado").exclude(motivo_cancelacion="").exists())

        call_command("generar_historial_demo", "--dias", "14", "--semilla", "1", stdout=StringIO())
        self.assertEqual(Pedido.objects.filter(es_historial=True).count(), primera)

        self.pedir([{"plato": self.plato.id, "cantidad": 1}])  # un pedido abierto de verdad
        call_command("reiniciar_demo", stdout=StringIO())
        self.assertEqual(Pedido.objects.filter(es_historial=True).count(), primera)
        self.assertFalse(Pedido.objects.filter(pagado=False).exists())

        # El historial no le avisa a la cocina de cancelaciones "recientes"
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get("/api/staff/pedidos/", {"cancelados_cliente": 1}).data, [])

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
