"""
Modelos del sistema de administración de talleres mecánicos.

Entidades propias (RF02):
    Cliente 1 ── N Vehiculo 1 ── N OrdenTrabajo N ── 1 Usuario (mecánico)
    OrdenTrabajo 1 ── N DetalleServicio N ── 1 Servicio
    OrdenTrabajo 1 ── N DetalleRepuesto N ── 1 Repuesto
    Historial: registro de operaciones de los usuarios (RF12)
    Perfil 1 ── 1 Usuario: datos personales adicionales (RF07)
"""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

from .roles import rol_de
from .validators import validar_patente, validar_rut, validar_telefono


class Cliente(models.Model):
    nombre = models.CharField("nombre completo", max_length=100)
    rut = models.CharField("RUT", max_length=12, unique=True, validators=[validar_rut],
                           help_text="Ejemplo: 12.345.678-5")
    telefono = models.CharField("teléfono", max_length=15, validators=[validar_telefono])
    email = models.EmailField("correo electrónico", blank=True,
                              help_text="Se usa para avisar cuando el vehículo está listo.")
    direccion = models.CharField("dirección", max_length=200, blank=True)
    creado = models.DateTimeField(auto_now_add=True)
    # Cuenta con la que el cliente entra al portal y ve solo sus órdenes
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="cliente", verbose_name="cuenta de acceso",
    )

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return f"{self.nombre} ({self.rut})"

    def get_absolute_url(self):
        return reverse("cliente_detalle", args=[self.pk])


class Vehiculo(models.Model):
    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT, related_name="vehiculos")
    patente = models.CharField(max_length=8, unique=True, validators=[validar_patente],
                               help_text="Formatos: AB1234 o BCDF12")
    marca = models.CharField(max_length=50)
    modelo = models.CharField(max_length=50)
    anio = models.PositiveIntegerField("año", validators=[MinValueValidator(1950)])
    color = models.CharField(max_length=30, blank=True)
    kilometraje = models.PositiveIntegerField("kilometraje actual", default=0)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["patente"]
        verbose_name = "vehículo"

    def __str__(self):
        return f"{self.patente} - {self.marca} {self.modelo}"

    def clean(self):
        if self.anio and self.anio > timezone.now().year + 1:
            raise ValidationError({"anio": "El año del vehículo no puede ser posterior al próximo año."})

    def get_absolute_url(self):
        return reverse("vehiculo_detalle", args=[self.pk])

    @property
    def orden_activa(self):
        return self.ordenes.filter(estado__in=ESTADOS_ACTIVOS).first()


class Servicio(models.Model):
    """Catálogo de servicios que ofrece el taller (mano de obra)."""

    nombre = models.CharField(max_length=100, unique=True)
    descripcion = models.TextField("descripción", blank=True)
    precio = models.PositiveIntegerField("precio (CLP)", validators=[MinValueValidator(1000)])
    duracion_horas = models.DecimalField("duración estimada (horas)", max_digits=4, decimal_places=1,
                                         validators=[MinValueValidator(Decimal("0.5"))])
    activo = models.BooleanField(default=True, help_text="Los servicios inactivos no se pueden agregar a órdenes.")

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Repuesto(models.Model):
    codigo = models.CharField("código", max_length=20, unique=True)
    nombre = models.CharField(max_length=100)
    marca = models.CharField(max_length=50, blank=True)
    precio = models.PositiveIntegerField("precio unitario (CLP)", validators=[MinValueValidator(100)])
    stock = models.PositiveIntegerField(default=0)
    stock_minimo = models.PositiveIntegerField("stock mínimo", default=3)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"

    @property
    def stock_bajo(self):
        return self.stock <= self.stock_minimo


class OrdenTrabajo(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        EN_PROCESO = "EN_PROCESO", "En proceso"
        FINALIZADA = "FINALIZADA", "Finalizada"
        ENTREGADA = "ENTREGADA", "Entregada"
        CANCELADA = "CANCELADA", "Cancelada"

    class Prioridad(models.TextChoices):
        BAJA = "BAJA", "Baja"
        MEDIA = "MEDIA", "Media"
        ALTA = "ALTA", "Alta"

    vehiculo = models.ForeignKey(Vehiculo, on_delete=models.PROTECT, related_name="ordenes", verbose_name="vehículo")
    mecanico = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="ordenes_asignadas", verbose_name="mecánico asignado",
    )
    creada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="ordenes_creadas",
    )
    descripcion_problema = models.TextField("problema informado por el cliente")
    diagnostico = models.TextField("diagnóstico del mecánico", blank=True)
    kilometraje_ingreso = models.PositiveIntegerField("kilometraje al ingreso")
    prioridad = models.CharField(max_length=10, choices=Prioridad.choices, default=Prioridad.MEDIA)
    estado = models.CharField(max_length=15, choices=Estado.choices, default=Estado.PENDIENTE, db_index=True)
    fecha_ingreso = models.DateTimeField(default=timezone.now, db_index=True)
    fecha_estimada_entrega = models.DateField("fecha estimada de entrega", null=True, blank=True)
    fecha_finalizacion = models.DateTimeField(null=True, blank=True)
    fecha_entrega = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-fecha_ingreso"]
        verbose_name = "orden de trabajo"
        verbose_name_plural = "órdenes de trabajo"

    def __str__(self):
        return f"{self.numero} - {self.vehiculo.patente}"

    def get_absolute_url(self):
        return reverse("orden_detalle", args=[self.pk])

    @property
    def numero(self):
        return f"OT-{self.pk:05d}" if self.pk else "OT-nueva"

    @property
    def esta_activa(self):
        return self.estado in ESTADOS_ACTIVOS

    @property
    def total_servicios(self):
        return sum(d.precio for d in self.servicios.all())

    @property
    def total_repuestos(self):
        return sum(d.subtotal for d in self.repuestos.all())

    @property
    def total(self):
        return self.total_servicios + self.total_repuestos

    def estados_siguientes(self):
        return TRANSICIONES.get(self.estado, [])

    def clean(self):
        # Regla de negocio: un vehículo no puede tener dos órdenes activas a la vez.
        if self.vehiculo_id and self.estado in ESTADOS_ACTIVOS:
            otras = OrdenTrabajo.objects.filter(vehiculo_id=self.vehiculo_id, estado__in=ESTADOS_ACTIVOS)
            if self.pk:
                otras = otras.exclude(pk=self.pk)
            otra = otras.first()
            if otra:
                raise ValidationError(
                    f"El vehículo ya tiene la orden {otra.numero} en estado "
                    f"'{otra.get_estado_display()}'. Debe finalizarla o cancelarla antes de abrir otra."
                )


ESTADOS_ACTIVOS = [OrdenTrabajo.Estado.PENDIENTE, OrdenTrabajo.Estado.EN_PROCESO]
ESTADOS_CERRADOS = [OrdenTrabajo.Estado.FINALIZADA, OrdenTrabajo.Estado.ENTREGADA]

# Flujo permitido entre estados (RF10)
TRANSICIONES = {
    OrdenTrabajo.Estado.PENDIENTE: [OrdenTrabajo.Estado.EN_PROCESO, OrdenTrabajo.Estado.CANCELADA],
    OrdenTrabajo.Estado.EN_PROCESO: [OrdenTrabajo.Estado.FINALIZADA, OrdenTrabajo.Estado.CANCELADA],
    OrdenTrabajo.Estado.FINALIZADA: [OrdenTrabajo.Estado.ENTREGADA],
    OrdenTrabajo.Estado.ENTREGADA: [],
    OrdenTrabajo.Estado.CANCELADA: [],
}


class DetalleServicio(models.Model):
    orden = models.ForeignKey(OrdenTrabajo, on_delete=models.CASCADE, related_name="servicios")
    servicio = models.ForeignKey(Servicio, on_delete=models.PROTECT, related_name="detalles")
    precio = models.PositiveIntegerField(help_text="Precio del servicio al momento de agregarlo.")
    agregado = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "servicio de la orden"
        verbose_name_plural = "servicios de la orden"
        constraints = [
            models.UniqueConstraint(fields=["orden", "servicio"], name="servicio_unico_por_orden"),
        ]

    def __str__(self):
        return f"{self.servicio} en {self.orden.numero}"


class DetalleRepuesto(models.Model):
    orden = models.ForeignKey(OrdenTrabajo, on_delete=models.CASCADE, related_name="repuestos")
    repuesto = models.ForeignKey(Repuesto, on_delete=models.PROTECT, related_name="detalles")
    cantidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    precio_unitario = models.PositiveIntegerField()
    agregado = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "repuesto de la orden"
        verbose_name_plural = "repuestos de la orden"

    def __str__(self):
        return f"{self.cantidad} x {self.repuesto.nombre} en {self.orden.numero}"

    @property
    def subtotal(self):
        return self.cantidad * self.precio_unitario


class Historial(models.Model):
    """Registro de operaciones relevantes realizadas por los usuarios (RF12)."""

    class Accion(models.TextChoices):
        CREAR = "CREAR", "Creación"
        EDITAR = "EDITAR", "Modificación"
        ELIMINAR = "ELIMINAR", "Eliminación"
        ESTADO = "ESTADO", "Cambio de estado"
        SESION = "SESION", "Sesión"
        EXPORTAR = "EXPORTAR", "Exportación"

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                related_name="historial")
    accion = models.CharField("acción", max_length=10, choices=Accion.choices)
    entidad = models.CharField(max_length=50)
    objeto_id = models.PositiveIntegerField(null=True, blank=True)
    descripcion = models.CharField("descripción", max_length=255)
    fecha = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "registro de historial"
        verbose_name_plural = "historial de operaciones"

    def __str__(self):
        return f"{self.fecha:%d-%m-%Y %H:%M} {self.usuario} {self.get_accion_display()}: {self.descripcion}"


class Perfil(models.Model):
    """Información personal adicional del usuario del sistema."""

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil"
    )
    telefono = models.CharField("teléfono", max_length=15, blank=True, validators=[validar_telefono])
    especialidad = models.CharField(
        max_length=100, blank=True, help_text="Para mecánicos: motor, frenos, electricidad, etc."
    )
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "perfil"
        verbose_name_plural = "perfiles"

    def __str__(self):
        return f"Perfil de {self.usuario.get_username()}"

    @property
    def rol(self):
        return rol_de(self.usuario) or "Sin rol"
