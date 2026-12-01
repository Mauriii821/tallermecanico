"""
API RESTful del taller (RF13) con Django REST Framework.

Las rutas se registran en app/urls.py con el prefijo api/.

Endpoints:
    GET  /api/                    Índice de endpoints
    GET  /api/clientes/           Lista clientes (?buscar=)
    POST /api/clientes/           Registra un cliente
    GET  /api/clientes/<id>/      Detalle de un cliente
    GET  /api/vehiculos/          Lista vehículos (?cliente=<id>, ?buscar=)
    POST /api/vehiculos/          Registra un vehículo
    GET  /api/vehiculos/<id>/     Detalle de un vehículo
    GET  /api/repuestos/          Lista repuestos (?stock_bajo=1)
    POST /api/repuestos/          Registra un repuesto (solo Administrador)
    GET  /api/ordenes/            Lista órdenes de trabajo (?estado=)
    GET  /api/ordenes/<id>/       Detalle de una orden

Se usa la misma base de datos del sistema web, por lo que todo lo registrado
por la API aparece inmediatamente en las páginas del sistema.
"""
from django.db.models import F, Q
from rest_framework import generics
from rest_framework.decorators import api_view
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.response import Response
from rest_framework.reverse import reverse

from .logica import ordenes_visibles, registrar_historial
from .models import Cliente, OrdenTrabajo, Repuesto, Vehiculo
from .roles import ADMINISTRADOR, RECEPCIONISTA, TODOS, tiene_rol
from .serializers import ClienteSerializer, OrdenTrabajoSerializer, RepuestoSerializer, VehiculoSerializer


# ---------------------------------------------------------------------------
# Permisos de la API
# ---------------------------------------------------------------------------
class LecturaPersonalEscrituraGestion(BasePermission):
    """GET: cualquier rol del personal. POST: Administrador o Recepcionista. Los clientes no usan la API."""

    message = "Su rol no tiene permiso para registrar información mediante la API."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return tiene_rol(request.user, *TODOS)
        return tiene_rol(request.user, ADMINISTRADOR, RECEPCIONISTA)


class LecturaPersonalEscrituraAdmin(BasePermission):
    """GET: cualquier usuario con rol. POST: solo Administrador."""

    message = "Solo el Administrador puede registrar repuestos mediante la API."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return tiene_rol(request.user, *TODOS)
        return tiene_rol(request.user, ADMINISTRADOR)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@api_view(["GET"])
def indice_api(request, format=None):
    return Response({
        "clientes": reverse("api_clientes", request=request, format=format),
        "vehiculos": reverse("api_vehiculos", request=request, format=format),
        "repuestos": reverse("api_repuestos", request=request, format=format),
        "ordenes": reverse("api_ordenes", request=request, format=format),
    })


class RegistrarCreacionMixin:
    entidad = ""

    def perform_create(self, serializer):
        objeto = serializer.save()
        registrar_historial(self.request.user, "CREAR", self.entidad,
                            f"Registró {self.entidad.lower()} {objeto} (vía API)", objeto.pk)


class ApiClientes(RegistrarCreacionMixin, generics.ListCreateAPIView):
    serializer_class = ClienteSerializer
    permission_classes = [LecturaPersonalEscrituraGestion]
    entidad = "Cliente"

    def get_queryset(self):
        qs = Cliente.objects.prefetch_related("vehiculos").order_by("nombre")
        buscar = self.request.query_params.get("buscar")
        if buscar:
            qs = qs.filter(Q(nombre__icontains=buscar) | Q(rut__icontains=buscar.replace(".", "")))
        return qs


class ApiClienteDetalle(generics.RetrieveAPIView):
    queryset = Cliente.objects.all()
    serializer_class = ClienteSerializer
    permission_classes = [LecturaPersonalEscrituraGestion]


class ApiVehiculos(RegistrarCreacionMixin, generics.ListCreateAPIView):
    serializer_class = VehiculoSerializer
    permission_classes = [LecturaPersonalEscrituraGestion]
    entidad = "Vehículo"

    def get_queryset(self):
        qs = Vehiculo.objects.select_related("cliente").order_by("patente")
        cliente = self.request.query_params.get("cliente")
        if cliente and cliente.isdigit():
            qs = qs.filter(cliente_id=cliente)
        buscar = self.request.query_params.get("buscar")
        if buscar:
            qs = qs.filter(Q(patente__icontains=buscar) | Q(marca__icontains=buscar) | Q(modelo__icontains=buscar))
        return qs


class ApiVehiculoDetalle(generics.RetrieveAPIView):
    queryset = Vehiculo.objects.select_related("cliente")
    serializer_class = VehiculoSerializer
    permission_classes = [LecturaPersonalEscrituraGestion]


class ApiRepuestos(RegistrarCreacionMixin, generics.ListCreateAPIView):
    serializer_class = RepuestoSerializer
    permission_classes = [LecturaPersonalEscrituraAdmin]
    entidad = "Repuesto"

    def get_queryset(self):
        qs = Repuesto.objects.order_by("nombre")
        if self.request.query_params.get("stock_bajo") == "1":
            qs = qs.filter(stock__lte=F("stock_minimo"))
        return qs


class ApiOrdenes(generics.ListAPIView):
    serializer_class = OrdenTrabajoSerializer
    permission_classes = [LecturaPersonalEscrituraGestion]

    def get_queryset(self):
        qs = ordenes_visibles(self.request.user).select_related("vehiculo__cliente", "mecanico")
        qs = qs.prefetch_related("servicios", "repuestos")
        estado = (self.request.query_params.get("estado") or "").upper()
        if estado in OrdenTrabajo.Estado.values:
            qs = qs.filter(estado=estado)
        return qs


class ApiOrdenDetalle(generics.RetrieveAPIView):
    serializer_class = OrdenTrabajoSerializer
    permission_classes = [LecturaPersonalEscrituraGestion]

    def get_queryset(self):
        return ordenes_visibles(self.request.user).select_related("vehiculo__cliente", "mecanico")
