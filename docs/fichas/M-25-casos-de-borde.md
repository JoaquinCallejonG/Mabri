# M-25, M-26, M-28, M-31 y M-32 — Casos de borde en Caja y errores claros

**Estado:** programada, falta que Joaquín la revise

## Lo que pidió Joaquín

> Tratar de momento seguir haciendo check a todo lo que es el flujo de proceso.
> Aprender a levantar los warnings, quizás a ver qué pasa en los casos de borde,
> hacer un chequeo de ese tipo y empezar a levantarme qué podemos hacer.

## Reglas

- **M-25** Cada cobro lleva una clave (`ventas.clave_cobro`, única). Si llega
  repetida, se devuelve la venta ya guardada. Tras un corte, Caja pregunta en
  `/caja/cobros/{clave}` si el cobro quedó y lo avisa.
- **M-26** La venta en curso se guarda en la pestaña del navegador. Vuelve si el
  servidor la rechaza, si venció la sesión o si se cortó internet. No pasa a otro
  turno ni a otra persona. Si el total cambió, no se cobra: se avisa.
- **M-28** El servidor no recibe descuentos desde la pantalla.
- **M-31** Un dato imposible vuelve a la pantalla con un aviso (`app/core/errores.py`).
- **M-32** El nombre del producto se muestra siempre como texto.
- No se vende un producto sin precio.
- Una entrada o salida de 0 unidades se rechaza. Un ajuste a 0 sí se permite.

## Supuestos

- SUPUESTO: una factura se emite entre 5 años atrás y 31 días adelante. Fuera de
  eso se pide revisar el año.

## Fuera de esta entrega

- M-27: redondeo del efectivo.
- Un retiro reintentado tras un corte sí puede quedar dos veces: se ve en la lista
  del turno.
