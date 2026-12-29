"use strict";

document.addEventListener("DOMContentLoaded", () => {
    // =====================================================
    // ELEMENTOS
    // =====================================================

    const createModal = document.getElementById("invoice-create-modal");
    const detailModal = document.getElementById("invoice-detail-modal");
    const providersModal = document.getElementById("providers-modal");

    const createForm = document.getElementById("invoice-create-form");

    const taxRateInput = document.getElementById("invoice-tax-rate");

    const previewNet = document.getElementById("preview-net");
    const previewTax = document.getElementById("preview-tax");
    const previewTotal = document.getElementById("preview-total");

    const searchInput = document.getElementById("invoice-search");
    const statusFilter = document.getElementById("invoice-status-filter");

    const rows = Array.from(document.querySelectorAll("[data-invoice-row]"));

    const resultCount = document.getElementById("invoice-result-count");
    const filteredEmpty = document.getElementById("invoice-filtered-empty");

    const lineProductSearch = document.getElementById("line-product-search");
    const lineProductResults = document.getElementById("line-product-results");
    const invoiceLinesBody = document.getElementById("invoice-lines-body");
    const invoiceLinesEmpty = document.getElementById("invoice-lines-empty");
    const lineasJsonInput = document.getElementById("lineas_json");
    const submitButton = document.getElementById("invoice-submit-button");

    const providerSelect = document.getElementById("invoice-provider");
    const numberInput = document.getElementById("invoice-number");
    const duplicateWarning = document.getElementById("invoice-duplicate-warning");
    const linesWarning = document.getElementById("invoice-lines-warning");

    // Los topes los define FacturaService; aquí solo se avisa antes.
    const limites = {
        cantidad: Number(createForm?.dataset.maxCantidad),
        costo_unitario: Number(createForm?.dataset.maxCostoUnitario),
        total: Number(createForm?.dataset.maxTotal),
    };

    // =====================================================
    // CATÁLOGO DE PRODUCTOS (para buscar líneas de la factura)
    // =====================================================

    let catalogoProductos = [];
    try {
        const raw = document.getElementById("productos-catalogo-data")?.textContent ?? "[]";
        catalogoProductos = JSON.parse(raw);
    } catch (error) {
        console.error("No se pudo leer el catálogo de productos:", error);
    }

    // Estado en memoria de las líneas de la factura que se está
    // armando. Cada línea = { producto_id, nombre, cantidad, costo_unitario }.
    // cantidad y costo_unitario guardan lo tecleado; se leen con leerEntero().
    let lineas = [];

    const formatMoney = (amount) => {
        return new Intl.NumberFormat("es-CL", {
            style: "currency",
            currency: "CLP",
            maximumFractionDigits: 0,
        }).format(Number(amount) || 0);
    };

    // =====================================================
    // MODALES
    // =====================================================

    const openModal = (modal) => {
        if (modal && typeof modal.showModal === "function") {
            modal.showModal();
        }
    };

    const closeModal = (modal) => {
        if (modal?.open) {
            modal.close();
        }
    };

    document.querySelectorAll("[data-open-invoice-modal]").forEach((button) => {
        button.addEventListener("click", () => {
            resetearFormularioFactura();
            openModal(createModal);
        });
    });

    document.querySelectorAll("[data-close-invoice-modal]").forEach((button) => {
        button.addEventListener("click", () => {
            closeModal(button.closest("dialog"));
        });
    });

    document.querySelectorAll("[data-open-providers-modal]").forEach((button) => {
        button.addEventListener("click", () => {
            openModal(providersModal);
        });
    });

    document.querySelectorAll("[data-close-providers-modal]").forEach((button) => {
        button.addEventListener("click", () => {
            closeModal(providersModal);
        });
    });

    [createModal, detailModal, providersModal].forEach((modal) => {
        modal?.addEventListener("click", (event) => {
            if (event.target === modal) {
                closeModal(modal);
            }
        });
    });

    // =====================================================
    // BÚSQUEDA/FILTRO DE LA TABLA DE FACTURAS
    // =====================================================

    const normalizeText = (value) => {
        return String(value ?? "")
            .toLocaleLowerCase("es")
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .trim();
    };

    const filterInvoices = () => {
        const search = normalizeText(searchInput?.value);
        const status = statusFilter?.value ?? "";

        let visible = 0;

        rows.forEach((row) => {
            const rowText = normalizeText(row.dataset.searchText);
            const rowStatus = row.dataset.status ?? "";

            const matchesSearch = !search || rowText.includes(search);
            const matchesStatus = !status || rowStatus === status;

            const shouldShow = matchesSearch && matchesStatus;
            row.hidden = !shouldShow;

            if (shouldShow) {
                visible += 1;
            }
        });

        if (resultCount) {
            resultCount.textContent = `${visible} facturas`;
        }

        if (filteredEmpty) {
            filteredEmpty.hidden = visible !== 0;
        }
    };

    searchInput?.addEventListener("input", filterInvoices);
    statusFilter?.addEventListener("change", filterInvoices);

    // =====================================================
    // CONSTRUCTOR DE LÍNEAS (LOTES FIFO)
    // =====================================================

    function resetearFormularioFactura() {
        createForm?.reset();
        limpiarDuplicada();
        lineas = [];
        renderizarLineas();
        if (lineProductSearch) lineProductSearch.value = "";
        ocultarResultadosBusqueda();
    }

    function ocultarResultadosBusqueda() {
        if (lineProductResults) {
            lineProductResults.hidden = true;
            lineProductResults.innerHTML = "";
        }
    }

    function buscarProductos(texto) {
        const query = normalizeText(texto);

        if (!query) return [];

        return catalogoProductos
            .filter((producto) => {
                const nombre = normalizeText(producto.nombre);
                const codigo = normalizeText(producto.codigo_barras);
                return nombre.includes(query) || codigo.includes(query);
            })
            .slice(0, 8);
    }

    function renderizarResultadosBusqueda(resultados) {
        if (!lineProductResults) return;

        if (resultados.length === 0) {
            lineProductResults.innerHTML = `<div class="invoice-lines__result-item"><span>Sin coincidencias</span></div>`;
            lineProductResults.hidden = false;
            return;
        }

        lineProductResults.innerHTML = resultados
            .map(
                (producto) => `
                <div class="invoice-lines__result-item" data-product-id="${producto.id}">
                    <span>${producto.nombre}</span>
                    <small>Stock actual: ${producto.stock}</small>
                </div>
            `
            )
            .join("");

        lineProductResults.hidden = false;

        lineProductResults.querySelectorAll("[data-product-id]").forEach((item) => {
            item.addEventListener("click", () => {
                agregarLinea(Number(item.dataset.productId));
                if (lineProductSearch) lineProductSearch.value = "";
                ocultarResultadosBusqueda();
            });
        });
    }

    lineProductSearch?.addEventListener("input", () => {
        const resultados = buscarProductos(lineProductSearch.value);
        renderizarResultadosBusqueda(resultados);
    });

    document.addEventListener("click", (event) => {
        if (
            lineProductResults &&
            !lineProductResults.contains(event.target) &&
            event.target !== lineProductSearch
        ) {
            ocultarResultadosBusqueda();
        }
    });

    function agregarLinea(productoId) {
        const producto = catalogoProductos.find((p) => p.id === productoId);
        if (!producto) return;

        const yaExiste = lineas.find((linea) => linea.producto_id === productoId);
        if (yaExiste) {
            yaExiste.cantidad = String((leerEntero(yaExiste.cantidad) ?? 0) + 1);
            renderizarLineas();
            return;
        }

        lineas.push({
            producto_id: producto.id,
            nombre: producto.nombre,
            cantidad: "1",
            costo_unitario: String(producto.costo_unitario || 0),
        });

        renderizarLineas();
    }

    function quitarLinea(productoId) {
        lineas = lineas.filter((linea) => linea.producto_id !== productoId);
        renderizarLineas();
    }

    // "1.250" y "1250" valen 1250. "2,5" o "2.5" no son enteros: null.
    function leerEntero(valor) {
        const texto = String(valor ?? "").trim();
        if (!/^(\d+|[1-9]\d{0,2}(\.\d{3})+)$/.test(texto)) return null;
        return Number(texto.replaceAll(".", ""));
    }

    function subtotalLinea(linea) {
        return (leerEntero(linea.cantidad) ?? 0) * (leerEntero(linea.costo_unitario) ?? 0);
    }

    function errorDeCampo(campo, valor) {
        const numero = leerEntero(valor);
        const esCantidad = campo === "cantidad";
        const nombre = esCantidad ? "La cantidad" : "El costo unitario";

        if (numero === null) return `${nombre} debe ser un número entero.`;
        if (esCantidad && numero < 1) return "La cantidad debe ser al menos 1.";

        const maximo = esCantidad ? limites.cantidad : limites.costo_unitario;
        if (numero > maximo) {
            return `${nombre} admite hasta ${maximo.toLocaleString("es-CL")}. Revisa si sobra una cifra.`;
        }
        return "";
    }

    function mostrarAviso(elemento, texto) {
        if (!elemento) return;
        elemento.textContent = texto;
        elemento.hidden = !texto;
    }

    // Marca cada campo malo y muestra el primer problema. Un campo con
    // error impide enviar el formulario.
    function validarLineas() {
        let aviso = "";

        invoiceLinesBody?.querySelectorAll("[data-line-field]").forEach((input) => {
            const error = errorDeCampo(input.dataset.lineField, input.value);
            input.setCustomValidity(error);
            aviso ||= error;
        });

        if (!aviso && calcularTotales().total > limites.total) {
            aviso = `El total supera ${formatMoney(limites.total)}. Revisa cantidades y costos.`;
        }

        mostrarAviso(linesWarning, aviso);
        return aviso;
    }

    function renderizarLineas() {
        if (!invoiceLinesBody) return;

        if (invoiceLinesEmpty) invoiceLinesEmpty.hidden = lineas.length !== 0;

        invoiceLinesBody.innerHTML = lineas
            .map(
                (linea) => `
                <tr data-line-row="${linea.producto_id}">
                    <td data-line-name></td>
                    <td>
                        <input
                            type="text"
                            inputmode="numeric"
                            autocomplete="off"
                            aria-label="Cantidad"
                            data-line-field="cantidad"
                        >
                    </td>
                    <td>
                        <input
                            type="text"
                            inputmode="numeric"
                            autocomplete="off"
                            aria-label="Costo unitario"
                            data-line-field="costo_unitario"
                        >
                    </td>
                    <td data-line-subtotal></td>
                    <td>
                        <button
                            type="button"
                            class="invoice-lines__remove"
                            aria-label="Quitar línea"
                        >
                            ×
                        </button>
                    </td>
                </tr>
            `
            )
            .join("");

        lineas.forEach((linea, indice) => {
            const fila = invoiceLinesBody.rows[indice];
            const subtotal = fila.querySelector("[data-line-subtotal]");

            fila.querySelector("[data-line-name]").textContent = linea.nombre;
            subtotal.textContent = formatMoney(subtotalLinea(linea));

            fila.querySelectorAll("[data-line-field]").forEach((input) => {
                const campo = input.dataset.lineField;
                input.value = linea[campo];

                // Solo se actualiza el subtotal: volver a dibujar la tabla
                // aquí quitaría el foco después de cada cifra.
                input.addEventListener("input", () => {
                    linea[campo] = input.value;
                    subtotal.textContent = formatMoney(subtotalLinea(linea));
                    actualizarTotales();
                });
            });

            fila.querySelector(".invoice-lines__remove").addEventListener("click", () => {
                quitarLinea(linea.producto_id);
            });
        });

        actualizarTotales();
    }

    function calcularTotales() {
        const neto = lineas.reduce((suma, linea) => suma + subtotalLinea(linea), 0);
        const tasa = Number(taxRateInput?.value) || 0;
        const iva = Math.round(neto * (tasa / 100));
        return { neto, iva, total: neto + iva };
    }

    function actualizarTotales() {
        const { neto, iva, total } = calcularTotales();

        if (previewNet) previewNet.textContent = formatMoney(neto);
        if (previewTax) previewTax.textContent = formatMoney(iva);
        if (previewTotal) previewTotal.textContent = formatMoney(total);

        validarLineas();
    }

    taxRateInput?.addEventListener("input", actualizarTotales);

    // =====================================================
    // AVISO DE FACTURA DUPLICADA
    // =====================================================

    let consultaDuplicada = 0;

    function limpiarDuplicada() {
        consultaDuplicada += 1; // descarta respuestas que vengan en camino
        numberInput?.setCustomValidity("");
        mostrarAviso(duplicateWarning, "");
    }

    async function revisarDuplicada() {
        limpiarDuplicada();
        const consulta = consultaDuplicada;
        if (!numberInput?.value.trim()) return;

        // Misma regla que FacturaService.normalizar_numero().
        const numero = numberInput.value.replace(/[\s.]/g, "").replace(/^0+/, "");
        if (!/^\d{1,10}$/.test(numero)) {
            const error = "El número de factura debe tener solo números, hasta 10 cifras.";
            numberInput.setCustomValidity(error);
            mostrarAviso(duplicateWarning, error);
            return;
        }

        if (!providerSelect?.value) return;

        const parametros = new URLSearchParams({
            proveedor_id: providerSelect.value,
            numero_factura: numberInput.value,
        });

        try {
            const respuesta = await fetch(`/facturas/duplicada?${parametros}`);
            if (!respuesta.ok) return;
            const datos = await respuesta.json();
            if (consulta !== consultaDuplicada || !datos.duplicada) return;

            numberInput.setCustomValidity("Esta factura ya está ingresada.");
            mostrarAviso(duplicateWarning, datos.mensaje);
        } catch (error) {
            // Sin aviso previo no pasa nada: el servidor la rechaza al guardar.
            console.error(error);
        }
    }

    numberInput?.addEventListener("input", limpiarDuplicada);
    numberInput?.addEventListener("change", revisarDuplicada);
    providerSelect?.addEventListener("change", revisarDuplicada);

    // =====================================================
    // ENVÍO DEL FORMULARIO
    // =====================================================

    createForm?.addEventListener("submit", async (event) => {
        // Se envía al final con submit(), después de revisar la duplicada:
        // si el servidor rechaza, la página recarga y se pierde lo escrito.
        event.preventDefault();

        if (lineas.length === 0) {
            Avisos.mostrar("Agrega al menos un producto a la factura antes de guardarla.");
            return;
        }

        if (validarLineas() || submitButton?.disabled) return;

        if (submitButton) submitButton.disabled = true;
        await revisarDuplicada();

        if (!createForm.reportValidity()) {
            if (submitButton) submitButton.disabled = false;
            return;
        }

        const payload = lineas.map((linea) => ({
            producto_id: linea.producto_id,
            cantidad: leerEntero(linea.cantidad),
            costo_unitario: leerEntero(linea.costo_unitario),
        }));

        if (lineasJsonInput) {
            lineasJsonInput.value = JSON.stringify(payload);
        }

        if (submitButton) {
            submitButton.textContent = "Guardando...";
        }

        createForm.submit();
    });

    // =====================================================
    // CONFIRMAR ANULACIÓN
    // =====================================================

    document.querySelectorAll("[data-confirm-anular]").forEach((form) => {
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            const confirmado = await Avisos.confirmar({
                titulo: `¿Anular la factura Nº ${form.dataset.number ?? ""}?`,
                texto: "Se descuenta del inventario el stock que había ingresado.",
                boton: "Anular factura",
            });

            if (confirmado !== null) form.submit();
        });
    });

    // =====================================================
    // MODAL DE DETALLE (trae las líneas por fetch)
    // =====================================================

    document.querySelectorAll("[data-view-invoice]").forEach((button) => {
        button.addEventListener("click", async () => {
            const facturaId = button.dataset.id;

            try {
                const respuesta = await fetch(`/facturas/${facturaId}/detalle`);
                if (!respuesta.ok) throw new Error("No se pudo cargar el detalle.");

                const datos = await respuesta.json();

                document.getElementById("detail-invoice-title").textContent =
                    `Factura Nº ${datos.numero_factura}`;
                document.getElementById("detail-provider").textContent = datos.proveedor ?? "—";
                document.getElementById("detail-status").textContent = datos.estado ?? "—";
                document.getElementById("detail-net").textContent = formatMoney(datos.monto_neto);
                document.getElementById("detail-tax").textContent = formatMoney(datos.iva);
                document.getElementById("detail-total").textContent = formatMoney(datos.monto_total);

                const detailLinesBody = document.getElementById("detail-lines-body");
                if (detailLinesBody) {
                    detailLinesBody.innerHTML = (datos.lineas || [])
                        .map(
                            (linea) => `
                            <tr>
                                <td>${linea.producto}</td>
                                <td>${linea.cantidad}</td>
                                <td>${formatMoney(linea.costo_unitario)}</td>
                                <td>${formatMoney(linea.subtotal)}</td>
                                <td>${linea.cantidad_disponible}</td>
                            </tr>
                        `
                        )
                        .join("");
                }

                openModal(detailModal);
            } catch (error) {
                console.error(error);
                Avisos.mostrar("No se pudo cargar el detalle de la factura.", "error");
            }
        });
    });

    // Primer render (formulario siempre parte vacío).
    renderizarLineas();
});
