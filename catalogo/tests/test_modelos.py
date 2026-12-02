from decimal import Decimal

from django.test import TestCase

from catalogo.models import Variante

from .utilidades import crear_atributo, crear_producto, crear_valor, crear_variante


class PrecioFinalTests(TestCase):
    def setUp(self):
        self.producto = crear_producto(precio=Decimal('25000.00'))

    def test_sin_precio_propio_usa_el_del_producto(self):
        variante = crear_variante(self.producto, precio=None)
        self.assertEqual(variante.precio_final(), Decimal('25000.00'))

    def test_con_precio_propio_usa_el_suyo(self):
        variante = crear_variante(self.producto, precio=Decimal('28000.00'))
        self.assertEqual(variante.precio_final(), Decimal('28000.00'))

    def test_precio_propio_cero_no_hereda_el_del_producto(self):
        variante = crear_variante(self.producto, precio=Decimal('0'))
        self.assertEqual(variante.precio_final(), Decimal('0'))


class DescripcionVarianteTests(TestCase):
    def setUp(self):
        # Tamaño se crea primero pero tiene orden mayor: tiene que ir después de Color.
        tamano = crear_atributo('Tamaño', orden=2)
        color = crear_atributo('Color', orden=1)
        self.producto = crear_producto(nombre='Bandolera')
        self.variante = crear_variante(
            self.producto, valores=[crear_valor(tamano, 'Grande'), crear_valor(color, 'Rosa')]
        )

    def test_los_valores_siguen_el_orden_de_los_atributos(self):
        self.assertEqual(self.variante.descripcion_valores(), 'Rosa / Grande')
        self.assertEqual(str(self.variante), 'Bandolera (Rosa / Grande)')

    def test_variante_sin_valores_muestra_el_producto(self):
        otro = crear_producto(slug='llavero', nombre='Llavero')
        self.assertEqual(str(crear_variante(otro)), 'Llavero')

    def test_variante_sin_guardar(self):
        self.assertEqual(str(Variante()), 'Variante nueva')

    def test_con_prefetch_no_hace_consultas_extra(self):
        variante = Variante.objects.prefetch_related('valores__atributo').get(pk=self.variante.pk)
        with self.assertNumQueries(0):
            variante.descripcion_valores()
