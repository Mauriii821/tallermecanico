"""Señales: perfil automático para cada usuario e historial de inicio/cierre de sesión."""
from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.db.models.signals import post_save
from django.dispatch import receiver

from .logica import registrar_historial
from .models import Perfil


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def crear_perfil(sender, instance, created, **kwargs):
    """Cada usuario nuevo recibe automáticamente su perfil."""
    if created:
        Perfil.objects.get_or_create(usuario=instance)


@receiver(user_logged_in)
def registrar_inicio_sesion(sender, request, user, **kwargs):
    registrar_historial(user, "SESION", "Sesión", "Inició sesión en el sistema")


@receiver(user_logged_out)
def registrar_cierre_sesion(sender, request, user, **kwargs):
    if user is None:
        return
    registrar_historial(user, "SESION", "Sesión", "Cerró sesión en el sistema")
