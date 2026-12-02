from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from catalogo.models import Categoria, Producto, Variante

from .utilidades import crear_producto, crear_variante


class BorradoLogicoTests(TestCase):
    def setUp(self):
        self.producto = crear_producto()

    def test_eliminar_no_borra_la_fila(self):
        self.producto.eliminar()
        self.assertTrue(self.producto.esta_eliminado)
        self.assertTrue(Producto.todos.filter(pk=self.producto.pk).exists())

    def test_objects_excluye_los_eliminados_y_todos_los_incluye(self):
        vigente = crear_producto(slug='mochila', categoria=self.producto.categoria)
        self.producto.eliminar()
        self.assertQuerySetEqual(Producto.objects.all(), [vigente])
        self.assertQuerySetEqual(Producto.todos.all(), [vigente, self.producto], ordered=False)
        self.assertQuerySetEqual(Producto.todos.eliminados(), [self.producto])
        self.assertQuerySetEqual(Producto.todos.no_eliminados(), [vigente])

    def test_restaurar_lo_vuelve_a_mostrar(self):
        self.producto.eliminar()
        self.producto.restaurar()
        self.assertFalse(self.producto.esta_eliminado)
        self.assertTrue(Producto.objects.filter(pk=self.producto.pk).exists())

    def test_eliminar_actualiza_actualizado_en(self):
        antes = timezone.now() - timedelta(days=1)
        Producto.objects.filter(pk=self.producto.pk).update(actualizado_en=antes)
        self.producto.refresh_from_db()
        self.producto.eliminar()
        self.producto.refresh_from_db()
        self.assertGreater(self.producto.actualizado_en, antes)

    def test_variante_sin_actualizado_en_tambien_se_puede_eliminar(self):
        variante = crear_variante(self.producto)
        variante.eliminar()
        self.assertFalse(Variante.objects.filter(pk=variante.pk).exists())

    def test_la_relacion_inversa_no_trae_eliminados(self):
        vigente = crear_variante(self.producto, clave_combinacion='1')
        crear_variante(self.producto, clave_combinacion='2').eliminar()
        self.assertQuerySetEqual(self.producto.variantes.all(), [vigente])

    def test_un_producto_eliminado_se_sigue_leyendo_por_fk(self):
        # Lo van a necesitar los ítems de pedido (M2): apuntan a variantes que pueden eliminarse.
        variante = crear_variante(self.producto)
        self.producto.eliminar()
        variante = Variante.objects.get(pk=variante.pk)
        self.assertEqual(variante.producto, self.producto)

    def test_una_categoria_eliminada_se_sigue_leyendo_por_fk(self):
        self.producto.categoria.eliminar()
        producto = Producto.objects.get(pk=self.producto.pk)
        self.assertFalse(Categoria.objects.filter(pk=producto.categoria_id).exists())
        self.assertEqual(producto.categoria.pk, producto.categoria_id)
