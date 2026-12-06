# Registro de modelos en el panel y decoradores (@admin.register, @admin.display).
from django.contrib import admin
# Arma HTML escapando los valores, para que no se pueda inyectar HTML en el panel.
from django.utils.html import format_html
# Versiones de Unfold de las clases del admin: así las pantallas toman su diseño.
from unfold.admin import ModelAdmin, StackedInline, TabularInline

from .models import (
    Atributo,
    Categoria,
    ImagenProducto,
    Personalizacion,
    Producto,
    ProductoAtributo,
    ProductoPersonalizacion,
    ValorAtributo,
)


# Registra Categoria en el panel con esta configuración.
@admin.register(Categoria)
class CategoriaAdmin(ModelAdmin):
    """Panel de categorías: listado con orden y estado editables, y slug automático."""

    # Columnas del listado.
    list_display = ['nombre', 'orden', 'activa']
    # Columnas que se pueden cambiar desde el listado, sin entrar a cada categoría.
    list_editable = ['orden', 'activa']
    # Campos en los que busca el buscador del listado.
    search_fields = ['nombre']
    # Completa el slug a partir del nombre mientras se escribe (sin acentos ni espacios).
    prepopulated_fields = {'slug': ['nombre']}


class ValorAtributoInline(TabularInline):
    """Valores de un atributo (Rosa, Negro, Chica…), cargados dentro de la pantalla del atributo."""

    # Modelo que se edita en esta tabla.
    model = ValorAtributo
    # Cantidad de filas vacías que se muestran para cargar valores nuevos.
    extra = 1
    # Columnas de la tabla, en este orden. muestra es un método de esta clase.
    fields = ['valor', 'color_hex', 'muestra', 'orden']
    # Se muestra pero no se edita: se calcula a partir de color_hex.
    readonly_fields = ['muestra']

    # Convierte el método en una columna; description es el título que se ve.
    @admin.display(description='Muestra')
    def muestra(self, obj):
        """Cuadradito con el color cargado, o una raya si el valor no tiene color."""
        if obj.color_hex:
            # format_html escapa el valor; además, el modelo ya valida el formato #RRGGBB.
            return format_html(
                '<span style="display:inline-block; width:24px; height:24px; '
                'border-radius:4px; border:1px solid #ccc; background:{};"></span>',
                obj.color_hex,
            )
        return '—'

# Registra Atributo en el panel con esta configuración.
@admin.register(Atributo)
class AtributoAdmin(ModelAdmin):
    """Panel de atributos (Color, Tamaño, Material) con sus valores en la misma pantalla."""

    # Columnas del listado.
    list_display = ['nombre', 'orden']
    # Tablas que se muestran debajo del formulario: acá, los valores del atributo.
    inlines = [ValorAtributoInline]


# Registra Personalizacion en el panel con esta configuración.
@admin.register(Personalizacion)
class PersonalizacionAdmin(ModelAdmin):
    """Panel de personalizaciones reutilizables (ej. bordado), con su precio extra."""

    # Columnas del listado.
    list_display = ['nombre', 'precio_extra', 'requiere_texto', 'max_caracteres', 'activa']
    # Filtros de la barra lateral del listado.
    list_filter = ['activa']


class ProductoAtributoInline(TabularInline):
    """Atributos por los que varía el producto (ej. Color y Tamaño). Definen sus variantes."""

    # Tabla intermedia entre producto y atributo.
    model = ProductoAtributo
    # Sin filas vacías: se agregan con el botón para agregar otra fila.
    extra = 0


class ProductoPersonalizacionInline(TabularInline):
    """Personalizaciones que se ofrecen para este producto."""

    # Tabla intermedia entre producto y personalización.
    model = ProductoPersonalizacion
    # Sin filas vacías: se agregan con el botón para agregar otra fila.
    extra = 0


class ImagenProductoInline(StackedInline):
    """Fotos del producto como tarjetas (se leen mejor en el celular), con vistas previas y orden."""

    # Modelo de las fotos.
    model = ImagenProducto
    # Una fila vacía, lista para subir una foto.
    extra = 1
    # Columnas de la tabla. La variante queda afuera hasta que las variantes estén en el panel.
    fields = ['vista_previa', 'archivo', 'texto_alternativo', 'orden']
    # Se muestran pero no se editan. vista_previa es un método de esta clase, no un campo del modelo.
    readonly_fields = ['vista_previa']

    # Convierte el método en una columna; description es el título que se ve.
    @admin.display(description='Vista previa')
    def vista_previa(self, obj):
        """Miniatura de la foto ya guardada, o una raya si todavía no hay foto."""
        # Solo una foto guardada tiene URL; una fila nueva todavía no.
        if obj.pk and obj.archivo:
            # format_html escapa la URL antes de insertarla en el HTML.
            return format_html(
                '<img src="{}" style="height: 80px; border-radius: 6px;">', obj.archivo.url
            )
        return '—'


# Registra Producto en el panel con esta configuración.
@admin.register(Producto)
class ProductoAdmin(ModelAdmin):
    """Panel de productos: listado con búsqueda y filtros, formulario por secciones y
    tablas de atributos, personalizaciones y fotos."""

    # Columnas del listado.
    list_display = ['nombre', 'categoria', 'precio', 'activo', 'destacado', 'hecho_a_pedido']
    # Se pueden activar o destacar productos desde el listado, sin entrar a cada uno.
    list_editable = ['activo', 'destacado']
    # Filtros de la barra lateral del listado.
    list_filter = ['categoria', 'activo', 'destacado', 'hecho_a_pedido']
    # Campos en los que busca el buscador del listado.
    search_fields = ['nombre']
    # Trae la categoría en la misma consulta que los productos: evita una consulta
    # extra por cada fila del listado (el problema N+1).
    list_select_related = ['categoria']
    # Completa el slug a partir del nombre mientras se escribe.
    prepopulated_fields = {'slug': ['nombre']}
    # Secciones del formulario. None es una sección sin título.
    fieldsets = [
        (None, {'fields': ['categoria', 'nombre', 'slug', 'descripcion']}),
        ('Precio', {'fields': ['precio']}),
        ('Opciones', {'fields': ['activo', 'destacado', 'hecho_a_pedido']}),
    ]
    # Tablas que se muestran debajo del formulario, en este orden.
    inlines = [ProductoAtributoInline, ProductoPersonalizacionInline, ImagenProductoInline]