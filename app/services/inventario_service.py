from sqlalchemy.orm import Session

from app.models.inventario import MovimientoInventario
from app.repositories.movimiento_inventario_repository import (
    MovimientoInventarioRepository,
)
from app.repositories.producto_repository import ProductoRepository


TIPOS_MOVIMIENTO_VALIDOS = {"entrada", "salida", "ajuste"}


class InventarioService:
    """
    Única puerta de entrada para modificar el stock de un producto.

    Ningún otro módulo (Ventas, Compras, Caja, ni las propias rutas)
    debe escribir directamente en `Producto.stock`. Todo cambio de
    stock pasa por aquí y queda, en la misma transacción, registrado
    como un movimiento trazable.
    """

    @staticmethod
    def registrar_movimiento(
        db: Session,
        producto_id: int,
        tipo: str,
        cantidad: int,
        usuario_id: int,
        motivo: str | None = None,
    ) -> MovimientoInventario:
        if tipo not in TIPOS_MOVIMIENTO_VALIDOS:
            raise ValueError(
                f"Tipo de movimiento inválido: {tipo!r}. "
                f"Debe ser uno de {sorted(TIPOS_MOVIMIENTO_VALIDOS)}."
            )

        if cantidad < 0:
            raise ValueError("La cantidad no puede ser negativa.")

        producto = ProductoRepository.obtener_por_id(db, producto_id)

        if producto is None:
            raise ValueError("Producto no encontrado.")

        stock_anterior = producto.stock

        if tipo == "entrada":
            stock_nuevo = stock_anterior + cantidad
        elif tipo == "salida":
            stock_nuevo = stock_anterior - cantidad

            if stock_nuevo < 0:
                raise ValueError(
                    "Stock insuficiente: "
                    f"hay {stock_anterior} unidades y se intentan "
                    f"retirar {cantidad}."
                )
        else:  # ajuste: la cantidad ingresada reemplaza el stock total
            stock_nuevo = cantidad

        # Se modifica el producto y se crea el movimiento dentro de la
        # misma transacción: o quedan ambos cambios, o no queda ninguno.
        producto.stock = stock_nuevo

        movimiento = MovimientoInventario(
            producto_id=producto_id,
            tipo=tipo,
            cantidad=cantidad,
            stock_anterior=stock_anterior,
            stock_nuevo=stock_nuevo,
            motivo=motivo,
            usuario_id=usuario_id,
        )

        MovimientoInventarioRepository.crear(db, movimiento)

        db.commit()
        db.refresh(producto)
        db.refresh(movimiento)

        return movimiento

    @staticmethod
    def listar_movimientos(
        db: Session,
        limite: int = 20,
    ) -> list[MovimientoInventario]:
        return MovimientoInventarioRepository.listar_ultimos(db, limite)

    @staticmethod
    def listar_movimientos_de_producto(
        db: Session,
        producto_id: int,
    ) -> list[MovimientoInventario]:
        return MovimientoInventarioRepository.listar_por_producto(
            db, producto_id
        )
