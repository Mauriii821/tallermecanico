from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin

from .models import (
    Cliente,
    DetalleRepuesto,
    DetalleServicio,
    Historial,
    OrdenTrabajo,
    Perfil,
    Repuesto,
    Servicio,
    Vehiculo,
)

User = get_user_model()


class PerfilInline(admin.StackedInline):
    model = Perfil
    can_delete = False


admin.site.unregister(User)


@admin.register(User)
class UsuarioAdmin(UserAdmin):
    inlines = [PerfilInline]
    list_display = ("username", "first_name", "last_name", "email", "is_active", "is_staff")

    def get_inline_instances(self, request, obj=None):
        # Al crear un usuario el perfil lo genera la señal post_save,
        # por eso el inline solo se muestra al editar.
        if obj is None:
            return []
        return super().get_inline_instances(request, obj)


class VehiculoInline(admin.TabularInline):
    model = Vehiculo
    extra = 0


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ("nombre", "rut", "telefono", "email")
    search_fields = ("nombre", "rut", "email")
    inlines = [VehiculoInline]


@admin.register(Vehiculo)
class VehiculoAdmin(admin.ModelAdmin):
    list_display = ("patente", "marca", "modelo", "anio", "cliente", "kilometraje")
    search_fields = ("patente", "marca", "modelo", "cliente__nombre")
    list_filter = ("marca",)


@admin.register(Servicio)
class ServicioAdmin(admin.ModelAdmin):
    list_display = ("nombre", "precio", "duracion_horas", "activo")
    list_filter = ("activo",)


@admin.register(Repuesto)
class RepuestoAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nombre", "marca", "precio", "stock", "stock_minimo")
    search_fields = ("codigo", "nombre")


class DetalleServicioInline(admin.TabularInline):
    model = DetalleServicio
    extra = 0


class DetalleRepuestoInline(admin.TabularInline):
    model = DetalleRepuesto
    extra = 0


@admin.register(OrdenTrabajo)
class OrdenTrabajoAdmin(admin.ModelAdmin):
    list_display = ("id", "vehiculo", "mecanico", "estado", "prioridad", "fecha_ingreso")
    list_filter = ("estado", "prioridad", "mecanico")
    search_fields = ("vehiculo__patente", "vehiculo__cliente__nombre")
    inlines = [DetalleServicioInline, DetalleRepuestoInline]


@admin.register(Historial)
class HistorialAdmin(admin.ModelAdmin):
    list_display = ("fecha", "usuario", "accion", "entidad", "descripcion")
    list_filter = ("accion", "entidad")
    search_fields = ("descripcion",)

    def has_change_permission(self, request, obj=None):
        return False  # el historial no se modifica
