"""Validaciones en Python (clean() y save()) y textos de los modelos."""

from django.core.exceptions import ValidationError
from django.test import TestCase

from catalogo.models import Variante

from .utilidades import crear_color, crear_material, crear_producto, crear_tamano, crear_variante


class TamanoDeOtroModeloTests(TestCase):
    def setUp(self):
        self.kiri = crear_producto(slug='kiri')
        self.luna = crear_producto(slug='luna', nombre='Luna')
        self.tamano_de_luna = crear_tamano(self.luna, nombre='Grande')

    def variante_con_tamano_ajeno(self):
        return Variante(
            producto=self.kiri,
            color=crear_color(),
            material=crear_material(),
            tamano=self.tamano_de_luna,
            precio=1000,
            dias_fabricacion=5,
        )

    def test_full_clean_da_error_en_el_tamano(self):
        with self.assertRaises(ValidationError) as contexto:
            self.variante_con_tamano_ajeno().full_clean()
        self.assertIn('tamano', contexto.exception.message_dict)
        self.assertIn('es de otro modelo', contexto.exception.message_dict['tamano'][0])

    def test_save_da_error_y_no_guarda(self):
        with self.assertRaises(ValidationError):
            self.variante_con_tamano_ajeno().save()
        self.assertFalse(Variante.todos.exists())

    def test_cambiar_a_un_tamano_ajeno_da_error(self):
        variante = crear_variante(self.kiri)
        variante.tamano = self.tamano_de_luna
        with self.assertRaises(ValidationError):
            variante.save()

    def test_tamano_del_mismo_modelo_pasa(self):
        variante = crear_variante(self.kiri)
        variante.full_clean()


class TextosTests(TestCase):
    def test_str_de_variante(self):
        producto = crear_producto(nombre='Kiri')
        variante = crear_variante(
            producto,
            color=crear_color('Rosa'),
            material=crear_material('Eco cuero'),
            tamano=crear_tamano(producto, 'Grande'),
        )
        self.assertEqual(str(variante), 'Kiri — Rosa / Eco cuero / Grande')

    def test_str_de_variante_sin_cargar(self):
        self.assertEqual(str(Variante()), 'Variante nueva')

    def test_color_normaliza_hex_a_mayusculas(self):
        color = crear_color('Rosa', hex='#d6286a')
        color.full_clean()
        self.assertEqual(color.hex, '#D6286A')

    def test_color_con_hex_invalido(self):
        color = crear_color('Rosa', hex='rosa')
        with self.assertRaises(ValidationError) as contexto:
            color.full_clean()
        self.assertIn('hex', contexto.exception.message_dict)
