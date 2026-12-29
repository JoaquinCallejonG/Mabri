# Cierre funcional antes de lo visual

**Tareas:** M-02, M-03, M-04, M-06, M-12, M-13, M-15, M-19b, M-21, M-22 y avisos

**Estado:** programada, falta que Joaquín la revise

## Lo que pidió Joaquín

> Quiero que continúes con todos los pendientes que tenemos antes de que entremos
> a la etapa visual. […] Ten especial cuidado en cómo interactúan estas
> aplicaciones entre sí, en la realización de las sumatorias […] en cliente, en
> dashboard. También agrégale este tema de los warnings para poder levantarlo y
> poder verlos. […] A los proveedores, una visión de revisión para poder
> registrarlos correctamente.

## Reglas del negocio

- Una venta o factura anulada no suma en ninguna pantalla.
- El día es el de Chile, de 00:00 a 24:00.
- Stock bajo: queda algo, pero no más que el mínimo. Sin stock: cero. No se mezclan.
- El stock cambia solo en Inventario, por una compra o por una venta.
- Un RUT de proveedor no se repite entre activos, aunque se escriba distinto, y su
  dígito verificador debe ser correcto.
- Un proveedor queda "por revisar" si le falta contacto, dirección o un RUT válido.
- Desactivar un proveedor, producto o cliente conserva su nombre y sus sumas.
- Elegir cliente al vender es opcional. No hay fiado.

## Avisos

| Aviso | Nivel | Lo ve el cajero |
|---|---|---|
| Caja abierta desde otro día | urgente | sí |
| Productos sin stock | urgente | sí |
| Productos con stock bajo | atención | sí |
| Productos sin precio o bajo el costo de la última compra con IVA | urgente | no |
| Facturas vencidas | urgente | sí |
| Facturas que vencen en 7 días | atención | sí |
| Proveedores por revisar | atención | no |

## Supuestos

- El cajero vende, registra retiros, abre y cierra caja, anula ventas de su turno y
  registra clientes. Ve productos e inventario sin cambiarlos. Joaquín agregó el
  29-12-2026 que también maneja facturas: ver `M-13-facturas-archivos-y-bodegas.md`.
- SUPUESTO: de un cliente basta nombre, y opcionalmente RUT, teléfono, correo y notas.
- SUPUESTO: se avisa de una factura 7 días antes de su vencimiento.

## Fuera de esta entrega

- Que una compra más cara cambie el costo o precio del producto: solo se avisa.
- Registrar solo el retiro de caja al marcar una factura como pagada: se recuerda.
- M-11 (boleta impresa), a la espera de la impresora.
