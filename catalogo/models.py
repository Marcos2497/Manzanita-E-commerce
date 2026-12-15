"""Modelos del catálogo. Diseño en docs/decisiones/0006-diseno-catalogo.md y docs/db/modelo.dbml."""

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models, transaction
from django.db.models import Count
from django.utils import timezone

from .imagenes import optimizar_foto


# Los unique del catálogo son parciales: solo entre filas no eliminadas, así un slug
# o una variante eliminada se puede volver a usar.
NO_ELIMINADO = models.Q(eliminado_en__isnull=True)

# Fotos mínimas de cada color de las variantes activas para publicar un modelo.
FOTOS_POR_COLOR = 2

# Lo usa la restricción de la base y el formset del panel, que compara las tarjetas entre sí.
COMBINACION_REPETIDA = 'Este modelo ya tiene una variante con ese color, material y tamaño.'


def campo_plata(**kwargs):
    """Plata: DecimalField(12, 2), según el CLAUDE.md."""
    return models.DecimalField(max_digits=12, decimal_places=2, **kwargs)


def campo_medida(verbose_name, **kwargs):
    """Medidas en cm: decimal(6,1)."""
    return models.DecimalField(verbose_name, max_digits=6, decimal_places=1, **kwargs)


validar_hex = RegexValidator(
    r'^#[0-9A-Fa-f]{6}$',
    'Escribí el color con el formato #RRGGBB, por ejemplo #D6286A.',
)


class BorradoLogicoQuerySet(models.QuerySet):
    def no_eliminados(self):
        return self.filter(eliminado_en__isnull=True)

    def eliminados(self):
        return self.filter(eliminado_en__isnull=False)


class NoEliminadosManager(models.Manager.from_queryset(BorradoLogicoQuerySet)):
    """Manager por defecto: excluye los eliminados."""

    def get_queryset(self):
        return super().get_queryset().no_eliminados()


class BorradoLogico(models.Model):
    """Borrado lógico: eliminar() marca la fecha en vez de borrar la fila.

    - `objects` (el manager por defecto) excluye los eliminados. También lo usan las
      relaciones inversas, así que `producto.variantes.all()` no trae variantes eliminadas.
    - `todos` incluye los eliminados (panel, restaurar).
    - El acceso por FK (ej. `item.variante`) usa el manager base de Django, que no filtra:
      un ítem de pedido sigue viendo su variante aunque se haya eliminado.
    """

    eliminado_en = models.DateTimeField('eliminado el', null=True, blank=True, editable=False)

    objects = NoEliminadosManager()
    todos = BorradoLogicoQuerySet.as_manager()

    class Meta:
        abstract = True

    @property
    def esta_eliminado(self):
        return self.eliminado_en is not None

    def eliminar(self):
        self.eliminado_en = timezone.now()
        self._guardar_borrado()

    def restaurar(self):
        self.eliminado_en = None
        self._guardar_borrado()

    def _guardar_borrado(self):
        campos = ['eliminado_en']
        # update_fields no actualiza un auto_now si no se lo nombra.
        if any(f.name == 'actualizado_en' for f in self._meta.concrete_fields):
            campos.append('actualizado_en')
        self.save(update_fields=campos)


class Categoria(BorradoLogico):
    nombre = models.CharField(max_length=80)
    slug = models.SlugField(max_length=90)
    orden = models.PositiveSmallIntegerField(default=0)
    activa = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'categoría'
        verbose_name_plural = 'categorías'
        ordering = ['orden', 'nombre']
        constraints = [
            models.UniqueConstraint(
                fields=['slug'],
                condition=NO_ELIMINADO,
                name='categoria_slug_unico',
                violation_error_message='Ya existe una categoría con ese slug.',
            ),
        ]

    def __str__(self):
        return self.nombre


class Producto(BorradoLogico):
    """En el panel se llama "Modelo". Sin precio: la tienda muestra "desde $X"."""

    categoria = models.ForeignKey(
        Categoria, on_delete=models.PROTECT, related_name='productos', verbose_name='categoría'
    )
    nombre = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140)
    descripcion = models.TextField(
        'descripción', blank=True, help_text='Incluí el forro y el cierre.'
    )
    destacado = models.BooleanField(default=False, help_text='Aparece en el inicio.')
    # Un modelo nuevo arranca como borrador.
    activo = models.BooleanField(
        'publicado',
        default=False,
        help_text='Se publica solo con variantes activas y sus fotos.',
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'modelo'
        verbose_name_plural = 'modelos'
        ordering = ['nombre']
        constraints = [
            models.UniqueConstraint(
                fields=['slug'],
                condition=NO_ELIMINADO,
                name='producto_slug_unico',
                violation_error_message='Ya existe un modelo con ese slug.',
            ),
        ]

    def __str__(self):
        return self.nombre

    def faltantes_para_publicar(self):
        """Lo que falta para publicar el modelo, como lista de textos. Vacía = se puede publicar.

        Hace falta al menos una variante activa (no eliminada) y FOTOS_POR_COLOR fotos de
        cada color de esas variantes.
        """
        colores = list(
            Color.objects.filter(
                variantes__producto=self,
                variantes__activa=True,
                variantes__eliminado_en__isnull=True,
            )
            .distinct()
            .order_by('nombre')
        )
        if not colores:
            return ['No tiene variantes activas.']

        fotos_por_color = dict(
            self.imagenes.filter(color__in=colores)
            .order_by()
            .values_list('color')
            .annotate(cantidad=Count('pk'))
        )
        faltantes = []
        for color in colores:
            cantidad = fotos_por_color.get(color.pk, 0)
            if cantidad < FOTOS_POR_COLOR:
                faltantes.append(
                    f'Faltan fotos del color {color.nombre}: tiene {cantidad} '
                    f'de {FOTOS_POR_COLOR}.'
                )
        return faltantes


class Tamano(models.Model):
    """Tamaño de un modelo, con sus medidas. "Único" si el modelo tiene uno solo."""

    producto = models.ForeignKey(
        Producto, on_delete=models.CASCADE, related_name='tamanos', verbose_name='modelo'
    )
    nombre = models.CharField(max_length=40, help_text='Ej. Chica, Grande o Único.')
    ancho_cm = campo_medida('ancho (cm)')
    alto_cm = campo_medida('alto (cm)')
    profundidad_cm = campo_medida('profundidad (cm)', null=True, blank=True)
    capacidad_litros = models.DecimalField(
        'capacidad (litros)', max_digits=5, decimal_places=1, null=True, blank=True
    )
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = 'tamaño'
        verbose_name_plural = 'tamaños'
        ordering = ['orden', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['producto', 'nombre'],
                name='tamano_nombre_unico_por_producto',
                violation_error_message='Este modelo ya tiene un tamaño con ese nombre.',
            ),
        ]

    def __str__(self):
        return self.nombre


class Color(models.Model):
    """La paleta. No se borra si está en uso: se desactiva."""

    nombre = models.CharField(max_length=40)
    hex = models.CharField('color', max_length=7, validators=[validar_hex])
    hex_secundario = models.CharField(
        'segundo tono',
        max_length=7,
        blank=True,
        validators=[validar_hex],
        help_text='Opcional, para los colores de dos tonos.',
    )
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'color'
        verbose_name_plural = 'colores'
        ordering = ['nombre']
        constraints = [
            models.UniqueConstraint(
                fields=['nombre'],
                name='color_nombre_unico',
                violation_error_message='Ya existe un color con ese nombre.',
            ),
        ]

    def __str__(self):
        return self.nombre

    def clean(self):
        super().clean()
        # El formato lo validan los RegexValidator de los campos; acá solo se normaliza.
        self.hex = self.hex.upper()
        self.hex_secundario = self.hex_secundario.upper()


class Material(models.Model):
    """Material que ve el cliente. Una combinación (ej. Tela y eco cuero) es una entrada propia."""

    nombre = models.CharField(max_length=80)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'material'
        verbose_name_plural = 'materiales'
        ordering = ['nombre']
        constraints = [
            models.UniqueConstraint(
                fields=['nombre'],
                name='material_nombre_unico',
                violation_error_message='Ya existe un material con ese nombre.',
            ),
        ]

    def __str__(self):
        return self.nombre


class Variante(BorradoLogico):
    """Combinación de color, material y tamaño de un modelo.

    Un modelo necesita al menos una variante activa para publicarse.
    """

    producto = models.ForeignKey(
        Producto, on_delete=models.CASCADE, related_name='variantes', verbose_name='modelo'
    )
    # PROTECT: los colores y materiales en uso se desactivan; los tamaños en uso no se borran.
    color = models.ForeignKey(Color, on_delete=models.PROTECT, related_name='variantes')
    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name='variantes')
    tamano = models.ForeignKey(
        Tamano, on_delete=models.PROTECT, related_name='variantes', verbose_name='tamaño'
    )
    precio = campo_plata()
    stock = models.IntegerField(default=0, help_text='Unidades listas para entregar.')
    dias_fabricacion = models.SmallIntegerField(
        'días de fabricación', help_text='Días hábiles de demora cuando no hay stock.'
    )
    acepta_bordado = models.BooleanField(default=False)
    precio_bordado = campo_plata(null=True, blank=True)
    max_letras_bordado = models.SmallIntegerField('máximo de letras', null=True, blank=True)
    sku = models.CharField('SKU', max_length=40, blank=True, help_text='Código interno, opcional.')
    activa = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'variante'
        verbose_name_plural = 'variantes'
        ordering = ['id']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(precio__gte=0),
                name='variante_precio_no_negativo',
                violation_error_message='El precio no puede ser negativo.',
            ),
            models.CheckConstraint(
                condition=models.Q(stock__gte=0),
                name='variante_stock_no_negativo',
                violation_error_message='El stock no puede ser negativo.',
            ),
            models.CheckConstraint(
                condition=models.Q(dias_fabricacion__gt=0),
                name='variante_dias_fabricacion_positivos',
                violation_error_message='Los días de fabricación tienen que ser al menos 1.',
            ),
            # Ojo: en SQL un CHECK que da NULL pasa, por eso se pide isnull=False explícito.
            models.CheckConstraint(
                condition=models.Q(
                    acepta_bordado=True,
                    precio_bordado__isnull=False,
                    precio_bordado__gte=0,
                    max_letras_bordado__isnull=False,
                    max_letras_bordado__gte=1,
                )
                | models.Q(
                    acepta_bordado=False,
                    precio_bordado__isnull=True,
                    max_letras_bordado__isnull=True,
                ),
                name='variante_bordado_coherente',
                violation_error_message=(
                    'Si la variante acepta bordado, indicá el precio del bordado (0 o más) y '
                    'el máximo de letras (1 o más). Si no acepta, dejá los dos vacíos.'
                ),
            ),
            models.UniqueConstraint(
                fields=['producto', 'color', 'material', 'tamano'],
                condition=NO_ELIMINADO,
                name='variante_combinacion_unica',
                violation_error_message=COMBINACION_REPETIDA,
            ),
        ]

    def __str__(self):
        """Ej. "Kiri — Rosa / Eco cuero / Grande".

        En listados, traer las variantes con select_related('producto', 'color',
        'material', 'tamano') para no hacer consultas por variante.
        """
        if not (self.producto_id and self.color_id and self.material_id and self.tamano_id):
            return 'Variante nueva'
        return f'{self.producto.nombre} — {self.descripcion()}'

    def descripcion(self):
        """Ej. "Rosa / Eco cuero / Grande". Es lo que copia el ítem del pedido."""
        return f'{self.color.nombre} / {self.material.nombre} / {self.tamano.nombre}'

    def get_inline_title(self):
        """Título de la tarjeta en el panel del modelo (Unfold lo busca con este nombre).

        Sin el nombre del modelo, que ya está arriba. Ej. "Rosa / Eco cuero / Grande · inactiva".
        """
        titulo = self.descripcion()
        if not self.activa:
            titulo += ' · inactiva'
        return titulo

    def _error_tamano(self):
        """Mensaje de error si el tamaño es de otro modelo; None si está bien."""
        if self.tamano_id is None or self.producto_id is None:
            return None
        if self.tamano.producto_id != self.producto_id:
            return f'El tamaño «{self.tamano.nombre}» es de otro modelo.'
        return None

    def clean(self):
        super().clean()
        error = self._error_tamano()
        if error:
            raise ValidationError({'tamano': error})

    def save(self, *args, **kwargs):
        # save() no llama a clean(): también se controla acá para lo que se cargue por código
        # (comandos, tests). bulk_create y update() no pasan por save().
        error = self._error_tamano()
        if error:
            raise ValidationError({'tamano': error})
        super().save(*args, **kwargs)


class MovimientoStock(models.Model):
    """Historial del stock. El saldo está en Variante.stock; se cambian juntos con
    catalogo.servicios.ajustar_stock, en la misma transacción."""

    class Motivo(models.TextChoices):
        INGRESO = 'ingreso', 'Ingreso'
        VENTA = 'venta', 'Venta'
        CANCELACION = 'cancelacion', 'Cancelación'
        AJUSTE = 'ajuste', 'Ajuste'

    variante = models.ForeignKey(
        Variante, on_delete=models.PROTECT, related_name='movimientos_stock'
    )
    motivo = models.CharField(max_length=20, choices=Motivo.choices)
    cantidad = models.IntegerField(help_text='Positiva entra, negativa sale.')
    nota = models.CharField(max_length=200, blank=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='+',
        verbose_name='hecho por',
    )
    creado_en = models.DateTimeField('fecha', auto_now_add=True)

    class Meta:
        verbose_name = 'movimiento de stock'
        verbose_name_plural = 'movimientos de stock'
        ordering = ['-creado_en', '-id']
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(cantidad=0),
                name='movimiento_stock_cantidad_no_cero',
                violation_error_message='La cantidad del movimiento no puede ser cero.',
            ),
        ]

    def __str__(self):
        return f'{self.get_motivo_display()} {self.cantidad:+d}'


class Imagen(models.Model):
    """Foto de un modelo, de un color en particular o general (sin color)."""

    producto = models.ForeignKey(
        Producto, on_delete=models.CASCADE, related_name='imagenes', verbose_name='modelo'
    )
    color = models.ForeignKey(
        Color, on_delete=models.PROTECT, null=True, blank=True, related_name='imagenes'
    )
    archivo = models.ImageField('foto', upload_to='productos/')
    texto_alternativo = models.CharField(max_length=150, blank=True)
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = 'foto'
        verbose_name_plural = 'fotos'
        ordering = ['orden', 'id']

    def __str__(self):
        return self.texto_alternativo or self.archivo.name

    def get_inline_title(self):
        """Título de la tarjeta en el panel del modelo (Unfold lo busca con este nombre).

        Ej. "Rosa · foto 1", o "General · foto 1" sin color. El número es la posición entre
        las fotos del mismo color, en el orden en que las muestra la tienda.
        """
        mismo_color = Imagen.objects.filter(producto_id=self.producto_id, color_id=self.color_id)
        anteriores = mismo_color.filter(
            models.Q(orden__lt=self.orden) | models.Q(orden=self.orden, pk__lt=self.pk)
        ).count()
        nombre = self.color.nombre if self.color_id else 'General'
        return f'{nombre} · foto {anteriores + 1}'

    def _archivo_es_nuevo(self):
        """True si se acaba de asignar un archivo subido (todavía no está en el storage)."""
        return bool(self.archivo) and not self.archivo._committed

    def clean(self):
        super().clean()
        # Se optimiza acá para mostrar los errores en el campo de la foto (en el panel,
        # en vez de un error 500). save() reusa el resultado y no la procesa dos veces.
        if self._archivo_es_nuevo():
            try:
                self._foto_optimizada = (self.archivo.file, optimizar_foto(self.archivo))
            except ValidationError as error:
                raise ValidationError({'archivo': error.messages}) from error

    def save(self, *args, **kwargs):
        """Optimiza la foto solo si el archivo es nuevo: cambiar el orden o el color no la toca."""
        archivo_viejo = None
        if self._archivo_es_nuevo():
            archivo_original, optimizada = getattr(self, '_foto_optimizada', (None, None))
            if archivo_original is not self.archivo.file:
                # No pasó por clean() (ej. se creó por código): se optimiza acá.
                optimizada = optimizar_foto(self.archivo)
            self._foto_optimizada = (None, None)
            if self.pk:
                archivo_viejo = (
                    Imagen.objects.filter(pk=self.pk).values_list('archivo', flat=True).first()
                )
            nombre = f'{self.producto.slug}-{uuid.uuid4().hex[:8]}.webp'
            # upload_to agrega la carpeta: productos/<slug>-<uuid corto>.webp
            self.archivo.save(nombre, optimizada, save=False)
        super().save(*args, **kwargs)
        if archivo_viejo and archivo_viejo != self.archivo.name:
            self._borrar_del_storage(archivo_viejo)

    def delete(self, *args, **kwargs):
        nombre = self.archivo.name
        resultado = super().delete(*args, **kwargs)
        if nombre:
            self._borrar_del_storage(nombre)
        return resultado

    def _borrar_del_storage(self, nombre):
        """Borra un archivo del storage (R2 o disco) recién cuando se confirma la transacción.

        Si la transacción se deshace, el archivo queda: la fila lo sigue usando. Así no
        quedan fotos huérfanas en R2 ni filas que apuntan a archivos borrados.
        """
        storage = self.archivo.storage
        transaction.on_commit(lambda: storage.delete(nombre))
