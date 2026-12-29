from sqlalchemy.orm import Session

from app.models.inventario import MovimientoInventario
from app.models.producto import Producto
from app.repositories.movimiento_inventario_repository import (
    MovimientoInventarioRepository,
)
from app.repositories.producto_repository import ProductoRepository
from app.services.bodega_service import BodegaService
from app.services.lote_service import LoteService


TIPOS_MOVIMIENTO_VALIDOS = {"entrada", "salida", "ajuste"}
MAX_STOCK = 1_000_000


class InventarioService:
    """
    Única puerta de entrada para modificar el stock de un producto.
    """

    @staticmethod
    def estado_stock(producto: Producto) -> str:
        """
        "sin_stock", "bajo" o "disponible". Única definición: la usan
        Productos, Inventario, Dashboard y los avisos.
        """
        if producto.stock <= 0:
            return "sin_stock"
        return "bajo" if producto.stock <= producto.stock_minimo else "disponible"

    @staticmethod
    def resumir_stock(productos: list[Producto]) -> dict[str, int]:
        estados = [InventarioService.estado_stock(p) for p in productos]
        return {
            "productos": len(productos),
            "unidades": sum(p.stock for p in productos),
            "stock_bajo": estados.count("bajo"),
            "sin_stock": estados.count("sin_stock"),
        }

    @staticmethod
    def _aplicar_movimiento(
        db: Session,
        producto_id: int,
        tipo: str,
        cantidad: int,
        usuario_id: int,
        motivo: str | None = None,
    ) -> tuple[Producto, MovimientoInventario]:
        """
        Igual que `registrar_movimiento`, pero SIN hacer commit.

        Existe para que otros services (VentaService, y en el futuro
        FacturaService) puedan descontar/aumentar stock como parte de
        su propia transacción, sin romper la regla de "todo o nada"
        de la sección 9 del roadmap. `registrar_movimiento()` sigue
        siendo el único punto de entrada para el flujo manual de
        Inventario (con su propio commit).
        """

        if tipo not in TIPOS_MOVIMIENTO_VALIDOS:
            raise ValueError(
                f"Tipo de movimiento inválido: {tipo!r}. "
                f"Debe ser uno de {sorted(TIPOS_MOVIMIENTO_VALIDOS)}."
            )

        if cantidad < 0:
            raise ValueError("La cantidad no puede ser negativa.")

        if motivo and len(motivo) > 150:
            motivo = motivo[:149] + "…"

        producto = ProductoRepository.bloquear(db, [producto_id]).get(producto_id)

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
        else:  # ajuste
            stock_nuevo = cantidad

        if stock_nuevo > MAX_STOCK:
            raise ValueError("El stock no puede pasar de 1.000.000. Revisa la cantidad.")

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
        LoteService.ajustar_al_stock(db, producto_id, stock_nuevo)
        BodegaService.ajustar_al_stock(db, producto_id, stock_nuevo, usuario_id)

        return producto, movimiento

    @staticmethod
    def registrar_movimiento(
        db: Session,
        producto_id: int,
        tipo: str,
        cantidad: int,
        usuario_id: int,
        motivo: str | None = None,
    ) -> MovimientoInventario:
        """Uso manual (pantalla de Inventario): confirma su propia transacción."""

        if tipo != "ajuste" and cantidad == 0:
            raise ValueError("Escribe cuántas unidades entran o salen.")

        producto, movimiento = InventarioService._aplicar_movimiento(
            db, producto_id, tipo, cantidad, usuario_id, motivo
        )

        db.commit()
        db.refresh(producto)
        db.refresh(movimiento)

        return movimiento

    @staticmethod
    def listar_movimientos(db: Session, limite: int = 20) -> list[MovimientoInventario]:
        return MovimientoInventarioRepository.listar_ultimos(db, limite)

    @staticmethod
    def listar_movimientos_de_producto(
        db: Session, producto_id: int
    ) -> list[MovimientoInventario]:
        return MovimientoInventarioRepository.listar_por_producto(db, producto_id)
