# M-27, M-29, M-30 y M-37 — Redondeo, cierres anteriores, motivo y avisos

**Estado:** programada, falta que Joaquín la revise

## Lo que pidió Joaquín

> Continuar con la auditoría y con los cambios que propones. Aplica los cambios
> para que yo los pueda revisar.

## Reglas

- **M-27** En efectivo el total termina en 0: de 1 a 5 baja, de 6 a 9 sube. Se
  redondea el total, no cada producto. Tarjeta y transferencia se cobran exactas.
  `ventas.total` guarda lo cobrado y `ventas.redondeo`, la diferencia, así caja,
  Dashboard y clientes suman lo mismo.
- **M-29** `/caja/cierres` lista los turnos cerrados y `/caja/cierres/{id}` muestra
  uno: contado, lo que debería haber, diferencia y motivo, retiros, anulaciones y
  ventas. Las cifras del cierre son las que se guardaron ese día. Si una venta se
  anula después, el cierre no cambia: se muestra aparte, por medio de pago.
- **M-30** Sin motivo no se anula una venta. Queda en `ventas.motivo_anulacion`.
- **M-37** Mabri pregunta antes de seguir, sin bloquear, cuando:
  1. la caja se abre con un monto distinto al que dejó el último cierre;
  2. el vuelto es mayor que el efectivo que había en la caja;
  3. hay otro retiro o ingreso igual en el turno (tipo, monto y descripción);
  4. el costo de una factura cambia más de 30 % respecto a la última compra.

## Supuestos

- SUPUESTO: los cierres los ve solo el administrador.
- SUPUESTO: si la caja abrió con otro monto, el administrador lo ve en la campana
  mientras dure ese turno.
- SUPUESTO: 30 % es un cambio de costo raro (`CAMBIO_DE_COSTO_RARO`).

## Casos de prueba

- Vendo $1.684 en efectivo: se cobra $1.680 y la caja cuadra. Con débito, $1.684.
- Vendo $1.686 en efectivo y recibo $1.686: falta dinero, son $1.690.
- Anulo sin escribir el motivo: no se anula y el stock no cambia.
- Pago dos veces $5.000 al panadero: la segunda vez pregunta.
- El último cierre dejó $5.000 y abro con $3.000: pregunta y queda en la campana.
- Vuelvo a ver un cierre de ayer con su diferencia, retiros y anulaciones.

## Fuera de esta entrega

- Los otros tres avisos de M-37: eliminar un producto con stock, nombre repetido y
  ajuste de inventario sin motivo.
- Motivo al anular una factura de compra.
