from django.contrib import admin
from unfold.admin import ModelAdmin, TabularInline
from .models import Atributo, Categoria, Personalizacion, Producto, ValorAtributo


# Registra aquí tus modelos y personaliza la interfaz de administración de cada uno.
@admin.register(Categoria)
class CategoriaAdmin(ModelAdmin):
    # Personaliza la lista de campos que se mostrarán en la vista de lista del modelo Categoria
    list_display = ['nombre', 'orden', 'activa']
    # Personaliza la lista de campos editables directamente desde la vista de lista
    list_editable = ['orden', 'activa']
    # Personaliza los filtros que se mostrarán en la barra lateral de la vista de lista
    search_fields = ['nombre']
    # Personaliza los campos que se mostrarán en la vista de detalle del modelo Categoria
    prepopulated_fields = {'slug': ['nombre']}


class ValorAtributoInline(TabularInline):
    model = ValorAtributo
    extra = 1
    fields = ['valor', 'color_hex', 'orden']


@admin.register(Atributo)
class AtributoAdmin(ModelAdmin):
    list_display = ['nombre', 'orden']
    inlines = [ValorAtributoInline]


@admin.register(Personalizacion)
class PersonalizacionAdmin(ModelAdmin):
    list_display = ['nombre', 'precio_extra', 'requiere_texto', 'max_caracteres', 'activa']
    list_filter = ['activa']

# Personaliza la interfaz de administración para el modelo Producto
@admin.register(Producto)
class ProductoAdmin(ModelAdmin):
    list_display = ['nombre', 'categoria', 'precio', 'activo', 'destacado', 'hecho_a_pedido']
    list_editable = ['activo', 'destacado']
    list_filter = ['categoria', 'activo', 'destacado', 'hecho_a_pedido']
    search_fields = ['nombre']
    list_select_related = ['categoria']
    prepopulated_fields = {'slug': ['nombre']}
    fieldsets = [
        (None, {'fields': ['categoria', 'nombre', 'slug', 'descripcion']}),
        ('Precio', {'fields': ['precio']}),
        ('Opciones', {'fields': ['activo', 'destacado', 'hecho_a_pedido']}),
    ]

