# Formularios propios del panel del catálogo.
from django import forms
# Clases de Unfold para que los campos declarados acá tomen el mismo diseño que el resto.
from unfold.widgets import COLOR_CLASSES, UnfoldBooleanWidget

from .models import Color, Material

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
