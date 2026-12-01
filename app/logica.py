"""
Reglas de negocio y consultas del taller (RF04, RF09, RF10, RF12).

Toda operación que cambie el estado de una orden o el stock de repuestos pasa
por estas funciones, tanto desde las vistas web como desde la API, para que
las reglas se apliquen siempre igual.

Reglas implementadas:
  1. Un vehículo no puede tener dos órdenes activas (pendiente / en proceso).
  2. No se pueden usar más repuestos que el stock disponible; el stock se
     descuenta al agregar y se devuelve al quitar o al cancelar la orden.
  3. Los estados solo avanzan según el flujo definido en TRANSICIONES y según
     el rol del usuario (el mecánico trabaja, la recepción entrega o cancela).
  4. Una orden no se puede finalizar sin mecánico, sin diagnóstico y sin al
     menos un servicio realizado.
  5. Las órdenes finalizadas, entregadas o canceladas ya no se pueden modificar.
"""
import logging
from datetime import datetime, time, timedelta

from django.db import IntegrityError, transaction
from django.db.models import F, IntegerField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import DetalleRepuesto, DetalleServicio, Historial, OrdenTrabajo, Repuesto
from .roles import ADMINISTRADOR, CLIENTE, MECANICO, RECEPCIONISTA, rol_de
from .validators import normalizar_patente

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Historial de operaciones (RF12)
# ---------------------------------------------------------------------------
def registrar_historial(usuario, accion, entidad, descripcion, objeto_id=None):
    """Guarda quién hizo qué y cuándo. Nunca interrumpe la operación principal."""
    try:
        Historial.objects.create(
            usuario=usuario if (usuario is not None and usuario.is_authenticated) else None,
            accion=accion,
            entidad=entidad,
            objeto_id=objeto_id,
            descripcion=str(descripcion)[:255],
        )
    except Exception:  # pragma: no cover - el historial no debe botar la aplicación
        logger.exception("No se pudo registrar el historial")


# ---------------------------------------------------------------------------
# Consultas para listados, dashboard y reportes (RF08, RF09, RF11)
# ---------------------------------------------------------------------------
def inicio_del_dia(fecha):
    """Fecha local -> datetime con zona horaria (funciona igual en SQLite, MySQL y PostgreSQL)."""
    try:
        return timezone.make_aware(datetime.combine(fecha, time.min))
    except Exception:
        # En Chile el cambio de horario ocurre a medianoche: esa hora puede no existir
        return timezone.make_aware(datetime.combine(fecha, time(1, 0)))


def con_totales(qs):
    """Agrega a cada orden el campo `total_calc` (servicios + repuestos) calculado en la base de datos."""
    servicios = (
        DetalleServicio.objects.filter(orden=OuterRef("pk"))
        .values("orden")
        .annotate(s=Sum("precio"))
        .values("s")
    )
    repuestos = (
        DetalleRepuesto.objects.filter(orden=OuterRef("pk"))
        .values("orden")
        .annotate(s=Sum(F("cantidad") * F("precio_unitario")))
        .values("s")
    )
    return qs.annotate(
        total_serv=Coalesce(Subquery(servicios, output_field=IntegerField()), Value(0), output_field=IntegerField()),
        total_rep=Coalesce(Subquery(repuestos, output_field=IntegerField()), Value(0), output_field=IntegerField()),
    ).annotate(total_calc=F("total_serv") + F("total_rep"))


def filtrar_ordenes(qs, datos):
    """Aplica búsqueda, filtros y orden a partir del cleaned_data de FiltroOrdenesForm."""
    q = (datos.get("q") or "").strip()
    if q:
        condicion = (
            Q(vehiculo__patente__icontains=normalizar_patente(q))
            | Q(vehiculo__cliente__nombre__icontains=q)
            | Q(vehiculo__cliente__rut__icontains=q.replace(".", ""))
            | Q(vehiculo__marca__icontains=q)
            | Q(vehiculo__modelo__icontains=q)
        )
        numero = q.upper().replace("OT-", "").lstrip("0")
        if numero.isdigit():
            condicion |= Q(pk=int(numero))
        qs = qs.filter(condicion)
    if datos.get("estado"):
        qs = qs.filter(estado=datos["estado"])
    if datos.get("prioridad"):
        qs = qs.filter(prioridad=datos["prioridad"])
    if datos.get("mecanico"):
        qs = qs.filter(mecanico=datos["mecanico"])
    if datos.get("desde"):
        qs = qs.filter(fecha_ingreso__gte=inicio_del_dia(datos["desde"]))
    if datos.get("hasta"):
        qs = qs.filter(fecha_ingreso__lt=inicio_del_dia(datos["hasta"] + timedelta(days=1)))
    qs = qs.order_by(datos.get("orden") or "-fecha_ingreso", "-pk")
    return qs


def describir_filtros(datos):
    """Texto legible de los filtros usados (se imprime en los reportes exportados)."""
    partes = []
    if datos.get("q"):
        partes.append(f"búsqueda '{datos['q']}'")
    if datos.get("estado"):
        partes.append(f"estado {OrdenTrabajo.Estado(datos['estado']).label}")
    if datos.get("prioridad"):
        partes.append(f"prioridad {datos['prioridad'].lower()}")
    if datos.get("mecanico"):
        m = datos["mecanico"]
        partes.append(f"mecánico {m.get_full_name() or m.username}")
    if datos.get("desde"):
        partes.append(f"desde {datos['desde']:%d-%m-%Y}")
    if datos.get("hasta"):
        partes.append(f"hasta {datos['hasta']:%d-%m-%Y}")
    return ", ".join(partes) if partes else "sin filtros (todas las órdenes)"


# ---------------------------------------------------------------------------
# Reglas de negocio
# ---------------------------------------------------------------------------
Estado = OrdenTrabajo.Estado


class ReglaNegocioError(Exception):
    """Error que se muestra al usuario cuando una operación no está permitida."""


# ---------------------------------------------------------------------------
# Permisos sobre una orden en particular
# ---------------------------------------------------------------------------
def cliente_de(user):
    """Ficha de cliente ligada a la cuenta, o None si la cuenta no es de un cliente."""
    from .models import Cliente

    if user is None or not user.is_authenticated:
        return None
    return Cliente.objects.filter(usuario=user).first()


def puede_ver_orden(user, orden):
    rol = rol_de(user)
    if rol in (ADMINISTRADOR, RECEPCIONISTA):
        return True
    if rol == CLIENTE:
        # El cliente solo ve las órdenes de los vehículos registrados a su nombre y RUT
        return orden.vehiculo.cliente.usuario_id == user.pk
    return rol == MECANICO and orden.mecanico_id == user.pk


def puede_trabajar_orden(user, orden):
    """Agregar servicios/repuestos o registrar diagnóstico (nunca el cliente)."""
    return rol_de(user) != CLIENTE and puede_ver_orden(user, orden)


def ordenes_visibles(user, queryset=None):
    """El mecánico solo ve las órdenes que tiene asignadas."""
    qs = queryset if queryset is not None else OrdenTrabajo.objects.all()
    if rol_de(user) == MECANICO:
        return qs.filter(mecanico=user)
    if rol_de(user) == CLIENTE:
        return qs.filter(vehiculo__cliente__usuario=user)
    if rol_de(user) in (ADMINISTRADOR, RECEPCIONISTA):
        return qs
    return qs.none()


# Qué roles pueden llevar una orden a cada estado
ROLES_POR_ESTADO = {
    Estado.EN_PROCESO: (ADMINISTRADOR, MECANICO),
    Estado.FINALIZADA: (ADMINISTRADOR, MECANICO),
    Estado.ENTREGADA: (ADMINISTRADOR, RECEPCIONISTA),
    Estado.CANCELADA: (ADMINISTRADOR, RECEPCIONISTA),
}


def estados_permitidos(user, orden):
    """Estados a los que este usuario puede mover la orden (para mostrar botones)."""
    rol = rol_de(user)
    permitidos = []
    for estado in orden.estados_siguientes():
        if rol not in ROLES_POR_ESTADO.get(estado, ()):
            continue
        if rol == MECANICO and orden.mecanico_id != user.pk:
            continue
        permitidos.append(estado)
    return permitidos


def validar_orden_editable(orden):
    if not orden.esta_activa:
        raise ReglaNegocioError(
            f"La orden {orden.numero} está '{orden.get_estado_display()}' y ya no se puede modificar."
        )


# ---------------------------------------------------------------------------
# Cambio de estado (RF10)
# ---------------------------------------------------------------------------
def cambiar_estado(orden, nuevo_estado, usuario, enlace_seguimiento=None):
    nuevo_estado = Estado(nuevo_estado)
    anterior = Estado(orden.estado)

    if nuevo_estado not in orden.estados_siguientes():
        raise ReglaNegocioError(
            f"No se puede pasar de '{anterior.label}' a '{nuevo_estado.label}'."
        )
    if nuevo_estado not in estados_permitidos(usuario, orden):
        raise ReglaNegocioError("Su rol no puede realizar este cambio de estado en esta orden.")

    if nuevo_estado in (Estado.EN_PROCESO, Estado.FINALIZADA) and not orden.mecanico_id:
        raise ReglaNegocioError("Debe asignar un mecánico antes de iniciar o finalizar el trabajo.")
    if nuevo_estado == Estado.FINALIZADA:
        if not orden.diagnostico.strip():
            raise ReglaNegocioError("Registre el diagnóstico antes de finalizar la orden.")
        if not orden.servicios.exists():
            raise ReglaNegocioError("Agregue al menos un servicio realizado antes de finalizar la orden.")

    with transaction.atomic():
        if nuevo_estado == Estado.CANCELADA:
            devolver_stock_orden(orden)
        if nuevo_estado == Estado.FINALIZADA:
            orden.fecha_finalizacion = timezone.now()
        if nuevo_estado == Estado.ENTREGADA:
            orden.fecha_entrega = timezone.now()
        orden.estado = nuevo_estado
        orden.save()
        registrar_historial(
            usuario, "ESTADO", "Orden de trabajo",
            f"{orden.numero}: {anterior.label} → {nuevo_estado.label}", orden.pk,
        )

    if nuevo_estado == Estado.FINALIZADA:
        # Funcionalidad adicional (RF15): aviso por correo con el comprobante PDF
        from .documentos import notificar_orden_finalizada

        return notificar_orden_finalizada(orden, usuario, enlace_seguimiento)
    return None


def devolver_stock_orden(orden):
    for detalle in orden.repuestos.select_related("repuesto"):
        Repuesto.objects.filter(pk=detalle.repuesto_id).update(stock=F("stock") + detalle.cantidad)


# ---------------------------------------------------------------------------
# Servicios y repuestos de la orden
# ---------------------------------------------------------------------------
def agregar_servicio(orden, servicio, usuario):
    validar_orden_editable(orden)
    if not servicio.activo:
        raise ReglaNegocioError("El servicio seleccionado no está activo.")
    try:
        with transaction.atomic():
            DetalleServicio.objects.create(orden=orden, servicio=servicio, precio=servicio.precio)
    except IntegrityError:
        raise ReglaNegocioError(f"El servicio '{servicio.nombre}' ya está agregado a esta orden.")
    registrar_historial(usuario, "EDITAR", "Orden de trabajo",
                        f"{orden.numero}: agregó servicio {servicio.nombre}", orden.pk)


def quitar_servicio(detalle, usuario):
    orden = detalle.orden
    validar_orden_editable(orden)
    nombre = detalle.servicio.nombre
    detalle.delete()
    registrar_historial(usuario, "EDITAR", "Orden de trabajo",
                        f"{orden.numero}: quitó servicio {nombre}", orden.pk)


def agregar_repuesto(orden, repuesto, cantidad, usuario):
    validar_orden_editable(orden)
    if cantidad < 1:
        raise ReglaNegocioError("La cantidad debe ser al menos 1.")
    with transaction.atomic():
        # Se bloquea la fila para que dos usuarios no usen el mismo stock a la vez
        repuesto = Repuesto.objects.select_for_update().get(pk=repuesto.pk)
        if repuesto.stock < cantidad:
            raise ReglaNegocioError(
                f"Stock insuficiente de '{repuesto.nombre}': disponible {repuesto.stock}, solicitado {cantidad}."
            )
        repuesto.stock -= cantidad
        repuesto.save(update_fields=["stock"])
        DetalleRepuesto.objects.create(
            orden=orden, repuesto=repuesto, cantidad=cantidad, precio_unitario=repuesto.precio
        )
    registrar_historial(usuario, "EDITAR", "Orden de trabajo",
                        f"{orden.numero}: agregó {cantidad} x {repuesto.nombre} (stock restante {repuesto.stock})",
                        orden.pk)
    return repuesto


def quitar_repuesto(detalle, usuario):
    orden = detalle.orden
    validar_orden_editable(orden)
    with transaction.atomic():
        Repuesto.objects.filter(pk=detalle.repuesto_id).update(stock=F("stock") + detalle.cantidad)
        descripcion = f"{orden.numero}: quitó {detalle.cantidad} x {detalle.repuesto.nombre} (stock devuelto)"
        detalle.delete()
    registrar_historial(usuario, "EDITAR", "Orden de trabajo", descripcion, orden.pk)
