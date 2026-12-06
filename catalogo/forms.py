"""Formularios del panel del catálogo."""

from django import forms
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet
from unfold.widgets import UnfoldAdminSelectWidget

from .models import ValorAtributo, Variante, VarianteValor


def armar_clave(valores):
    """Clave de una combinación: los ids de los valores ordenados, ej. "3-7".

    Si el producto no tiene atributos, la clave queda vacía.
    """
    return '-'.join(str(pk) for pk in sorted(valor.pk for valor in valores))


class VarianteForm(forms.ModelForm):
    """Formulario de una variante. Los selectores de atributos los agrega crear_form_variante()."""

    # Atributos del producto, en orden. Los completa crear_form_variante().
    atributos = []

    class Meta:
        model = Variante
        fields = ['precio', 'sku', 'activa']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Clave de la combinación elegida. Se calcula en clean().
        self.clave = ''
        # Si la variante ya existe, preselecciona sus valores en los selectores.
        if self.instance.pk:
            for variante_valor in self.instance.variantevalor_set.all():
                self.initial[f'atributo_{variante_valor.atributo_id}'] = variante_valor.valor_id

    def valores_elegidos(self):
        """Los valores elegidos en los selectores, en el orden de los atributos."""
        return [self.cleaned_data.get(f'atributo_{atributo.pk}') for atributo in self.atributos]

    def clean(self):
        cleaned_data = super().clean()
        valores = self.valores_elegidos()
        # Si falta algún valor, ese selector ya muestra "Este campo es obligatorio".
        if all(valores):
            self.clave = armar_clave(valores)
        return cleaned_data

    def save(self, commit=True):
        variante = super().save(commit=False)
        variante.clave_combinacion = self.clave
        if commit:
            variante.save()
            self.guardar_valores(variante)
        return variante

    def guardar_valores(self, variante):
        """Deja en VarianteValor exactamente los valores elegidos."""
        valores = self.valores_elegidos()
        # Primero se borran los que ya no van. Así, cambiar Rosa por Negro no choca
        # con el unique (variante, atributo).
        VarianteValor.objects.filter(variante=variante).exclude(valor__in=valores).delete()
        for valor in valores:
            VarianteValor.objects.get_or_create(
                variante=variante, valor=valor, defaults={'atributo': valor.atributo}
            )


def crear_form_variante(atributos):
    """Arma una clase de formulario con un selector por cada atributo del producto."""
    selectores = {
        f'atributo_{atributo.pk}': forms.ModelChoiceField(
            queryset=ValorAtributo.objects.filter(atributo=atributo),
            label=atributo.nombre,
            widget=UnfoldAdminSelectWidget(),
        )
        for atributo in atributos
    }
    # type(VarianteForm) es la metaclase de los ModelForm. Crear la clase a través de
    # ella hace que Django registre los selectores como campos del formulario.
    return type(VarianteForm)(
        'VarianteFormConAtributos',
        (VarianteForm,),
        {**selectores, 'atributos': list(atributos)},
    )


class VarianteFormSet(BaseInlineFormSet):
    """Valida el conjunto de variantes de un producto."""

    def clean(self):
        super().clean()
        # Si alguna variante ya tiene errores, primero se corrigen esos.
        if any(self.errors):
            return
        claves = set()
        for form in self.forms:
            # Se saltean las filas vacías y las marcadas para borrar.
            if not form.cleaned_data or form.cleaned_data.get('DELETE'):
                continue
            if form.clave in claves:
                raise ValidationError(
                    'Hay dos variantes con la misma combinación. Cambiá o borrá una de las dos.'
                )
            claves.add(form.clave)