"""
Roles del sistema y control de acceso.

Los roles se implementan con grupos de Django (django.contrib.auth.models.Group).
Un usuario pertenece a un solo grupo de rol; el superusuario se considera
Administrador.

Este archivo contiene:
  - Los nombres de los roles y funciones para consultarlos.
  - El decorador @rol_requerido y el mixin RolRequeridoMixin que protegen las
    vistas. Si el usuario no ha iniciado sesión se redirige al login; si su rol
    no tiene acceso se responde 403, incluso al escribir la URL directamente.
  - El context processor rol_usuario, que deja el rol disponible en las plantillas.
"""
from functools import wraps

from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

ADMINISTRADOR = "Administrador"
RECEPCIONISTA = "Recepcionista"
MECANICO = "Mecánico"
CLIENTE = "Cliente"

ROLES = [ADMINISTRADOR, RECEPCIONISTA, MECANICO, CLIENTE]

# Roles del personal del taller. El rol Cliente no se asigna desde "Usuarios":
# su cuenta se crea desde la ficha del cliente para quedar ligada a su nombre y RUT.
ROLES_PERSONAL = [ADMINISTRADOR, RECEPCIONISTA, MECANICO]
ROLES_CHOICES = [(rol, rol) for rol in ROLES_PERSONAL]

# Atajos para los permisos más usados en las vistas
GESTION = (ADMINISTRADOR, RECEPCIONISTA)
TODOS = (ADMINISTRADOR, RECEPCIONISTA, MECANICO)  # todo el personal (no incluye Cliente)


def rol_de(user):
    """Devuelve el nombre del rol del usuario o None si no tiene rol."""
    if user is None or not user.is_authenticated:
        return None
    # Se guarda en caché en el objeto usuario para no repetir la consulta.
    if hasattr(user, "_rol_cache"):
        return user._rol_cache
    if user.is_superuser:
        rol = ADMINISTRADOR
    else:
        grupos = set(user.groups.values_list("name", flat=True))
        rol = next((r for r in ROLES if r in grupos), None)
    user._rol_cache = rol
    return rol


def tiene_rol(user, *roles):
    return rol_de(user) in roles


def es_admin(user):
    return tiene_rol(user, ADMINISTRADOR)


def es_recepcionista(user):
    return tiene_rol(user, RECEPCIONISTA)


def es_mecanico(user):
    return tiene_rol(user, MECANICO)


def asignar_rol(user, rol):
    """Deja al usuario únicamente en el grupo del rol indicado."""
    from django.contrib.auth.models import Group

    grupos_rol = Group.objects.filter(name__in=ROLES)
    user.groups.remove(*grupos_rol)
    if rol:
        grupo, _ = Group.objects.get_or_create(name=rol)
        user.groups.add(grupo)
    if hasattr(user, "_rol_cache"):
        del user._rol_cache


# ---------------------------------------------------------------------------
# Protección de vistas
# ---------------------------------------------------------------------------
def rol_requerido(*roles):
    def decorador(vista):
        @wraps(vista)
        def _envoltura(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if roles and not tiene_rol(request.user, *roles):
                raise PermissionDenied("Su rol no tiene acceso a esta sección.")
            return vista(request, *args, **kwargs)

        return _envoltura

    return decorador


class RolRequeridoMixin(LoginRequiredMixin):
    """Mixin para vistas basadas en clases. Definir `roles = (...)`."""

    roles = ()

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if self.roles and not tiene_rol(request.user, *self.roles):
            raise PermissionDenied("Su rol no tiene acceso a esta sección.")
        return super().dispatch(request, *args, **kwargs)


# ---------------------------------------------------------------------------
# Context processor (configurado en settings.TEMPLATES)
# ---------------------------------------------------------------------------
def rol_usuario(request):
    """Deja disponible el rol del usuario en todas las plantillas."""
    rol = rol_de(getattr(request, "user", None))
    return {
        "rol_actual": rol,
        "es_admin": rol == ADMINISTRADOR,
        "es_recepcionista": rol == RECEPCIONISTA,
        "es_mecanico": rol == MECANICO,
        "es_gestion": rol in (ADMINISTRADOR, RECEPCIONISTA),
        "es_cliente": rol == CLIENTE,
    }
