"""Formulario de color del panel: la casilla "Tiene segundo tono"."""

from django.test import TestCase

from catalogo.forms import ColorForm

from .utilidades import crear_color


class ColorFormSegundoTonoTests(TestCase):
    def datos(self, **kwargs):
        # Lo que manda el navegador: el selector de color siempre trae un valor.
        return {
            'nombre': 'Rosa y blanco',
            'hex': '#d6286a',
            'hex_secundario': '#ffffff',
            'activo': 'on',
            **kwargs,
        }

    def test_sin_la_casilla_el_segundo_tono_queda_vacio(self):
        form = ColorForm(data=self.datos())
        self.assertTrue(form.is_valid(), form.errors)
        color = form.save()
        color.refresh_from_db()
        self.assertEqual(color.hex_secundario, '')

    def test_con_la_casilla_se_guarda_el_segundo_tono(self):
        form = ColorForm(data=self.datos(tiene_segundo_tono='on'))
        self.assertTrue(form.is_valid(), form.errors)
        color = form.save()
        color.refresh_from_db()
        self.assertEqual(color.hex, '#D6286A')
        self.assertEqual(color.hex_secundario, '#FFFFFF')

    def test_con_la_casilla_y_sin_segundo_tono_da_error(self):
        form = ColorForm(data=self.datos(tiene_segundo_tono='on', hex_secundario=''))
        self.assertFalse(form.is_valid())
        self.assertIn('hex_secundario', form.errors)

    def test_al_editar_un_color_con_segundo_tono_la_casilla_aparece_tildada(self):
        color = crear_color(nombre='Rosa y blanco', hex_secundario='#FFFFFF')
        form = ColorForm(instance=color)
        self.assertTrue(form['tiene_segundo_tono'].value())

    def test_al_editar_un_color_sin_segundo_tono_la_casilla_aparece_destildada(self):
        color = crear_color(nombre='Rosa')
        form = ColorForm(instance=color)
        self.assertFalse(form['tiene_segundo_tono'].value())
