# Facturas del cajero, documentos y bodegas

**Tareas:** M-13 (ajuste), M-23 documento de la factura, M-24 bodegas

**Estado:** programada, falta que Joaquín la revise

## Lo que pidió Joaquín

> El cajero también puede entrar y anular las compras de facturas que lleguen.
> […] Si se pagó algo, de momento no da chance a corregir algún error. […] Ya sea
> para modificar la cantidad del producto, el precio o el total de la factura, los
> números, hay que entrar a modificarlos, para que quede eso correcto computado.

> [Los PDF:] si es que anotar el registro solamente y eliminarla, o si se puede
> guardar de alguna manera como comprimida. […] Que se pueda ir a buscar, ya sea
> escáner, foto, lo que sea necesario.

> Sí, la bodega de movimiento existen en la base real, así que crea, modifica y
> asimílalo tal cual como está apuntado.

## Corregir una factura

- El cajero ve, ingresa, corrige, marca pagada y anula facturas. Los proveedores,
  productos y ajustes de stock siguen siendo del administrador.
- Se corrige aunque esté pagada. Una anulada no: se ingresa de nuevo.
- Al inventario va solo la diferencia. Anoté 12 panes y eran 10: salen 2.
- La cantidad no baja de lo ya vendido de esa compra.
- Si ya se había arreglado el stock con un ajuste, ese conteo manda y no se
  descuenta otra vez.
- Si cambia el costo, las ventas que salieron de esa compra toman el costo
  correcto. El precio cobrado al cliente no cambia.
- Total = neto + IVA + ajuste. Si el total impreso no calza (flete, otros
  impuestos, redondeo), se escribe y la diferencia queda como ajuste.
- Cada ingreso, corrección, pago, anulación y documento queda en el historial de la
  factura con fecha y persona.

## Documento de la factura

- Un PDF, o hasta 10 fotos JPG, PNG o WEBP que se juntan en un PDF, una por página.
- Las fotos se achican a 2.000 puntos por lado. Una de 1,7 MB quedó en 0,24 MB.
- Un PDF se guarda tal cual. Hasta 15 MB por archivo.
- Vive en la carpeta `archivos/` (ARCHIVOS_DIR), fuera de GitHub, y solo se abre
  con sesión. **Esa carpeta se respalda junto con la base.**
- Reemplazar un documento no borra el anterior.

## Bodegas

- Tablas `bodegas` y `movimientos_bodega` tal como están declaradas. Si ya existen
  en la base, la migración conserva sus datos.
- El stock del producto es el total. Una bodega dice dónde está una parte; el resto
  está en la sala de ventas.
- Mover mercadería no cambia el total. No se mueve más de lo que hay.
- Al ingresar una factura se elige dónde queda. Corregirla o anularla mueve lo mismo
  en esa bodega.
- Si se vende más de lo que había en la sala, lo que falta sale solo de la bodega que
  más tiene, y queda anotado como salida automática. La venta nunca se frena por esto.
- Una bodega con mercadería no se desactiva.

## Supuestos

- SUPUESTO: el cajero mueve mercadería entre lugares; crear y desactivar bodegas es
  del administrador.
- SUPUESTO: el cajero ve los avisos de facturas vencidas o por vencer, pero no los de
  proveedores ni de precios.
- SUPUESTO: el total impreso puede alejarse hasta 50 % de lo calculado; más que eso
  se considera un error de tecleo.
- SUPUESTO: corregir una factura pagada no mueve dinero en Caja: Mabri lo recuerda.

## Fuera de esta entrega

- Leer solo los datos de la foto o del PDF.
- Guardar los documentos en la nube: se decide al publicar Mabri.
