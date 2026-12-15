"""Optimización de las fotos al guardarlas (catalogo/imagenes.py e Imagen.save)."""

from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.test import TestCase
from PIL import Image

from catalogo.imagenes import LADO_MAXIMO, MAXIMO_BYTES, optimizar_foto
from catalogo.models import Imagen

from .utilidades import MediaTemporalMixin, crear_producto, foto_de_prueba

# Etiqueta EXIF de orientación. 6 = la cámara estaba girada: hay que rotar 90° a la derecha.
ORIENTACION = 0x0112


def abrir(contenido):
    """Abre la foto optimizada (bytes) con Pillow."""
    return Image.open(BytesIO(contenido))


class OptimizarFotoTests(TestCase):
    """La función sola, sin modelo ni storage."""

    def test_sale_en_webp_con_el_lado_maximo(self):
        foto = abrir(optimizar_foto(foto_de_prueba(3000, 2000)).read())
        self.assertEqual(foto.format, 'WEBP')
        self.assertEqual(foto.size, (LADO_MAXIMO, 1067))

    def test_las_fotos_chicas_no_se_agrandan(self):
        foto = abrir(optimizar_foto(foto_de_prueba(800, 600)).read())
        self.assertEqual(foto.size, (800, 600))

    def test_una_foto_con_orientacion_exif_queda_derecha(self):
        exif = Image.Exif()
        exif[ORIENTACION] = 6
        # Guardada acostada (más ancha que alta), con la marca de que va parada.
        foto = abrir(optimizar_foto(foto_de_prueba(400, 200, exif=exif)).read())
        self.assertEqual(foto.size, (200, 400))

    def test_la_foto_guardada_no_tiene_exif(self):
        exif = Image.Exif()
        exif[ORIENTACION] = 1
        exif[0x010F] = 'Marca del celular'  # Make
        foto = abrir(optimizar_foto(foto_de_prueba(exif=exif)).read())
        self.assertEqual(dict(foto.getexif()), {})
        self.assertNotIn('exif', foto.info)

    def test_png_con_transparencia_la_conserva(self):
        png = foto_de_prueba(formato='PNG', modo='RGBA')
        foto = abrir(optimizar_foto(png).read())
        self.assertEqual(foto.mode, 'RGBA')

    def test_jpeg_sin_transparencia_sale_en_rgb(self):
        foto = abrir(optimizar_foto(foto_de_prueba()).read())
        self.assertEqual(foto.mode, 'RGB')

    def test_un_archivo_que_no_es_imagen_da_error(self):
        archivo = SimpleUploadedFile('foto.jpg', b'esto no es una foto')
        with self.assertRaisesMessage(ValidationError, 'no es una foto'):
            optimizar_foto(archivo)

    def test_un_formato_no_admitido_da_error(self):
        with self.assertRaisesMessage(ValidationError, 'JPEG, PNG o WebP'):
            optimizar_foto(foto_de_prueba(formato='GIF', modo='P'))

    def test_un_archivo_de_mas_de_15_mb_da_error(self):
        archivo = SimpleUploadedFile('grande.jpg', b'0' * (MAXIMO_BYTES + 1))
        with self.assertRaisesMessage(ValidationError, 'más de 15 MB'):
            optimizar_foto(archivo)


class GuardarImagenTests(MediaTemporalMixin, TestCase):
    """Imagen.save(): cuándo se optimiza y qué pasa con el archivo viejo."""

    def setUp(self):
        self.producto = crear_producto(slug='kiri')

    def crear_imagen(self, **kwargs):
        imagen = Imagen(producto=self.producto, archivo=foto_de_prueba(3000, 2000), **kwargs)
        imagen.full_clean()
        imagen.save()
        return imagen

    def existe(self, nombre):
        return Imagen._meta.get_field('archivo').storage.exists(nombre)

    def test_se_guarda_en_webp_con_el_nombre_del_modelo(self):
        imagen = self.crear_imagen()
        self.assertRegex(imagen.archivo.name, r'^productos/kiri-[0-9a-f]{8}\.webp$')
        with imagen.archivo.open('rb') as archivo:
            foto = Image.open(archivo)
            self.assertEqual(foto.format, 'WEBP')
            self.assertLessEqual(max(foto.size), LADO_MAXIMO)

    def test_sin_pasar_por_clean_tambien_se_optimiza(self):
        imagen = Imagen.objects.create(producto=self.producto, archivo=foto_de_prueba())
        self.assertTrue(imagen.archivo.name.endswith('.webp'))

    def test_un_archivo_que_no_es_imagen_da_error_en_el_campo_de_la_foto(self):
        imagen = Imagen(
            producto=self.producto,
            archivo=SimpleUploadedFile('foto.jpg', b'esto no es una foto'),
        )
        with self.assertRaises(ValidationError) as contexto:
            imagen.full_clean()
        self.assertIn('archivo', contexto.exception.message_dict)

    def test_cambiar_el_orden_no_la_reprocesa(self):
        imagen = self.crear_imagen()
        nombre = imagen.archivo.name
        with imagen.archivo.open('rb') as archivo:
            contenido = archivo.read()
        imagen.orden = 5
        imagen.full_clean()
        imagen.save()
        imagen.refresh_from_db()
        self.assertEqual(imagen.archivo.name, nombre)
        with imagen.archivo.open('rb') as archivo:
            self.assertEqual(archivo.read(), contenido)

    def test_reemplazar_la_foto_borra_el_archivo_viejo(self):
        imagen = self.crear_imagen()
        viejo = imagen.archivo.name
        imagen.archivo = foto_de_prueba()
        with self.captureOnCommitCallbacks(execute=True):
            imagen.save()
        self.assertFalse(self.existe(viejo))
        self.assertTrue(self.existe(imagen.archivo.name))
        self.assertNotEqual(imagen.archivo.name, viejo)

    def test_borrar_la_imagen_borra_el_archivo(self):
        imagen = self.crear_imagen()
        nombre = imagen.archivo.name
        with self.captureOnCommitCallbacks(execute=True):
            imagen.delete()
        self.assertFalse(self.existe(nombre))

    def test_si_la_transaccion_se_deshace_el_archivo_queda(self):
        imagen = self.crear_imagen()
        nombre = imagen.archivo.name
        # delete() deja el pk en None: se guarda antes.
        pk = imagen.pk
        with self.captureOnCommitCallbacks(execute=True):
            try:
                with transaction.atomic():
                    imagen.delete()
                    raise RuntimeError('algo falló después de borrar')
            except RuntimeError:
                pass
        self.assertTrue(self.existe(nombre))
        self.assertTrue(Imagen.objects.filter(pk=pk).exists())

