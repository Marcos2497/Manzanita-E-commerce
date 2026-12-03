from django.contrib import admin
from unfold.admin import ModelAdmin, TabularInline

from .models import Atributo, Categoria, Personalizacion, ValorAtributo

# Register your models here and customize the admin interface for each model.
@admin.register(Categoria)
class CategoriaAdmin(ModelAdmin):
    list_display = ['nombre', 'orden', 'activa']
    # Customize the list display
    list_editable = ['orden', 'activa']
    search_fields = ['nombre']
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