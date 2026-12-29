from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.producto import Producto
from app.repositories.producto_repository import ProductoRepository
from app.services.inventario_service import MAX_STOCK, InventarioService

# Topes contra errores de tecleo o el lector escribiendo en otro campo.
MAX_COSTO = 1_000_000
MAX_GANANCIA = 999

# El stock no está: solo cambia desde Inventario.
CAMPOS_EDITABLES = {
    "nombre",
    "codigo_barras",
    "categoria",
    "costo_unitario",
    "porcentaje_ganancia",
    "stock_minimo",
    "descripcion",
}


class ProductoService:
    @staticmethod
    def _calcular_precio(costo_unitario: int, porcentaje_ganancia) -> int:
        return round(costo_unitario * (1 + float(porcentaje_ganancia) / 100))

    @staticmethod
    def listar_activos(db: Session) -> list[Producto]:
        return ProductoRepository.listar_activos(db)

    @staticmethod
    def obtener_por_id(db: Session, producto_id: int) -> Producto | None:
        return ProductoRepository.obtener_por_id(db, producto_id)

    @staticmethod
    def crear_producto(
        db: Session,
        nombre,
        codigo_barras,
        categoria,
        costo_unitario,
        porcentaje_ganancia,
        stock=0,
        stock_minimo=0,
        descripcion=None,
        usuario_id: int | None = None,
    ) -> Producto:
        """Con stock inicial deja su movimiento, y por eso exige `usuario_id`."""
        if not 0 <= stock <= MAX_STOCK:
            raise ValueError("El stock inicial debe estar entre 0 y 1.000.000.")

        producto = Producto(stock=0)
        ProductoService._aplicar(
            db,
            producto,
            {
                "nombre": nombre,
                "codigo_barras": codigo_barras,
                "categoria": categoria,
                "costo_unitario": costo_unitario,
                "porcentaje_ganancia": porcentaje_ganancia,
                "stock_minimo": stock_minimo,
                "descripcion": descripcion,
            },
        )
        db.add(producto)
        ProductoService._guardar(db, producto, confirmar=False)

        if stock:
            InventarioService._aplicar_movimiento(
                db,
                producto_id=producto.id,
                tipo="entrada",
                cantidad=stock,
                usuario_id=usuario_id,
                motivo="Stock inicial",
            )

        return ProductoService._guardar(db, producto)

    @staticmethod
    def modificar_producto(db: Session, producto_id: int, **cambios) -> Producto:
        producto = ProductoService._exigir(db, producto_id)
        ajenos = set(cambios) - CAMPOS_EDITABLES
        if ajenos:
            raise ValueError(f"No se puede editar aquí: {', '.join(sorted(ajenos))}.")

        ProductoService._aplicar(db, producto, cambios)
        return ProductoService._guardar(db, producto)

    @staticmethod
    def desactivar_producto(db: Session, producto_id: int) -> Producto:
        producto = ProductoService._exigir(db, producto_id)
        return ProductoRepository.desactivar(db, producto)

    @staticmethod
    def _exigir(db: Session, producto_id: int) -> Producto:
        producto = ProductoRepository.obtener_por_id(db, producto_id)
        if producto is None or not producto.activo:
            raise ValueError("Producto no encontrado.")
        return producto

    @staticmethod
    def _aplicar(db: Session, producto: Producto, cambios: dict) -> None:
        """Valida todo antes de tocar el producto."""
        datos = dict(cambios)

        for campo, maximo in (("nombre", 150), ("codigo_barras", 50), ("categoria", 80)):
            if campo in datos:
                datos[campo] = (datos[campo] or "").strip()
                if len(datos[campo]) > maximo:
                    raise ValueError(f"El dato {campo} admite hasta {maximo} letras.")

        if datos.get("nombre") == "":
            raise ValueError("Escribe el nombre del producto.")
        if "categoria" in datos:
            datos["categoria"] = datos["categoria"] or "Sin categoría"
        if "codigo_barras" in datos:
            datos["codigo_barras"] = datos["codigo_barras"] or None
        if not 0 <= datos.get("costo_unitario", 0) <= MAX_COSTO:
            raise ValueError("El costo debe estar entre $0 y $1.000.000.")
        if not 0 <= datos.get("porcentaje_ganancia", 0) <= MAX_GANANCIA:
            raise ValueError("La ganancia debe estar entre 0% y 999%.")
        if not 0 <= datos.get("stock_minimo", 0) <= MAX_STOCK:
            raise ValueError("El stock mínimo debe estar entre 0 y 1.000.000.")

        if datos.get("codigo_barras"):
            otro = ProductoRepository.buscar_activo_por_codigo(db, datos["codigo_barras"])
            if otro is not None and otro.id != producto.id:
                raise ValueError(
                    f"El código {datos['codigo_barras']} ya lo usa {otro.nombre}."
                )

        for campo, valor in datos.items():
            setattr(producto, campo, valor)
        if "costo_unitario" in datos or "porcentaje_ganancia" in datos:
            producto.precio = ProductoService._calcular_precio(
                producto.costo_unitario, producto.porcentaje_ganancia
            )

    @staticmethod
    def _guardar(db: Session, producto: Producto, confirmar: bool = True) -> Producto:
        # Dos altas a la vez con el mismo código: decide el índice de la base.
        try:
            if not confirmar:
                db.flush()
                return producto
            return ProductoRepository.actualizar(db, producto)
        except IntegrityError as error:
            db.rollback()
            if "uq_productos_codigo_activo" not in str(error.orig):
                raise
            raise ValueError("Ya existe un producto con ese código de barras.") from error
