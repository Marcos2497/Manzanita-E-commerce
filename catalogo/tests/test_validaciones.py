"""Validaciones en Python (full_clean): lo que usa el panel para mostrar errores en español."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from catalogo.models import Personalizacion, Producto, ValorAtributo, VarianteValor

from .utilidades import crear_atributo, crear_producto, crear_valor, crear_variante


class VarianteValorTests(TestCase):
    def setUp(self):
        self.color = crear_atributo('Color')
        self.tamano = crear_atributo('Tamaño')
        self.rosa = crear_valor(self.color, 'Rosa')
        self.negro = crear_valor(self.color, 'Negro')
        self.grande = crear_valor(self.tamano, 'Grande')
        self.variante = crear_variante(crear_producto())

    def test_save_completa_el_atributo_desde_el_valor(self):
        vv = VarianteValor.objects.create(variante=self.variante, valor=self.rosa)
        self.assertEqual(vv.atributo, self.color)

    def test_save_rechaza_un_atributo_distinto_al_del_valor(self):
        with self.assertRaises(ValueError):
            VarianteValor.objects.create(variante=self.variante, valor=self.rosa, atributo=self.tamano)

    def test_clean_completa_el_atributo_desde_el_valor(self):
        vv = VarianteValor(variante=self.variante, valor=self.grande)
        vv.full_clean()
        self.assertEqual(vv.atributo, self.tamano)

    def test_clean_rechaza_un_atributo_distinto_al_del_valor(self):
        vv = VarianteValor(variante=self.variante, valor=self.rosa, atributo=self.tamano)
        with self.assertRaises(ValidationError) as cm:
            vv.full_clean()
        self.assertEqual(cm.exception.message_dict['valor'], ['El valor «Rosa» no es del atributo «Tamaño».'])

    def test_full_clean_detecta_dos_valores_del_mismo_atributo(self):
        VarianteValor.objects.create(variante=self.variante, valor=self.rosa)
        vv = VarianteValor(variante=self.variante, valor=self.negro)
        with self.assertRaisesMessage(ValidationError, 'La variante ya tiene un valor para ese atributo.'):
            vv.full_clean()


class ColorHexTests(TestCase):
    def setUp(self):
        self.color = crear_atributo('Color')

    def test_formato_invalido_da_error(self):
        for invalido in ['D6286A', '#D6286', '#D6286AA', '#GGGGGG', 'rosa']:
            with self.subTest(invalido=invalido):
                valor = ValorAtributo(atributo=self.color, valor='Rosa', color_hex=invalido)
                with self.assertRaises(ValidationError) as cm:
                    valor.full_clean()
                self.assertIn('color_hex', cm.exception.message_dict)

    def test_minusculas_se_pasan_a_mayusculas(self):
        valor = ValorAtributo(atributo=self.color, valor='Rosa', color_hex='#d6286a')
        valor.full_clean()
        self.assertEqual(valor.color_hex, '#D6286A')

    def test_vacio_es_valido(self):
        ValorAtributo(atributo=crear_atributo('Tamaño'), valor='Grande', color_hex='').full_clean()


class MensajesDeRestriccionesTests(TestCase):
    """Las restricciones también se validan en full_clean, con el mensaje en español."""

    def test_precio_negativo(self):
        producto = Producto(categoria=crear_producto().categoria, nombre='X', slug='x', precio=Decimal('-1'))
        with self.assertRaisesMessage(ValidationError, 'El precio no puede ser negativo.'):
            producto.full_clean()

    def test_slug_repetido(self):
        existente = crear_producto(slug='bandolera')
        producto = Producto(categoria=existente.categoria, nombre='Otra', slug='bandolera', precio=1)
        with self.assertRaisesMessage(ValidationError, 'Ya existe un producto con ese slug.'):
            producto.full_clean()

    def test_requiere_texto_sin_maximo(self):
        bordado = Personalizacion(nombre='Bordado', requiere_texto=True)
        with self.assertRaisesMessage(ValidationError, 'indicá la cantidad máxima de caracteres'):
            bordado.full_clean()
