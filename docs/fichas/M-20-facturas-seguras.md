# M-20, M-07 y M-19a — Facturas: cantidades, duplicadas y total

**Estado:** pedida por Joaquín el 29-12-2026 / en revisión (PR 1)

## Lo que pidió Joaquín

> Corregirás el código para que las cantidades no se corten. Además, que no
> ingresen cantidades estratosféricas. También necesitamos una validación de
> factura: con el número de la factura generar una clave. Algún mensaje que
> alerte de que la factura está duplicada. Y no sumar factura anulada en total
> facturado. Una sola factura anulada, el total es 0.

## Para qué sirve

Quien recibe mercadería copia la factura del proveedor. Un número cortado, una
cifra de más o la misma factura dos veces dejan mal el stock y las compras.

## Reglas del negocio

- La llave de una factura es **proveedor + número**. No se genera un código
  nuevo: dos proveedores sí pueden tener el mismo número.
- "100", "00100" y "1.00" son el mismo número. Solo se aceptan cifras, hasta 10.
- Una factura anulada libera su número y se puede volver a ingresar.
- La base de datos también impide la duplicada, aunque dos personas guarden a
  la vez (índice único parcial).
- Neto, IVA y total facturado no suman anuladas. "Facturas registradas" sí las
  cuenta, porque el documento existe.
- Cantidades y costos son enteros. "1.250" vale 1250 y "2,5" se rechaza.

## Qué pasa si algo sale mal

- Un número de factura inválido se marca antes de enviar.
- Al salir del número aparece el aviso con fecha, monto y estado de la factura
  ya ingresada, y el formulario no se envía.
- El campo malo se marca en rojo con su explicación. No se pierde lo escrito.
- Si algo llega igual al servidor, se rechaza sin tocar el stock.

## Módulos que toca

Facturas y, a través de `InventarioService`, el stock.

## Casos de prueba

- [x] Tecleo 24 unidades y queda 24; tecleo 1.250 de costo y queda 1250.
- [x] El total se actualiza mientras escribo.
- [x] 10.000 unidades se aceptan y 10.001 se rechazan.
- [x] Misma factura dos veces: se rechaza y el stock sube una sola vez.
- [x] Otro proveedor con el mismo número: se acepta.
- [x] Factura anulada: se puede volver a ingresar.
- [x] Una sola factura anulada: el total facturado es $0.

## Supuestos

- SUPUESTO: topes de 10.000 unidades por línea, $1.000.000 de costo unitario y
  $100.000.000 por factura. Están al inicio de `factura_service.py`.
- SUPUESTO: un proveedor no usa el mismo número en una factura afecta y otra
  exenta. Mabri todavía no guarda el tipo de documento.

## Fuera de esta entrega

- M-19b: conservar el nombre del proveedor desactivado.
- Detectar el mismo proveedor creado dos veces con el RUT escrito distinto.
