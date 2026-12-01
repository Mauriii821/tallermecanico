from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from .validators import (
    calcular_dv,
    normalizar_patente,
    normalizar_rut,
    validar_patente,
    validar_rut,
)


class ValidadoresTests(SimpleTestCase):
    """Pruebas de las validaciones de formato. Ejecutar con: python manage.py test"""

    def test_digito_verificador(self):
        self.assertEqual(calcular_dv("12345678"), "5")
        self.assertEqual(calcular_dv("11111111"), "1")

    def test_rut(self):
        self.assertEqual(normalizar_rut("12.345.678-5"), "12345678-5")
        validar_rut("12.345.678-5")
        with self.assertRaises(ValidationError):
            validar_rut("12.345.678-4")

    def test_patente(self):
        self.assertEqual(normalizar_patente("bc-df·12"), "BCDF12")
        validar_patente("AB1234")
        with self.assertRaises(ValidationError):
            validar_patente("ABC123")
