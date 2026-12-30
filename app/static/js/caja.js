document.addEventListener("DOMContentLoaded", () => {

    // =====================================================
    // ESTADO DEL CARRITO (se guarda en la pestaña: ver VENTA EN CURSO)
    // =====================================================

    const carrito = new Map(); // producto_id -> { producto, cantidad }

    // Último producto que se agregó al carrito (clic o código de
    // barras). Lo usan los atajos de teclado +/- para saber a qué
    // línea aplicar el cambio sin tener que enfocar la fila.
    let ultimoProductoAgregadoId = null;

    const VENTA_EN_CURSO = "mabri.venta";
    let claveCobro = nuevaClave();
    let recuperando = true; // hasta saber si quedó una venta a medias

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
    const summaryRedondeo = document.querySelector("[data-summary-rounding]");
    const summaryTotal = document.querySelector("[data-summary-total]");
    const chargeButton = document.querySelector(".charge-button");
    const chargeButtonAmount = chargeButton?.querySelector("strong");

    const saleForm = document.querySelector("#formulario-venta");
    const hiddenProductosJson = document.querySelector("#productos_json");
    const hiddenClave = document.querySelector("#clave_cobro");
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

    // Devuelve por qué no se pudo agregar, o null si quedó en la venta.
    function agregarProducto(productoId, cantidad = 1) {
        const producto = catalogoProductos.get(String(productoId));

        if (!producto) return "Ese producto ya no está en el catálogo.";

        const existente = carrito.get(producto.id);
        const cantidadActual = existente ? existente.cantidad : 0;
        const nuevaCantidad = cantidadActual + cantidad;

        if (nuevaCantidad > producto.stock) {
            return producto.stock > 0
                ? `Solo hay ${producto.stock} unidades disponibles de "${producto.nombre}".`
                : `"${producto.nombre}" no tiene stock.`;
        }

        carrito.set(producto.id, { producto, cantidad: nuevaCantidad });
        ultimoProductoAgregadoId = producto.id;
        renderizarCarrito();
        return null;
    }

    function agregarOAvisar(productoId) {
        const problema = agregarProducto(productoId);
        if (problema) Avisos.mostrar(problema);
    }

    function cambiarCantidad(productoId, delta) {
        const item = carrito.get(String(productoId));

        if (!item) return;

        const nuevaCantidad = item.cantidad + delta;

        if (nuevaCantidad <= 0) {
            carrito.delete(String(productoId));
        } else if (nuevaCantidad > item.producto.stock) {
            Avisos.mostrar(`Solo hay ${item.producto.stock} unidades disponibles.`);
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
            agregarOAvisar(boton.dataset.productId);
        });
    });


    // =====================================================
    // ATAJO DE TECLADO: +/- ajustan la cantidad del último
    // producto agregado al carrito (además de los botones +/−
    // de cada fila, que siguen funcionando igual).
    // =====================================================
    //
    // Solo funciona desde el lector de códigos o sin ningún campo activo:
    // si el cajero está escribiendo un monto o un motivo, no interfiere.

    document.addEventListener("keydown", (evento) => {
        if (evento.key !== "+" && evento.key !== "-") return;

        const activo = document.activeElement;

        if (activo !== barcodeInput && activo?.matches("input:not([type='radio']), textarea, select")) return;
        if (document.querySelector("dialog[open]")) return;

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
        const buscado = Escaner.normalizar(codigo);

        for (const producto of catalogoProductos.values()) {
            if (producto.codigo && Escaner.normalizar(producto.codigo) === buscado) {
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
                Avisos.mostrar(`No se encontró ningún producto con el código ${codigo}.`);
            } else {
                agregarOAvisar(producto.id);
            }

            barcodeInput.focus();
        });

        // Mantiene el foco en el campo de escaneo mientras se está
        // vendiendo, tal como recomienda el roadmap.
        barcodeInput.focus();
    }

    // La cámara del celular o la webcam: un producto tras otro.
    document.querySelector("#escanear-venta")?.addEventListener("click", () => {
        Escaner.abrir({
            titulo: "Escanear productos",
            continuo: true,
            alLeer(codigo) {
                const producto = buscarPorCodigoBarras(codigo);
                if (!producto) {
                    return { ok: false, texto: `Ningún producto tiene el código ${codigo}.` };
                }

                const problema = agregarProducto(producto.id);
                if (problema) return { ok: false, texto: problema };

                const { cantidad } = carrito.get(producto.id);
                return {
                    ok: true,
                    texto: `${producto.nombre}: ${cantidad} en la venta. ` +
                        `Total ${formatearMonto(calcularTotales().total)}.`,
                };
            },
        });
    });


    // =====================================================
    // RENDER DEL CARRITO Y TOTALES
    // =====================================================

    function metodoElegido() {
        return document.querySelector("input[name='metodo_pago']:checked")?.value;
    }

    // Misma cuenta que redondear_efectivo() en venta_service.py: el efectivo
    // termina en 0. De 1 a 5 baja y de 6 a 9 sube.
    function redondearEfectivo(total) {
        const resto = total % 10;
        return total - resto + (resto > 5 ? 10 : 0);
    }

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

        const total = metodoElegido() === "efectivo" ? redondearEfectivo(subtotal) : subtotal;

        return { subtotal, neto, iva, redondeo: total - subtotal, total };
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
                    <strong data-item-name></strong>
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

            fila.querySelector("[data-item-name]").textContent = producto.nombre;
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

        mostrarTotales();
        guardarVenta();
    }

    function mostrarTotales() {
        const totales = calcularTotales();

        if (summaryRedondeo) {
            summaryRedondeo.hidden = totales.redondeo === 0;
            summaryRedondeo.querySelector("strong").textContent =
                `${totales.redondeo > 0 ? "+" : "−"}${formatearMonto(Math.abs(totales.redondeo))}`;
        }
        if (summaryNeto) summaryNeto.textContent = formatearMonto(totales.neto);
        if (summaryIva) summaryIva.textContent = formatearMonto(totales.iva);
        if (summaryTotal) summaryTotal.textContent = formatearMonto(totales.total);
        if (chargeButtonAmount) {
            chargeButtonAmount.textContent = formatearMonto(totales.total);
        }

        actualizarVuelto();
        actualizarBarraVenta(totales.total);
    }

    // Barra de abajo en celular y tableta: cuánto va, mientras la venta no se ve.
    const barraVenta = document.querySelector("[data-barra-venta]");
    const panelVenta = document.querySelector("#venta-actual");
    let ventaALaVista = false;

    function actualizarBarraVenta(total) {
        if (!barraVenta) return;
        const unidades = [...carrito.values()].reduce((suma, item) => suma + item.cantidad, 0);

        barraVenta.hidden = unidades === 0 || ventaALaVista;
        barraVenta.querySelector("[data-barra-cantidad]").textContent =
            unidades === 1 ? "1 producto" : `${unidades} productos`;
        barraVenta.querySelector("[data-barra-total]").textContent = formatearMonto(total);
    }

    if (barraVenta && panelVenta) {
        new IntersectionObserver(([entrada]) => {
            ventaALaVista = entrada.isIntersecting;
            actualizarBarraVenta(calcularTotales().total);
        }).observe(panelVenta);
    }

    // Vuelto en vivo. En rojo si lo recibido todavía no alcanza.
    function actualizarVuelto() {
        const vuelto = document.querySelector("#monto-vuelto");
        if (!vuelto || !montoRecibidoInput) return;

        const { total } = calcularTotales();
        const recibido = montoRecibidoInput.value;
        const diferencia = Number(recibido) - total;
        const falta = recibido !== "" && diferencia < 0;

        vuelto.textContent = recibido === "" || total === 0
            ? "$0"
            : falta ? `Faltan ${formatearMonto(-diferencia)}` : formatearMonto(diferencia);
        vuelto.classList.toggle("is-short", falta);
    }

    montoRecibidoInput?.addEventListener("input", actualizarVuelto);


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
                    mostrarTotales(); // solo el efectivo se redondea
                }
            });
        });
    }


    // =====================================================
    // ENVÍO DEL FORMULARIO: se completan los campos ocultos
    // justo antes de mandar el POST a /caja/ventas
    // =====================================================

    function revisarPago() {
        const metodo = document.querySelector("input[name='metodo_pago']:checked");
        if (!metodo) return "Elige el método de pago.";
        if (metodo.value !== "efectivo") {
            // Lo escrito antes de cambiar de método no se envía.
            montoRecibidoInput.value = "";
            return null;
        }

        const { total } = calcularTotales();
        const recibido = Number(montoRecibidoInput.value);
        const invalido = montoRecibidoInput.value === "" || !Number.isInteger(recibido);

        if (invalido || recibido < total || recibido > Number(saleForm.dataset.maxMonto)) {
            montoRecibidoInput.focus();
        }
        if (invalido) return "Escribe cuánto dinero recibiste, en pesos enteros.";
        if (recibido < total) {
            return `Faltan ${formatearMonto(total - recibido)} para completar el pago.`;
        }
        if (recibido > Number(saleForm.dataset.maxMonto)) {
            return "El monto recibido es demasiado alto. Revísalo.";
        }
        return null;
    }

    // El vuelto sale de lo que ya había en el cajón, no del billete recibido.
    // Devuelve el texto de la pregunta, o null si alcanza.
    function avisoDeVuelto() {
        if (metodoElegido() !== "efectivo") return null;
        const vuelto = Number(montoRecibidoInput.value) - calcularTotales().total;
        const enCaja = Number(saleForm.dataset.efectivo);
        if (vuelto <= enCaja) return null;
        return `Hay que dar ${formatearMonto(vuelto)} y en la caja hay ${formatearMonto(enCaja)}. ` +
            "Pide un billete más chico o consigue sencillo antes de cobrar.";
    }

    let vueltoAceptado = false;

    if (saleForm) {
        saleForm.addEventListener("submit", async (evento) => {
            if (carrito.size === 0) {
                evento.preventDefault();
                Avisos.mostrar("Agrega al menos un producto antes de cobrar.");
                return;
            }

            const problema = revisarPago();
            if (problema) {
                evento.preventDefault();
                Avisos.mostrar(problema);
                return;
            }

            const sinVuelto = vueltoAceptado ? null : avisoDeVuelto();
            vueltoAceptado = false;
            if (sinVuelto) {
                evento.preventDefault();
                const acepta = await Avisos.confirmar({
                    titulo: "No alcanza el efectivo para el vuelto",
                    texto: sinVuelto,
                    boton: "Cobrar igual",
                    peligro: false,
                });
                if (acepta === null) return;
                vueltoAceptado = true;
                saleForm.requestSubmit();
                return;
            }

            // Un doble clic no debe cobrar dos veces.
            if (chargeButton) chargeButton.disabled = true;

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
            if (hiddenTotal) hiddenTotal.value = totales.total;
            hiddenClave.value = claveCobro;
            guardarVenta(true);
        });
    }


    // =====================================================
    // VENTA EN CURSO: sobrevive a un rechazo, a una sesión vencida
    // y a un corte de internet
    // =====================================================
    //
    // Cada cobro lleva una clave. Si se corta la conexión, la pantalla
    // pregunta al servidor si ese cobro quedó guardado; y si se envía de
    // nuevo con la misma clave, el servidor no lo guarda dos veces.

    function nuevaClave() {
        // randomUUID() solo existe con HTTPS; esto funciona siempre.
        return Array.from(crypto.getRandomValues(new Uint8Array(16)),
            (n) => n.toString(16).padStart(2, "0")).join("");
    }

    function guardarVenta(enviada = false) {
        if (!saleForm || recuperando) return;
        if (carrito.size === 0) {
            sessionStorage.removeItem(VENTA_EN_CURSO);
            return;
        }
        sessionStorage.setItem(VENTA_EN_CURSO, JSON.stringify({
            turno: saleForm.dataset.turno,
            clave: claveCobro,
            enviada,
            items: Array.from(carrito.values(), ({ producto, cantidad }) => [producto.id, cantidad]),
            metodo: metodoElegido(),
            recibido: montoRecibidoInput?.value,
            cliente: document.querySelector("#cliente_id")?.value,
        }));
    }

    function reponerCarrito(venta) {
        const cambios = [];
        venta.items.forEach(([id, cantidad]) => {
            const producto = catalogoProductos.get(String(id));
            const queda = Math.min(cantidad, Math.max(producto?.stock ?? 0, 0));
            if (queda > 0) carrito.set(producto.id, { producto, cantidad: queda });
            if (queda < cantidad) {
                cambios.push(producto ? `de ${producto.nombre} quedan ${queda}` : "un producto ya no está a la venta");
            }
        });

        const metodo = [...paymentRadios].find((radio) => radio.value === venta.metodo);
        if (metodo) {
            metodo.checked = true;
            metodo.dispatchEvent(new Event("change"));
        }
        if (montoRecibidoInput) montoRecibidoInput.value = venta.recibido || "";
        const cliente = document.querySelector("#cliente_id");
        if (cliente && venta.cliente) cliente.value = venta.cliente;

        if (cambios.length) Avisos.mostrar(`Ajusté el carrito: ${cambios.join(", ")}.`);
    }

    async function recuperarVenta() {
        const url = new URL(location.href);
        const cobrada = url.searchParams.get("cobro");
        url.searchParams.delete("cobro");
        history.replaceState(null, "", url);

        const venta = JSON.parse(sessionStorage.getItem(VENTA_EN_CURSO) || "null");
        if (!venta || venta.clave === cobrada) return;

        if (venta.enviada) {
            const respuesta = await fetch(`/caja/cobros/${venta.clave}`, {
                headers: { Accept: "application/json" },
            }).catch(() => null);
            const cobro = respuesta?.ok ? await respuesta.json() : null;
            if (cobro?.registrada) {
                Avisos.mostrar(`El cobro anterior sí quedó guardado. ${cobro.mensaje}`, "exito");
                return;
            }
        }

        // Otro turno u otra persona empieza con el carrito vacío.
        if (venta.turno !== saleForm.dataset.turno) return;
        claveCobro = venta.clave;
        reponerCarrito(venta);
    }

    // Al volver atrás, el navegador puede mostrar la página como quedó al cobrar.
    window.addEventListener("pageshow", (evento) => {
        if (evento.persisted) location.reload();
    });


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

    // Diferencia en vivo: si no cuadra, el motivo pasa a ser obligatorio.
    const contado = document.querySelector("#monto_cierre");
    const cajaDiferencia = document.querySelector("[data-diferencia]");
    const motivoDiferencia = document.querySelector("#observacion");

    contado?.addEventListener("input", () => {
        const vacio = contado.value === "";
        const diferencia = Number(contado.value) - Number(contado.dataset.esperado);

        cajaDiferencia.hidden = vacio;
        cajaDiferencia.classList.toggle("is-negative", diferencia < 0);
        cajaDiferencia.classList.toggle("is-positive", diferencia === 0);
        cajaDiferencia.querySelector("strong").textContent =
            diferencia === 0 ? "La caja cuadra"
                : `${diferencia < 0 ? "Faltan" : "Sobran"} ${formatearMonto(Math.abs(diferencia))}`;

        motivoDiferencia.required = !vacio && diferencia !== 0;
        document.querySelector("[data-motivo-obligatorio]").hidden =
            !motivoDiferencia.required;
    });


    // =====================================================
    // APERTURA: avisa si no parte con lo que dejó el último cierre
    // =====================================================

    const formApertura = document.querySelector(".opening-form[data-ultimo-cierre]");
    let aperturaAceptada = false;

    formApertura?.addEventListener("submit", async (evento) => {
        const inicial = Number(formApertura.elements.monto_inicial.value);
        const cierre = Number(formApertura.dataset.ultimoCierre);
        if (aperturaAceptada || inicial === cierre) return;

        evento.preventDefault();
        const acepta = await Avisos.confirmar({
            titulo: `${inicial < cierre ? "Faltan" : "Hay"} ${formatearMonto(Math.abs(inicial - cierre))}` +
                `${inicial < cierre ? "" : " de más"} respecto al último cierre`,
            texto: `El último cierre dejó ${formatearMonto(cierre)} y vas a abrir con ` +
                `${formatearMonto(inicial)}. Si contaste bien, ábrela: el dueño verá el aviso.`,
            boton: "Abrir igual",
            peligro: false,
        });
        if (acepta === null) return;
        aperturaAceptada = true;
        formApertura.requestSubmit();
    });


    // =====================================================
    // RETIROS E INGRESOS
    // =====================================================

    const modalMovimiento = document.querySelector("#modal-movimiento");

    document.querySelector("[data-abrir-movimiento]")?.addEventListener("click", () => {
        modalMovimiento.showModal();
        document.querySelector("#movimiento-monto").focus();
    });

    document.querySelectorAll("[data-cerrar-movimiento]").forEach((boton) => {
        boton.addEventListener("click", () => modalMovimiento.close());
    });

    modalMovimiento?.querySelectorAll("input[name='tipo']").forEach((radio) => {
        radio.addEventListener("change", () => {
            const select = document.querySelector("#movimiento-categoria");
            const opciones = [...select.options];

            opciones.forEach((opcion) => {
                opcion.hidden = opcion.disabled = opcion.dataset.tipo !== radio.value;
            });
            opciones.find((opcion) => !opcion.disabled).selected = true;
        });
    });

    // CajaService compara igual: mismo tipo, monto y descripción en el turno.
    const igualar = (texto) => texto.trim().replace(/\s+/g, " ").toLowerCase();

    modalMovimiento?.querySelector("form").addEventListener("submit", async (evento) => {
        const form = evento.currentTarget;
        const monto = document.querySelector("#movimiento-monto");
        const disponible = Number(monto.dataset.disponible);
        const esRetiro = modalMovimiento.querySelector("input[value='RETIRO']").checked;

        if (esRetiro && Number(monto.value) > disponible) {
            evento.preventDefault();
            Avisos.mostrar(`Solo hay ${formatearMonto(disponible)} en efectivo en la caja.`);
            monto.focus();
            return;
        }

        if (form.elements.repetir.value === "true") return;
        const tipo = esRetiro ? "RETIRO" : "INGRESO";
        const igual = [...document.querySelectorAll("[data-movimiento]")].find((otro) =>
            otro.dataset.movimiento === tipo &&
            otro.dataset.monto === String(Number(monto.value)) &&
            igualar(otro.dataset.descripcion) === igualar(form.elements.descripcion.value)
        );
        if (!igual) return;

        evento.preventDefault();
        const acepta = await Avisos.confirmar({
            titulo: `¿Registrar otro ${tipo.toLowerCase()} igual?`,
            texto: `A las ${igual.dataset.hora} ya se registró ${formatearMonto(Number(monto.value))}: ` +
                `${igual.dataset.descripcion}.`,
            boton: "Sí, es otro",
            peligro: false,
        });
        if (acepta === null) return;
        form.elements.repetir.value = "true";
        form.requestSubmit();
    });

    // Un segundo clic no debe registrar el movimiento o el cierre dos veces.
    document.querySelectorAll("dialog.modal form").forEach((form) => {
        form.addEventListener("submit", (evento) => {
            if (evento.defaultPrevented) return;
            form.querySelector("button[type='submit']").disabled = true;
        });
    });


    // =====================================================
    // ANULAR VENTA (desde el historial del turno)
    // =====================================================

    document.querySelectorAll("[data-anular-venta]").forEach((boton) => {
        boton.addEventListener("click", async () => {
            const ventaId = boton.dataset.anularVenta;
            const motivo = await Avisos.confirmar({
                titulo: `¿Anular la boleta N° ${boton.dataset.boleta}?`,
                texto:
                    "Los productos vuelven al inventario" +
                    (boton.dataset.metodo === "efectivo"
                        ? ` y salen ${boton.dataset.total} en efectivo de la caja.`
                        : `. Recuerda devolver ${boton.dataset.total} por el mismo medio de pago.`),
                boton: "Anular venta",
                campo: "Motivo",
                obligatorio: true,
            });

            if (motivo === null) return; // canceló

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
                // Dentro de una ventana abierta, para que no quede tapada.
                (input.closest("dialog") || document.body).append(overlay);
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


    // Primer render, con la venta que haya quedado a medias.
    if (saleForm) {
        recuperarVenta().finally(() => {
            recuperando = false;
            renderizarCarrito();
        });
    }
});
