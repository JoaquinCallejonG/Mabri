# Mabri POS

Sistema de caja, inventario y compras para un almacén de barrio en Chile.
Monolito modular: FastAPI, SQLAlchemy 2, Alembic, PostgreSQL y Jinja2.
Joaquín decide el negocio y está aprendiendo: explica en español, sin rodeos,
qué cambia y por qué.

## Capas

`routes → services → repositories → models`

- **Route**: recibe el formulario, llama a un service y redirige. Sin reglas.
- **Service**: reglas de negocio y dueño de la transacción.
- **Repository**: consultas. No decide.
- **Schema**: valida lo que entra.

Usa Caja/Ventas (`app/services/venta_service.py`) como ejemplo a imitar.

## Reglas que no se rompen

1. El stock solo cambia a través de `InventarioService`, y cada cambio deja un
   movimiento. Productos define qué es un producto; Inventario, cuánto hay;
   Bodegas (`BodegaService`), dónde está.
2. Si una operación toca varias tablas, es una sola transacción: todo o nada.
   Dentro de ella usa `_aplicar_movimiento()`, que no hace commit.
3. Los totales se calculan en el servidor. Lo que envía el navegador no se cree.
4. Nada con historia se borra: se desactiva o se anula.
5. Toda ruta exige `UsuarioActual`, salvo login y `/health`. Usuarios,
   proveedores y cambios de catálogo o stock exigen `SoloAdministrador`. El cajero
   sí ingresa, corrige y anula facturas, y mueve mercadería entre bodegas.
6. El dinero son pesos enteros (`int`), nunca `float`. El efectivo se cobra terminado en 0
   (`redondear_efectivo`): `Venta.total` es lo cobrado y `Venta.redondeo`, la diferencia.
7. Las fechas con hora llevan zona horaria (`Base` ya lo aplica). "Hoy" y
   "ahora" salen de `app/core/fechas.py`, en hora de Chile.
8. Toda tabla o columna nueva va con su migración de Alembic. Revisa a mano lo
   que genera `--autogenerate`. No edites una migración ya aplicada.
9. No agregues microservicios, React, colas ni Redis.
10. Una suma se define una vez y todas las pantallas la reutilizan. Las anuladas
    nunca suman. Stock bajo o agotado: `InventarioService.estado_stock`.
11. Nunca `alert`, `confirm` ni `prompt`: usa `Avisos` (`static/js/avisos.js`).
    Lo que necesita atención se agrega en `AvisosService`.
    Un error que se escapa lo convierte en aviso `app/core/errores.py`.
12. Colores, letras y bordes se definen solo en `static/css/tema.css`, desde sus escalas
    de azules y amarillos: nada verde, y el rojo es solo error o anular. El amarillo
    (`--accion`) es para el botón principal de la pantalla y nada más.
    Negro solo en títulos y números importantes (`letras.css`, clase `numero`).
13. Un código se escanea con `Escaner` (`static/js/escaner.js`) y el botón de
    `_escaner.html`. Toda pantalla debe servir desde 320 px: lo común está en
    `static/css/adaptable.css`, y las tablas que no caben pasan solas a tarjetas.

## Comandos

```bash
pip install -r requirements.txt -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload

# Pruebas: base aparte, el nombre debe terminar en _test
createdb mabri_test
TEST_DATABASE_URL=postgresql+psycopg://usuario:clave@localhost:5432/mabri_test pytest

# Datos para recorrer las pantallas, y cómo sacarlos
python -m scripts.datos_prueba crear
python -m scripts.datos_prueba anular
```

## Cómo se trabaja

- Las tareas tienen un código (`M-07`) y viven en el vault de Obsidian,
  en `Cerebro MabriPOS/04_DESARROLLO/Tablero.md`. El vault manda sobre el estado.
- Lo que Joaquín dicta para un módulo se guarda como ficha en `docs/fichas/`.
- Una tarea, una rama, un pull request. Joaquín revisa y une.
- Un módulo no está terminado por tener pantalla: necesita datos reales,
  validaciones, errores claros, pruebas y documentación.
- Una prueba marcada `xfail` es un error conocido con su código de tarea. Al
  corregirlo, quita la marca; no la uses para esconder una falla nueva.
