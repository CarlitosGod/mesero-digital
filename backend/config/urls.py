from django.conf import settings
from django.contrib import admin
from django.http import FileResponse
from django.shortcuts import redirect
from django.urls import include, path, re_path


def frontend(request):
    """Entrega el index.html de Angular para cualquier ruta del frontend (/mesa/..., /cocina, /salon).
    Si el frontend no está compilado (modo desarrollo) manda al admin."""
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        return redirect("/admin/")
    return FileResponse(open(index, "rb"), content_type="text/html")


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("restaurante.urls")),
    re_path(r"^(?!api/|admin/|static/).*$", frontend),
]
