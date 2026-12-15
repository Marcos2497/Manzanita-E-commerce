# Registro de modelos en el panel, decoradores y mensajes al usuario.
from django.contrib import admin, messages
# IntegrityError: el error de la base cuando se viola una restricción (ej. slug repetido).
from django.db import IntegrityError, transaction
# format_html arma HTML escapando los valores que se le pasan.
from django.utils.html import format_html
# Versiones de Unfold de las clases del admin: así las pantallas toman su diseño.
from unfold.admin import ModelAdmin, StackedInline

from .forms import (
    ColorForm,
    FormSetDelModelo,
    ImagenForm,
    MaterialForm,
    ProductoForm,
    TamanoFormSet,
    VarianteForm,
    VarianteFormSet,
)
from .models import Categoria, Color, Imagen, Material, Producto, Tamano, Variante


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
    """Base para los paneles de modelos con borrado lógico (categorías, modelos y variantes).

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
    # Campos del formulario.
    fields = ['nombre', 'slug', 'orden', 'activa']
    # Campos en los que busca el buscador del listado.
    search_fields = ['nombre']
    # Completa el slug a partir del nombre mientras se escribe (sin acentos ni espacios).
    prepopulated_fields = {'slug': ['nombre']}


class TamanoInline(StackedInline):
    """Tamaños dentro del modelo. Las unidades (cm, litros) ya están en los nombres de los campos."""

    model = Tamano
    formset = TamanoFormSet
    fields = ['nombre', 'ancho_cm', 'alto_cm', 'profundidad_cm', 'capacidad_litros', 'orden']
    # Sin filas vacías de más: se agregan con el botón.
    extra = 0
    # Plantilla que Unfold muestra antes de las tarjetas de tamaños, con la ayuda.
    template_before = 'catalogo/admin/tamanos_ayuda.html'
    # Y después: el aviso de que las variantes se cargan con los tamaños ya guardados.
    template_after = 'catalogo/admin/variantes_ayuda.html'


class VarianteInline(StackedInline):
    """Variantes dentro del modelo, en tarjetas plegadas: puede haber muchas.

    ProductoAdmin.get_inline_instances lo muestra solo si el modelo ya tiene tamaños guardados.
    """

    model = Variante
    form = VarianteForm
    formset = VarianteFormSet
    # Tarjetas plegadas; Unfold abre las que tienen errores.
    collapsible = True
    extra = 0
    # Para dejar de vender una variante se destilda "activa". El borrado de los inlines
    # borra la fila de verdad y choca con los movimientos de stock (PROTECT): bloque 9.
    can_delete = False
    # Stock de solo lectura: se cambia con ajustar_stock(), que deja el movimiento (bloque 7).
    readonly_fields = ['stock']
    # Después de las variantes: el aviso de que las fotos se suben con las variantes guardadas.
    template_after = 'catalogo/admin/fotos_ayuda.html'

    def get_fields(self, request, obj=None):
        """Campos por filas. obj es el modelo (Producto), no la variante."""
        combinacion = ('color', 'material', 'tamano')
        if obj is not None and obj.tamanos.count() == 1:
            # Un solo tamaño: no se muestra el selector y VarianteForm lo asigna.
            combinacion = ('color', 'material')
        return [
            combinacion,
            ('precio', 'stock', 'dias_fabricacion'),
            ('acepta_bordado', 'precio_bordado', 'max_letras_bordado'),
            ('activa', 'sku'),
        ]

    def get_queryset(self, request):
        # El título de cada tarjeta usa color, material y tamaño: en la misma consulta.
        return super().get_queryset(request).select_related('color', 'material', 'tamano')


class ImagenInline(StackedInline):
    """Fotos del modelo, cada una de un color de sus variantes o general (sin color).

    ProductoAdmin.get_inline_instances lo muestra solo si el modelo tiene variantes. Las
    fotos se borran desde la tarjeta: no tienen borrado lógico, e Imagen.delete() borra
    también el archivo del storage.
    """

    model = Imagen
    form = ImagenForm
    formset = FormSetDelModelo
    fields = ['vista_previa', 'archivo', 'color', 'texto_alternativo', 'orden']
    readonly_fields = ['vista_previa']
    extra = 0

    @admin.display(description='vista previa')
    def vista_previa(self, obj):
        if not (obj and obj.pk and obj.archivo):
            return '—'
        return format_html(
            '<img src="{}" alt="" loading="lazy" '
            'style="max-height:6rem;max-width:6rem;object-fit:cover;border-radius:.5rem;">',
            obj.archivo.url,
        )

    def get_queryset(self, request):
        # El título de cada tarjeta usa el color: en la misma consulta.
        return super().get_queryset(request).select_related('color')


@admin.register(Producto)
class ProductoAdmin(BorradoLogicoAdmin):
    """Panel de modelos (Producto en el código), con sus tamaños, variantes y fotos.

    "Publicado" no se edita desde el listado: publicar va a tener una regla (bloque 8).
    """

    form = ProductoForm
    inlines = [TamanoInline, VarianteInline, ImagenInline]
    list_display = ['nombre', 'categoria', 'activo', 'destacado']
    list_editable = ['destacado']
    list_filter = ['categoria', 'activo', 'destacado']
    search_fields = ['nombre']
    # Trae la categoría en la misma consulta del listado.
    list_select_related = ['categoria']
    fieldsets = [
        ('Datos', {'fields': ['categoria', 'nombre', 'slug', 'descripcion']}),
        ('Opciones', {'fields': ['destacado', 'activo']}),
    ]
    prepopulated_fields = {'slug': ['nombre']}

    def get_inline_instances(self, request, obj=None):
        """Variantes, solo si el modelo ya tiene tamaños guardados; fotos, si tiene variantes."""
        instancias = super().get_inline_instances(request, obj)
        ocultos = []
        if obj is None or not obj.tamanos.exists():
            ocultos.append(VarianteInline)
        # obj.variantes no incluye las eliminadas.
        if obj is None or not obj.variantes.exists():
            ocultos.append(ImagenInline)
        return [i for i in instancias if not isinstance(i, tuple(ocultos))]

    def save_related(self, request, form, formsets, change):
        """Guarda los inlines y recién ahí controla si el modelo se puede publicar."""
        # Primero se guardan los inlines (tamaños, variantes y fotos).
        super().save_related(request, form, formsets, change)
        modelo = form.instance
        if not modelo.activo:
            return
        faltantes = modelo.faltantes_para_publicar()
        if faltantes:
            # Se despublica tocando solo esos campos.
            modelo.activo = False
            modelo.save(update_fields=['activo', 'actualizado_en'])
            messages.warning(request, 'Se guardó sin publicar. ' + ' '.join(faltantes))


@admin.register(Color)
class ColorAdmin(ModelAdmin):
    """Panel de colores: se eligen con el selector del navegador y se desactivan en vez de borrarse."""

    form = ColorForm
    list_display = ['nombre', 'muestra', 'activo']
    list_editable = ['activo']
    list_filter = ['activo']
    search_fields = ['nombre']
    # "tiene_segundo_tono" es un campo del formulario, no del modelo.
    fields = ['nombre', 'hex', 'tiene_segundo_tono', 'hex_secundario', 'activo']

    @admin.display(description='muestra')
    def muestra(self, obj):
        """Círculo con el color; si tiene segundo tono, mitad y mitad."""
        if obj.hex_secundario:
            fondo = format_html(
                'linear-gradient(90deg, {} 50%, {} 50%)', obj.hex, obj.hex_secundario
            )
        else:
            fondo = obj.hex
        return format_html(
            '<span title="{}" style="display:inline-block;width:1.5rem;height:1.5rem;'
            'border-radius:9999px;border:1px solid rgba(0,0,0,.15);background:{};"></span>',
            obj.hex if not obj.hex_secundario else f'{obj.hex} / {obj.hex_secundario}',
            fondo,
        )


@admin.register(Material)
class MaterialAdmin(ModelAdmin):
    """Panel de materiales: se desactivan en vez de borrarse."""

    form = MaterialForm
    list_display = ['nombre', 'activo']
    list_editable = ['activo']
    list_filter = ['activo']
    search_fields = ['nombre']
    fields = ['nombre', 'activo']
