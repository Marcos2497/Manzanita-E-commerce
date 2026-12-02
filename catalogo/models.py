"""Modelos del catálogo. Diseño en docs/db/modelo.dbml (grupo catalogo)."""

from django.db import models


def campo_plata(**kwargs):
    """Plata: DecimalField(12, 2), según el CLAUDE.md."""
    return models.DecimalField(max_digits=12, decimal_places=2, **kwargs)


class Categoria(models.Model):
    nombre = models.CharField(max_length=80)
    slug = models.SlugField(max_length=90)
    descripcion = models.TextField(blank=True)
    imagen = models.ImageField(upload_to='categorias/', blank=True)
    orden = models.PositiveSmallIntegerField(default=0)
    activa = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)


class Atributo(models.Model):
    """Color, Tamaño, Material."""

    nombre = models.CharField(max_length=40)
    orden = models.PositiveSmallIntegerField(default=0)


class ValorAtributo(models.Model):
    """Rosa, Grande, Cuero ecológico."""

    atributo = models.ForeignKey(Atributo, on_delete=models.CASCADE, related_name='valores')
    valor = models.CharField(max_length=40)
    color_hex = models.CharField(max_length=7, blank=True)  # Solo para Color, ej. #D6286A
    orden = models.PositiveSmallIntegerField(default=0)


class Personalizacion(models.Model):
    """Reutilizable: el mismo bordado se ofrece en varios productos."""

    nombre = models.CharField(max_length=80)
    precio_extra = campo_plata(default=0)
    requiere_texto = models.BooleanField(default=False)
    max_caracteres = models.PositiveSmallIntegerField(null=True, blank=True)
    activa = models.BooleanField(default=True)


class Producto(models.Model):
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name='productos')
    nombre = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140)
    descripcion = models.TextField(blank=True)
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


class ProductoAtributo(models.Model):
    """Por qué atributos varía cada producto. Arma los selectores de la tienda."""

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE)
    atributo = models.ForeignKey(Atributo, on_delete=models.PROTECT)


class ProductoPersonalizacion(models.Model):
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE)
    personalizacion = models.ForeignKey(Personalizacion, on_delete=models.PROTECT)


class Variante(models.Model):
    """Todo producto tiene al menos una variante."""

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='variantes')
    # Opcional. null (no '') cuando no se carga, para que no choque con el unique.
    sku = models.CharField(max_length=40, null=True, blank=True)
    # Ids de los valores ordenados, ej. "3-7". La arma la app; vacía si el producto no tiene atributos.
    clave_combinacion = models.CharField(max_length=100, blank=True, editable=False)
    precio = campo_plata(null=True, blank=True)  # null = usa el precio del producto
    activa = models.BooleanField(default=True)
    valores = models.ManyToManyField(ValorAtributo, through='VarianteValor', blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)


class VarianteValor(models.Model):
    variante = models.ForeignKey(Variante, on_delete=models.CASCADE)
    valor = models.ForeignKey(ValorAtributo, on_delete=models.PROTECT)
    # Copia del atributo del valor: habilita el unique (variante, atributo).
    atributo = models.ForeignKey(Atributo, on_delete=models.PROTECT)


class ImagenProducto(models.Model):
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='imagenes')
    # Opcional: foto de un color en particular.
    variante = models.ForeignKey(
        Variante, on_delete=models.SET_NULL, null=True, blank=True, related_name='imagenes'
    )
    archivo = models.ImageField(upload_to='productos/')
    texto_alternativo = models.CharField(max_length=150, blank=True)
    orden = models.PositiveSmallIntegerField(default=0)
