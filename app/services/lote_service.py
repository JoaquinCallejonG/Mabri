from sqlalchemy.orm import Session

from app.models.factura import FacturaDetalle
from app.models.producto import Producto
from app.repositories.factura_repository import FacturaRepository


class LoteService:
    """
    Costo FIFO: lo primero que entró es lo primero que sale.

    Cada línea de factura es un lote. El stock que no viene de una factura
    (el inicial o una entrada manual) no tiene lote: se considera el más
    antiguo y vale el `costo_unitario` del producto.

    Regla: la suma de los lotes nunca supera el stock. Quien llama debe
    tener bloqueado el producto (ProductoRepository.bloquear).
    """

    @staticmethod
    def ajustar_al_stock(db: Session, producto_id: int, stock: int) -> None:
        """
        Si salió mercadería sin venta (merma, ajuste, o ventas anteriores a
        este costeo), descuenta el exceso empezando por el lote más antiguo.
        """
        lotes = FacturaRepository.listar_lotes_disponibles(db, producto_id)
        exceso = sum(lote.cantidad_disponible for lote in lotes) - stock

        for lote in lotes:
            if exceso <= 0:
                break
            sacar = min(exceso, lote.cantidad_disponible)
            lote.cantidad_disponible -= sacar
            exceso -= sacar

        db.flush()

    @staticmethod
    def consumir(
        db: Session, producto: Producto, cantidad: int
    ) -> list[tuple[FacturaDetalle | None, int, int]]:
        """
        Descuenta `cantidad` de los lotes y devuelve de dónde salió:
        [(lote o None, cantidad, costo_unitario), ...]. Se llama antes de
        bajar el stock.
        """
        LoteService.ajustar_al_stock(db, producto.id, producto.stock)
        lotes = FacturaRepository.listar_lotes_disponibles(db, producto.id)
        sin_lote = producto.stock - sum(lote.cantidad_disponible for lote in lotes)

        consumos = []
        sacar = min(cantidad, sin_lote)
        if sacar > 0:
            consumos.append((None, sacar, producto.costo_unitario))
            cantidad -= sacar

        for lote in lotes:
            if cantidad <= 0:
                break
            sacar = min(cantidad, lote.cantidad_disponible)
            lote.cantidad_disponible -= sacar
            cantidad -= sacar
            consumos.append((lote, sacar, lote.costo_unitario))

        db.flush()
        return consumos
