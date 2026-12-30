"""M-13: qué puede hacer cada perfil."""

import pytest

from app.models import MovimientoInventario, Usuario
from app.services.caja_service import CajaService
from app.services.usuario_service import UsuarioService
from app.services.venta_service import VentaService
from tests.test_movimientos_y_cierre import vender


@pytest.mark.parametrize("ruta", ["/proveedores", "/proveedores/1", "/usuarios"])
def test_cajero_no_abre_pantallas_de_administrador(cliente_cajero, ruta):
    respuesta = cliente_cajero.get(ruta)
    assert respuesta.status_code == 303
    assert respuesta.headers["location"].startswith("/dashboard?error=")


@pytest.mark.parametrize(
    ("ruta", "datos"),
    [
        ("/productos/crear", {"nombre": "Intruso"}),
        ("/productos/{id}/editar", {"nombre": "Intruso"}),
        ("/productos/{id}/eliminar", {}),
        ("/inventario/movimientos/crear", {"producto_id": "{id}", "tipo": "salida", "cantidad": 5}),
        ("/proveedores/crear", {"nombre": "X", "rut": "76.123.456-0"}),
        ("/usuarios/crear", {"nombre": "X", "nombre_usuario": "x", "password": "12345678", "rol": "administrador"}),
        ("/usuarios/{cajero}/editar", {"rol": "administrador", "activo": "true"}),
    ],
)
def test_cajero_no_cambia_lo_reservado(
    db, cliente_cajero, cajero, crear_producto, ruta, datos
):
    producto = crear_producto(nombre="Pan", stock=10)
    ids = {"id": producto.id, "cajero": cajero.id}
    respuesta = cliente_cajero.post(
        ruta.format(**ids),
        data={k: v.format(**ids) if isinstance(v, str) else v for k, v in datos.items()},
    )
    assert respuesta.headers["location"].startswith("/dashboard?error=")
    db.expire_all()
    assert (producto.nombre, producto.stock, producto.activo) == ("Pan", 10, True)
    assert cajero.rol == "cajero"
    assert db.query(MovimientoInventario).count() == 0
    assert db.query(Usuario).count() == 1


def test_cajero_vende_retira_y_cierra(db, cliente_cajero, crear_producto):
    pan = crear_producto(precio=1000, stock=5)
    cliente_cajero.post("/caja/abrir", data={"turno": "mañana", "monto_inicial": 5000})
    venta = cliente_cajero.post(
        "/caja/ventas",
        data={
            "productos_json": f'[{{"producto_id": {pan.id}, "cantidad": 2}}]',
            "metodo_pago": "efectivo",
            "monto_recibido": 2000,
        },
    )
    assert "Venta+registrada" in venta.headers["location"]
    retiro = cliente_cajero.post(
        "/caja/movimientos",
        data={"tipo": "RETIRO", "monto": 3000, "categoria": "proveedor", "descripcion": "Panadero"},
    )
    assert "Retiro" in retiro.headers["location"]
    cierre = cliente_cajero.post("/caja/cerrar", data={"monto_cierre": 4000})
    assert "cuadr" in cierre.headers["location"]


def test_cajero_no_ve_costos(db, cajero, cliente_cajero, caja_abierta, crear_producto):
    vender(db, cajero, [(crear_producto(costo_unitario=777, precio=1000), 1)])
    pagina = cliente_cajero.get("/caja").text
    assert "$1.000" in pagina
    assert "$777" not in pagina


def test_cajero_solo_anula_en_su_turno(
    db, usuario, cajero, caja_abierta, crear_producto
):
    pan = crear_producto(precio=1000)
    antigua = vender(db, cajero, [(pan, 1)], metodo_pago="debito")
    CajaService.cerrar_caja(db, 20000, cajero.id)
    CajaService.abrir_caja(db, "tarde", 20000, cajero.id)
    nueva = vender(db, cajero, [(pan, 1)], metodo_pago="debito")

    VentaService.anular_venta(db, nueva.id, cajero.id, "Error de prueba", solo_turno_actual=True)
    with pytest.raises(ValueError, match="otro turno"):
        VentaService.anular_venta(db, antigua.id, cajero.id, "Error de prueba", solo_turno_actual=True)
    db.rollback()
    VentaService.anular_venta(db, antigua.id, usuario.id, "Error de prueba")
    assert (antigua.estado, nueva.estado) == ("anulada", "anulada")


def test_administrador_crea_cajero_y_puede_entrar(db, cliente_autenticado):
    cliente_autenticado.post(
        "/usuarios/crear",
        data={"nombre": "Ana", "nombre_usuario": " ANA ", "password": "clave-larga", "rol": "cajero"},
    )
    cliente_autenticado.post("/auth/logout")
    respuesta = cliente_autenticado.post(
        "/auth/login", data={"identificador": "ana", "password": "clave-larga"}
    )
    assert respuesta.headers["location"] == "/dashboard"


def test_siempre_queda_un_administrador(db, usuario):
    for rol, activo in (("cajero", True), ("administrador", False)):
        with pytest.raises(ValueError, match="al menos un administrador"):
            UsuarioService.modificar(db, usuario.id, rol, activo)
        db.rollback()
    otro = UsuarioService.crear(db, "Otro", "otro", "12345678", "administrador")
    UsuarioService.modificar(db, usuario.id, "cajero", True)
    assert (usuario.rol, otro.rol) == ("cajero", "administrador")


def test_cambiar_clave_solo_si_se_escribe(db, usuario):
    antes = usuario.password_hash
    UsuarioService.modificar(db, usuario.id, "administrador", True, "")
    assert usuario.password_hash == antes
    UsuarioService.modificar(db, usuario.id, "administrador", True, "clave-nueva")
    assert usuario.password_hash != antes


@pytest.mark.parametrize(
    "datos", [("", "ana", "12345678", "cajero"), ("Ana", "a na", "12345678", "cajero"),
              ("Ana", "ana", "corta", "cajero"), ("Ana", "ana", "12345678", "jefe"),
              ("Ana", "admin_prueba", "12345678", "cajero")]
)
def test_usuario_incorrecto_se_rechaza(db, usuario, datos):
    with pytest.raises(ValueError):
        UsuarioService.crear(db, *datos)
