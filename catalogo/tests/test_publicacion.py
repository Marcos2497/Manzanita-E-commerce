"""Producto.faltantes_para_publicar()."""

from django.test import TestCase

from .utilidades import crear_color, crear_fotos, crear_producto, crear_tamano, crear_variante


class FaltantesParaPublicarTests(TestCase):
    def setUp(self):
        self.producto = crear_producto()
        self.rosa = crear_color('Rosa', hex='#D6286A')
        self.negro = crear_color('Negro', hex='#000000')

    def test_modelo_nuevo_arranca_como_borrador(self):
        self.assertFalse(self.producto.activo)

    def test_sin_variantes(self):
        self.assertEqual(self.producto.faltantes_para_publicar(), ['No tiene variantes activas.'])

    def test_solo_variantes_inactivas_o_eliminadas(self):
        crear_variante(self.producto, color=self.rosa, activa=False)
        crear_variante(self.producto, color=self.negro).eliminar()
        crear_fotos(self.producto, self.rosa, 2)
        self.assertEqual(self.producto.faltantes_para_publicar(), ['No tiene variantes activas.'])

    def test_un_color_con_una_foto(self):
        crear_variante(self.producto, color=self.rosa)
        crear_fotos(self.producto, self.rosa, 1)
        self.assertEqual(
            self.producto.faltantes_para_publicar(),
            ['Faltan fotos del color Rosa: tiene 1 de 2.'],
        )

    def test_completo(self):
        crear_variante(self.producto, color=self.rosa)
        crear_variante(self.producto, color=self.negro)
        crear_fotos(self.producto, self.rosa, 2)
        crear_fotos(self.producto, self.negro, 3)
        self.assertEqual(self.producto.faltantes_para_publicar(), [])

    def test_lista_cada_color_que_falta(self):
        crear_variante(self.producto, color=self.rosa)
        crear_variante(self.producto, color=self.negro)
        crear_fotos(self.producto, self.rosa, 2)
        self.assertEqual(
            self.producto.faltantes_para_publicar(),
            ['Faltan fotos del color Negro: tiene 0 de 2.'],
        )

    def test_un_color_en_varios_tamanos_cuenta_una_vez(self):
        crear_variante(self.producto, color=self.rosa)
        crear_variante(self.producto, color=self.rosa, tamano=crear_tamano(self.producto, 'Grande'))
        crear_fotos(self.producto, self.rosa, 2)
        self.assertEqual(self.producto.faltantes_para_publicar(), [])

    def test_no_cuentan_fotos_sin_color_ni_de_otro_modelo(self):
        crear_variante(self.producto, color=self.rosa)
        otro = crear_producto(slug='luna', nombre='Luna')
        crear_fotos(otro, self.rosa, 2)
        self.producto.imagenes.create(archivo='productos/general.webp')
        self.assertEqual(
            self.producto.faltantes_para_publicar(),
            ['Faltan fotos del color Rosa: tiene 0 de 2.'],
        )

    def test_no_pide_fotos_de_colores_de_variantes_inactivas(self):
        crear_variante(self.producto, color=self.rosa)
        crear_variante(self.producto, color=self.negro, activa=False)
        crear_fotos(self.producto, self.rosa, 2)
        self.assertEqual(self.producto.faltantes_para_publicar(), [])
