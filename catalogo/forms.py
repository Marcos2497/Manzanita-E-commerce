# Formularios propios del panel del catálogo.
from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
# Formset base de los inlines de Unfold (agrega paginación); los de este archivo heredan de él.
from unfold.forms import PaginationInlineFormSet
# Clases de Unfold para que los campos declarados acá tomen el mismo diseño que el resto.
from unfold.widgets import COLOR_CLASSES, UnfoldBooleanWidget

from .models import (
    COMBINACION_REPETIDA,
    Categoria,
    Color,
    Imagen,
    Material,
    Producto,
    Tamano,
    Variante,
)

# Texto de ayuda del campo "activo" en colores y materiales.
AYUDA_DESACTIVAR_COLOR = 'Si el color ya no se usa, desactivalo en vez de borrarlo.'
AYUDA_DESACTIVAR_MATERIAL = 'Si el material ya no se usa, desactivalo en vez de borrarlo.'


class SelectorDeColor(forms.ColorInput):
    """El selector de color del navegador (input type="color"), con el estilo de Unfold."""

    def __init__(self, attrs=None):
        super().__init__(attrs={'class': ' '.join(COLOR_CLASSES), **(attrs or {})})


class ColorForm(forms.ModelForm):
    """Formulario de color: la dueña elige los tonos con el selector, sin escribir códigos.

    El selector del navegador nunca queda vacío (siempre manda un color), así que el
    segundo tono se activa con la casilla "Tiene segundo tono". Sin tildarla, el
    segundo tono se guarda vacío aunque el selector mande un valor.
    """

    # Campo solo del formulario: no existe en el modelo.
    tiene_segundo_tono = forms.BooleanField(
        label='Tiene segundo tono',
        required=False,
        widget=UnfoldBooleanWidget,
        help_text='Tildala si el color es de dos tonos y elegí el segundo abajo.',
    )

    class Meta:
        model = Color
        fields = ['nombre', 'hex', 'tiene_segundo_tono', 'hex_secundario', 'activo']
        widgets = {
            'hex': SelectorDeColor,
            'hex_secundario': SelectorDeColor,
        }
        help_texts = {
            'hex_secundario': 'Solo se guarda si está tildada la casilla de arriba.',
            'activo': AYUDA_DESACTIVAR_COLOR,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Al editar un color que ya tiene segundo tono, la casilla aparece tildada.
        if self.instance.pk and self.instance.hex_secundario:
            self.initial['tiene_segundo_tono'] = True

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data.get('tiene_segundo_tono'):
            # Sin la casilla, se descarta lo que mande el selector.
            cleaned_data['hex_secundario'] = ''
        elif not cleaned_data.get('hex_secundario') and 'hex_secundario' not in self.errors:
            self.add_error('hex_secundario', 'Elegí el segundo tono o destildá la casilla.')
        return cleaned_data


class MaterialForm(forms.ModelForm):
    class Meta:
        model = Material
        fields = ['nombre', 'activo']
        help_texts = {'activo': AYUDA_DESACTIVAR_MATERIAL}


class ProductoForm(forms.ModelForm):
    """Formulario de modelo: en el selector de categoría, solo las activas y no eliminadas."""

    class Meta:
        model = Producto
        fields = ['categoria', 'nombre', 'slug', 'descripcion', 'destacado', 'activo']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'categoria' not in self.fields:
            return
        disponibles = Q(activa=True, eliminado_en__isnull=True)
        # Si el modelo ya está en una categoría que después se desactivó o eliminó, se
        # sigue mostrando: si no, el formulario no dejaría guardar ningún otro cambio.
        if self.instance.categoria_id:
            disponibles |= Q(pk=self.instance.categoria_id)
        self.fields['categoria'].queryset = Categoria.todos.filter(disponibles)


class TamanoFormSet(PaginationInlineFormSet):
    """Tamaños de un modelo. Un tamaño en uso no se puede borrar (PROTECT en la base)."""

    def clean(self):
        # Este chequeo va antes de super().clean(): el admin de Django ya frena el borrado
        # de un tamaño protegido, pero con un mensaje técnico ("provocaría la eliminación de
        # los siguientes objetos relacionados protegidos…") que taparía a este.
        errores = []
        for form in self.forms:
            if not (self.can_delete and self._should_delete_form(form) and form.instance.pk):
                continue
            # Variante.todos incluye las eliminadas: la base también las cuenta.
            en_uso = Variante.todos.filter(tamano=form.instance).count()
            if en_uso:
                # El nombre guardado, por si la dueña también lo cambió en la fila.
                nombre = form.initial.get('nombre', form.instance.nombre)
                lo_usan = 'lo usa 1 variante' if en_uso == 1 else f'lo usan {en_uso} variantes'
                errores.append(
                    f'No se puede borrar el tamaño «{nombre}» porque {lo_usan}.'
                )
        if errores:
            raise ValidationError(errores)
        super().clean()


# Campos de la restricción variante_combinacion_unica.
CAMPOS_COMBINACION = {'producto', 'color', 'material', 'tamano'}


class VarianteForm(forms.ModelForm):
    """Tarjeta de variante dentro del modelo.

    - Color y material: solo los activos, más el que la variante ya usa.
    - Tamaño: solo los del modelo. Si el modelo tiene uno solo, el inline saca el campo
      (ver VarianteInline.get_fields) y acá se asigna ese tamaño.
    - Stock: no está en el formulario (es de solo lectura en el inline). Se cambia con
      ajustar_stock(), que deja el movimiento.
    """

    class Meta:
        model = Variante
        fields = [
            'color', 'material', 'tamano',
            'precio', 'dias_fabricacion',
            'acepta_bordado', 'precio_bordado', 'max_letras_bordado',
            'activa', 'sku',
        ]

    def __init__(self, *args, producto=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Mismo criterio que la categoría en ProductoForm: el que ya usa se sigue mostrando.
        if 'color' in self.fields:
            self.fields['color'].queryset = Color.objects.filter(
                Q(activo=True) | Q(pk=self.instance.color_id)
            )
        if 'material' in self.fields:
            self.fields['material'].queryset = Material.objects.filter(
                Q(activo=True) | Q(pk=self.instance.material_id)
            )
        if 'tamano' in self.fields:
            self.fields['tamano'].queryset = (
                Tamano.objects.filter(producto=producto) if producto else Tamano.objects.none()
            )
        elif producto is not None and not self.instance.tamano_id:
            # Un solo tamaño: se asigna sin mostrar el selector.
            self.instance.tamano = producto.tamanos.first()

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data.get('acepta_bordado'):
            # Sin bordado, se descarta lo que se haya escrito (como el segundo tono en ColorForm).
            cleaned_data['precio_bordado'] = None
            cleaned_data['max_letras_bordado'] = None
        else:
            if cleaned_data.get('precio_bordado') is None and 'precio_bordado' not in self.errors:
                self.add_error('precio_bordado', 'Indicá el precio del bordado (0 si es gratis).')
            if cleaned_data.get('max_letras_bordado') is None and (
                'max_letras_bordado' not in self.errors
            ):
                self.add_error('max_letras_bordado', 'Indicá el máximo de letras.')
        return cleaned_data

    def validate_constraints(self):
        super().validate_constraints()
        if {'color', 'material', 'tamano'} & self.errors.keys():
            return
        # Django saltea en silencio la restricción de combinación única: su condición usa
        # eliminado_en, que no está en el formulario (y el tamaño tampoco, si el modelo
        # tiene uno solo). Se valida acá solo esa, con los campos que necesita.
        necesarios = CAMPOS_COMBINACION | {'eliminado_en'}
        excluidos = {campo.name for campo in Variante._meta.fields} - necesarios
        try:
            self.instance.validate_constraints(exclude=excluidos)
        except ValidationError as error:
            self.add_error(None, error)


class FormSetDelModelo(PaginationInlineFormSet):
    """Base de los inlines del modelo: cada tarjeta recibe el modelo (producto=...).

    Lo usan los selectores que dependen del modelo (tamaños, colores de las fotos).
    """

    def get_form_kwargs(self, index):
        return {**super().get_form_kwargs(index), 'producto': self.instance}


class VarianteFormSet(FormSetDelModelo):
    """Variantes de un modelo. Compara las tarjetas entre sí para no repetir combinaciones."""

    def clean(self):
        super().clean()
        # La restricción de la base es condicional (solo no eliminadas) y Django no compara
        # esas entre formularios: dos tarjetas nuevas iguales llegarían a la base (error 500).
        vistas = set()
        for form in self.forms:
            if not form.has_changed() and form.instance.pk is None:
                continue
            if not hasattr(form, 'cleaned_data') or form.errors:
                continue
            # Con el formulario válido, la instancia ya tiene los valores de la tarjeta
            # (también el tamaño asignado solo, cuando el modelo tiene uno).
            variante = form.instance
            combinacion = (variante.color_id, variante.material_id, variante.tamano_id)
            if combinacion in vistas:
                form.add_error(None, COMBINACION_REPETIDA)
            else:
                vistas.add(combinacion)


class ImagenForm(forms.ModelForm):
    """Tarjeta de foto dentro del modelo.

    Color: solo los de las variantes no eliminadas del modelo, más el que la foto ya tiene.
    Vacío es una foto general.
    """

    class Meta:
        model = Imagen
        fields = ['archivo', 'color', 'texto_alternativo', 'orden']
        help_texts = {
            'texto_alternativo': 'Si queda vacío, la tienda usa el nombre del modelo y el color.',
        }

    def __init__(self, *args, producto=None, **kwargs):
        super().__init__(*args, **kwargs)
        if 'color' not in self.fields:
            return
        de_las_variantes = (
            Q(variantes__producto=producto, variantes__eliminado_en__isnull=True)
            if producto is not None
            else Q(pk__in=[])
        )
        campo = self.fields['color']
        campo.queryset = Color.objects.filter(
            de_las_variantes | Q(pk=self.instance.color_id)
        ).distinct()
        campo.empty_label = 'Sin color (foto general)'
