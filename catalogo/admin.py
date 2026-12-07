# Registro de modelos en el panel, decoradores y mensajes al usuario.
from django.contrib import admin, messages
# Arma HTML escapando los valores, para que no se pueda inyectar HTML en el panel.
from django.utils.html import format_html
# IntegrityError: el error de la base cuando se viola una restricción (ej. slug repetido).
from django.db import IntegrityError, transaction
# Versiones de Unfold de las clases del admin: así las pantallas toman su diseño.
from unfold.admin import ModelAdmin, StackedInline, TabularInline
from .forms import VarianteFormSet, crear_form_variante

from .models import (
    Atributo,
    Categoria,
    ImagenProducto,
    Personalizacion,
    Producto,
    ProductoAtributo,
    ProductoPersonalizacion,
    ValorAtributo,
    Variante,
)
from django import forms

class EliminadosFilter(admin.SimpleListFilter):
    """Filtro de la barra lateral: muestra los no eliminados (por defecto) o los eliminados."""

    # Título del filtro en la barra lateral.
    title = 'estado'
    # Nombre del parámetro en la URL: ?eliminados=si
    parameter_name = 'eliminados'

    def lookups(self, request, model_admin):
        # Opciones del filtro: (valor en la URL, texto que se ve).
        return [('si', 'Eliminados')]

    def choices(self, changelist):
        # Reemplaza la opción "Todos" de Django, que acá sería engañosa:
        # sin elegir nada se ven solo los no eliminados.
        yield {
            'selected': self.value() is None,
            'query_string': changelist.get_query_string(remove=[self.parameter_name]),
            'display': 'No eliminados',
        }
        yield {
            'selected': self.value() == 'si',
            'query_string': changelist.get_query_string({self.parameter_name: 'si'}),
            'display': 'Eliminados',
        }

    def queryset(self, request, queryset):
        # Sin elegir nada, se ocultan los eliminados.
        if self.value() == 'si':
            return queryset.eliminados()
        return queryset.no_eliminados()


class BorradoLogicoAdmin(ModelAdmin):
    """Base para los paneles de modelos con borrado lógico (categorías y productos).

    Borrar marca la fecha de eliminación en vez de borrar la fila, y la acción
    "Restaurar" la devuelve. Así nunca se pierde un producto que ya se vendió.
    """

    # Acciones extra del listado, además de "Eliminar seleccionados".
    actions = ['restaurar_seleccionados']

    def get_queryset(self, request):
        # El manager por defecto (objects) oculta los eliminados. El panel usa todos,
        # así el filtro puede mostrarlos y se puede abrir uno eliminado.
        queryset = self.model.todos.get_queryset()
        ordering = self.get_ordering(request)
        if ordering:
            queryset = queryset.order_by(*ordering)
        return queryset

    def get_list_filter(self, request):
        # Suma el filtro de eliminados a los filtros que ya tenga cada panel.
        return [*super().get_list_filter(request), EliminadosFilter]

    def delete_model(self, request, obj):
        # Botón "Eliminar" dentro de un registro: borrado lógico.
        obj.eliminar()

    def delete_queryset(self, request, queryset):
        # Acción "Eliminar seleccionados" del listado: borrado lógico de cada uno.
        for obj in queryset:
            obj.eliminar()

    def get_deleted_objects(self, objs, request):
        # La confirmación de Django lista lo que se borraría en cascada y bloquea si hay
        # relaciones protegidas. Con borrado lógico no se borra nada más, así que
        # se muestra solo lo elegido.
        objetos = [str(obj) for obj in objs]
        conteo = {self.model._meta.verbose_name_plural: len(objetos)}
        return objetos, conteo, set(), []

    @admin.action(description='Restaurar los seleccionados')
    def restaurar_seleccionados(self, request, queryset):
        """Quita la marca de eliminado. Si el slug ya lo usa otro registro, avisa y lo saltea."""
        restaurados = 0
        conflictos = []
        for obj in queryset.eliminados():
            try:
                # atomic: si la base rechaza uno, no afecta a los demás.
                with transaction.atomic():
                    obj.restaurar()
                restaurados += 1
            except IntegrityError:
                conflictos.append(str(obj))
        if restaurados:
            self.message_user(request, f'Restaurados: {restaurados}.', messages.SUCCESS)
        if conflictos:
            self.message_user(
                request,
                'No se pudo restaurar porque el slug ya lo usa otro registro: '
                + ', '.join(conflictos)
                + '. Cambiá el slug y volvé a intentar.',
                messages.WARNING,
            )


# Registra Categoria en el panel con esta configuración.
@admin.register(Categoria)
class CategoriaAdmin(BorradoLogicoAdmin):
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
    """Valores de un atributo (Rosa, Negro, Chica…). Si el atributo es un color, se eligen con una paleta."""

    # Modelo que se edita en esta tabla.
    model = ValorAtributo
    # Una fila vacía para cargar un valor nuevo.
    extra = 1

    def get_fields(self, request, obj=None):
        # obj es el atributo. La columna de color aparece solo si el atributo es un color.
        if obj is not None and obj.usa_color:
            return ['valor', 'color_hex', 'orden']
        return ['valor', 'orden']

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == 'color_hex':
            # Selector de color del navegador: se elige el color y el código se completa solo.
            kwargs['widget'] = forms.TextInput(
                attrs={'type': 'color', 'style': 'width: 56px; height: 36px; cursor: pointer;'}
            )
        return super().formfield_for_dbfield(db_field, request, **kwargs)


# Registra Atributo en el panel con esta configuración.
@admin.register(Atributo)
class AtributoAdmin(ModelAdmin):
    """Panel de atributos (Color, Tamaño, Material) con sus valores en la misma pantalla."""

    # Columnas del listado.
    list_display = ['nombre', 'usa_color', 'orden']
    # Tablas que se muestran debajo del formulario: acá, los valores del atributo.
    inlines = [ValorAtributoInline]

    def get_inlines(self, request, obj):
        # En el alta no se muestran los valores: la columna de color depende de
        # «es un color», que todavía no está guardado.
        if obj is None:
            return []
        return self.inlines

    def add_view(self, request, form_url='', extra_context=None):
        # Aviso en la pantalla de alta, para que la dueña sepa cómo seguir.
        if request.method == 'GET':
            messages.info(
                request,
                'Escribí el nombre del atributo, tildá «es un color» si corresponde y tocá '
                '«Guardar y continuar editando». Después vas a poder cargar sus valores.',
            )
        return super().add_view(request, form_url, extra_context)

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


class VarianteInline(TabularInline):
    """Variantes del producto: un selector por cada atributo del producto, más precio, SKU y activa."""

    # Modelo que se edita en esta tabla.
    model = Variante
    # Validación del conjunto: combinaciones repetidas.
    formset = VarianteFormSet
    # Una fila vacía para cargar una variante nueva.
    extra = 1

    def atributos_del_producto(self, producto):
        """Atributos por los que varía el producto, en orden."""
        if producto is None:
            return []
        return list(producto.atributos.order_by('orden', 'nombre'))

    def get_fields(self, request, obj=None):
        # obj es el producto, el registro "padre" de este inline.
        selectores = [f'atributo_{atributo.pk}' for atributo in self.atributos_del_producto(obj)]
        return [*selectores, 'precio', 'sku', 'activa']

    def get_formset(self, request, obj=None, **kwargs):
        # El formulario se arma para este producto, con un selector por atributo.
        kwargs['form'] = crear_form_variante(self.atributos_del_producto(obj))
        return super().get_formset(request, obj, **kwargs)

# Registra Producto en el panel con esta configuración.
@admin.register(Producto)
class ProductoAdmin(BorradoLogicoAdmin):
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
    inlines = [ProductoAtributoInline, VarianteInline, ProductoPersonalizacionInline, ImagenProductoInline]
    
    def get_inlines(self, request, obj):
        # En el alta no se muestran las variantes: sus selectores dependen de los
        # atributos, que todavía no están guardados.
        if obj is None:
            return [inline for inline in self.inlines if inline is not VarianteInline]
        return self.inlines

    def add_view(self, request, form_url='', extra_context=None):
        # Aviso en la pantalla de alta, para que la dueña sepa cómo seguir.
        if request.method == 'GET':
            messages.info(
                request,
                'Cargá los datos del producto y sus atributos, y tocá «Guardar y continuar '
                'editando». Después vas a poder cargar las variantes.',
            )
        return super().add_view(request, form_url, extra_context)