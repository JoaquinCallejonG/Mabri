from sqlalchemy.orm import Session

from app.models.bodega import Bodega, MovimientoBodega
from app.repositories.bodega_repository import BodegaRepository
from app.repositories.producto_repository import ProductoRepository
from app.repositories.usuario_repository import UsuarioRepository

SALA = "la sala de ventas"


class BodegaService:
    """
    Dónde está la mercadería. El total sigue siendo `productos.stock` y solo lo
    cambia InventarioService; aquí se reparte entre bodegas y sala de ventas.

    Regla: lo guardado en bodegas nunca supera el stock del producto.
    """

    @staticmethod
    def listar(db: Session) -> list[Bodega]:
        return BodegaRepository.listar(db)

    @staticmethod
    def listar_activas(db: Session) -> list[Bodega]:
        return [b for b in BodegaRepository.listar(db) if b.estado == "activo"]

    @staticmethod
    def guardar(
        db: Session,
        nombre: str,
        ubicacion: str = "",
        descripcion: str = "",
        bodega_id: int | None = None,
    ) -> Bodega:
        """Crea una bodega, o cambia sus datos si viene `bodega_id`."""
        nombre = " ".join((nombre or "").split())
        ubicacion = (ubicacion or "").strip()
        if not nombre:
            raise ValueError("Escribe el nombre de la bodega.")
        if len(nombre) > 150 or len(ubicacion) > 250:
            raise ValueError("El nombre admite 150 letras y la ubicación 250.")
        for otra in BodegaService.listar_activas(db):
            if otra.id != bodega_id and otra.nombre.lower() == nombre.lower():
                raise ValueError(f"Ya existe una bodega llamada {otra.nombre}.")

        if bodega_id is None:
            bodega = Bodega(nombre=nombre, estado="activo")
            db.add(bodega)
        else:
            bodega = BodegaService._bloquear(db, [bodega_id])[bodega_id]
            bodega.nombre = nombre
        bodega.ubicacion = ubicacion or None
        bodega.descripcion = (descripcion or "").strip() or None
        db.commit()
        return bodega

    @staticmethod
    def cambiar_estado(db: Session, bodega_id: int, activa: bool) -> Bodega:
        bodega = BodegaService._bloquear(db, [bodega_id])[bodega_id]
        if not activa and BodegaRepository.existencias(db, bodega_id=bodega_id):
            raise ValueError(
                f"{bodega.nombre} todavía tiene mercadería. Muévela antes de desactivarla."
            )
        if activa and any(
            otra.id != bodega.id and otra.nombre.lower() == bodega.nombre.lower()
            for otra in BodegaService.listar_activas(db)
        ):
            raise ValueError(f"Ya hay otra bodega activa llamada {bodega.nombre}.")
        bodega.estado = "activo" if activa else "inactivo"
        db.commit()
        return bodega

    @staticmethod
    def mover(
        db: Session,
        producto_id: int,
        cantidad: int,
        desde_id: int | None,
        hacia_id: int | None,
        usuario_id: int,
        nota: str = "",
    ) -> str:
        """
        Cambia mercadería de lugar; None es la sala de ventas. No toca el stock
        total. Devuelve el mensaje para la pantalla.
        """
        if cantidad <= 0:
            raise ValueError("La cantidad debe ser mayor a cero.")
        if desde_id == hacia_id:
            raise ValueError("Elige dos lugares distintos.")

        # El producto queda reservado: una venta simultánea espera su turno.
        producto = ProductoRepository.bloquear(db, [producto_id]).get(producto_id)
        if producto is None:
            raise ValueError("Producto no encontrado.")
        bodegas = BodegaService._bloquear(
            db, [i for i in (desde_id, hacia_id) if i is not None]
        )
        if hacia_id is not None and bodegas[hacia_id].estado != "activo":
            raise ValueError(f"{bodegas[hacia_id].nombre} está desactivada.")

        guardado = BodegaRepository.existencias(db, producto_id=producto_id)
        if desde_id is None:
            hay = producto.stock - sum(guardado.values())
        else:
            hay = guardado.get((desde_id, producto_id), 0)
        desde = bodegas[desde_id].nombre if desde_id else SALA
        hacia = bodegas[hacia_id].nombre if hacia_id else SALA
        if cantidad > hay:
            raise ValueError(
                f"En {desde} hay {max(hay, 0)} de {producto.nombre} y quieres mover {cantidad}."
            )

        traslado = desde_id is not None and hacia_id is not None
        texto = f"De {desde} a {hacia}"
        salida = None
        if desde_id is not None:
            salida = BodegaService._anotar(
                db, producto_id, desde_id, "salida", cantidad,
                "traslado" if traslado else "manual", None, texto, usuario_id, nota,
            )
        if hacia_id is not None:
            BodegaService._anotar(
                db, producto_id, hacia_id, "entrada", cantidad,
                "traslado" if traslado else "manual",
                salida.id if salida else None, texto, usuario_id, nota,
            )
        db.commit()
        return f"{cantidad} de {producto.nombre}: {texto[0].lower()}{texto[1:]}."

    # ------------------------------------------------------------------
    # Sin commit: los llaman Inventario y Facturas en su transacción, con
    # el producto ya bloqueado.
    # ------------------------------------------------------------------

    @staticmethod
    def _mover_por_factura(
        db: Session,
        factura_id: int,
        numero: str,
        bodega_id: int,
        producto_id: int,
        cambio: int,
        usuario_id: int,
    ) -> None:
        """
        Guarda (+) o saca (-) de la bodega lo que trajo una factura. Al sacar,
        si ya se llevaron parte a la sala, saca solo lo que queda. En una
        bodega desactivada no entra nada: queda en la sala.
        """
        if cambio > 0:
            bodega = BodegaService._bloquear(db, [bodega_id])[bodega_id]
            if bodega.estado != "activo":
                return
        if cambio < 0:
            hay = BodegaRepository.existencias(db, producto_id, bodega_id)
            cambio = -min(-cambio, max(hay.get((bodega_id, producto_id), 0), 0))
        if cambio:
            BodegaService._anotar(
                db, producto_id, bodega_id, "entrada" if cambio > 0 else "salida",
                abs(cambio), "factura", factura_id, f"Factura Nº{numero}", usuario_id,
            )

    @staticmethod
    def ajustar_al_stock(
        db: Session, producto_id: int, stock: int, usuario_id: int
    ) -> None:
        """
        Si se vendió o descontó más de lo que había en la sala, el resto salió
        de una bodega sin anotarse: se anota aquí, desde la que más tiene.
        """
        guardado = BodegaRepository.existencias(db, producto_id=producto_id)
        exceso = sum(guardado.values()) - stock
        for (bodega_id, _), hay in sorted(guardado.items(), key=lambda x: (-x[1], x[0])):
            if exceso <= 0:
                break
            sacar = min(exceso, hay)
            if sacar <= 0:
                continue
            BodegaService._anotar(
                db, producto_id, bodega_id, "salida", sacar, "ajuste_stock", None,
                "Salida automática: en la sala no quedaba suficiente", usuario_id,
            )
            exceso -= sacar

    @staticmethod
    def _bloquear(db: Session, bodega_ids: list[int]) -> dict[int, Bodega]:
        bodegas = BodegaRepository.bloquear(db, bodega_ids)
        if len(bodegas) != len(set(bodega_ids)):
            raise ValueError("Bodega no encontrada.")
        return bodegas

    @staticmethod
    def _anotar(
        db, producto_id, bodega_id, tipo, cantidad, origen, referencia_id,
        texto, usuario_id, nota="",
    ) -> MovimientoBodega:
        # La tabla no tiene columna de usuario: quién lo hizo va en la descripción.
        usuario = UsuarioRepository.buscar_por_id(db, usuario_id)
        partes = [texto, (nota or "").strip(), usuario.nombre if usuario else ""]
        return BodegaRepository.crear_movimiento(
            db,
            MovimientoBodega(
                producto_id=producto_id,
                bodega_id=bodega_id,
                tipo_movimiento=tipo,
                cantidad=cantidad,
                origen=origen,
                referencia_id=referencia_id,
                descripcion=" · ".join(parte for parte in partes if parte),
            ),
        )
