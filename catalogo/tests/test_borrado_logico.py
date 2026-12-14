"""Borrado lógico: `objects` excluye los eliminados y `todos` los incluye."""

from django.test import TestCase

from catalogo.models import Categoria, Producto, Variante

from .utilidades import crear_categoria, crear_producto, crear_variante


class BorradoLogicoTests(TestCase):
    def test_objects_excluye_los_eliminados_y_todos_los_incluye(self):
        for Modelo, crear in [
            (Categoria, lambda: crear_categoria(slug='mochilas')),
            (Producto, lambda: crear_producto(slug='luna')),
            (Variante, lambda: crear_variante(crear_producto(slug='sol'))),
        ]:
            with self.subTest(modelo=Modelo.__name__):
                eliminado = crear()
                eliminado.eliminar()
                self.assertTrue(eliminado.esta_eliminado)
                self.assertNotIn(eliminado, Modelo.objects.all())
                self.assertIn(eliminado, Modelo.todos.all())
                self.assertIn(eliminado, Modelo.todos.eliminados())

    def test_relacion_inversa_no_trae_variantes_eliminadas(self):
        producto = crear_producto()
        variante = crear_variante(producto)
        variante.eliminar()
        self.assertFalse(producto.variantes.exists())

    def test_fk_sigue_viendo_lo_eliminado(self):
        variante = crear_variante(crear_producto())
        variante.producto.eliminar()
        variante = Variante.objects.get(pk=variante.pk)
        self.assertEqual(variante.producto.slug, 'kiri')

    def test_restaurar(self):
        producto = crear_producto()
        producto.eliminar()
        producto.restaurar()
        self.assertFalse(producto.esta_eliminado)
        self.assertIn(producto, Producto.objects.all())

    def test_slug_de_eliminado_se_puede_reusar(self):
        producto = crear_producto(slug='kiri')
        producto.eliminar()
        nuevo = crear_producto(slug='kiri', categoria=producto.categoria)
        self.assertEqual(Producto.objects.get(slug='kiri'), nuevo)
