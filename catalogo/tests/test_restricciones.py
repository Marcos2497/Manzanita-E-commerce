"""Restricciones de la base de datos (CheckConstraint y UniqueConstraint).

Se crean filas con objects.create(), que no valida en Python: así se prueba que la
regla la hace cumplir PostgreSQL. Cada caso verifica el nombre de la restricción que falla.
"""

from contextlib import contextmanager
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase

from catalogo.models import Atributo, ProductoAtributo, ProductoPersonalizacion, VarianteValor

from .utilidades import (
    crear_atributo,
    crear_categoria,
    crear_personalizacion,
    crear_producto,
    crear_valor,
    crear_variante,
)


class RestriccionTestCase(TestCase):
    @contextmanager
    def assertViola(self, restriccion):
        """Espera un IntegrityError de la restricción indicada.

        transaction.atomic() aísla el error para que el test pueda seguir usando la base.
        """
        with self.assertRaisesMessage(IntegrityError, f'"{restriccion}"'):
            with transaction.atomic():
                yield


class PreciosTests(RestriccionTestCase):
    def test_producto_con_precio_negativo_falla(self):
        with self.assertViola('producto_precio_no_negativo'):
            crear_producto(precio=Decimal('-1'))

    def test_producto_con_precio_cero_se_puede_guardar(self):
        crear_producto(precio=Decimal('0'))

    def test_variante_con_precio_negativo_falla(self):
        producto = crear_producto()
        with self.assertViola('variante_precio_no_negativo'):
            crear_variante(producto, precio=Decimal('-0.01'))

    def test_variante_sin_precio_propio_se_puede_guardar(self):
        crear_variante(crear_producto(), precio=None)

    def test_personalizacion_con_precio_extra_negativo_falla(self):
        with self.assertViola('personalizacion_precio_extra_no_negativo'):
            crear_personalizacion(precio_extra=Decimal('-5'))


class MaxCaracteresTests(RestriccionTestCase):
    def test_requiere_texto_sin_maximo_falla(self):
        with self.assertViola('personalizacion_max_caracteres_si_requiere_texto'):
            crear_personalizacion(requiere_texto=True, max_caracteres=None)

    def test_requiere_texto_con_maximo_cero_falla(self):
        with self.assertViola('personalizacion_max_caracteres_si_requiere_texto'):
            crear_personalizacion(requiere_texto=True, max_caracteres=0)

    def test_requiere_texto_con_maximo_se_puede_guardar(self):
        crear_personalizacion(requiere_texto=True, max_caracteres=10)

    def test_sin_texto_no_necesita_maximo(self):
        crear_personalizacion(requiere_texto=False, max_caracteres=None)


class SlugsTests(RestriccionTestCase):
    def test_slug_de_categoria_repetido_falla(self):
        crear_categoria(slug='mochilas')
        with self.assertViola('categoria_slug_unico'):
            crear_categoria(slug='mochilas')

    def test_slug_de_categoria_eliminada_se_puede_reusar(self):
        crear_categoria(slug='mochilas').eliminar()
        crear_categoria(slug='mochilas')

    def test_slug_de_producto_repetido_falla(self):
        crear_producto(slug='bandolera')
        with self.assertViola('producto_slug_unico'):
            crear_producto(slug='bandolera', categoria=crear_categoria(slug='otra'))

    def test_slug_de_producto_eliminado_se_puede_reusar(self):
        crear_producto(slug='bandolera').eliminar()
        crear_producto(slug='bandolera', categoria=crear_categoria(slug='otra'))


class CombinacionTests(RestriccionTestCase):
    def setUp(self):
        self.producto = crear_producto()

    def test_combinacion_repetida_en_un_producto_falla(self):
        crear_variante(self.producto, clave_combinacion='3-7')
        with self.assertViola('variante_combinacion_unica'):
            crear_variante(self.producto, clave_combinacion='3-7')

    def test_dos_variantes_sin_atributos_en_un_producto_fallan(self):
        crear_variante(self.producto, clave_combinacion='')
        with self.assertViola('variante_combinacion_unica'):
            crear_variante(self.producto, clave_combinacion='')

    def test_la_misma_combinacion_en_otro_producto_se_puede_guardar(self):
        crear_variante(self.producto, clave_combinacion='3-7')
        crear_variante(crear_producto(slug='mochila'), clave_combinacion='3-7')

    def test_combinacion_de_variante_eliminada_se_puede_reusar(self):
        crear_variante(self.producto, clave_combinacion='3-7').eliminar()
        crear_variante(self.producto, clave_combinacion='3-7')


class SkuTests(RestriccionTestCase):
    def setUp(self):
        self.producto = crear_producto()

    def test_sku_repetido_falla(self):
        crear_variante(self.producto, clave_combinacion='1', sku='BAN-01')
        with self.assertViola('variante_sku_unico'):
            crear_variante(self.producto, clave_combinacion='2', sku='BAN-01')

    def test_varias_variantes_sin_sku_se_pueden_guardar(self):
        crear_variante(self.producto, clave_combinacion='1', sku=None)
        crear_variante(self.producto, clave_combinacion='2', sku=None)

    def test_sku_de_variante_eliminada_se_puede_reusar(self):
        crear_variante(self.producto, clave_combinacion='1', sku='BAN-01').eliminar()
        crear_variante(self.producto, clave_combinacion='2', sku='BAN-01')


class UniqueComunesTests(RestriccionTestCase):
    def test_nombre_de_atributo_repetido_falla(self):
        crear_atributo('Color')
        with self.assertViola('atributo_nombre_unico'):
            Atributo.objects.create(nombre='Color')

    def test_valor_repetido_en_un_atributo_falla(self):
        color = crear_atributo('Color')
        crear_valor(color, 'Rosa')
        with self.assertViola('valor_atributo_unico'):
            crear_valor(color, 'Rosa')

    def test_el_mismo_valor_en_otro_atributo_se_puede_guardar(self):
        crear_valor(crear_atributo('Color'), 'Natural')
        crear_valor(crear_atributo('Material'), 'Natural')

    def test_atributo_repetido_en_un_producto_falla(self):
        producto, color = crear_producto(), crear_atributo('Color')
        ProductoAtributo.objects.create(producto=producto, atributo=color)
        with self.assertViola('producto_atributo_unico'):
            ProductoAtributo.objects.create(producto=producto, atributo=color)

    def test_personalizacion_repetida_en_un_producto_falla(self):
        producto, bordado = crear_producto(), crear_personalizacion()
        ProductoPersonalizacion.objects.create(producto=producto, personalizacion=bordado)
        with self.assertViola('producto_personalizacion_unica'):
            ProductoPersonalizacion.objects.create(producto=producto, personalizacion=bordado)

    def test_dos_valores_del_mismo_atributo_en_una_variante_fallan(self):
        color = crear_atributo('Color')
        rosa, negro = crear_valor(color, 'Rosa'), crear_valor(color, 'Negro')
        variante = crear_variante(crear_producto(), valores=[rosa])
        with self.assertViola('variante_un_valor_por_atributo'):
            VarianteValor.objects.create(variante=variante, valor=negro)
