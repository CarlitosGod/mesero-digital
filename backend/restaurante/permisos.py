"""Dos niveles de personal.

- Administrador: superusuario o miembro del grupo "Administradores". Maneja la carta y las mesas.
- Personal normal (is_staff, como el usuario demo): cocina y salón, y Gestión en solo lectura.
"""

from rest_framework.permissions import SAFE_METHODS, BasePermission

GRUPO_ADMINISTRADORES = "Administradores"


def es_administrador(user) -> bool:
    if not (user and user.is_authenticated and user.is_active):
        return False
    return user.is_superuser or user.groups.filter(name=GRUPO_ADMINISTRADORES).exists()


class GestionPermiso(BasePermission):
    """Todo el personal puede leer Gestión; solo el administrador puede crear, editar o borrar."""

    message = "Solo el administrador puede hacer cambios en Gestión."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated and user.is_staff):
            return False
        return request.method in SAFE_METHODS or es_administrador(user)
