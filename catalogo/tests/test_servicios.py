"""catalogo.servicios.ajustar_stock: saldo y movimiento juntos."""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from catalogo.models import MovimientoStock
from catalogo.servicios import ajustar_stock

from .utilidades import crear_producto, crear_variante

Motivo = MovimientoStock.Motivo


class AjustarStockTests(TestCase):
    def setUp(self):
        self.variante = crear_variante(crear_producto(), stock=3)

    def stock_en_la_base(self):
        self.variante.refresh_from_db(fields=['stock'])
        return self.variante.stock

    def test_suma(self):
        ajustar_stock(self.variante, 5, Motivo.INGRESO)
        self.assertEqual(self.variante.stock, 8)  # la instancia recibida se actualiza
        self.assertEqual(self.stock_en_la_base(), 8)

    def test_resta(self):
        ajustar_stock(self.variante, -2, Motivo.VENTA)
        self.assertEqual(self.stock_en_la_base(), 1)

    def test_puede_quedar_en_cero(self):
        ajustar_stock(self.variante, -3, Motivo.VENTA)
        self.assertEqual(self.stock_en_la_base(), 0)

    def test_crea_el_movimiento_con_su_motivo(self):
        usuario = get_user_model().objects.create_user('duena')
        movimiento = ajustar_stock(
            self.variante, -1, Motivo.AJUSTE, usuario=usuario, nota='Se rompió una'
        )
        movimiento.refresh_from_db()
        self.assertEqual(movimiento.variante, self.variante)
        self.assertEqual(movimiento.motivo, Motivo.AJUSTE)
        self.assertEqual(movimiento.cantidad, -1)
        self.assertEqual(movimiento.creado_por, usuario)
        self.assertEqual(movimiento.nota, 'Se rompió una')

    def test_un_movimiento_por_ajuste(self):
        ajustar_stock(self.variante, 5, Motivo.INGRESO)
        ajustar_stock(self.variante, -2, Motivo.VENTA)
        motivos = list(
            self.variante.movimientos_stock.order_by('id').values_list('motivo', 'cantidad')
        )
        self.assertEqual(motivos, [(Motivo.INGRESO, 5), (Motivo.VENTA, -2)])

    def test_no_deja_el_stock_negativo(self):
        with self.assertRaisesMessage(ValidationError, 'No hay stock suficiente'):
            ajustar_stock(self.variante, -4, Motivo.VENTA)
        self.assertEqual(self.stock_en_la_base(), 3)
        self.assertEqual(self.variante.stock, 3)
        self.assertFalse(MovimientoStock.objects.exists())

    def test_cantidad_cero(self):
        with self.assertRaises(ValidationError):
            ajustar_stock(self.variante, 0, Motivo.AJUSTE)
        self.assertFalse(MovimientoStock.objects.exists())

    def test_motivo_desconocido(self):
        with self.assertRaises(ValidationError):
            ajustar_stock(self.variante, 1, 'regalo')
        self.assertEqual(self.stock_en_la_base(), 3)
        self.assertFalse(MovimientoStock.objects.exists())

    def test_funciona_con_una_variante_eliminada(self):
        self.variante.eliminar()
        ajustar_stock(self.variante, 1, Motivo.CANCELACION)
        self.assertEqual(self.stock_en_la_base(), 4)
