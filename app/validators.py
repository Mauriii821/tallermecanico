"""Validaciones de formato: RUT, patente de vehículos y teléfono."""
import re

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

validar_telefono = RegexValidator(
    r"^\+?\d{8,12}$", "Ingrese un teléfono válido: entre 8 y 12 dígitos, opcionalmente con +."
)

_RUT_RE = re.compile(r"^(\d{7,8})-([\dK])$")
# Patentes chilenas: formato antiguo AA1234 y formato nuevo BBBB12
_PATENTE_RE = re.compile(r"^([A-Z]{2}\d{4}|[A-Z]{4}\d{2})$")


def normalizar_rut(rut):
    """'12.345.678-k' -> '12345678-K'"""
    rut = (rut or "").replace(".", "").replace(" ", "").strip().upper()
    if rut and "-" not in rut and len(rut) > 1:
        rut = f"{rut[:-1]}-{rut[-1]}"
    return rut


def calcular_dv(numero):
    """Calcula el dígito verificador de un RUT (algoritmo módulo 11)."""
    suma, multiplicador = 0, 2
    for digito in reversed(str(numero)):
        suma += int(digito) * multiplicador
        multiplicador = 2 if multiplicador == 7 else multiplicador + 1
    resto = 11 - (suma % 11)
    if resto == 11:
        return "0"
    if resto == 10:
        return "K"
    return str(resto)


def validar_rut(valor):
    rut = normalizar_rut(valor)
    coincidencia = _RUT_RE.match(rut)
    if not coincidencia:
        raise ValidationError("Formato de RUT inválido. Ejemplo válido: 12.345.678-5")
    numero, dv = coincidencia.groups()
    if calcular_dv(numero) != dv:
        raise ValidationError("El dígito verificador del RUT no es correcto.")


def normalizar_patente(patente):
    """'ab-12·34' -> 'AB1234'"""
    return re.sub(r"[\s\-·.]", "", (patente or "")).upper()


def validar_patente(valor):
    if not _PATENTE_RE.match(normalizar_patente(valor)):
        raise ValidationError("Patente inválida. Formatos aceptados: AB1234 o BCDF12.")
