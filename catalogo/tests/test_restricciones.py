"""Restricciones de la base: se prueban sin full_clean(), directo contra PostgreSQL.

Cada assert busca el nombre de la restricción en el error, para no aprobar
por una restricción equivocada.
"""

from contextlib import contextmanager
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase

from catalogo.models import Color, Material, MovimientoStock

from .utilidades import crear_color, crear_material, crear_producto, crear_tamano, crear_variante


class AssertRestriccionMixin:
    @contextmanager
    def assertViolaRestriccion(self, nombre):
        """Espera un IntegrityError de la restricción `nombre`.

        atomic(): en PostgreSQL, tras un error la transacción del test queda inutilizable;
        el savepoint la deja usable para lo que siga.
        """
        with self.assertRaisesMessage(IntegrityError, nombre), transaction.atomic():
            yield


class RestriccionesVarianteTests(AssertRestriccionMixin, TestCase):
    def setUp(self):
        self.producto = crear_producto()

    def test_precio_negativo(self):
        with self.assertViolaRestriccion('variante_precio_no_negativo'):
            crear_variante(self.producto, precio=Decimal('-1.00'))

    def test_precio_cero_se_permite(self):
        variante = crear_variante(self.producto, precio=Decimal('0.00'))
        self.assertEqual(variante.precio, Decimal('0.00'))

    def test_stock_negativo(self):
        with self.assertViolaRestriccion('variante_stock_no_negativo'):
            crear_variante(self.producto, stock=-1)

    def test_dias_fabricacion_en_cero(self):
        with self.assertViolaRestriccion('variante_dias_fabricacion_positivos'):
            crear_variante(self.producto, dias_fabricacion=0)


class RestriccionesBordadoTests(AssertRestriccionMixin, TestCase):
    def setUp(self):
        self.producto = crear_producto()

    def test_acepta_bordado_completo(self):
        variante = crear_variante(
            self.producto,
            acepta_bordado=True,
            precio_bordado=Decimal('0.00'),
            max_letras_bordado=1,
        )
        self.assertTrue(variante.acepta_bordado)

    def test_no_acepta_bordado_sin_datos(self):
        variante = crear_variante(self.producto)
        self.assertIsNone(variante.precio_bordado)
        self.assertIsNone(variante.max_letras_bordado)

    def test_acepta_bordado_sin_precio(self):
        with self.assertViolaRestriccion('variante_bordado_coherente'):
            crear_variante(self.producto, acepta_bordado=True, max_letras_bordado=8)

    def test_acepta_bordado_sin_max_letras(self):
        with self.assertViolaRestriccion('variante_bordado_coherente'):
            crear_variante(self.producto, acepta_bordado=True, precio_bordado=Decimal('3000'))

    def test_acepta_bordado_con_precio_negativo(self):
        with self.assertViolaRestriccion('variante_bordado_coherente'):
            crear_variante(
                self.producto,
                acepta_bordado=True,
                precio_bordado=Decimal('-1'),
                max_letras_bordado=8,
            )

    def test_acepta_bordado_con_max_letras_cero(self):
        with self.assertViolaRestriccion('variante_bordado_coherente'):
            crear_variante(
                self.producto,
                acepta_bordado=True,
                precio_bordado=Decimal('3000'),
                max_letras_bordado=0,
            )

    def test_no_acepta_bordado_con_precio(self):
        with self.assertViolaRestriccion('variante_bordado_coherente'):
            crear_variante(self.producto, precio_bordado=Decimal('3000'))

    def test_no_acepta_bordado_con_max_letras(self):
        with self.assertViolaRestriccion('variante_bordado_coherente'):
            crear_variante(self.producto, max_letras_bordado=8)


class VarianteRepetidaTests(AssertRestriccionMixin, TestCase):
    def setUp(self):
        self.producto = crear_producto()
        self.variante = crear_variante(self.producto)

    def test_repetida_entre_no_eliminadas(self):
        with self.assertViolaRestriccion('variante_combinacion_unica'):
            crear_variante(self.producto)

    def test_se_puede_repetir_si_la_anterior_esta_eliminada(self):
        self.variante.eliminar()
        nueva = crear_variante(self.producto)
        self.assertNotEqual(nueva.pk, self.variante.pk)

    def test_otro_tamano_no_es_repetida(self):
        grande = crear_tamano(self.producto, nombre='Grande')
        crear_variante(self.producto, tamano=grande)
        self.assertEqual(self.producto.variantes.count(), 2)

    def test_restaurar_una_repetida_choca(self):
        self.variante.eliminar()
        crear_variante(self.producto)
        with self.assertViolaRestriccion('variante_combinacion_unica'):
            self.variante.restaurar()


class NombresUnicosTests(AssertRestriccionMixin, TestCase):
    def test_color_con_nombre_repetido(self):
        crear_color('Rosa')
        with self.assertViolaRestriccion('color_nombre_unico'):
            Color.objects.create(nombre='Rosa', hex='#FCE4EC')

    def test_material_con_nombre_repetido(self):
        crear_material('Eco cuero')
        with self.assertViolaRestriccion('material_nombre_unico'):
            Material.objects.create(nombre='Eco cuero')

    def test_tamano_repetido_en_el_mismo_modelo(self):
        producto = crear_producto()
        crear_tamano(producto, nombre='Grande')
        with self.assertViolaRestriccion('tamano_nombre_unico_por_producto'):
            producto.tamanos.create(nombre='Grande', ancho_cm=30, alto_cm=20)

    def test_mismo_tamano_en_otro_modelo_se_permite(self):
        crear_tamano(crear_producto(slug='kiri'), nombre='Grande')
        otro = crear_tamano(crear_producto(slug='luna'), nombre='Grande')
        self.assertEqual(otro.nombre, 'Grande')


class RestriccionesMovimientoTests(AssertRestriccionMixin, TestCase):
    def test_cantidad_cero(self):
        variante = crear_variante(crear_producto())
        with self.assertViolaRestriccion('movimiento_stock_cantidad_no_cero'):
            MovimientoStock.objects.create(
                variante=variante, motivo=MovimientoStock.Motivo.AJUSTE, cantidad=0
            )
