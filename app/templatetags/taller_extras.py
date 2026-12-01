from django import template

register = template.Library()

COLORES_ESTADO = {
    "PENDIENTE": "warning",
    "EN_PROCESO": "primary",
    "FINALIZADA": "success",
    "ENTREGADA": "secondary",
    "CANCELADA": "danger",
}
COLORES_PRIORIDAD = {"BAJA": "secondary", "MEDIA": "info", "ALTA": "danger"}
ICONOS_ACCION = {
    "CREAR": ("plus-circle", "success"),
    "EDITAR": ("pencil-square", "primary"),
    "ELIMINAR": ("trash", "danger"),
    "ESTADO": ("arrow-repeat", "warning"),
    "SESION": ("box-arrow-in-right", "secondary"),
    "EXPORTAR": ("file-earmark-arrow-down", "info"),
}


@register.filter
def clp(valor):
    """1234567 -> $1.234.567"""
    try:
        return "$" + f"{int(valor):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "$0"


@register.filter
def miles(valor):
    try:
        return f"{int(valor):,}".replace(",", ".")
    except (TypeError, ValueError):
        return valor


@register.filter
def color_estado(estado):
    return COLORES_ESTADO.get(str(estado), "secondary")


@register.filter
def color_prioridad(prioridad):
    return COLORES_PRIORIDAD.get(str(prioridad), "secondary")


@register.filter
def icono_accion(accion):
    return ICONOS_ACCION.get(str(accion), ("dot", "secondary"))[0]


@register.filter
def color_accion(accion):
    return ICONOS_ACCION.get(str(accion), ("dot", "secondary"))[1]


@register.filter
def nombre_usuario(usuario):
    if not usuario:
        return "Sistema"
    return usuario.get_full_name() or usuario.get_username()


@register.simple_tag(takes_context=True)
def url_pagina(context, numero):
    """URL de otra página manteniendo la búsqueda y los filtros actuales (?q=...&estado=...&page=N)."""
    parametros = context["request"].GET.copy()
    parametros["page"] = numero
    return "?" + parametros.urlencode()
