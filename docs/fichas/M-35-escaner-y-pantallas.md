# M-35 y M-36 — Escanear con la cámara y pantallas adaptables

**Estado:** entregada para revisar (2026-12-29)

## Lo que pidió Joaquín

> Revisión de formatos: cuando administremos páginas, que se ajuste a
> dispositivos móviles, tabletas o cualquiera sea el caso. Agregar el módulo con
> la cámara del teléfono o la cámara web, poder escanear un código QR.

## Escáner (M-35)

- Lee código de barras (EAN-13, EAN-8, UPC, Code 128) y QR.
- **Caja**: botón «Cámara». Queda abierta y cada producto suma 1 a la venta.
- **Facturas**: cada lectura suma 1 unidad a la factura.
- **Productos**: llena el código al crear o editar, y busca. **Inventario**: busca.
- El QR sirve si trae el mismo código guardado en el producto.

### Reglas

- El código debe leerse igual dos veces seguidas antes de contarlo.
- Un producto quieto frente a la cámara se cuenta una vez. Para sumar otro igual
  se retira de la imagen más de un segundo, o se usa + en la venta.
- Si se ven un código de barras y un QR juntos, vale el de barras.
- Un QR con un enlace no se busca como producto.
- UPC de 12 cifras y el mismo con un 0 delante son el mismo código.
- La imagen no se guarda ni sale del equipo.

### Límite del navegador

La cámara en vivo exige `https://` o `localhost`. Por la red del almacén con
`http://` no abre, y queda «Usar una foto», que sí funciona.

### Segunda parte (2026-12-29)

> Que esta misma lógica con la cámara la utilices en todos los lugares donde
> tengas que escanear un producto: cargarlo, registrarlo, darle este número. Y
> dejar habilitado el botón para el código de barras.

- También en **Inventario → Registrar movimiento** y **Bodegas → Mover
  mercadería**: el código elige el producto de la lista.
- En **Productos**, un código que no existe abre el registro con el número ya
  puesto. Al escribir o escanear un código que ya es de otro producto, avisa.
- La ventana tiene dos opciones: **Cámara** y **Lector de barras**. La segunda
  espera una pistola USB o Bluetooth, que escribe como un teclado, y también
  permite anotar el código a mano. Se recuerda la última elegida en cada equipo.
- Falta probar con un lector real cuando Joaquín tenga uno.

## Pantallas (M-36)

- Los estilos llevan versión en su dirección (`app/templates_config.py`): al
  actualizar Mabri el navegador no mezcla páginas nuevas con estilos viejos. Eso
  causaba la lupa gigante de Facturas.

- Una tabla que no cabe se muestra como tarjetas (`static/js/adaptable.js`).
- En celular y tableta vertical, Caja sigue el orden productos, venta y pago. Una
  barra abajo muestra cuánto va y lleva a la venta.
- Indicadores de a dos en el celular, botones de 44 px al tacto y campos de 16 px
  para que el iPhone no acerque la pantalla.

## Casos de prueba

- [x] Dos bebidas iguales, una tras otra: quedan 2 en la venta.
- [x] La misma bebida quieta frente a la cámara: queda 1.
- [x] Código que no existe: avisa y no agrega nada.
- [x] Sin cámara, o con `http://`: lo explica y permite usar una foto.
- [x] 320, 390, 768, 844, 1024, 1366 y 1920 px: ninguna pantalla se corta.
- [ ] En un celular real, con envases reales.

## Supuestos

- SUPUESTO: al escanear en Facturas se suma 1 unidad; la cantidad se corrige a mano.

## Fuera de esta entrega

- Imprimir QR propios para productos sin código, como el pan.
