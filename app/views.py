"""
Vistas del sistema de taller mecánico.

Secciones:
  1. Inicio/cierre de sesión, perfil y gestión de usuarios (RF05, RF06, RF07)
  2. Dashboard (RF08)
  3. Mantenedores: clientes, vehículos, servicios y repuestos (RF03, RF09)
  4. Órdenes de trabajo: CRUD, estados, servicios y repuestos (RF03, RF10)
  5. Comprobante PDF (RF15), reportes (RF11) e historial (RF12)
"""
from collections import Counter
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, ProtectedError, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from . import documentos, logica
from .forms import (
    AccesoClienteForm,
    AgregarRepuestoForm,
    AgregarServicioForm,
    CambiarPasswordForm,
    ClienteForm,
    DatosUsuarioForm,
    DiagnosticoForm,
    FiltroHistorialForm,
    FiltroOrdenesForm,
    LoginForm,
    OrdenTrabajoForm,
    PerfilForm,
    RepuestoForm,
    ServicioForm,
    UsuarioCrearForm,
    UsuarioEditarForm,
    VehiculoForm,
)
from .logica import (
    con_totales,
    describir_filtros,
    filtrar_ordenes,
    inicio_del_dia,
    ordenes_visibles,
    registrar_historial,
)
from .models import (
    ESTADOS_ACTIVOS,
    ESTADOS_CERRADOS,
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
from .roles import (
    ADMINISTRADOR,
    CLIENTE,
    GESTION,
    MECANICO,
    ROLES,
    TODOS,
    RolRequeridoMixin,
    asignar_rol,
    rol_de,
    rol_requerido,
)

User = get_user_model()


# ---------------------------------------------------------------------------
# Inicio y cierre de sesión (RF05)
# ---------------------------------------------------------------------------
class IniciarSesionView(auth_views.LoginView):
    template_name = "app/login.html"
    authentication_form = LoginForm
    # Se permite abrir el login aunque ya haya una sesión iniciada, para poder
    # cambiar de cuenta (por ejemplo, de mecánico a administrador). Al ingresar
    # con otra cuenta, Django cierra la sesión anterior automáticamente.
    redirect_authenticated_user = False

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        usuario = form.get_user()
        messages.success(self.request, f"Bienvenido/a, {usuario.get_full_name() or usuario.username}.")
        return respuesta


class CerrarSesionView(auth_views.LogoutView):
    """Django 5 exige que el cierre de sesión se haga por POST."""

    http_method_names = ["get", "post", "options"]

    def get(self, request, *args, **kwargs):
        # Si alguien escribe /logout/ en la barra, no se muestra una página en blanco (405)
        if request.user.is_authenticated:
            messages.info(request, "Para cerrar sesión use la opción \"Cerrar sesión\" del menú de usuario.")
            return redirect("inicio")
        return redirect("login")

    def post(self, request, *args, **kwargs):
        respuesta = super().post(request, *args, **kwargs)
        messages.info(request, "Sesión cerrada correctamente.")
        return respuesta


def csrf_fallido(request, reason=""):
    """
    Se ejecuta cuando un formulario llega con un token CSRF vencido.

    Caso típico: la página de login quedó abierta (o se volvió a ella con el
    botón Atrás) y entretanto se inició sesión con otra cuenta. Iniciar sesión
    renueva el token, así que el formulario antiguo queda inválido.
    En vez del error 403 genérico, se vuelve a mostrar la página con un aviso.
    """
    if request.path == reverse("login"):
        messages.warning(request, "La página de inicio de sesión había caducado. Ingrese sus datos nuevamente.")
        destino = reverse("login")
        siguiente = request.POST.get("next") or request.GET.get("next")
        if siguiente and siguiente.startswith("/") and not siguiente.startswith("//"):
            destino += f"?next={siguiente}"
        return redirect(destino)
    volver = request.META.get("HTTP_REFERER", "")
    if not url_has_allowed_host_and_scheme(volver, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        volver = reverse("inicio")
    return render(request, "app/csrf_fallido.html", {"volver": volver}, status=403)


# ---------------------------------------------------------------------------
# Perfil del usuario (RF07)
# ---------------------------------------------------------------------------
@login_required
def perfil(request):
    perfil_obj, _ = Perfil.objects.get_or_create(usuario=request.user)
    return render(request, "app/perfil.html", {"perfil": perfil_obj})


@login_required
def editar_perfil(request):
    perfil_obj, _ = Perfil.objects.get_or_create(usuario=request.user)
    if request.method == "POST":
        form_usuario = DatosUsuarioForm(request.POST, instance=request.user)
        form_perfil = PerfilForm(request.POST, instance=perfil_obj)
        if form_usuario.is_valid() and form_perfil.is_valid():
            with transaction.atomic():
                form_usuario.save()
                form_perfil.save()
            registrar_historial(request.user, "EDITAR", "Perfil", "Actualizó sus datos personales", request.user.pk)
            messages.success(request, "Sus datos fueron actualizados correctamente.")
            return redirect("perfil")
        messages.error(request, "Revise los campos marcados.")
    else:
        form_usuario = DatosUsuarioForm(instance=request.user)
        form_perfil = PerfilForm(instance=perfil_obj)
    return render(
        request,
        "app/form_perfil.html",
        {"form_usuario": form_usuario, "form_perfil": form_perfil},
    )


class CambiarPasswordView(auth_views.PasswordChangeView):
    template_name = "app/cambiar_password.html"
    form_class = CambiarPasswordForm
    success_url = reverse_lazy("perfil")

    def form_valid(self, form):
        respuesta = super().form_valid(form)  # mantiene la sesión activa
        registrar_historial(self.request.user, "EDITAR", "Perfil", "Cambió su contraseña", self.request.user.pk)
        messages.success(self.request, "Contraseña actualizada correctamente.")
        return respuesta


# ---------------------------------------------------------------------------
# Gestión de usuarios y asignación de roles (RF06) - solo Administrador
# ---------------------------------------------------------------------------
@rol_requerido(ADMINISTRADOR)
def lista_usuarios(request):
    usuarios = User.objects.prefetch_related("groups").order_by("username")
    q = request.GET.get("q", "").strip()
    rol = request.GET.get("rol", "")
    if q:
        usuarios = usuarios.filter(
            Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q)
        )
    if rol in ROLES:
        if rol == ADMINISTRADOR:
            usuarios = usuarios.filter(Q(groups__name=rol) | Q(is_superuser=True)).distinct()
        else:
            usuarios = usuarios.filter(groups__name=rol)
    pagina = Paginator(usuarios, 10).get_page(request.GET.get("page"))
    for u in pagina:
        u.rol_nombre = rol_de(u) or "Sin rol"
    return render(
        request,
        "app/usuarios.html",
        {"page_obj": pagina, "q": q, "rol_filtro": rol, "roles": ROLES},
    )


@rol_requerido(ADMINISTRADOR)
def crear_usuario(request):
    if request.method == "POST":
        form = UsuarioCrearForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                usuario = form.save()
                asignar_rol(usuario, form.cleaned_data["rol"])
                perfil_obj, _ = Perfil.objects.get_or_create(usuario=usuario)
                perfil_obj.telefono = form.cleaned_data.get("telefono", "")
                perfil_obj.save()
            registrar_historial(
                request.user, "CREAR", "Usuario",
                f"Creó el usuario {usuario.username} con rol {form.cleaned_data['rol']}", usuario.pk,
            )
            messages.success(request, f"Usuario {usuario.username} creado correctamente.")
            return redirect("usuarios")
        messages.error(request, "Revise los campos marcados.")
    else:
        form = UsuarioCrearForm()
    return render(request, "app/form_usuario.html", {"form": form, "titulo": "Nuevo usuario"})


@rol_requerido(ADMINISTRADOR)
def editar_usuario(request, pk):
    usuario = get_object_or_404(User, pk=pk)
    rol_anterior = rol_de(usuario)
    if rol_anterior == CLIENTE:
        # Las cuentas de cliente se manejan desde su ficha, para no convertirlas en personal
        ficha = logica.cliente_de(usuario)
        messages.info(request, "Las cuentas de cliente se administran desde la ficha del cliente.")
        return redirect(ficha.get_absolute_url() if ficha else "usuarios")
    if request.method == "POST":
        form = UsuarioEditarForm(request.POST, instance=usuario)
        if form.is_valid():
            nuevo_rol = form.cleaned_data["rol"]
            if usuario == request.user and (nuevo_rol != ADMINISTRADOR or not form.cleaned_data["is_active"]):
                messages.error(request, "No puede quitarse el rol de Administrador ni desactivar su propia cuenta.")
                return redirect("editar_usuario", pk=usuario.pk)
            with transaction.atomic():
                form.save()
                asignar_rol(usuario, nuevo_rol)
            detalle = f"Editó el usuario {usuario.username}"
            if rol_anterior != nuevo_rol:
                detalle += f" (rol: {rol_anterior or 'sin rol'} → {nuevo_rol})"
            registrar_historial(request.user, "EDITAR", "Usuario", detalle, usuario.pk)
            messages.success(request, f"Usuario {usuario.username} actualizado.")
            return redirect("usuarios")
        messages.error(request, "Revise los campos marcados.")
    else:
        form = UsuarioEditarForm(instance=usuario)
    return render(
        request,
        "app/form_usuario.html",
        {"form": form, "titulo": f"Editar usuario: {usuario.username}", "usuario_editado": usuario},
    )


# ===========================================================================
# DASHBOARD Y MANTENEDORES
# ===========================================================================
MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]


# ---------------------------------------------------------------------------
# Dashboard (RF08)
# ---------------------------------------------------------------------------
def _ultimos_meses(cantidad=6):
    """Lista de (etiqueta, inicio, fin) de los últimos meses, del más antiguo al actual."""
    hoy = timezone.localdate()
    anio, mes = hoy.year, hoy.month
    meses = []
    for _ in range(cantidad):
        meses.append((anio, mes))
        mes -= 1
        if mes == 0:
            anio, mes = anio - 1, 12
    resultado = []
    for anio, mes in reversed(meses):
        inicio = hoy.replace(year=anio, month=mes, day=1)
        fin = (inicio + timedelta(days=32)).replace(day=1)
        resultado.append((f"{MESES[mes - 1]} {anio}", inicio_del_dia(inicio), inicio_del_dia(fin)))
    return resultado


@login_required
def inicio(request):
    usuario = request.user
    rol = rol_de(usuario)
    if rol == CLIENTE:
        return redirect("mis_ordenes")
    ordenes = ordenes_visibles(usuario)
    meses = _ultimos_meses(6)
    inicio_mes, fin_mes = meses[-1][1], meses[-1][2]

    cerradas_mes = con_totales(
        ordenes.filter(estado__in=ESTADOS_CERRADOS, fecha_finalizacion__gte=inicio_mes, fecha_finalizacion__lt=fin_mes)
    )
    ingresos_mes = sum(o.total_calc for o in cerradas_mes)

    if rol == MECANICO:
        indicadores = [
            {"titulo": "Mis órdenes pendientes", "valor": ordenes.filter(estado=OrdenTrabajo.Estado.PENDIENTE).count(),
             "icono": "hourglass-split", "color": "warning", "url": reverse("ordenes") + "?estado=PENDIENTE"},
            {"titulo": "Mis órdenes en proceso", "valor": ordenes.filter(estado=OrdenTrabajo.Estado.EN_PROCESO).count(),
             "icono": "tools", "color": "primary", "url": reverse("ordenes") + "?estado=EN_PROCESO"},
            {"titulo": "Finalizadas este mes", "valor": cerradas_mes.count(),
             "icono": "check2-circle", "color": "success", "url": reverse("ordenes") + "?estado=FINALIZADA"},
            {"titulo": "Total asignadas", "valor": ordenes.count(),
             "icono": "clipboard-data", "color": "secondary", "url": reverse("ordenes")},
        ]
    else:
        indicadores = [
            {"titulo": "Clientes registrados", "valor": Cliente.objects.count(),
             "icono": "people", "color": "primary", "url": reverse("clientes")},
            {"titulo": "Órdenes activas", "valor": ordenes.filter(estado__in=ESTADOS_ACTIVOS).count(),
             "icono": "tools", "color": "warning", "url": reverse("ordenes")},
            {"titulo": "Ingresos del mes", "valor": ingresos_mes, "es_monto": True,
             "icono": "cash-coin", "color": "success", "url": reverse("reportes")},
            {"titulo": "Repuestos con stock bajo",
             "valor": Repuesto.objects.filter(stock__lte=F("stock_minimo")).count(),
             "icono": "exclamation-triangle", "color": "danger", "url": reverse("repuestos") + "?stock_bajo=1"},
        ]

    # Gráfico 1: órdenes por estado
    conteo_estados = dict(ordenes.order_by().values("estado").annotate(n=Count("pk")).values_list("estado", "n"))
    grafico_estados = {
        "labels": [etiqueta for _, etiqueta in OrdenTrabajo.Estado.choices],
        "datos": [conteo_estados.get(valor, 0) for valor, _ in OrdenTrabajo.Estado.choices],
    }
    # Gráfico 2: órdenes ingresadas e ingresos por mes
    grafico_meses = {"labels": [], "ordenes": [], "ingresos": []}
    for etiqueta, desde, hasta in meses:
        grafico_meses["labels"].append(etiqueta)
        grafico_meses["ordenes"].append(ordenes.filter(fecha_ingreso__gte=desde, fecha_ingreso__lt=hasta).count())
        cerradas = con_totales(ordenes.filter(estado__in=ESTADOS_CERRADOS,
                                              fecha_finalizacion__gte=desde, fecha_finalizacion__lt=hasta))
        grafico_meses["ingresos"].append(sum(o.total_calc for o in cerradas))

    recientes = ordenes.select_related("vehiculo__cliente", "mecanico")[:6]
    actividad = Historial.objects.select_related("usuario")
    if rol != ADMINISTRADOR:
        actividad = actividad.filter(usuario=usuario)
    actividad = actividad.exclude(accion=Historial.Accion.SESION)[:8]

    stock_bajo = Repuesto.objects.filter(stock__lte=F("stock_minimo")).order_by("stock")[:5] if rol != MECANICO else []

    return render(request, "app/inicio.html", {
        "indicadores": indicadores,
        "grafico_estados": grafico_estados,
        "grafico_meses": grafico_meses,
        "recientes": recientes,
        "actividad": actividad,
        "stock_bajo": stock_bajo,
    })


# ---------------------------------------------------------------------------
# Mixins genéricos para los mantenedores (RF03, RF09, RF12)
# ---------------------------------------------------------------------------
class ListaBusquedaMixin:
    """Búsqueda por texto (?q=), ordenamiento (?orden=) y paginación."""

    paginate_by = 10
    campos_busqueda = ()
    ordenes_validos = {}
    orden_defecto = "pk"

    def get_queryset(self):
        qs = super().get_queryset()
        self.q = self.request.GET.get("q", "").strip()
        if self.q and self.campos_busqueda:
            condicion = Q()
            for campo in self.campos_busqueda:
                condicion |= Q(**{f"{campo}__icontains": self.q})
            qs = qs.filter(condicion)
        qs = self.aplicar_filtros(qs)
        orden = self.request.GET.get("orden", "")
        self.orden_actual = orden if orden in self.ordenes_validos else self.orden_defecto
        return qs.order_by(self.orden_actual, "pk")

    def aplicar_filtros(self, qs):
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update({"q": self.q, "orden_actual": self.orden_actual, "ordenes_validos": self.ordenes_validos,
                    "total_resultados": ctx["paginator"].count if ctx.get("paginator") else len(ctx["object_list"])})
        return ctx


class GuardarConHistorialMixin:
    """Mensajes de resultado + registro en historial al crear o editar."""

    entidad = ""
    url_cancelar = None

    def form_valid(self, form):
        es_nuevo = form.instance.pk is None
        respuesta = super().form_valid(form)
        verbo = "Registró" if es_nuevo else "Modificó"
        registrar_historial(self.request.user, "CREAR" if es_nuevo else "EDITAR", self.entidad,
                            f"{verbo} {self.entidad.lower()} {self.object}", self.object.pk)
        messages.success(self.request, f"{self.entidad} {'registrado' if es_nuevo else 'actualizado'} correctamente.")
        return respuesta

    def form_invalid(self, form):
        messages.error(self.request, "No se pudo guardar. Revise los campos marcados.")
        return super().form_invalid(form)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        es_nuevo = not getattr(self, "object", None)
        ctx["titulo"] = f"{'Nuevo' if es_nuevo else 'Editar'} {self.entidad.lower()}"
        ctx["url_cancelar"] = self.get_success_url() if not es_nuevo else str(self.url_cancelar)
        return ctx


class EliminarConHistorialMixin:
    entidad = ""
    mensaje_protegido = "No se puede eliminar porque tiene registros asociados."
    template_name = "app/confirmar_eliminar.html"

    def post(self, request, *args, **kwargs):
        # Se sobrescribe post() (y no form_valid) para funcionar igual en Django 3.2, 4.x y 5.x
        objeto = self.object = self.get_object()
        descripcion, pk = str(objeto), objeto.pk
        try:
            objeto.delete()
        except ProtectedError:
            messages.error(self.request, self.mensaje_protegido)
            return redirect(objeto.get_absolute_url() if hasattr(objeto, "get_absolute_url") else self.success_url)
        registrar_historial(self.request.user, "ELIMINAR", self.entidad, f"Eliminó {self.entidad.lower()} {descripcion}", pk)
        messages.success(self.request, f"{self.entidad} eliminado correctamente.")
        return redirect(self.success_url)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["entidad"] = self.entidad
        ctx["url_cancelar"] = (self.object.get_absolute_url() if hasattr(self.object, "get_absolute_url")
                               else str(self.success_url))
        return ctx


# ---------------------------------------------------------------------------
# Clientes
# ---------------------------------------------------------------------------
class ClienteLista(RolRequeridoMixin, ListaBusquedaMixin, ListView):
    roles = GESTION
    model = Cliente
    template_name = "app/clientes.html"
    campos_busqueda = ("nombre", "rut", "email", "telefono")
    ordenes_validos = {"nombre": "Nombre (A-Z)", "-nombre": "Nombre (Z-A)", "-creado": "Más recientes",
                       "-num_vehiculos": "Más vehículos"}
    orden_defecto = "nombre"

    def get_queryset(self):
        self.queryset = Cliente.objects.annotate(num_vehiculos=Count("vehiculos"))
        return super().get_queryset()

    def aplicar_filtros(self, qs):
        self.con_email = self.request.GET.get("con_email", "")
        if self.con_email == "si":
            qs = qs.exclude(email="")
        elif self.con_email == "no":
            qs = qs.filter(email="")
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["con_email"] = self.con_email
        return ctx


class ClienteDetalle(RolRequeridoMixin, DetailView):
    roles = GESTION
    model = Cliente
    template_name = "app/cliente_detalle.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["vehiculos"] = self.object.vehiculos.all()
        ctx["ordenes"] = con_totales(
            OrdenTrabajo.objects.filter(vehiculo__cliente=self.object).select_related("vehiculo", "mecanico")
        )[:15]
        return ctx


class _ClienteFormBase(RolRequeridoMixin, GuardarConHistorialMixin):
    roles = GESTION
    model = Cliente
    form_class = ClienteForm
    template_name = "app/form_cliente.html"
    entidad = "Cliente"
    url_cancelar = reverse_lazy("clientes")


class ClienteCrear(_ClienteFormBase, CreateView):
    pass


class ClienteEditar(_ClienteFormBase, UpdateView):
    pass


class ClienteEliminar(RolRequeridoMixin, EliminarConHistorialMixin, DeleteView):
    roles = (ADMINISTRADOR,)
    model = Cliente
    entidad = "Cliente"
    success_url = reverse_lazy("clientes")
    mensaje_protegido = "No se puede eliminar el cliente porque tiene vehículos registrados."


# ---------------------------------------------------------------------------
# Vehículos
# ---------------------------------------------------------------------------
class VehiculoLista(RolRequeridoMixin, ListaBusquedaMixin, ListView):
    roles = TODOS
    model = Vehiculo
    template_name = "app/vehiculos.html"
    campos_busqueda = ("patente", "marca", "modelo", "cliente__nombre", "cliente__rut")
    ordenes_validos = {"patente": "Patente", "marca": "Marca", "-anio": "Año (más nuevo)",
                       "-kilometraje": "Mayor kilometraje"}
    orden_defecto = "patente"

    def get_queryset(self):
        self.queryset = Vehiculo.objects.select_related("cliente")
        return super().get_queryset()

    def aplicar_filtros(self, qs):
        self.marca = self.request.GET.get("marca", "")
        if self.marca:
            qs = qs.filter(marca__iexact=self.marca)
        self.antiguedad = self.request.GET.get("antiguedad", "")
        anio_actual = timezone.localdate().year
        if self.antiguedad == "nuevo":
            qs = qs.filter(anio__gte=anio_actual - 5)
        elif self.antiguedad == "antiguo":
            qs = qs.filter(anio__lt=anio_actual - 5)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["marcas"] = Vehiculo.objects.order_by("marca").values_list("marca", flat=True).distinct()
        ctx["marca"] = self.marca
        ctx["antiguedad"] = self.antiguedad
        return ctx


class VehiculoDetalle(RolRequeridoMixin, DetailView):
    roles = TODOS
    model = Vehiculo
    template_name = "app/vehiculo_detalle.html"

    def get_queryset(self):
        return Vehiculo.objects.select_related("cliente")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["ordenes"] = con_totales(
            ordenes_visibles(self.request.user, self.object.ordenes.select_related("mecanico"))
        )
        ctx["orden_activa"] = self.object.orden_activa
        return ctx


class _VehiculoFormBase(RolRequeridoMixin, GuardarConHistorialMixin):
    roles = GESTION
    model = Vehiculo
    form_class = VehiculoForm
    template_name = "app/form_vehiculo.html"
    entidad = "Vehículo"
    url_cancelar = reverse_lazy("vehiculos")

    def get_initial(self):
        inicial = super().get_initial()
        if self.request.GET.get("cliente"):
            inicial["cliente"] = self.request.GET["cliente"]
        return inicial


class VehiculoCrear(_VehiculoFormBase, CreateView):
    pass


class VehiculoEditar(_VehiculoFormBase, UpdateView):
    pass


class VehiculoEliminar(RolRequeridoMixin, EliminarConHistorialMixin, DeleteView):
    roles = (ADMINISTRADOR,)
    model = Vehiculo
    entidad = "Vehículo"
    success_url = reverse_lazy("vehiculos")
    mensaje_protegido = "No se puede eliminar el vehículo porque tiene órdenes de trabajo registradas."


# ---------------------------------------------------------------------------
# Servicios (catálogo)
# ---------------------------------------------------------------------------
class ServicioLista(RolRequeridoMixin, ListaBusquedaMixin, ListView):
    roles = TODOS
    model = Servicio
    template_name = "app/servicios.html"
    campos_busqueda = ("nombre", "descripcion")
    ordenes_validos = {"nombre": "Nombre", "precio": "Precio (menor)", "-precio": "Precio (mayor)",
                       "-veces": "Más solicitados"}
    orden_defecto = "nombre"

    def get_queryset(self):
        self.queryset = Servicio.objects.annotate(veces=Count("detalles"))
        return super().get_queryset()

    def aplicar_filtros(self, qs):
        self.activo = self.request.GET.get("activo", "")
        if self.activo in ("1", "0"):
            qs = qs.filter(activo=self.activo == "1")
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["activo"] = self.activo
        return ctx


class _ServicioFormBase(RolRequeridoMixin, GuardarConHistorialMixin):
    roles = (ADMINISTRADOR,)
    model = Servicio
    form_class = ServicioForm
    template_name = "app/form_servicio.html"
    entidad = "Servicio"
    url_cancelar = reverse_lazy("servicios")
    success_url = reverse_lazy("servicios")


class ServicioCrear(_ServicioFormBase, CreateView):
    pass


class ServicioEditar(_ServicioFormBase, UpdateView):
    pass


class ServicioEliminar(RolRequeridoMixin, EliminarConHistorialMixin, DeleteView):
    roles = (ADMINISTRADOR,)
    model = Servicio
    entidad = "Servicio"
    success_url = reverse_lazy("servicios")
    mensaje_protegido = "No se puede eliminar: el servicio ya fue usado en órdenes. Puede marcarlo como inactivo."


# ---------------------------------------------------------------------------
# Repuestos (inventario)
# ---------------------------------------------------------------------------
class RepuestoLista(RolRequeridoMixin, ListaBusquedaMixin, ListView):
    roles = TODOS
    model = Repuesto
    template_name = "app/repuestos.html"
    campos_busqueda = ("codigo", "nombre", "marca")
    ordenes_validos = {"nombre": "Nombre", "stock": "Menor stock", "-stock": "Mayor stock",
                       "precio": "Precio (menor)", "-precio": "Precio (mayor)"}
    orden_defecto = "nombre"

    def aplicar_filtros(self, qs):
        self.stock_bajo = self.request.GET.get("stock_bajo", "")
        if self.stock_bajo == "1":
            qs = qs.filter(stock__lte=F("stock_minimo"))
        self.marca = self.request.GET.get("marca", "")
        if self.marca:
            qs = qs.filter(marca__iexact=self.marca)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["stock_bajo"] = self.stock_bajo
        ctx["marca"] = self.marca
        ctx["marcas"] = Repuesto.objects.exclude(marca="").order_by("marca").values_list("marca", flat=True).distinct()
        return ctx


class _RepuestoFormBase(RolRequeridoMixin, GuardarConHistorialMixin):
    roles = (ADMINISTRADOR,)
    model = Repuesto
    form_class = RepuestoForm
    template_name = "app/form_repuesto.html"
    entidad = "Repuesto"
    url_cancelar = reverse_lazy("repuestos")
    success_url = reverse_lazy("repuestos")


class RepuestoCrear(_RepuestoFormBase, CreateView):
    pass


class RepuestoEditar(_RepuestoFormBase, UpdateView):
    pass


class RepuestoEliminar(RolRequeridoMixin, EliminarConHistorialMixin, DeleteView):
    roles = (ADMINISTRADOR,)
    model = Repuesto
    entidad = "Repuesto"
    success_url = reverse_lazy("repuestos")
    mensaje_protegido = "No se puede eliminar: el repuesto ya fue usado en órdenes de trabajo."


# ---------------------------------------------------------------------------
# Historial de operaciones (RF12)
# ---------------------------------------------------------------------------
@rol_requerido(*TODOS)
def historial(request):
    registros = Historial.objects.select_related("usuario")
    es_administrador = rol_de(request.user) == ADMINISTRADOR
    if not es_administrador:
        # Recepcionistas y mecánicos solo ven sus propias operaciones
        registros = registros.filter(usuario=request.user)

    form = FiltroHistorialForm(request.GET or None)
    if not es_administrador:
        del form.fields["usuario"]
    if form.is_bound and form.is_valid():
        datos = form.cleaned_data
        if datos.get("q"):
            registros = registros.filter(Q(descripcion__icontains=datos["q"]) | Q(entidad__icontains=datos["q"]))
        if datos.get("accion"):
            registros = registros.filter(accion=datos["accion"])
        if datos.get("usuario"):
            registros = registros.filter(usuario=datos["usuario"])
        if datos.get("desde"):
            registros = registros.filter(fecha__gte=inicio_del_dia(datos["desde"]))
        if datos.get("hasta"):
            registros = registros.filter(fecha__lt=inicio_del_dia(datos["hasta"] + timedelta(days=1)))

    pagina = Paginator(registros, 20).get_page(request.GET.get("page"))
    return render(request, "app/historial.html", {
        "form": form, "page_obj": pagina, "es_administrador_historial": es_administrador,
    })


# ===========================================================================
# ÓRDENES DE TRABAJO
# ===========================================================================
Estado = OrdenTrabajo.Estado


def _obtener_orden(request, pk):
    """Obtiene la orden verificando que el usuario tenga acceso (también por URL directa)."""
    orden = get_object_or_404(
        OrdenTrabajo.objects.select_related("vehiculo__cliente", "mecanico", "creada_por"), pk=pk
    )
    if not logica.puede_ver_orden(request.user, orden):
        raise PermissionDenied("Esta orden no está asignada a usted.")
    return orden


# ---------------------------------------------------------------------------
# Listado con búsqueda, filtros, orden y paginación (RF09)
# ---------------------------------------------------------------------------
@rol_requerido(*TODOS)
def lista_ordenes(request):
    form = FiltroOrdenesForm(request.GET or None)
    if rol_de(request.user) == MECANICO:
        del form.fields["mecanico"]  # el mecánico solo ve sus órdenes
    ordenes = con_totales(
        logica.ordenes_visibles(request.user).select_related("vehiculo__cliente", "mecanico")
    )
    datos = form.cleaned_data if (form.is_bound and form.is_valid()) else {}
    ordenes = filtrar_ordenes(ordenes, datos)
    pagina = Paginator(ordenes, 10).get_page(request.GET.get("page"))
    return render(request, "app/ordenes.html", {
        "form": form, "page_obj": pagina, "total_resultados": pagina.paginator.count,
        "estados": Estado.choices,
    })


# ---------------------------------------------------------------------------
# Crear, editar y eliminar (RF03)
# ---------------------------------------------------------------------------
@rol_requerido(*GESTION)
def crear_orden(request):
    inicial = {}
    vehiculo_id = request.GET.get("vehiculo")
    if vehiculo_id and vehiculo_id.isdigit():
        vehiculo = Vehiculo.objects.filter(pk=vehiculo_id).first()
        if vehiculo:
            inicial = {"vehiculo": vehiculo, "kilometraje_ingreso": vehiculo.kilometraje}

    if request.method == "POST":
        form = OrdenTrabajoForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                orden = form.save(commit=False)
                orden.creada_por = request.user
                orden.save()
                # El kilometraje del vehículo se actualiza con el de ingreso
                vehiculo = orden.vehiculo
                if orden.kilometraje_ingreso > vehiculo.kilometraje:
                    vehiculo.kilometraje = orden.kilometraje_ingreso
                    vehiculo.save(update_fields=["kilometraje"])
                registrar_historial(request.user, "CREAR", "Orden de trabajo",
                                    f"Creó la orden {orden.numero} para {vehiculo.patente}", orden.pk)
            messages.success(request, f"Orden {orden.numero} creada correctamente.")
            return redirect(orden)
        messages.error(request, "No se pudo crear la orden. Revise los datos.")
    else:
        form = OrdenTrabajoForm(initial=inicial)
    return render(request, "app/form_orden.html", {"form": form, "titulo": "Nueva orden de trabajo"})


@rol_requerido(*GESTION)
def editar_orden(request, pk):
    orden = _obtener_orden(request, pk)
    if not orden.esta_activa:
        messages.error(request, f"La orden {orden.numero} está {orden.get_estado_display().lower()} y no se puede editar.")
        return redirect(orden)
    mecanico_anterior = orden.mecanico
    if request.method == "POST":
        form = OrdenTrabajoForm(request.POST, instance=orden)
        if form.is_valid():
            orden = form.save()
            detalle = f"Modificó la orden {orden.numero}"
            if mecanico_anterior != orden.mecanico:
                nombre = (orden.mecanico.get_full_name() or orden.mecanico.username) if orden.mecanico else "nadie"
                detalle += f" (mecánico asignado: {nombre})"
            registrar_historial(request.user, "EDITAR", "Orden de trabajo", detalle, orden.pk)
            messages.success(request, f"Orden {orden.numero} actualizada.")
            return redirect(orden)
        messages.error(request, "No se pudo guardar. Revise los datos.")
    else:
        form = OrdenTrabajoForm(instance=orden)
    return render(request, "app/form_orden.html",
                  {"form": form, "titulo": f"Editar orden {orden.numero}", "orden": orden})


@rol_requerido(ADMINISTRADOR)
def eliminar_orden(request, pk):
    orden = _obtener_orden(request, pk)
    # Regla: solo se eliminan órdenes que no tienen trabajo realizado
    if orden.estado not in (Estado.PENDIENTE, Estado.CANCELADA):
        messages.error(request, "Solo se pueden eliminar órdenes pendientes o canceladas.")
        return redirect(orden)
    if request.method == "POST":
        numero = orden.numero
        with transaction.atomic():
            if orden.estado != Estado.CANCELADA:
                logica.devolver_stock_orden(orden)  # las canceladas ya devolvieron su stock
            orden.delete()
            registrar_historial(request.user, "ELIMINAR", "Orden de trabajo", f"Eliminó la orden {numero}", pk)
        messages.success(request, f"Orden {numero} eliminada.")
        return redirect("ordenes")
    return render(request, "app/confirmar_eliminar.html", {
        "object": orden, "entidad": "Orden de trabajo", "url_cancelar": orden.get_absolute_url(),
    })


# ---------------------------------------------------------------------------
# Detalle de la orden y operaciones sobre ella (RF10)
# ---------------------------------------------------------------------------
@rol_requerido(*TODOS)
def detalle_orden(request, pk):
    orden = _obtener_orden(request, pk)
    puede_trabajar = logica.puede_trabajar_orden(request.user, orden) and orden.esta_activa
    flujo = [Estado.PENDIENTE, Estado.EN_PROCESO, Estado.FINALIZADA, Estado.ENTREGADA]
    contexto = {
        "orden": orden,
        "servicios": orden.servicios.select_related("servicio"),
        "repuestos": orden.repuestos.select_related("repuesto"),
        "estados_permitidos": [(e, Estado(e).label) for e in logica.estados_permitidos(request.user, orden)],
        "flujo_estados": flujo,
        "indice_actual": flujo.index(orden.estado) if orden.estado in flujo else 0,
        "puede_trabajar": puede_trabajar,
        "historial_orden": orden_historial(orden),
    }
    # Código QR de seguimiento para entregar al cliente (RF15)
    enlace = documentos.url_seguimiento(orden, request)
    contexto.update({"enlace_seguimiento": enlace, "qr_seguimiento": documentos.qr_data_uri(enlace)})
    if puede_trabajar:
        contexto.update({
            "form_diagnostico": DiagnosticoForm(instance=orden),
            "form_servicio": AgregarServicioForm(),
            "form_repuesto": AgregarRepuestoForm(),
        })
    return render(request, "app/orden_detalle.html", contexto)


def orden_historial(orden):
    from .models import Historial

    return Historial.objects.filter(entidad="Orden de trabajo", objeto_id=orden.pk).select_related("usuario")[:15]


@require_POST
@rol_requerido(*TODOS)
def cambiar_estado(request, pk):
    orden = _obtener_orden(request, pk)
    nuevo = request.POST.get("estado", "")
    if nuevo not in Estado.values:
        messages.error(request, "Estado no válido.")
        return redirect(orden)
    try:
        correo_enviado = logica.cambiar_estado(
            orden, nuevo, request.user, documentos.url_seguimiento(orden, request)
        )
    except logica.ReglaNegocioError as error:
        messages.error(request, str(error))
        return redirect(orden)
    messages.success(request, f"La orden {orden.numero} pasó a '{orden.get_estado_display()}'.")
    if nuevo == Estado.FINALIZADA:
        if correo_enviado:
            messages.info(request, f"Se envió un correo de aviso a {orden.vehiculo.cliente.email} con el comprobante.")
        else:
            messages.warning(request, "No se envió correo de aviso (el cliente no tiene correo o falló el envío).")
    return redirect(orden)


@require_POST
@rol_requerido(*TODOS)
def guardar_diagnostico(request, pk):
    orden = _obtener_orden(request, pk)
    try:
        logica.validar_orden_editable(orden)
    except logica.ReglaNegocioError as error:
        messages.error(request, str(error))
        return redirect(orden)
    form = DiagnosticoForm(request.POST, instance=orden)
    if form.is_valid():
        form.save()
        registrar_historial(request.user, "EDITAR", "Orden de trabajo", f"{orden.numero}: registró diagnóstico", orden.pk)
        messages.success(request, "Diagnóstico guardado.")
    else:
        messages.error(request, " ".join(form.errors.get("diagnostico", ["Diagnóstico no válido."])))
    return redirect(orden)


@require_POST
@rol_requerido(*TODOS)
def agregar_servicio(request, pk):
    orden = _obtener_orden(request, pk)
    form = AgregarServicioForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Seleccione un servicio válido.")
        return redirect(orden)
    try:
        logica.agregar_servicio(orden, form.cleaned_data["servicio"], request.user)
        messages.success(request, f"Servicio '{form.cleaned_data['servicio'].nombre}' agregado.")
    except logica.ReglaNegocioError as error:
        messages.error(request, str(error))
    return redirect(orden)


@require_POST
@rol_requerido(*TODOS)
def quitar_servicio(request, pk, detalle_pk):
    orden = _obtener_orden(request, pk)
    detalle = get_object_or_404(DetalleServicio, pk=detalle_pk, orden=orden)
    try:
        logica.quitar_servicio(detalle, request.user)
        messages.success(request, "Servicio quitado de la orden.")
    except logica.ReglaNegocioError as error:
        messages.error(request, str(error))
    return redirect(orden)


@require_POST
@rol_requerido(*TODOS)
def agregar_repuesto(request, pk):
    orden = _obtener_orden(request, pk)
    form = AgregarRepuestoForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Seleccione un repuesto y una cantidad válida (1 a 100).")
        return redirect(orden)
    try:
        repuesto = logica.agregar_repuesto(orden, form.cleaned_data["repuesto"], form.cleaned_data["cantidad"],
                                           request.user)
        messages.success(request, f"Repuesto agregado. Stock restante de '{repuesto.nombre}': {repuesto.stock}.")
        if repuesto.stock_bajo:
            messages.warning(request, f"Atención: '{repuesto.nombre}' quedó con stock bajo.")
    except logica.ReglaNegocioError as error:
        messages.error(request, str(error))
    return redirect(orden)


@require_POST
@rol_requerido(*TODOS)
def quitar_repuesto(request, pk, detalle_pk):
    orden = _obtener_orden(request, pk)
    detalle = get_object_or_404(DetalleRepuesto.objects.select_related("repuesto"), pk=detalle_pk, orden=orden)
    try:
        logica.quitar_repuesto(detalle, request.user)
        messages.success(request, "Repuesto quitado y stock devuelto al inventario.")
    except logica.ReglaNegocioError as error:
        messages.error(request, str(error))
    return redirect(orden)


# ---------------------------------------------------------------------------
# Comprobante PDF (funcionalidad adicional RF15)
# ---------------------------------------------------------------------------
@rol_requerido(*TODOS, CLIENTE)
def comprobante_pdf(request, pk):
    orden = _obtener_orden(request, pk)
    enlace = documentos.url_seguimiento(orden, request)
    respuesta = HttpResponse(documentos.comprobante_orden_pdf(orden, enlace), content_type="application/pdf")
    descarga = "attachment" if request.GET.get("descargar") else "inline"
    respuesta["Content-Disposition"] = f'{descarga}; filename="comprobante_{orden.numero}.pdf"'
    return respuesta


def seguimiento(request, token):
    """
    Página PÚBLICA que el cliente abre al escanear el QR de su comprobante (RF15).

    No requiere iniciar sesión: el enlace lleva un token firmado con la
    SECRET_KEY, así que no se puede adivinar el de otra orden ni modificarlo.
    Solo muestra datos de la orden, sin RUT, teléfono ni correo del cliente.
    """
    taller = {
        "taller_nombre": settings.TALLER_NOMBRE,
        "taller_direccion": settings.TALLER_DIRECCION,
        "taller_telefono": settings.TALLER_TELEFONO,
    }
    pk = documentos.pk_desde_token(token)
    if pk is None:
        return render(request, "app/seguimiento.html", {**taller, "invalido": True}, status=404)
    orden = get_object_or_404(OrdenTrabajo.objects.select_related("vehiculo__cliente", "mecanico"), pk=pk)
    flujo = [Estado.PENDIENTE, Estado.EN_PROCESO, Estado.FINALIZADA, Estado.ENTREGADA]
    return render(request, "app/seguimiento.html", {
        **taller,
        "orden": orden,
        "servicios": orden.servicios.select_related("servicio"),
        "repuestos": orden.repuestos.select_related("repuesto"),
        "flujo_estados": flujo,
        "indice_actual": flujo.index(orden.estado) if orden.estado in flujo else 0,
        "primer_nombre": orden.vehiculo.cliente.nombre.split()[0],
    })


# ===========================================================================
# PORTAL DEL CLIENTE
# ===========================================================================
@rol_requerido(*GESTION)
def acceso_cliente(request, pk):
    """Crea la cuenta del cliente (usuario = su RUT) o le cambia la contraseña."""
    cliente = get_object_or_404(Cliente, pk=pk)
    usuario = cliente.usuario
    if request.method == "POST":
        form = AccesoClienteForm(request.POST, usuario=usuario)
        if form.is_valid():
            if usuario is None:
                if User.objects.filter(username=cliente.rut).exists():
                    messages.error(request, f"Ya existe un usuario con el nombre {cliente.rut}.")
                    return redirect(cliente)
                partes = cliente.nombre.split()
                with transaction.atomic():
                    usuario = User.objects.create_user(
                        username=cliente.rut,
                        email=cliente.email,
                        password=form.cleaned_data["password1"],
                        first_name=partes[0],
                        last_name=" ".join(partes[1:]),
                    )
                    asignar_rol(usuario, CLIENTE)
                    cliente.usuario = usuario
                    cliente.save(update_fields=["usuario"])
                registrar_historial(request.user, "CREAR", "Usuario",
                                    f"Creó el acceso al portal del cliente {cliente.nombre} ({cliente.rut})", usuario.pk)
                messages.success(request, f"Acceso creado. El cliente ingresa con su RUT {cliente.rut} y la contraseña indicada.")
            else:
                usuario.set_password(form.cleaned_data["password1"])
                usuario.is_active = True
                usuario.save()
                registrar_historial(request.user, "EDITAR", "Usuario",
                                    f"Cambió la contraseña del portal del cliente {cliente.nombre}", usuario.pk)
                messages.success(request, "Contraseña del cliente actualizada.")
            return redirect(cliente)
        messages.error(request, "Revise los campos marcados.")
    else:
        form = AccesoClienteForm(usuario=usuario)
    return render(request, "app/form_acceso_cliente.html", {"form": form, "cliente": cliente})


@require_POST
@rol_requerido(*GESTION)
def desactivar_acceso_cliente(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    if cliente.usuario:
        cliente.usuario.is_active = not cliente.usuario.is_active
        cliente.usuario.save(update_fields=["is_active"])
        estado = "activó" if cliente.usuario.is_active else "desactivó"
        registrar_historial(request.user, "EDITAR", "Usuario",
                            f"{estado.capitalize()} el acceso al portal del cliente {cliente.nombre}", cliente.usuario.pk)
        messages.success(request, f"Se {estado} el acceso del cliente.")
    return redirect(cliente)


@rol_requerido(CLIENTE)
def mis_ordenes(request):
    """Portal del cliente: solo las órdenes de los vehículos registrados a su nombre y RUT."""
    cliente = logica.cliente_de(request.user)
    ordenes = []
    vehiculos = []
    if cliente:
        vehiculos = cliente.vehiculos.all()
        ordenes = con_totales(
            OrdenTrabajo.objects.filter(vehiculo__cliente=cliente).select_related("vehiculo")
        )
    return render(request, "app/mis_ordenes.html", {
        "cliente": cliente, "ordenes": ordenes, "vehiculos": vehiculos,
    })


@rol_requerido(CLIENTE)
def mi_orden(request, pk):
    """Detalle de solo lectura de una orden del propio cliente. Si es de otro cliente: 404."""
    cliente = logica.cliente_de(request.user)
    orden = get_object_or_404(
        OrdenTrabajo.objects.select_related("vehiculo__cliente", "mecanico"), pk=pk, vehiculo__cliente=cliente,
    )
    flujo = [Estado.PENDIENTE, Estado.EN_PROCESO, Estado.FINALIZADA, Estado.ENTREGADA]
    return render(request, "app/seguimiento.html", {
        "taller_nombre": settings.TALLER_NOMBRE,
        "taller_direccion": settings.TALLER_DIRECCION,
        "taller_telefono": settings.TALLER_TELEFONO,
        "orden": orden,
        "servicios": orden.servicios.select_related("servicio"),
        "repuestos": orden.repuestos.select_related("repuesto"),
        "flujo_estados": flujo,
        "indice_actual": flujo.index(orden.estado) if orden.estado in flujo else 0,
        "primer_nombre": orden.vehiculo.cliente.nombre.split()[0],
        "vista_cliente": True,
    })


# ===========================================================================
# REPORTES
# ===========================================================================
FORMATOS = {
    "pdf": ("application/pdf", "pdf"),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
    "csv": ("text/csv; charset=utf-8", "csv"),
}


@rol_requerido(*GESTION)
def reporte_ordenes(request):
    form = FiltroOrdenesForm(request.GET or None)
    datos = form.cleaned_data if (form.is_bound and form.is_valid()) else {}
    ordenes = filtrar_ordenes(
        con_totales(OrdenTrabajo.objects.select_related("vehiculo__cliente", "mecanico")), datos
    )
    lista = list(ordenes)  # la misma lista se muestra y se exporta
    conteo = Counter(o.estado for o in lista)
    resumen = {
        "cantidad": len(lista),
        "monto": sum(o.total_calc for o in lista),
        "por_estado": [
            (etiqueta, conteo[valor]) for valor, etiqueta in OrdenTrabajo.Estado.choices if conteo[valor]
        ],
    }
    resumen["promedio"] = round(resumen["monto"] / resumen["cantidad"]) if resumen["cantidad"] else 0
    filtros_texto = describir_filtros(datos)

    formato = request.GET.get("exportar", "")
    if formato in FORMATOS and not form.errors:
        if formato == "pdf":
            contenido = documentos.reporte_pdf(lista, resumen, filtros_texto)
        elif formato == "xlsx":
            contenido = documentos.reporte_excel(lista, resumen, filtros_texto)
        else:
            contenido = documentos.reporte_csv(lista, resumen)
        tipo, extension = FORMATOS[formato]
        nombre = f"reporte_ordenes_{timezone.localtime():%Y%m%d_%H%M}.{extension}"
        registrar_historial(request.user, "EXPORTAR", "Reporte",
                            f"Exportó reporte de órdenes a {extension.upper()} ({resumen['cantidad']} órdenes; "
                            f"{filtros_texto})")
        respuesta = HttpResponse(contenido, content_type=tipo)
        respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
        return respuesta

    parametros = request.GET.copy()
    parametros.pop("exportar", None)
    parametros.pop("page", None)
    return render(request, "app/reportes.html", {
        "form": form, "ordenes": lista, "resumen": resumen, "filtros_texto": filtros_texto,
        "parametros": parametros.urlencode(),
    })
