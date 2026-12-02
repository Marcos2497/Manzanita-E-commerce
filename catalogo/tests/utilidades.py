"""Funciones para crear datos de prueba con lo mínimo obligatorio."""

from decimal import Decimal

from catalogo.models import (
    Atributo,
    Categoria,
    Personalizacion,
    Producto,
    ValorAtributo,
    Variante,
    VarianteValor,
)


def crear_categoria(slug='carteras', **kwargs):
    return Categoria.objects.create(nombre=kwargs.pop('nombre', 'Carteras'), slug=slug, **kwargs)


def crear_producto(slug='bandolera', categoria=None, **kwargs):
    kwargs.setdefault('nombre', 'Bandolera')
    kwargs.setdefault('precio', Decimal('25000.00'))
    return Producto.objects.create(
        categoria=categoria or crear_categoria(slug=f'cat-{slug}'), slug=slug, **kwargs
    )


def crear_atributo(nombre='Color', orden=0):
    return Atributo.objects.create(nombre=nombre, orden=orden)


def crear_valor(atributo, valor, **kwargs):
    return ValorAtributo.objects.create(atributo=atributo, valor=valor, **kwargs)


def crear_variante(producto, valores=(), **kwargs):
    """Crea la variante con sus valores; la clave se arma como lo va a hacer el panel (#6)."""
    clave = '-'.join(str(pk) for pk in sorted(v.pk for v in valores))
    kwargs.setdefault('clave_combinacion', clave)
    variante = Variante.objects.create(producto=producto, **kwargs)
    for valor in valores:
        VarianteValor.objects.create(variante=variante, valor=valor)
    return variante


def crear_personalizacion(**kwargs):
    kwargs.setdefault('nombre', 'Bordado con nombre o inicial')
    return Personalizacion.objects.create(**kwargs)
