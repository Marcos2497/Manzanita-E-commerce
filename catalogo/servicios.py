"""Operaciones del catálogo que tocan más de una tabla."""

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import MovimientoStock, Variante


def ajustar_stock(variante, cantidad, motivo, usuario=None, nota=''):
    """Suma (cantidad > 0) o resta (cantidad < 0) stock y registra el movimiento.

    El saldo y el movimiento se guardan en la misma transacción. La fila de la variante
    se bloquea (select_for_update) para que dos ventas simultáneas no pisen el saldo.
    Actualiza también `variante.stock` de la instancia recibida. Devuelve el movimiento.
    """
    if cantidad == 0:
        raise ValidationError('La cantidad no puede ser cero.')
    if motivo not in MovimientoStock.Motivo.values:
        raise ValidationError(f'Motivo de movimiento desconocido: «{motivo}».')

    with transaction.atomic():
        # todos: también se puede mover el stock de una variante eliminada
        # (ej. la cancelación de un pedido viejo).
        bloqueada = Variante.todos.select_for_update().get(pk=variante.pk)
        nuevo_stock = bloqueada.stock + cantidad
        if nuevo_stock < 0:
            raise ValidationError(
                f'No hay stock suficiente de {bloqueada}: hay {bloqueada.stock} y se '
                f'quieren descontar {-cantidad}.'
            )
        # update() en vez de save(): solo cambia el stock, sin volver a validar la variante.
        Variante.todos.filter(pk=bloqueada.pk).update(stock=nuevo_stock)
        movimiento = MovimientoStock.objects.create(
            variante=bloqueada,
            motivo=motivo,
            cantidad=cantidad,
            nota=nota,
            creado_por=usuario,
        )

    variante.stock = nuevo_stock
    return movimiento
