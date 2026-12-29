# M-11 — Boleta imprimible

**Estado:** planificada, sin construir. Espera la impresora (Joaquín, 29-12-2026)

## Lo que pidió Joaquín

> Ese aún no lo vamos a poder tener, pero sí tenerlo en mente, al menos armado
> y orquestado para saber qué hacer, ya que no tengo la máquina.

## Dos cosas distintas

| | Comprobante de Mabri | Boleta electrónica |
|---|---|---|
| Qué es | Detalle de la compra para el cliente | Documento tributario del SII |
| Número | El correlativo de Mabri (`numero_boleta`) | Folio autorizado por el SII |
| Qué falta | Impresora y esta tarea | Un emisor: el portal del SII, el equipo de pago o un proveedor |

El "N° de boleta" de Mabri es interno: **imprimirlo no reemplaza la boleta del
SII**. Desde 2025 el SII regula la entrega del comprobante en ventas
presenciales (Resolución Exenta 12 de 2025 y su ajuste posterior). Confirmar con
el contador qué se entrega hoy en el almacén y en qué formato.
Fuente: https://www.sii.cl/normativa_legislacion/resoluciones/2025/reso12.pdf

## Lo que ya está listo

- Número correlativo, fecha, medio de pago, total y monto recibido guardados.
- Precio de cada producto congelado en la venta: si después cambia, no afecta.
- `VentaService.buscar_boleta()` entrega una venta con todas sus líneas.

## Pasos cuando llegue la impresora

1. Guardar el nombre del producto en `venta_detalles`. Hoy se lee del producto,
   y si se renombra cambiaría en una boleta antigua.
2. Ruta `GET /caja/ventas/{id}/comprobante`, con sesión, en ancho de 80 mm (o
   58 mm, según el rollo) e impresión con `window.print()`.
3. Botón "Imprimir" en el historial y en el aviso de venta registrada.
4. Título "Comprobante interno, no válido como boleta" mientras no haya emisor.
5. Aparte, como tarea nueva: integrar un emisor de boleta electrónica.

## Qué comprar

SUPUESTO: impresora térmica de 80 mm, USB, con controlador de Windows. Así
imprime desde el navegador sin programar nada especial.

## Casos de prueba

- [ ] Muestra número, productos y total guardados, aunque el precio cambie después.
- [ ] Si el producto se renombra, la boleta antigua conserva el nombre.
- [ ] Una venta anulada se imprime marcada como "Anulada".
- [ ] Sin sesión, lleva al login.

## Preguntas para Joaquín

- ¿Cómo entregas hoy la boleta: portal del SII, máquina de tarjetas u otro?
