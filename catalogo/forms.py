# Formularios propios del panel del catálogo.
from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
# Formset base de los inlines de Unfold (agrega paginación); el de tamaños hereda de él.
from unfold.forms import PaginationInlineFormSet
# Clases de Unfold para que los campos declarados acá tomen el mismo diseño que el resto.
from unfold.widgets import COLOR_CLASSES, UnfoldBooleanWidget

from .models import Categoria, Color, Material, Producto, Variante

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
