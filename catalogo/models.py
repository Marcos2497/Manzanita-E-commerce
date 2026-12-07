"""Modelos del catálogo. Diseño en docs/db/modelo.dbml (grupo catalogo)."""

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone


# Los unique del catálogo son parciales: solo entre filas no eliminadas, así un slug
# o un sku de algo eliminado se puede volver a usar.
NO_ELIMINADO = models.Q(eliminado_en__isnull=True)


def campo_plata(**kwargs):
    """Plata: DecimalField(12, 2), según el CLAUDE.md."""
    return models.DecimalField(max_digits=12, decimal_places=2, **kwargs)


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
    descripcion = models.TextField('descripción', blank=True)
    imagen = models.ImageField(upload_to='categorias/', blank=True)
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


class Atributo(models.Model):
    """Color, Tamaño, Material."""

    nombre = models.CharField(max_length=40)
    orden = models.PositiveSmallIntegerField(default=0)
    # Si es True, sus valores se eligen con un selector de color (ej. el atributo Color).
    usa_color = models.BooleanField(
        'es un color',
        default=False,
        help_text='Tildalo si los valores de este atributo son colores: así se eligen con una paleta.',
    )

    class Meta:
        verbose_name = 'atributo'
        verbose_name_plural = 'atributos'
        ordering = ['orden', 'nombre']
        constraints = [
            models.UniqueConstraint(
                fields=['nombre'],
                name='atributo_nombre_unico',
                violation_error_message='Ya existe un atributo con ese nombre.',
            ),
        ]

    def __str__(self):
        return self.nombre


class ValorAtributo(models.Model):
    """Rosa, Grande, Cuero ecológico."""

    atributo = models.ForeignKey(Atributo, on_delete=models.CASCADE, related_name='valores')
    valor = models.CharField(max_length=40)
    color_hex = models.CharField(  # Solo para Color, ej. #D6286A
        'color',
        max_length=7,
        blank=True,
        validators=[
            RegexValidator(
                r'^#[0-9A-Fa-f]{6}$',
                'Escribí el color con el formato #RRGGBB, por ejemplo #D6286A.',
            )
        ],
    )
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = 'valor de atributo'
        verbose_name_plural = 'valores de atributo'
        ordering = ['orden', 'valor']
        constraints = [
            models.UniqueConstraint(
                fields=['atributo', 'valor'],
                name='valor_atributo_unico',
                violation_error_message='Ese valor ya existe para este atributo.',
            ),
        ]

    def __str__(self):
        return self.valor

    def clean(self):
        super().clean()
        # El formato lo valida el RegexValidator del campo; acá solo se normaliza.
        self.color_hex = self.color_hex.upper()
        # Si el atributo es un color, el valor tiene que tener su color.
        if self.atributo_id and self.atributo.usa_color and not self.color_hex:
            raise ValidationError({'color_hex': 'Elegí el color.'})


class Personalizacion(models.Model):
    """Reutilizable: el mismo bordado se ofrece en varios productos."""

    nombre = models.CharField(max_length=80)
    precio_extra = campo_plata(default=0)
    requiere_texto = models.BooleanField(default=False)
    max_caracteres = models.PositiveSmallIntegerField('máximo de caracteres', null=True, blank=True)
    activa = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'personalización'
        verbose_name_plural = 'personalizaciones'
        ordering = ['nombre']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(precio_extra__gte=0),
                name='personalizacion_precio_extra_no_negativo',
                violation_error_message='El precio extra no puede ser negativo.',
            ),
            # Ojo: en SQL un CHECK con NULL pasa, por eso se pide isnull=False explícito.
            models.CheckConstraint(
                condition=models.Q(requiere_texto=False)
                | models.Q(max_caracteres__isnull=False, max_caracteres__gte=1),
                name='personalizacion_max_caracteres_si_requiere_texto',
                violation_error_message=(
                    'Si la personalización requiere texto, indicá la cantidad máxima de caracteres.'
                ),
            ),
        ]

    def __str__(self):
        return self.nombre


class Producto(BorradoLogico):
    categoria = models.ForeignKey(
        Categoria, on_delete=models.PROTECT, related_name='productos', verbose_name='categoría'
    )
    nombre = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140)
    descripcion = models.TextField('descripción', blank=True)
    # Vale para todas las variantes, salvo que la variante tenga precio propio.
    precio = campo_plata()
    # Sin derecho de arrepentimiento (art. 1116 CCyC); se avisa en el checkout.
    hecho_a_pedido = models.BooleanField(default=False)
    destacado = models.BooleanField(default=False)  # Aparece en el inicio
    activo = models.BooleanField(default=True)  # False = no se muestra en la tienda
    atributos = models.ManyToManyField(Atributo, through='ProductoAtributo', blank=True)
    personalizaciones = models.ManyToManyField(
        Personalizacion, through='ProductoPersonalizacion', blank=True
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'producto'
        verbose_name_plural = 'productos'
        ordering = ['nombre']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(precio__gte=0),
                name='producto_precio_no_negativo',
                violation_error_message='El precio no puede ser negativo.',
            ),
            models.UniqueConstraint(
                fields=['slug'],
                condition=NO_ELIMINADO,
                name='producto_slug_unico',
                violation_error_message='Ya existe un producto con ese slug.',
            ),
        ]

    def __str__(self):
        return self.nombre


class ProductoAtributo(models.Model):
    """Por qué atributos varía cada producto. Arma los selectores de la tienda."""

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE)
    atributo = models.ForeignKey(Atributo, on_delete=models.PROTECT)

    class Meta:
        verbose_name = 'atributo del producto'
        verbose_name_plural = 'atributos del producto'
        constraints = [
            models.UniqueConstraint(
                fields=['producto', 'atributo'],
                name='producto_atributo_unico',
                violation_error_message='El producto ya tiene ese atributo.',
            ),
        ]

    def __str__(self):
        return str(self.atributo)


class ProductoPersonalizacion(models.Model):
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE)
    personalizacion = models.ForeignKey(
        Personalizacion, on_delete=models.PROTECT, verbose_name='personalización'
    )

    class Meta:
        verbose_name = 'personalización del producto'
        verbose_name_plural = 'personalizaciones del producto'
        constraints = [
            models.UniqueConstraint(
                fields=['producto', 'personalizacion'],
                name='producto_personalizacion_unica',
                violation_error_message='El producto ya tiene esa personalización.',
            ),
        ]

    def __str__(self):
        return str(self.personalizacion)


class Variante(BorradoLogico):
    """Todo producto tiene al menos una variante."""

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='variantes')
    # Opcional. null (no '') cuando no se carga, para que no choque con el unique.
    sku = models.CharField('SKU', max_length=40, null=True, blank=True)
    # Ids de los valores ordenados, ej. "3-7". La arma la app; vacía si el producto no tiene atributos.
    clave_combinacion = models.CharField(
        'combinación', max_length=100, blank=True, editable=False
    )
    precio = campo_plata(null=True, blank=True)  # null = usa el precio del producto
    activa = models.BooleanField(default=True)
    valores = models.ManyToManyField(ValorAtributo, through='VarianteValor', blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'variante'
        verbose_name_plural = 'variantes'
        ordering = ['id']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(precio__isnull=True) | models.Q(precio__gte=0),
                name='variante_precio_no_negativo',
                violation_error_message='El precio de la variante no puede ser negativo.',
            ),
            models.UniqueConstraint(
                fields=['producto', 'clave_combinacion'],
                condition=NO_ELIMINADO,
                name='variante_combinacion_unica',
                violation_error_message='Este producto ya tiene una variante con esa combinación.',
            ),
            # Los sku NULL no chocan entre sí (en PostgreSQL NULL no es igual a NULL).
            models.UniqueConstraint(
                fields=['sku'],
                condition=NO_ELIMINADO,
                name='variante_sku_unico',
                violation_error_message='Ya existe una variante con ese SKU.',
            ),
        ]

    def __str__(self):
        if self.pk is None:
            return 'Variante nueva'
        valores = self.descripcion_valores()
        return f'{self.producto} ({valores})' if valores else str(self.producto)

    def descripcion_valores(self):
        """Los valores en el orden de los atributos, ej. "Rosa / Grande".

        Para no hacer consultas por variante: prefetch_related('valores__atributo').
        """
        valores = sorted(self.valores.all(), key=lambda v: (v.atributo.orden, v.atributo.nombre))
        return ' / '.join(v.valor for v in valores)

    def precio_final(self):
        """El precio propio de la variante o, si no tiene, el del producto.

        Lee self.producto: en listados, traer las variantes con select_related('producto')
        para no hacer una consulta por variante.
        """
        return self.precio if self.precio is not None else self.producto.precio


class VarianteValor(models.Model):
    variante = models.ForeignKey(Variante, on_delete=models.CASCADE)
    valor = models.ForeignKey(ValorAtributo, on_delete=models.PROTECT)
    # Copia del atributo del valor: habilita el unique (variante, atributo).
    # blank=True: lo completa clean() desde el valor (full_clean valida los campos antes de
    # llamar a clean()). En la base sigue siendo NOT NULL.
    atributo = models.ForeignKey(Atributo, on_delete=models.PROTECT, blank=True)

    class Meta:
        verbose_name = 'valor de la variante'
        verbose_name_plural = 'valores de la variante'
        constraints = [
            models.UniqueConstraint(
                fields=['variante', 'atributo'],
                name='variante_un_valor_por_atributo',
                violation_error_message='La variante ya tiene un valor para ese atributo.',
            ),
        ]

    def __str__(self):
        return str(self.valor)

    def clean(self):
        # Completar el atributo antes de que full_clean() valide el unique (variante, atributo).
        super().clean()
        if self.valor_id is None:
            return
        if self.atributo_id is None:
            self.atributo_id = self.valor.atributo_id
        elif self.atributo_id != self.valor.atributo_id:
            raise ValidationError(
                {
                    'valor': f'El valor «{self.valor.valor}» no es del atributo '
                    f'«{self.atributo.nombre}».'
                }
            )

    def save(self, *args, **kwargs):
        # save() no llama a clean(): también se controla acá para lo que se cargue por código
        # (comandos, tests). bulk_create y update() no pasan por save().
        if self.valor_id is not None:
            if self.atributo_id is None:
                self.atributo_id = self.valor.atributo_id
            elif self.atributo_id != self.valor.atributo_id:
                raise ValueError('El atributo de VarianteValor no coincide con el de su valor.')
        super().save(*args, **kwargs)


class ImagenProducto(models.Model):
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='imagenes')
    # Opcional: foto de un color en particular.
    variante = models.ForeignKey(
        Variante, on_delete=models.SET_NULL, null=True, blank=True, related_name='imagenes'
    )
    archivo = models.ImageField('foto', upload_to='productos/')
    texto_alternativo = models.CharField(max_length=150, blank=True)
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = 'foto del producto'
        verbose_name_plural = 'fotos del producto'
        ordering = ['orden', 'id']

    def __str__(self):
        return self.texto_alternativo or self.archivo.name
