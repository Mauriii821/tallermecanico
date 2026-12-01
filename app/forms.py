"""Formularios del sistema con validaciones (RF03, RF04, RF07, RF09)."""
import re

from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, UserCreationForm
from django.utils import timezone

from .models import Cliente, Historial, OrdenTrabajo, Perfil, Repuesto, Servicio, Vehiculo
from .roles import MECANICO, ROLES_CHOICES, rol_de
from .validators import normalizar_patente, normalizar_rut, validar_telefono

User = get_user_model()


class BootstrapFormMixin:
    """Agrega las clases CSS de Bootstrap 5 a todos los campos del formulario."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            widget = campo.widget
            if isinstance(widget, (forms.CheckboxInput, forms.RadioSelect, forms.CheckboxSelectMultiple)):
                clase = "form-check-input"
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                clase = "form-select"
            else:
                clase = "form-control"
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {clase}".strip()

    def full_clean(self):
        super().full_clean()
        # Marca en rojo los campos con errores
        if self.is_bound:
            for nombre in self.errors:
                if nombre in self.fields:
                    widget = self.fields[nombre].widget
                    if "is-invalid" not in widget.attrs.get("class", ""):
                        widget.attrs["class"] = f"{widget.attrs.get('class', '')} is-invalid".strip()


# ---------------------------------------------------------------------------
# Usuarios, perfil y roles (RF05, RF06, RF07)
# ---------------------------------------------------------------------------
class LoginForm(BootstrapFormMixin, AuthenticationForm):
    def clean_username(self):
        # Los clientes ingresan con su RUT: se acepta con o sin puntos (12.345.678-5)
        usuario = (self.cleaned_data.get("username") or "").strip()
        if re.fullmatch(r"[\d.]{7,10}-?[\dkK]", usuario):
            return normalizar_rut(usuario)
        return usuario


class AccesoClienteForm(BootstrapFormMixin, forms.Form):
    """Contraseña de la cuenta con la que el cliente entra al portal."""

    password1 = forms.CharField(label="Contraseña", strip=False, widget=forms.PasswordInput,
                                help_text="Mínimo 8 caracteres; no puede ser solo números.")
    password2 = forms.CharField(label="Repetir contraseña", strip=False, widget=forms.PasswordInput)

    def __init__(self, *args, usuario=None, **kwargs):
        self.usuario = usuario
        super().__init__(*args, **kwargs)

    def clean(self):
        datos = super().clean()
        p1, p2 = datos.get("password1"), datos.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Las contraseñas no coinciden.")
        elif p1:
            try:
                password_validation.validate_password(p1, self.usuario)
            except forms.ValidationError as error:
                self.add_error("password1", error)
        return datos


class CambiarPasswordForm(BootstrapFormMixin, PasswordChangeForm):
    pass


class _EmailUnicoMixin:
    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if not email:
            raise forms.ValidationError("El correo electrónico es obligatorio.")
        repetidos = User.objects.filter(email__iexact=email)
        if self.instance and self.instance.pk:
            repetidos = repetidos.exclude(pk=self.instance.pk)
        if repetidos.exists():
            raise forms.ValidationError("Ya existe un usuario registrado con este correo.")
        return email


class DatosUsuarioForm(_EmailUnicoMixin, BootstrapFormMixin, forms.ModelForm):
    """Datos básicos que el propio usuario puede modificar."""

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]
        labels = {"first_name": "Nombre", "last_name": "Apellido", "email": "Correo electrónico"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        self.fields["email"].required = True


class PerfilForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Perfil
        fields = ["telefono", "especialidad"]


class UsuarioCrearForm(_EmailUnicoMixin, BootstrapFormMixin, UserCreationForm):
    """Creación de usuarios por el administrador, con asignación de rol."""

    rol = forms.ChoiceField(choices=ROLES_CHOICES)
    telefono = forms.CharField(label="Teléfono", max_length=15, required=False, validators=[validar_telefono])

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["username", "first_name", "last_name", "email"]
        labels = {"first_name": "Nombre", "last_name": "Apellido", "email": "Correo electrónico"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nombre in ("first_name", "last_name", "email"):
            self.fields[nombre].required = True


class UsuarioEditarForm(_EmailUnicoMixin, BootstrapFormMixin, forms.ModelForm):
    """Edición de usuarios por el administrador (datos, rol y estado)."""

    rol = forms.ChoiceField(choices=ROLES_CHOICES)

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "is_active"]
        labels = {
            "first_name": "Nombre",
            "last_name": "Apellido",
            "email": "Correo electrónico",
            "is_active": "Cuenta activa",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["rol"].initial = rol_de(self.instance)


# ---------------------------------------------------------------------------
# Taller
# ---------------------------------------------------------------------------
def mecanicos_activos():
    return User.objects.filter(groups__name=MECANICO, is_active=True).order_by("first_name", "username")


class MecanicoChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.get_full_name() or obj.username


# ---------------------------------------------------------------------------
# CRUD de entidades (RF03 + validaciones RF04)
# ---------------------------------------------------------------------------
class ClienteForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Cliente
        fields = ["nombre", "rut", "telefono", "email", "direccion"]
        widgets = {"telefono": forms.TextInput(attrs={"placeholder": "+56912345678"})}

    def clean_rut(self):
        # Se normaliza antes de la validación de duplicados del modelo
        return normalizar_rut(self.cleaned_data["rut"])

    def clean_nombre(self):
        nombre = " ".join(self.cleaned_data["nombre"].split())
        if len(nombre) < 3:
            raise forms.ValidationError("El nombre debe tener al menos 3 caracteres.")
        return nombre.title()

    def clean_email(self):
        return (self.cleaned_data.get("email") or "").lower()


class VehiculoForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Vehiculo
        fields = ["cliente", "patente", "marca", "modelo", "anio", "color", "kilometraje"]

    def clean_patente(self):
        return normalizar_patente(self.cleaned_data["patente"])

    def clean_marca(self):
        return self.cleaned_data["marca"].strip().title()

    def clean_kilometraje(self):
        km = self.cleaned_data["kilometraje"]
        # Regla: el kilometraje de un vehículo nunca puede disminuir
        if self.instance.pk and km < self.instance.kilometraje:
            raise forms.ValidationError(
                f"El kilometraje no puede ser menor al registrado ({self.instance.kilometraje:,} km).".replace(",", ".")
            )
        return km


class ServicioForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Servicio
        fields = ["nombre", "descripcion", "precio", "duracion_horas", "activo"]
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 3})}

    def clean_nombre(self):
        nombre = " ".join(self.cleaned_data["nombre"].split())
        repetido = Servicio.objects.filter(nombre__iexact=nombre).exclude(pk=self.instance.pk)
        if repetido.exists():
            raise forms.ValidationError("Ya existe un servicio con ese nombre.")
        return nombre


class RepuestoForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Repuesto
        fields = ["codigo", "nombre", "marca", "precio", "stock", "stock_minimo"]

    def clean_codigo(self):
        codigo = self.cleaned_data["codigo"].strip().upper()
        if Repuesto.objects.filter(codigo__iexact=codigo).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Ya existe un repuesto con ese código.")
        return codigo


# ---------------------------------------------------------------------------
# Órdenes de trabajo
# ---------------------------------------------------------------------------
class OrdenTrabajoForm(BootstrapFormMixin, forms.ModelForm):
    mecanico = MecanicoChoiceField(queryset=User.objects.none(), required=False, label="Mecánico asignado",
                                   empty_label="Sin asignar por ahora")

    class Meta:
        model = OrdenTrabajo
        fields = ["vehiculo", "mecanico", "prioridad", "kilometraje_ingreso", "fecha_estimada_entrega",
                  "descripcion_problema"]
        widgets = {
            "fecha_estimada_entrega": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "descripcion_problema": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["mecanico"].queryset = mecanicos_activos()
        self.fields["vehiculo"].queryset = Vehiculo.objects.select_related("cliente").order_by("patente")
        self.fields["vehiculo"].label_from_instance = (
            lambda v: f"{v.patente} - {v.marca} {v.modelo} ({v.cliente.nombre})"
        )
        if self.instance.pk:
            # El vehículo no se cambia una vez creada la orden
            self.fields["vehiculo"].disabled = True

    def clean(self):
        datos = super().clean()
        vehiculo = datos.get("vehiculo")
        km = datos.get("kilometraje_ingreso")
        if vehiculo and km is not None and not self.instance.pk and km < vehiculo.kilometraje:
            self.add_error(
                "kilometraje_ingreso",
                f"No puede ser menor al último kilometraje registrado del vehículo "
                f"({vehiculo.kilometraje:,} km).".replace(",", "."),
            )
        fecha = datos.get("fecha_estimada_entrega")
        inicio = timezone.localdate(self.instance.fecha_ingreso) if self.instance.pk else timezone.localdate()
        if fecha and fecha < inicio:
            self.add_error("fecha_estimada_entrega", "La fecha estimada no puede ser anterior a la fecha de ingreso.")
        return datos


class DiagnosticoForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = OrdenTrabajo
        fields = ["diagnostico"]
        widgets = {"diagnostico": forms.Textarea(attrs={"rows": 4})}

    def clean_diagnostico(self):
        texto = self.cleaned_data["diagnostico"].strip()
        if len(texto) < 10:
            raise forms.ValidationError("Describa el diagnóstico con al menos 10 caracteres.")
        return texto


class AgregarServicioForm(BootstrapFormMixin, forms.Form):
    servicio = forms.ModelChoiceField(queryset=Servicio.objects.none(), empty_label="Seleccione un servicio")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["servicio"].queryset = Servicio.objects.filter(activo=True)


class AgregarRepuestoForm(BootstrapFormMixin, forms.Form):
    repuesto = forms.ModelChoiceField(queryset=Repuesto.objects.none(), empty_label="Seleccione un repuesto")
    cantidad = forms.IntegerField(min_value=1, max_value=100, initial=1)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["repuesto"].queryset = Repuesto.objects.filter(stock__gt=0)
        self.fields["repuesto"].label_from_instance = lambda r: f"{r.nombre} (stock: {r.stock})"


# ---------------------------------------------------------------------------
# Búsquedas, filtros y reportes (RF09 / RF11)
# ---------------------------------------------------------------------------
ORDEN_LISTADO_CHOICES = [
    ("-fecha_ingreso", "Más recientes primero"),
    ("fecha_ingreso", "Más antiguas primero"),
    ("-total_calc", "Mayor monto"),
    ("estado", "Estado"),
    ("vehiculo__patente", "Patente"),
]


class FiltroOrdenesForm(BootstrapFormMixin, forms.Form):
    q = forms.CharField(required=False, label="Buscar",
                        widget=forms.TextInput(attrs={"placeholder": "N° orden, patente, cliente o RUT"}))
    estado = forms.ChoiceField(required=False, choices=[("", "Todos los estados")] + OrdenTrabajo.Estado.choices)
    prioridad = forms.ChoiceField(required=False,
                                  choices=[("", "Todas las prioridades")] + OrdenTrabajo.Prioridad.choices)
    mecanico = MecanicoChoiceField(queryset=User.objects.none(), required=False, empty_label="Todos los mecánicos")
    desde = forms.DateField(required=False, label="Desde", widget=forms.DateInput(attrs={"type": "date"}))
    hasta = forms.DateField(required=False, label="Hasta", widget=forms.DateInput(attrs={"type": "date"}))
    orden = forms.ChoiceField(required=False, choices=ORDEN_LISTADO_CHOICES, label="Ordenar por")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["mecanico"].queryset = mecanicos_activos()

    def clean(self):
        datos = super().clean()
        desde, hasta = datos.get("desde"), datos.get("hasta")
        if desde and hasta and desde > hasta:
            self.add_error("hasta", "La fecha 'hasta' debe ser posterior a 'desde'.")
        return datos


class FiltroHistorialForm(BootstrapFormMixin, forms.Form):
    q = forms.CharField(required=False, label="Buscar",
                        widget=forms.TextInput(attrs={"placeholder": "Texto de la operación"}))
    accion = forms.ChoiceField(required=False, choices=[("", "Todas las acciones")] + Historial.Accion.choices)
    usuario = forms.ModelChoiceField(queryset=User.objects.none(), required=False, empty_label="Todos los usuarios")
    desde = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    hasta = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["usuario"].queryset = User.objects.order_by("username")

    def clean(self):
        datos = super().clean()
        desde, hasta = datos.get("desde"), datos.get("hasta")
        if desde and hasta and desde > hasta:
            self.add_error("hasta", "La fecha 'hasta' debe ser posterior a 'desde'.")
        return datos
