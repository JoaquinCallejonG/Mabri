from datetime import date

from sqlalchemy.orm import Session

from app.core.fechas import limites_del_dia
from app.repositories.venta_repository import VentaRepository
from app.services.caja_service import CajaService
from app.services.inventario_service import InventarioService
from app.services.producto_service import ProductoService
from app.services.venta_service import METODOS_PAGO_VALIDOS, VentaService

MEDIOS = ("efectivo", "debito", "credito", "transferencia")
assert set(MEDIOS) == METODOS_PAGO_VALIDOS


class DashboardService:
    """
    Resumen de un día. No guarda nada ni repite reglas: suma las mismas
    ventas que Caja y usa la misma definición de stock que Inventario.
    """

    @staticmethod
    def resumir_dia(db: Session, dia: date) -> dict:
        desde, hasta = limites_del_dia(dia)
        por_medio = VentaRepository.sumar_por_medio_de_pago(db, desde, hasta)
        cantidad = sum(ventas for ventas, _ in por_medio.values())
        total = sum(monto for _, monto in por_medio.values())

        return {
            "total_ventas": total,
            "cantidad_ventas": cantidad,
            "productos_vendidos": VentaRepository.contar_unidades(db, desde, hasta),
            "ticket_promedio": round(total / cantidad) if cantidad else 0,
            "medios_de_pago": {
                medio: por_medio.get(medio, (0, 0))[1] for medio in MEDIOS
            },
        }

    @staticmethod
    def ultimas_ventas(db: Session, dia: date, limite: int = 8) -> list[dict]:
        ventas = VentaRepository.listar_ultimas(db, *limites_del_dia(dia), limite)
        return VentaService._con_lineas(db, ventas)

    @staticmethod
    def resumir_caja(db: Session) -> dict | None:
        sesion = CajaService.obtener_sesion_abierta(db)
        if sesion is None:
            return None
        return {"sesion": sesion, **CajaService.obtener_resumen_turno(db, sesion)}

    @staticmethod
    def resumir_stock(db: Session) -> dict:
        productos = ProductoService.listar_activos(db)
        por_reponer = [
            producto
            for producto in productos
            if InventarioService.estado_stock(producto) != "disponible"
        ]
        return {
            **InventarioService.resumir_stock(productos),
            "por_reponer": sorted(por_reponer, key=lambda p: (p.stock, p.nombre)),
        }
