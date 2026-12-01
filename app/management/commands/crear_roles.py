from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

from app.roles import ADMINISTRADOR, CLIENTE, MECANICO, RECEPCIONISTA

# Permisos de Django asociados a cada rol (además de las restricciones de las vistas).
PERMISOS = {
    ADMINISTRADOR: "__all__",
    RECEPCIONISTA: [
        "view_cliente", "add_cliente", "change_cliente",
        "view_vehiculo", "add_vehiculo", "change_vehiculo",
        "view_ordentrabajo", "add_ordentrabajo", "change_ordentrabajo",
        "view_servicio", "view_repuesto", "view_historial",
    ],
    MECANICO: [
        "view_vehiculo", "view_ordentrabajo", "change_ordentrabajo",
        "view_servicio", "view_repuesto",
        "add_detalleservicio", "delete_detalleservicio",
        "add_detallerepuesto", "delete_detallerepuesto",
    ],
    CLIENTE: [],  # sin permisos de Django: solo ve sus órdenes en el portal
}


class Command(BaseCommand):
    help = "Crea los grupos de roles (Administrador, Recepcionista, Mecánico, Cliente) con sus permisos."

    def handle(self, *args, **options):
        permisos_taller = Permission.objects.filter(content_type__app_label="app")
        for rol, codigos in PERMISOS.items():
            grupo, creado = Group.objects.get_or_create(name=rol)
            if codigos == "__all__":
                grupo.permissions.set(permisos_taller)
            else:
                grupo.permissions.set(permisos_taller.filter(codename__in=codigos))
            self.stdout.write(f"  {'Creado' if creado else 'Actualizado'} rol {rol} "
                              f"({grupo.permissions.count()} permisos)")
        self.stdout.write(self.style.SUCCESS("Roles listos."))
