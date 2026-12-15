"""Pantallas del panel del catálogo: modelos con sus tamaños, variantes y fotos, colores y
materiales."""

from decimal import Decimal

from django.urls import reverse

from catalogo.models import COMBINACION_REPETIDA, Imagen, Producto, Tamano, Variante

from .utilidades import (
    MediaTemporalMixin,
    PanelTestCase,
    crear_categoria,
    crear_color,
    crear_material,
    crear_producto,
    crear_tamano,
    crear_variante,
    foto_de_prueba,
)


def formulario_de_control(prefijo, total=0, iniciales=0):
    """Los campos ocultos que Django pide en cada inline (ManagementForm)."""
    return {
        f'{prefijo}-TOTAL_FORMS': str(total),
        f'{prefijo}-INITIAL_FORMS': str(iniciales),
        f'{prefijo}-MIN_NUM_FORMS': '0',
        f'{prefijo}-MAX_NUM_FORMS': '1000',
    }


def datos_del_modelo(producto):
    """El POST del formulario del modelo, sin tocar tamaños, variantes ni fotos.

    Con INITIAL_FORMS en 0, los tamaños, variantes y fotos guardados no se procesan. Los
    datos de un inline que no se muestra se ignoran.
    """
    return {
        'categoria': producto.categoria_id,
        'nombre': producto.nombre,
        'slug': producto.slug,
        'descripcion': producto.descripcion,
        **formulario_de_control('tamanos'),
        **formulario_de_control('variantes'),
        **formulario_de_control('imagenes'),
    }


def tarjeta_de_variante(indice, producto, **valores):
    """Los campos de una tarjeta nueva de variante, con el prefijo del formset."""
    campos = {
        'id': '',
        'producto': producto.pk,
        'precio': '25000.00',
        'dias_fabricacion': '5',
        'activa': 'on',
        **valores,
    }
    return {f'variantes-{indice}-{campo}': valor for campo, valor in campos.items()}


def url_de_edicion(producto):
    return reverse('admin:catalogo_producto_change', args=[producto.pk])


def formset_de(respuesta, prefijo):
    """El formset de un inline en la respuesta del panel, o None si no se muestra."""
    for inline in respuesta.context['inline_admin_formsets']:
        if inline.formset.prefix == prefijo:
            return inline.formset
    return None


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
                # En el alta solo está el inline de tamaños (sin tamaños).
                **formulario_de_control('tamanos'),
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
            **datos_del_modelo(producto),
            **formulario_de_control('tamanos', total=1, iniciales=1),
            'tamanos-0-id': tamano.pk,
            'tamanos-0-producto': producto.pk,
            'tamanos-0-nombre': tamano.nombre,
            'tamanos-0-ancho_cm': tamano.ancho_cm,
            'tamanos-0-alto_cm': tamano.alto_cm,
            'tamanos-0-orden': tamano.orden,
            'tamanos-0-DELETE': 'on',
        }

    def guardar(self):
        return self.client.post(url_de_edicion(self.producto), self.datos_borrando_el_tamano())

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


class InlineDeVariantesTests(PanelTestCase):
    """Cuándo aparecen las tarjetas de variantes."""

    AYUDA = 'Guardá el modelo con sus tamaños para cargar las variantes.'

    def test_edicion_de_un_modelo_con_variantes_responde_200(self):
        producto = crear_producto()
        crear_variante(producto, activa=False)
        respuesta = self.client.get(url_de_edicion(producto))
        self.assertEqual(respuesta.status_code, 200)
        self.assertIsNotNone(formset_de(respuesta, 'variantes'))
        # Título de la tarjeta, sin el nombre del modelo.
        self.assertContains(respuesta, 'Rosa / Eco cuero / Único · inactiva')
        self.assertNotContains(respuesta, self.AYUDA)

    def test_el_alta_no_muestra_variantes(self):
        respuesta = self.client.get(reverse('admin:catalogo_producto_add'))
        self.assertIsNone(formset_de(respuesta, 'variantes'))
        self.assertContains(respuesta, self.AYUDA)

    def test_sin_tamanos_no_muestra_variantes(self):
        respuesta = self.client.get(url_de_edicion(crear_producto()))
        self.assertIsNone(formset_de(respuesta, 'variantes'))
        self.assertContains(respuesta, self.AYUDA)


class SelectoresDeVarianteTests(PanelTestCase):
    """Opciones de color, material y tamaño en las tarjetas."""

    def setUp(self):
        super().setUp()
        self.producto = crear_producto()
        self.chica = crear_tamano(self.producto, nombre='Chica')
        self.grande = crear_tamano(self.producto, nombre='Grande')
        self.rosa = crear_color()
        self.gris = crear_color(nombre='Gris', hex='#888888', activo=False)
        self.cuero = crear_material()
        self.lona = crear_material(nombre='Lona', activo=False)
        self.tamano_ajeno = crear_tamano(crear_producto(slug='luna', nombre='Luna'), 'Mediana')

    def tarjeta_nueva(self):
        respuesta = self.client.get(url_de_edicion(self.producto))
        return formset_de(respuesta, 'variantes').empty_form

    def test_no_ofrece_inactivos_ni_tamanos_de_otro_modelo(self):
        campos = self.tarjeta_nueva().fields
        self.assertQuerySetEqual(campos['color'].queryset, [self.rosa])
        self.assertQuerySetEqual(campos['material'].queryset, [self.cuero])
        self.assertQuerySetEqual(
            campos['tamano'].queryset, [self.chica, self.grande], ordered=False
        )

    def test_el_color_inactivo_que_ya_usa_la_variante_sigue_apareciendo(self):
        crear_variante(self.producto, color=self.gris, tamano=self.chica)
        respuesta = self.client.get(url_de_edicion(self.producto))
        formset = formset_de(respuesta, 'variantes')
        self.assertIn(self.gris, formset.forms[0].fields['color'].queryset)
        # En una tarjeta nueva, no.
        self.assertNotIn(self.gris, formset.empty_form.fields['color'].queryset)


class GuardarVariantesTests(PanelTestCase):
    """Guardar tarjetas de variantes desde el formulario del modelo."""

    def setUp(self):
        super().setUp()
        self.producto = crear_producto()
        self.unico = crear_tamano(self.producto)
        self.rosa = crear_color()
        self.cuero = crear_material()

    def guardar(self, *tarjetas, iniciales=0):
        datos = {
            **datos_del_modelo(self.producto),
            **formulario_de_control('variantes', total=len(tarjetas), iniciales=iniciales),
        }
        for indice, valores in enumerate(tarjetas):
            datos.update(tarjeta_de_variante(indice, self.producto, **valores))
        return self.client.post(url_de_edicion(self.producto), datos)

    def tarjeta(self, **valores):
        return {'color': self.rosa.pk, 'material': self.cuero.pk, **valores}

    def test_con_un_solo_tamano_no_muestra_el_selector(self):
        respuesta = self.client.get(url_de_edicion(self.producto))
        self.assertNotIn('tamano', formset_de(respuesta, 'variantes').empty_form.fields)

    def test_con_un_solo_tamano_se_guarda_con_ese_tamano(self):
        respuesta = self.guardar(self.tarjeta())
        self.assertRedirects(respuesta, reverse('admin:catalogo_producto_changelist'))
        self.assertEqual(Variante.objects.get().tamano, self.unico)

    def test_el_stock_arranca_en_0_aunque_llegue_un_valor(self):
        self.guardar(self.tarjeta(stock='50'))
        self.assertEqual(Variante.objects.get().stock, 0)

    def test_dos_tarjetas_iguales_muestran_el_error_y_no_guardan_nada(self):
        respuesta = self.guardar(self.tarjeta(), self.tarjeta())
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, COMBINACION_REPETIDA)
        self.assertFalse(Variante.todos.exists())

    def test_combinacion_que_ya_existe_muestra_el_error_en_la_tarjeta(self):
        crear_variante(self.producto, color=self.rosa, material=self.cuero, tamano=self.unico)
        respuesta = self.guardar(self.tarjeta())
        tarjeta = formset_de(respuesta, 'variantes').forms[0]
        self.assertIn(COMBINACION_REPETIDA, tarjeta.non_field_errors())
        self.assertEqual(Variante.todos.count(), 1)

    def test_combinacion_que_ya_existe_con_varios_tamanos(self):
        # Con selector de tamaño también: Django sola no la validaba (error 500).
        grande = crear_tamano(self.producto, nombre='Grande')
        crear_variante(self.producto, color=self.rosa, material=self.cuero, tamano=grande)
        respuesta = self.guardar(self.tarjeta(tamano=grande.pk))
        tarjeta = formset_de(respuesta, 'variantes').forms[0]
        self.assertIn(COMBINACION_REPETIDA, tarjeta.non_field_errors())
        self.assertEqual(Variante.todos.count(), 1)

    def test_bordado_destildado_vacia_los_campos(self):
        self.guardar(self.tarjeta(precio_bordado='1500', max_letras_bordado='10'))
        variante = Variante.objects.get()
        self.assertFalse(variante.acepta_bordado)
        self.assertIsNone(variante.precio_bordado)
        self.assertIsNone(variante.max_letras_bordado)

    def test_bordado_tildado_se_guarda(self):
        self.guardar(
            self.tarjeta(acepta_bordado='on', precio_bordado='0', max_letras_bordado='10')
        )
        variante = Variante.objects.get()
        self.assertEqual(variante.precio_bordado, Decimal('0'))
        self.assertEqual(variante.max_letras_bordado, 10)

    def test_bordado_tildado_sin_precio_muestra_el_error_en_el_campo(self):
        respuesta = self.guardar(self.tarjeta(acepta_bordado='on', max_letras_bordado='10'))
        tarjeta = formset_de(respuesta, 'variantes').forms[0]
        self.assertEqual(
            tarjeta.errors['precio_bordado'], ['Indicá el precio del bordado (0 si es gratis).']
        )
        # Solo ese error: no se suma el mensaje general de la restricción de la base.
        self.assertEqual(list(tarjeta.errors), ['precio_bordado'])
        self.assertFalse(Variante.todos.exists())

    def test_bordado_tildado_sin_maximo_de_letras_muestra_el_error_en_el_campo(self):
        respuesta = self.guardar(self.tarjeta(acepta_bordado='on', precio_bordado='1500'))
        tarjeta = formset_de(respuesta, 'variantes').forms[0]
        self.assertEqual(tarjeta.errors['max_letras_bordado'], ['Indicá el máximo de letras.'])


class FotosEnElPanelTests(MediaTemporalMixin, PanelTestCase):
    """Tarjetas de fotos dentro del modelo y su efecto en la publicación."""

    AYUDA = 'Cargá las variantes y guardá para subir las fotos de cada color.'

    def setUp(self):
        super().setUp()
        self.producto = crear_producto(slug='kiri')
        self.rosa = crear_color()
        crear_variante(self.producto, color=self.rosa)

    def subir_fotos(self, *colores, publicar=True):
        """Guarda el modelo subiendo una foto nueva por cada color pedido."""
        datos = {
            **datos_del_modelo(self.producto),
            **formulario_de_control('imagenes', total=len(colores)),
        }
        if publicar:
            datos['activo'] = 'on'
        for indice, color in enumerate(colores):
            datos.update({
                f'imagenes-{indice}-id': '',
                f'imagenes-{indice}-producto': self.producto.pk,
                f'imagenes-{indice}-archivo': foto_de_prueba(),
                f'imagenes-{indice}-color': color.pk if color else '',
                f'imagenes-{indice}-orden': str(indice),
            })
        return self.client.post(url_de_edicion(self.producto), datos, follow=True)

    def test_la_edicion_con_fotos_responde_200(self):
        Imagen.objects.create(producto=self.producto, color=self.rosa, archivo=foto_de_prueba())
        Imagen.objects.create(producto=self.producto, archivo=foto_de_prueba())
        respuesta = self.client.get(url_de_edicion(self.producto))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Rosa · foto 1')
        self.assertContains(respuesta, 'General · foto 1')
        # Vista previa con la foto optimizada.
        self.assertContains(respuesta, '<img src="/media/productos/kiri-')
        self.assertContains(respuesta, 'la tienda usa el nombre del modelo y el color')
        self.assertNotContains(respuesta, self.AYUDA)

    def test_sin_variantes_no_muestra_las_fotos(self):
        sin_variantes = crear_producto(slug='luna', nombre='Luna')
        crear_tamano(sin_variantes)
        respuesta = self.client.get(url_de_edicion(sin_variantes))
        self.assertIsNone(formset_de(respuesta, 'imagenes'))
        self.assertContains(respuesta, self.AYUDA)

    def test_el_selector_solo_ofrece_los_colores_de_las_variantes(self):
        crear_color(nombre='Azul', hex='#0000FF')
        gris = crear_color(nombre='Gris', hex='#888888')
        crear_variante(self.producto, color=gris).eliminar()
        respuesta = self.client.get(url_de_edicion(self.producto))
        campo = formset_de(respuesta, 'imagenes').empty_form.fields['color']
        self.assertQuerySetEqual(campo.queryset, [self.rosa])
        self.assertEqual(campo.empty_label, 'Sin color (foto general)')

    def test_el_color_que_ya_tiene_la_foto_sigue_apareciendo(self):
        azul = crear_color(nombre='Azul', hex='#0000FF')
        Imagen.objects.create(producto=self.producto, color=azul, archivo=foto_de_prueba())
        respuesta = self.client.get(url_de_edicion(self.producto))
        formset = formset_de(respuesta, 'imagenes')
        self.assertIn(azul, formset.forms[0].fields['color'].queryset)
        self.assertNotIn(azul, formset.empty_form.fields['color'].queryset)

    def test_con_2_fotos_de_cada_color_queda_publicado(self):
        respuesta = self.subir_fotos(self.rosa, self.rosa)
        self.assertEqual(respuesta.status_code, 200)
        self.producto.refresh_from_db()
        self.assertTrue(self.producto.activo)
        self.assertEqual(self.producto.imagenes.count(), 2)
        self.assertNotContains(respuesta, 'Se guardó sin publicar')

    def test_con_1_foto_de_un_color_queda_sin_publicar_y_avisa(self):
        respuesta = self.subir_fotos(self.rosa)
        self.producto.refresh_from_db()
        self.assertFalse(self.producto.activo)
        self.assertContains(respuesta, 'Se guardó sin publicar.')
        self.assertContains(respuesta, 'Faltan fotos del color Rosa: tiene 1 de 2.')

    def test_las_fotos_generales_no_cuentan_para_un_color(self):
        self.subir_fotos(self.rosa, None)
        self.producto.refresh_from_db()
        self.assertFalse(self.producto.activo)
