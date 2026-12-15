"""Pantallas del panel del catálogo y el borrado de tamaños en uso."""

from django.urls import reverse

from catalogo.models import Producto, Tamano

from .utilidades import (
    PanelTestCase,
    crear_categoria,
    crear_color,
    crear_material,
    crear_producto,
    crear_tamano,
    crear_variante,
)


class PublicarDesdeElPanelTests(PanelTestCase):
    """Publicar desde el formulario del modelo respeta faltantes_para_publicar()."""

    def test_no_publica_un_modelo_sin_variantes(self):
        categoria = crear_categoria()
        respuesta = self.client.post(
            reverse('admin:catalogo_producto_add'),
            {
                'categoria': categoria.pk,
                'nombre': 'Kiri',
                'slug': 'kiri',
                'activo': 'on',
                # Formulario de control del inline de tamaños (sin tamaños).
                'tamanos-TOTAL_FORMS': '0',
                'tamanos-INITIAL_FORMS': '0',
                'tamanos-MIN_NUM_FORMS': '0',
                'tamanos-MAX_NUM_FORMS': '1000',
            },
            follow=True,
        )
        self.assertFalse(Producto.objects.get(slug='kiri').activo)
        self.assertContains(respuesta, 'Se guardó sin publicar')


class PantallasDelPanelTests(PanelTestCase):
    """Listado, alta y edición de cada panel del catálogo responden 200."""

    def setUp(self):
        super().setUp()
        self.objetos = {
            'categoria': crear_categoria(),
            'producto': crear_producto(),
            'color': crear_color(),
            'material': crear_material(),
        }

    def test_listado_alta_y_edicion_responden_200(self):
        for modelo, objeto in self.objetos.items():
            urls = [
                reverse(f'admin:catalogo_{modelo}_changelist'),
                reverse(f'admin:catalogo_{modelo}_add'),
                reverse(f'admin:catalogo_{modelo}_change', args=[objeto.pk]),
            ]
            for url in urls:
                with self.subTest(url=url):
                    self.assertEqual(self.client.get(url).status_code, 200)


class BorrarTamanoTests(PanelTestCase):
    """Borrar un tamaño desde el inline del modelo."""

    def setUp(self):
        super().setUp()
        self.producto = crear_producto()
        self.tamano = crear_tamano(self.producto, nombre='Grande')

    def datos_borrando_el_tamano(self):
        """El POST del formulario del modelo con el tamaño marcado para borrar."""
        producto, tamano = self.producto, self.tamano
        return {
            'categoria': producto.categoria_id,
            'nombre': producto.nombre,
            'slug': producto.slug,
            'descripcion': producto.descripcion,
            'tamanos-TOTAL_FORMS': '1',
            'tamanos-INITIAL_FORMS': '1',
            'tamanos-MIN_NUM_FORMS': '0',
            'tamanos-MAX_NUM_FORMS': '1000',
            'tamanos-0-id': tamano.pk,
            'tamanos-0-producto': producto.pk,
            'tamanos-0-nombre': tamano.nombre,
            'tamanos-0-ancho_cm': tamano.ancho_cm,
            'tamanos-0-alto_cm': tamano.alto_cm,
            'tamanos-0-orden': tamano.orden,
            'tamanos-0-DELETE': 'on',
        }

    def guardar(self):
        url = reverse('admin:catalogo_producto_change', args=[self.producto.pk])
        return self.client.post(url, self.datos_borrando_el_tamano())

    def test_tamano_en_uso_muestra_el_error_y_no_borra_nada(self):
        crear_variante(self.producto, tamano=self.tamano)
        respuesta = self.guardar()
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(
            respuesta, 'No se puede borrar el tamaño «Grande» porque lo usa 1 variante.'
        )
        # No aparece el mensaje técnico que trae el admin de Django.
        self.assertNotContains(respuesta, 'objetos relacionados protegidos')
        self.assertTrue(Tamano.objects.filter(pk=self.tamano.pk).exists())

    def test_cuenta_tambien_las_variantes_eliminadas(self):
        crear_variante(self.producto, tamano=self.tamano)
        eliminada = crear_variante(
            self.producto, tamano=self.tamano, material=crear_material(nombre='Lona')
        )
        eliminada.eliminar()
        respuesta = self.guardar()
        self.assertContains(
            respuesta, 'No se puede borrar el tamaño «Grande» porque lo usan 2 variantes.'
        )
        self.assertTrue(Tamano.objects.filter(pk=self.tamano.pk).exists())

    def test_tamano_sin_uso_se_borra(self):
        respuesta = self.guardar()
        self.assertRedirects(respuesta, reverse('admin:catalogo_producto_changelist'))
        self.assertFalse(Tamano.objects.filter(pk=self.tamano.pk).exists())
        self.assertTrue(Producto.objects.filter(pk=self.producto.pk).exists())
