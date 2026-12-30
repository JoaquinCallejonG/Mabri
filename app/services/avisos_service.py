from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.fechas import ZONA, hoy
from app.repositories.factura_repository import FacturaRepository
from app.services.caja_service import CajaService, pesos
from app.services.inventario_service import InventarioService
from app.services.producto_service import ProductoService
from app.services.proveedor_service import ProveedorService

DIAS_POR_VENCER = 7


def _nombrar(nombres: list[str], maximo: int = 3) -> str:
    """'Pan, Leche, Arroz y 2 más'."""
    lista = ", ".join(nombres[:maximo])
    resto = len(nombres) - maximo
    return f"{lista} y {resto} más" if resto > 0 else lista


def _contar(cantidad: int, uno: str, varios: str) -> str:
    return f"{cantidad} {uno if cantidad == 1 else varios}"


class AvisosService:
    """
    Lo que hoy necesita atención. Se calcula al consultarlo y no se guarda:
    un aviso desaparece solo cuando se resuelve lo que lo causó.
    """

    @staticmethod
    def listar(db: Session, es_administrador: bool) -> list[dict]:
        avisos = (
            AvisosService._de_caja(db, es_administrador)
            + AvisosService._de_stock(db)
            + AvisosService._de_facturas(db)
        )
        if es_administrador:
            avisos += AvisosService._de_precios(db) + AvisosService._de_proveedores(db)
        return sorted(avisos, key=lambda aviso: aviso["nivel"] != "urgente")

    @staticmethod
    def _aviso(nivel: str, titulo: str, detalle: str, enlace: str) -> dict:
        return {"nivel": nivel, "titulo": titulo, "detalle": detalle, "enlace": enlace}

    @staticmethod
    def _de_caja(db: Session, es_administrador: bool) -> list[dict]:
        sesion = CajaService.obtener_sesion_abierta(db)
        if sesion is None:
            return []

        avisos = []
        apertura = sesion.fecha_apertura.astimezone(ZONA)
        if apertura.date() < hoy():
            avisos.append(
                AvisosService._aviso(
                    "urgente",
                    "La caja sigue abierta desde otro día",
                    f"Se abrió el {apertura:%d/%m/%Y} a las {apertura:%H:%M}. "
                    "Cuéntala y ciérrala.",
                    "/caja",
                )
            )

        # Quien abrió ya lo confirmó en la pantalla: esto es para el dueño.
        cierre = CajaService.obtener_ultimo_cierre(db) if es_administrador else None
        if cierre is not None and cierre.efectivo_contado is not None:
            cambio = sesion.monto_inicial - cierre.efectivo_contado
            if cambio:
                avisos.append(
                    AvisosService._aviso(
                        "atencion",
                        f"La caja abrió con {pesos(abs(cambio))} "
                        f"{'menos' if cambio < 0 else 'más'} que el último cierre",
                        f"El turno {cierre.turno} cerró con "
                        f"{pesos(cierre.efectivo_contado)} y este abrió con "
                        f"{pesos(sesion.monto_inicial)}.",
                        f"/caja/cierres/{cierre.id}",
                    )
                )
        return avisos

    @staticmethod
    def _de_stock(db: Session) -> list[dict]:
        grupos: dict[str, list[str]] = {"sin_stock": [], "bajo": [], "disponible": []}
        for producto in ProductoService.listar_activos(db):
            grupos[InventarioService.estado_stock(producto)].append(producto.nombre)

        avisos = []
        if agotados := grupos["sin_stock"]:
            avisos.append(
                AvisosService._aviso(
                    "urgente",
                    _contar(len(agotados), "producto sin stock", "productos sin stock"),
                    _nombrar(agotados),
                    "/inventario?stock=empty",
                )
            )
        if bajos := grupos["bajo"]:
            avisos.append(
                AvisosService._aviso(
                    "atencion",
                    _contar(
                        len(bajos), "producto con stock bajo", "productos con stock bajo"
                    ),
                    _nombrar(bajos),
                    "/inventario?stock=low",
                )
            )
        return avisos

    @staticmethod
    def _de_precios(db: Session) -> list[dict]:
        """El precio no cubre lo que costó la última compra, con su IVA."""
        costos = FacturaRepository.ultimo_costo_con_iva(db)
        productos = ProductoService.listar_activos(db)
        sin_precio = [p.nombre for p in productos if p.precio == 0]
        a_perdida = [
            f"{p.nombre} (cuesta {pesos(costos[p.id])}, se vende a {pesos(p.precio)})"
            for p in productos
            if 0 < p.precio < costos.get(p.id, 0)
        ]

        avisos = []
        if sin_precio:
            avisos.append(
                AvisosService._aviso(
                    "urgente",
                    _contar(len(sin_precio), "producto sin precio", "productos sin precio"),
                    f"Se venderían a $0: {_nombrar(sin_precio)}.",
                    "/productos",
                )
            )
        if a_perdida:
            avisos.append(
                AvisosService._aviso(
                    "urgente",
                    _contar(
                        len(a_perdida),
                        "producto se vende bajo su costo",
                        "productos se venden bajo su costo",
                    ),
                    f"Según la última compra con IVA: {_nombrar(a_perdida, 2)}.",
                    "/productos",
                )
            )
        return avisos

    @staticmethod
    def _de_facturas(db: Session) -> list[dict]:
        limite = hoy() + timedelta(days=DIAS_POR_VENCER)
        pendientes = FacturaRepository.listar_pendientes_hasta(db, limite)
        vencidas = [f for f in pendientes if f.fecha_vencimiento < hoy()]
        por_vencer = [f for f in pendientes if f.fecha_vencimiento >= hoy()]

        avisos = []
        if vencidas:
            avisos.append(
                AvisosService._aviso(
                    "urgente",
                    _contar(len(vencidas), "factura vencida", "facturas vencidas"),
                    f"Suman {pesos(sum(f.monto_total for f in vencidas))} por pagar.",
                    "/facturas",
                )
            )
        if por_vencer:
            avisos.append(
                AvisosService._aviso(
                    "atencion",
                    _contar(len(por_vencer), "factura por vencer", "facturas por vencer"),
                    f"Suman {pesos(sum(f.monto_total for f in por_vencer))} y vencen "
                    f"en los próximos {DIAS_POR_VENCER} días.",
                    "/facturas",
                )
            )
        return avisos

    @staticmethod
    def _de_proveedores(db: Session) -> list[dict]:
        incompletos = [
            proveedor.nombre
            for proveedor in ProveedorService.listar_activos(db)
            if ProveedorService.por_revisar(proveedor)
        ]
        if not incompletos:
            return []
        return [
            AvisosService._aviso(
                "atencion",
                _contar(
                    len(incompletos), "proveedor por revisar", "proveedores por revisar"
                ),
                f"Les faltan datos: {_nombrar(incompletos)}."
                if len(incompletos) > 1
                else f"Faltan datos de {incompletos[0]}.",
                "/proveedores",
            )
        ]
