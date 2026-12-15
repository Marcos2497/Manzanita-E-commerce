"""Optimización de las fotos de productos al subirlas (ADR 0004).

Las fotos de celular pesan varios MB: se guardan en WebP, de hasta 1600 px de lado y sin
metadatos (traen la ubicación GPS y el bucket es público).
"""

import math
from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

# Lado más largo de la foto guardada, en píxeles. Las más chicas no se agrandan.
LADO_MAXIMO = 1600
# Calidad WebP (0 a 100): 80 se ve igual que el original y pesa mucho menos.
CALIDAD = 80
# Tamaño máximo del archivo subido.
MAXIMO_MB = 15
MAXIMO_BYTES = MAXIMO_MB * 1024 * 1024
# Formatos que se aceptan, como los nombra Pillow.
FORMATOS_ADMITIDOS = {'JPEG', 'PNG', 'WEBP'}

ERROR_NO_ES_IMAGEN = 'El archivo no es una foto o está dañado. Subí una foto en JPEG, PNG o WebP.'
ERROR_FORMATO = 'Ese formato no se admite. Subí la foto en JPEG, PNG o WebP.'
ERROR_PESO = f'La foto pesa más de {MAXIMO_MB} MB. Subí una más liviana.'


def optimizar_foto(archivo):
    """Recibe el archivo subido y devuelve la foto optimizada (ContentFile, sin nombre).

    Lanza ValidationError con un mensaje para la dueña si el archivo no sirve.
    """
    if archivo.size > MAXIMO_BYTES:
        raise ValidationError(ERROR_PESO, code='foto_pesada')

    archivo.seek(0)
    try:
        imagen = Image.open(archivo)
        formato = imagen.format
        if formato not in FORMATOS_ADMITIDOS:
            raise ValidationError(ERROR_FORMATO, code='foto_formato')
        if formato == 'JPEG':
            # Memoria: el JPEG se decodifica directamente a una escala reducida (1/2, 1/4 o
            # 1/8), la menor que siga teniendo al menos LADO_MAXIMO de lado más largo. Así
            # una foto de 48 MP no se abre entera en la VM de 1 GB.
            imagen.draft(imagen.mode, _tamano_para_draft(imagen.size))
        # Gira según la orientación EXIF: si no, las fotos de celular quedan acostadas.
        # También carga la imagen; si está dañada, falla acá.
        imagen = ImageOps.exif_transpose(imagen)
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValidationError(ERROR_NO_ES_IMAGEN, code='foto_invalida') from error

    # Conserva la transparencia de los PNG (y WebP); el resto, a RGB.
    imagen = imagen.convert('RGBA' if _tiene_transparencia(imagen) else 'RGB')
    # thumbnail achica manteniendo la proporción y nunca agranda.
    imagen.thumbnail((LADO_MAXIMO, LADO_MAXIMO), Image.Resampling.LANCZOS)

    salida = BytesIO()
    # Sin EXIF ni XMP: se pasan vacíos para que no se copie nada del original. El perfil
    # de color (ICC) se conserva para que los colores se vean como en la foto.
    imagen.save(
        salida,
        'WEBP',
        quality=CALIDAD,
        exif=b'',
        xmp=b'',
        icc_profile=imagen.info.get('icc_profile'),
    )
    return ContentFile(salida.getvalue())


def _tamano_para_draft(tamano):
    """Tamaño mínimo que se le pide a draft(): el lado más largo llega a LADO_MAXIMO."""
    ancho, alto = tamano
    escala = LADO_MAXIMO / max(ancho, alto)
    if escala >= 1:
        return tamano
    return (math.ceil(ancho * escala), math.ceil(alto * escala))


def _tiene_transparencia(imagen):
    if imagen.mode in ('RGBA', 'LA', 'PA'):
        return True
    # PNG con paleta o en escala de grises con un color marcado como transparente.
    return 'transparency' in imagen.info
