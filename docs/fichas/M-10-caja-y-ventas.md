# M-05, M-08, M-09, M-10 y M-14 — Caja y Ventas

**Estado:** pedida por Joaquín el 29-12-2026 / en revisión (PR 1)

## Lo que pidió Joaquín

> Ingresos y retiros que no son ventas. Para pagar al panadero tengo que sacar
> desde acá, entonces necesito registrarlos como gastos que van saliendo desde
> la caja. Nunca damos fiado: el producto se paga en el momento. Guardar el
> costo de cada venta. Que las alertas sean un warning desde JavaScript y no
> un mensaje que salga desde la página web.

## Reglas del negocio

- **Efectivo esperado** = inicial + ventas en efectivo + ingresos − retiros −
  devoluciones en efectivo de ventas de otros turnos.
- Un retiro lleva monto, motivo y a quién o para qué. No puede superar el
  efectivo que hay: lo vendido con tarjeta no está en el cajón.
- El cierre muestra lo vendido por medio de pago. Si falta o sobra dinero, el
  motivo es obligatorio.
- **Costo FIFO:** sale primero lo que se compró primero. El costo queda guardado
  en la venta y no cambia. Al anular, cada unidad vuelve a su lote.
- Una merma o ajuste hacia abajo también gasta los lotes más antiguos.
- Una factura no se anula si ya salió parte de su mercadería.
- Ventas, retiros y cierre pasan de a uno. La base impide dos cajas abiertas.
- Al anular una venta de un turno cerrado, el dinero sale de la caja abierta
  ahora y el cierre anterior no cambia (confirmado por Joaquín, 29-12-2026).
- No hay fiado: toda venta lleva su medio de pago.

## Avisos

`app/static/js/avisos.js` reemplaza `alert`, `confirm` y `prompt` en toda la
app. No volver a usarlos: `Avisos.mostrar()` y `Avisos.confirmar()`.

## Supuestos

- SUPUESTO: el stock que no vino de una factura se considera el más antiguo y
  cuesta lo que dice el producto.
- SUPUESTO: motivos de retiro: pago a proveedor, gasto del local, retiro del
  dueño y otro. Se cambian en `CATEGORIAS`, en `caja_service.py`.
- El costo es el que se escribe en la factura, neto. El precio de venta incluye
  IVA: para calcular ganancia hay que comparar neto con neto.

## Fuera de esta entrega

- M-11: boleta imprimible (tiene su ficha).
- Corregir un retiro mal escrito: hoy se compensa con un ingreso.
- Ventas anteriores a este cambio: aparecen con costo "Sin dato".
