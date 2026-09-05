document.addEventListener("DOMContentLoaded", () => {

    // =====================================================
    // ESTADO DEL CARRITO (en memoria, se reinicia al recargar)
    // =====================================================

    const carrito = new Map(); // producto_id -> { producto, cantidad }

    // Último producto que se agregó al carrito (clic o código de
    // barras). Lo usan los atajos de teclado +/- para saber a qué
    // línea aplicar el cambio sin tener que enfocar la fila.
    let ultimoProductoAgregadoId = null;

    const catalogoProductos = new Map();

    document.querySelectorAll("[data-add-product]").forEach((boton) => {
        const card = boton.closest(".caja-product-card");

        if (!card) return;

        catalogoProductos.set(boton.dataset.productId, {
            id: boton.dataset.productId,
            nombre: card.dataset.productName || "",
            codigo: card.dataset.productCode || "",
            precio: Number(card.dataset.productPrice || 0),
            stock: Number(card.dataset.productStock || 0),
        });
    });


    // =====================================================
    // ELEMENTOS
    // =====================================================

    const searchInput = document.querySelector("#buscador-productos");
    const productCards = document.querySelectorAll(".caja-product-card");
    const barcodeInput = document.querySelector("#codigo-barras");

    const cartContainer = document.querySelector("[data-cart-items]");
    const emptyCartMessage = document.querySelector("[data-cart-empty]");

    const summaryNeto = document.querySelector("[data-summary-net]");
    const summaryIva = document.querySelector("[data-summary-tax]");
    const summaryTotal = document.querySelector("[data-summary-total]");
    const chargeButton = document.querySelector(".charge-button");
    const chargeButtonAmount = chargeButton?.querySelector("strong");

    const saleForm = document.querySelector("#formulario-venta");
    const hiddenProductosJson = document.querySelector("#productos_json");
    const hiddenSubtotal = document.querySelector("#subtotal_input");
    const hiddenDescuento = document.querySelector("#descuento_input");
    const hiddenTotal = document.querySelector("#total_input");

    const paymentRadios = document.querySelectorAll(
        "input[name='metodo_pago']"
    );
    const cashPaymentSection = document.querySelector("[data-cash-payment]");
    const montoRecibidoInput = document.querySelector("#monto_recibido");

    const closeModal = document.querySelector("#modal-cierre-caja");
    const openCloseModalButton = document.querySelector(
        "[data-open-close-modal]"
    );
    const closeModalButtons = document.querySelectorAll(
        "[data-close-close-modal]"
    );

    // Confirmado (sección 5.4 de la revisión): 19% para el desglose
    // visual del carrito. El total que se cobra y se guarda no
    // depende de este cálculo, solo el desglose informativo.
    const IVA_PORCENTAJE = 19;


    // =====================================================
    // FORMATO DE MONEDA (CLP)
    // =====================================================

    const formatearMonto = (valor) =>
        "$" + Math.round(valor).toLocaleString("es-CL");


    // =====================================================
    // BÚSQUEDA DE PRODUCTOS
    // =====================================================

    if (searchInput) {
        searchInput.addEventListener("input", () => {
            const valor = searchInput.value.trim().toLowerCase();

            productCards.forEach((card) => {
                const nombre = card.dataset.productName || "";
                const codigo = card.dataset.productCode || "";

                card.hidden = !(
                    nombre.toLowerCase().includes(valor) ||
                    codigo.toLowerCase().includes(valor)
                );
            });
        });
    }


    // =====================================================
    // CARRITO: agregar / quitar / cambiar cantidad
    // =====================================================

    function agregarProducto(productoId, cantidad = 1) {
        const producto = catalogoProductos.get(String(productoId));

        if (!producto) {
            console.warn("Producto no encontrado en el catálogo:", productoId);
            return;
        }

        const existente = carrito.get(producto.id);
        const cantidadActual = existente ? existente.cantidad : 0;
        const nuevaCantidad = cantidadActual + cantidad;

        if (nuevaCantidad > producto.stock) {
            alert(
                `Solo hay ${producto.stock} unidades disponibles de ` +
                    `"${producto.nombre}".`
            );
            return;
        }

        carrito.set(producto.id, { producto, cantidad: nuevaCantidad });
        ultimoProductoAgregadoId = producto.id;
        renderizarCarrito();
    }

    function cambiarCantidad(productoId, delta) {
        const item = carrito.get(String(productoId));

        if (!item) return;

        const nuevaCantidad = item.cantidad + delta;

        if (nuevaCantidad <= 0) {
            carrito.delete(String(productoId));
        } else if (nuevaCantidad > item.producto.stock) {
            alert(`Solo hay ${item.producto.stock} unidades disponibles.`);
            return;
        } else {
            item.cantidad = nuevaCantidad;
        }

        renderizarCarrito();
    }

    function quitarProducto(productoId) {
        carrito.delete(String(productoId));
        renderizarCarrito();
    }

    document.querySelectorAll("[data-add-product]").forEach((boton) => {
        boton.addEventListener("click", () => {
            agregarProducto(boton.dataset.productId, 1);
        });
    });


    // =====================================================
    // ATAJO DE TECLADO: +/- ajustan la cantidad del último
    // producto agregado al carrito (además de los botones +/−
    // de cada fila, que siguen funcionando igual).
    // =====================================================
    //
    // Se ignora mientras el foco está en un campo de dinero
    // (monto_recibido, monto_inicial, monto_cierre) para no
    // interferir si el cajero está escribiendo un valor ahí.

    const CAMPOS_DINERO_IDS = ["monto_recibido", "monto_inicial", "monto_cierre"];

    document.addEventListener("keydown", (evento) => {
        if (evento.key !== "+" && evento.key !== "-") return;

        const idCampoActivo = document.activeElement?.id || "";

        if (CAMPOS_DINERO_IDS.includes(idCampoActivo)) return;

        if (!ultimoProductoAgregadoId) return;
        if (!carrito.has(String(ultimoProductoAgregadoId))) return;

        evento.preventDefault();
        cambiarCantidad(ultimoProductoAgregadoId, evento.key === "+" ? 1 : -1);
    });


    // =====================================================
    // LECTOR DE CÓDIGO DE BARRAS
    // =====================================================
    //
    // La mayoría de los lectores USB actúan como teclado: escriben el
    // código y luego un Enter. Este listener detecta ese Enter, busca
    // el producto en el catálogo ya cargado en la página (sin
    // necesidad de otra consulta al backend) y lo agrega al carrito.
    // El cursor vuelve automáticamente al campo para el siguiente
    // escaneo, tal como pide la sección 6 del roadmap.

    function buscarPorCodigoBarras(codigo) {
        for (const producto of catalogoProductos.values()) {
            if (producto.codigo && producto.codigo === codigo) {
                return producto;
            }
        }
        return null;
    }

    if (barcodeInput) {
        barcodeInput.addEventListener("keydown", (evento) => {
            if (evento.key !== "Enter") return;

            evento.preventDefault();

            const codigo = barcodeInput.value.trim();
            barcodeInput.value = "";

            if (!codigo) return;

            const producto = buscarPorCodigoBarras(codigo);

            if (!producto) {
                alert(`No se encontró ningún producto con el código ${codigo}.`);
            } else {
                agregarProducto(producto.id, 1);
            }

            barcodeInput.focus();
        });

        // Mantiene el foco en el campo de escaneo mientras se está
        // vendiendo, tal como recomienda el roadmap.
        barcodeInput.focus();
    }


    // =====================================================
    // RENDER DEL CARRITO Y TOTALES
    // =====================================================

    function calcularTotales() {
        let subtotal = 0;

        carrito.forEach(({ producto, cantidad }) => {
            subtotal += producto.precio * cantidad;
        });

        // El neto/IVA que se muestra aquí es solo referencial para el
        // cajero: el total real siempre se recalcula en el servidor
        // (VentaService.crear_venta), que es la fuente de verdad.
        const neto = Math.round(subtotal / (1 + IVA_PORCENTAJE / 100));
        const iva = subtotal - neto;

        return { subtotal, neto, iva, total: subtotal };
    }

    function renderizarCarrito() {
        if (!cartContainer) return;

        cartContainer.innerHTML = "";

        if (carrito.size === 0) {
            if (emptyCartMessage) emptyCartMessage.hidden = false;
            if (chargeButton) chargeButton.disabled = true;
        } else {
            if (emptyCartMessage) emptyCartMessage.hidden = true;
            if (chargeButton) chargeButton.disabled = false;
        }

        carrito.forEach(({ producto, cantidad }) => {
            const fila = document.createElement("div");
            fila.className = "cart-item";

            fila.innerHTML = `
                <div class="cart-item__info">
                    <strong>${producto.nombre}</strong>
                    <span>${formatearMonto(producto.precio)} c/u</span>
                </div>
                <div class="quantity-control">
                    <button type="button" data-decrease-item="${producto.id}">−</button>
                    <span>${cantidad}</span>
                    <button type="button" data-increase-item="${producto.id}">+</button>
                </div>
                <strong>${formatearMonto(producto.precio * cantidad)}</strong>
                <button type="button" data-remove-item="${producto.id}" aria-label="Quitar">×</button>
            `;

            cartContainer.appendChild(fila);
        });

        cartContainer.querySelectorAll("[data-increase-item]").forEach((b) => {
            b.addEventListener("click", () =>
                cambiarCantidad(b.dataset.increaseItem, 1)
            );
        });
        cartContainer.querySelectorAll("[data-decrease-item]").forEach((b) => {
            b.addEventListener("click", () =>
                cambiarCantidad(b.dataset.decreaseItem, -1)
            );
        });
        cartContainer.querySelectorAll("[data-remove-item]").forEach((b) => {
            b.addEventListener("click", () =>
                quitarProducto(b.dataset.removeItem)
            );
        });

        const totales = calcularTotales();

        if (summaryNeto) summaryNeto.textContent = formatearMonto(totales.neto);
        if (summaryIva) summaryIva.textContent = formatearMonto(totales.iva);
        if (summaryTotal) summaryTotal.textContent = formatearMonto(totales.total);
        if (chargeButtonAmount) {
            chargeButtonAmount.textContent = formatearMonto(totales.total);
        }
    }


    // =====================================================
    // MÉTODO DE PAGO (radios, no un <select>)
    // =====================================================

    if (paymentRadios.length && cashPaymentSection) {
        paymentRadios.forEach((radio) => {
            radio.addEventListener("change", () => {
                if (radio.checked) {
                    cashPaymentSection.hidden = radio.value !== "efectivo";

                    if (montoRecibidoInput) {
                        montoRecibidoInput.required = radio.value === "efectivo";
                    }
                }
            });
        });
    }


    // =====================================================
    // ENVÍO DEL FORMULARIO: se completan los campos ocultos
    // justo antes de mandar el POST a /caja/ventas
    // =====================================================

    if (saleForm) {
        saleForm.addEventListener("submit", (evento) => {
            if (carrito.size === 0) {
                evento.preventDefault();
                alert("Agrega al menos un producto antes de cobrar.");
                return;
            }

            const items = Array.from(carrito.values()).map(
                ({ producto, cantidad }) => ({
                    producto_id: Number(producto.id),
                    cantidad,
                })
            );

            const totales = calcularTotales();

            if (hiddenProductosJson) {
                hiddenProductosJson.value = JSON.stringify(items);
            }
            if (hiddenSubtotal) hiddenSubtotal.value = totales.subtotal;
            if (hiddenDescuento && !hiddenDescuento.value) {
                hiddenDescuento.value = 0;
            }
            if (hiddenTotal) hiddenTotal.value = totales.total;
        });
    }


    // =====================================================
    // MODAL DE CIERRE
    // =====================================================

    if (openCloseModalButton && closeModal) {
        openCloseModalButton.addEventListener("click", () => {
            closeModal.showModal();
        });
    }

    closeModalButtons.forEach((boton) => {
        boton.addEventListener("click", () => {
            closeModal?.close();
        });
    });


    // =====================================================
    // ANULAR VENTA (si la vista agrega un botón por venta en un
    // futuro historial, reutiliza este helper — hoy no hay ninguna
    // pantalla de historial, así que no se dispara automáticamente)
    // =====================================================

    document.querySelectorAll("[data-anular-venta]").forEach((boton) => {
        boton.addEventListener("click", () => {
            const ventaId = boton.dataset.anularVenta;
            const motivo = prompt("Motivo de la anulación (opcional):", "");

            if (motivo === null) return; // canceló el prompt

            const form = document.createElement("form");
            form.method = "post";
            form.action = `/caja/ventas/${ventaId}/anular`;

            const input = document.createElement("input");
            input.type = "hidden";
            input.name = "motivo";
            input.value = motivo;

            form.appendChild(input);
            document.body.appendChild(form);
            form.submit();
        });
    });


    // =====================================================
    // CALCULADORA RÁPIDA (para contar efectivo: apertura,
    // vuelto y cierre de caja)
    // =====================================================
    //
    // Cualquier input con [data-calc-target] recibe un botón "🧮" al
    // lado. Al hacer clic, abre un teclado numérico simple; el
    // resultado se escribe directamente en el input.

    function crearCalculadora() {
        const overlay = document.createElement("div");
        overlay.className = "calc-overlay";
        overlay.hidden = true;

        overlay.innerHTML = `
            <div class="calc-box">
                <div class="calc-display" data-calc-display>0</div>
                <div class="calc-grid">
                    <button type="button" data-calc-key="7">7</button>
                    <button type="button" data-calc-key="8">8</button>
                    <button type="button" data-calc-key="9">9</button>
                    <button type="button" data-calc-key="/">÷</button>
                    <button type="button" data-calc-key="4">4</button>
                    <button type="button" data-calc-key="5">5</button>
                    <button type="button" data-calc-key="6">6</button>
                    <button type="button" data-calc-key="*">×</button>
                    <button type="button" data-calc-key="1">1</button>
                    <button type="button" data-calc-key="2">2</button>
                    <button type="button" data-calc-key="3">3</button>
                    <button type="button" data-calc-key="-">−</button>
                    <button type="button" data-calc-key="0">0</button>
                    <button type="button" data-calc-clear>C</button>
                    <button type="button" data-calc-key="+">+</button>
                    <button type="button" data-calc-key="=" data-calc-equals>=</button>
                </div>
                <div class="calc-actions">
                    <button type="button" class="button button--secondary" data-calc-cancel>
                        Cancelar
                    </button>
                    <button type="button" class="button button--primary" data-calc-apply>
                        Usar este valor
                    </button>
                </div>
            </div>
        `;

        document.body.appendChild(overlay);

        const display = overlay.querySelector("[data-calc-display]");
        let expresion = "";
        let targetInput = null;

        function actualizarDisplay() {
            display.textContent = expresion || "0";
        }

        overlay.querySelectorAll("[data-calc-key]").forEach((tecla) => {
            tecla.addEventListener("click", () => {
                expresion += tecla.dataset.calcKey;
                actualizarDisplay();
            });
        });

        overlay.querySelector("[data-calc-clear]").addEventListener("click", () => {
            expresion = "";
            actualizarDisplay();
        });

        overlay.querySelector("[data-calc-cancel]").addEventListener("click", () => {
            overlay.hidden = true;
            expresion = "";
        });

        overlay.querySelector("[data-calc-apply]").addEventListener("click", () => {
            let resultado = 0;

            // Solo dígitos y operadores básicos: no se evalúa texto
            // arbitrario del usuario.
            if (/^[0-9+\-*/.]*$/.test(expresion) && expresion.length) {
                try {
                    // eslint-disable-next-line no-new-func
                    resultado = Function(`"use strict"; return (${expresion})`)();
                } catch {
                    resultado = 0;
                }
            }

            if (targetInput) {
                targetInput.value = Math.round(Number(resultado) || 0);
                targetInput.dispatchEvent(new Event("input", { bubbles: true }));
            }

            overlay.hidden = true;
            expresion = "";
        });

        return {
            abrir(input) {
                targetInput = input;
                expresion = "";
                actualizarDisplay();
                overlay.hidden = false;
            },
        };
    }

    const calculadora = crearCalculadora();

    document.querySelectorAll("[data-calc-target]").forEach((input) => {
        const boton = document.createElement("button");
        boton.type = "button";
        boton.className = "calc-trigger";
        boton.setAttribute("aria-label", "Abrir calculadora");
        boton.textContent = "🧮";

        input.insertAdjacentElement("afterend", boton);

        boton.addEventListener("click", () => calculadora.abrir(input));
    });


    // Primer render (por si el carrito llegara con datos precargados
    // en el futuro).
    renderizarCarrito();
});
