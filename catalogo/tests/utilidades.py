"""Funciones para crear datos de prueba con lo mínimo obligatorio, y las bases de los tests
del panel y de las fotos."""

import shutil
import tempfile
from decimal import Decimal
from io import BytesIO

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from catalogo.models import Categoria, Color, Imagen, Material, Producto, Tamano, Variante


def crear_categoria(slug='carteras', **kwargs):
    kwargs.setdefault('nombre', 'Carteras')
    return Categoria.objects.create(slug=slug, **kwargs)


def crear_producto(slug='kiri', categoria=None, **kwargs):
    kwargs.setdefault('nombre', 'Kiri')
    return Producto.objects.create(
        categoria=categoria or crear_categoria(slug=f'cat-{slug}'), slug=slug, **kwargs
    )


def crear_color(nombre='Rosa', hex='#D6286A', **kwargs):
    color, _ = Color.objects.get_or_create(nombre=nombre, defaults={'hex': hex, **kwargs})
    return color


def crear_material(nombre='Eco cuero', **kwargs):
    material, _ = Material.objects.get_or_create(nombre=nombre, defaults=kwargs)
    return material


def crear_tamano(producto, nombre='Único', **kwargs):
    kwargs.setdefault('ancho_cm', Decimal('20.0'))
    kwargs.setdefault('alto_cm', Decimal('15.0'))
    tamano, _ = Tamano.objects.get_or_create(producto=producto, nombre=nombre, defaults=kwargs)
    return tamano


def crear_variante(producto, color=None, material=None, tamano=None, **kwargs):
    """Crea una variante válida. Lo que no se pasa usa Rosa / Eco cuero / Único."""
    kwargs.setdefault('precio', Decimal('25000.00'))
    kwargs.setdefault('dias_fabricacion', 5)
    return Variante.objects.create(
        producto=producto,
        color=color or crear_color(),
        material=material or crear_material(),
        tamano=tamano or crear_tamano(producto),
        **kwargs,
    )


def crear_fotos(producto, color, cantidad):
    """Crea fotos sin archivo real: alcanza con la ruta para contar fotos por color."""
    return [
        Imagen.objects.create(
            producto=producto, color=color, archivo=f'productos/{producto.slug}-{color.pk}-{i}.webp'
        )
        for i in range(cantidad)
    ]


# En los tests no se corre collectstatic, así que el manifiesto de WhiteNoise no existe.
# El panel se prueba con el almacenamiento de estáticos simple de Django.
@override_settings(
    STORAGES={
        **settings.STORAGES,
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    }
)
class PanelTestCase(TestCase):
    """Base para los tests del panel: un superusuario con la sesión iniciada."""

    @classmethod
    def setUpTestData(cls):
        cls.superusuario = get_user_model().objects.create_superuser(
            'duena', 'duena@example.com', 'clave-de-prueba'
        )

    def setUp(self):
        self.client.force_login(self.superusuario)


class MediaTemporalMixin:
    """Las fotos de los tests van a una carpeta temporal en disco, que se borra al final.

    También fuerza el disco local aunque R2_BUCKET esté en el entorno: los tests nunca
    escriben en el bucket.
    """

    @classmethod
    def setUpClass(cls):
        cls.media_root = tempfile.mkdtemp(prefix='manzanitas-media-')
        cls.addClassCleanup(shutil.rmtree, cls.media_root, ignore_errors=True)
        configuracion = override_settings(
            MEDIA_ROOT=cls.media_root,
            STORAGES={
                'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
                'staticfiles': {
                    'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'
                },
            },
        )
        configuracion.enable()
        cls.addClassCleanup(configuracion.disable)
        super().setUpClass()


def foto_de_prueba(
    ancho=800, alto=600, formato='JPEG', modo='RGB', nombre=None, exif=None
):
    """Una foto generada en memoria, como la que sube el navegador."""
    imagen = Image.new(modo, (ancho, alto), color=(214, 40, 106, 128)[: len(modo)])
    contenido = BytesIO()
    opciones = {'exif': exif} if exif is not None else {}
    imagen.save(contenido, formato, **opciones)
    nombre = nombre or f'foto.{formato.lower()}'
    return SimpleUploadedFile(nombre, contenido.getvalue(), content_type=f'image/{formato.lower()}')
