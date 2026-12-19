from django.urls import include, path
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.routers import DefaultRouter

from . import gestion, views

router = DefaultRouter()
router.register("pedidos", views.PedidoStaffViewSet, basename="staff-pedidos")
router.register("platos", views.PlatoStaffViewSet, basename="staff-platos")
router.register("llamados", views.LlamadoStaffViewSet, basename="staff-llamados")
router.register("mesas", views.MesaStaffViewSet, basename="staff-mesas")

# Gestión: carta, mesas y estadísticas (el personal normal solo lee; ver permisos.py)
router_gestion = DefaultRouter()
router_gestion.register("categorias", gestion.CategoriaGestionViewSet, basename="gestion-categorias")
router_gestion.register("platos", gestion.PlatoGestionViewSet, basename="gestion-platos")
router_gestion.register("mesas", gestion.MesaGestionViewSet, basename="gestion-mesas")

urlpatterns = [
    # Cliente
    path("menu/", views.menu, name="menu"),
    path("mesas/<uuid:token>/", views.mesa_detalle, name="mesa-detalle"),
    path("mesas/<uuid:token>/pedidos/", views.mesa_pedidos, name="mesa-pedidos"),
    path(
        "mesas/<uuid:token>/pedidos/<int:pedido_id>/cancelar/",
        views.mesa_cancelar_pedido,
        name="mesa-cancelar-pedido",
    ),
    path("mesas/<uuid:token>/llamar/", views.mesa_llamar, name="mesa-llamar"),
    path("mesas/<uuid:token>/qr.svg", views.mesa_qr, name="mesa-qr"),
    # Personal
    path("auth/login/", obtain_auth_token, name="login"),
    path("auth/yo/", views.yo, name="yo"),
    path("staff/", include(router.urls)),
    path("gestion/estadisticas/", gestion.estadisticas_view, name="gestion-estadisticas"),
    path("gestion/", include(router_gestion.urls)),
]
