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
            yaExiste.cantidad += 1;
            renderizarLineas();
            return;
        }

        lineas.push({
            producto_id: producto.id,
            nombre: producto.nombre,
            cantidad: 1,
            costo_unitario: producto.costo_unitario || 0,
        });

        renderizarLineas();
    }

    function quitarLinea(productoId) {
        lineas = lineas.filter((linea) => linea.producto_id !== productoId);
        renderizarLineas();
    }

    function actualizarLinea(productoId, campo, valor) {
        const linea = lineas.find((l) => l.producto_id === productoId);
        if (!linea) return;

        const numero = Number(valor);
        linea[campo] = Number.isFinite(numero) && numero >= 0 ? numero : 0;

        renderizarLineas();
    }

    function renderizarLineas() {
        if (!invoiceLinesBody) return;

        if (lineas.length === 0) {
            invoiceLinesBody.innerHTML = "";
            if (invoiceLinesEmpty) invoiceLinesEmpty.hidden = false;
        } else {
            if (invoiceLinesEmpty) invoiceLinesEmpty.hidden = true;

            invoiceLinesBody.innerHTML = lineas
                .map((linea) => {
                    const subtotal = linea.cantidad * linea.costo_unitario;

                    return `
                        <tr data-line-row="${linea.producto_id}">
                            <td>${linea.nombre}</td>
                            <td>
                                <input
                                    type="number"
                                    min="1"
                                    value="${linea.cantidad}"
                                    data-line-field="cantidad"
                                    data-product-id="${linea.producto_id}"
                                >
                            </td>
                            <td>
                                <input
                                    type="number"
                                    min="0"
                                    value="${linea.costo_unitario}"
                                    data-line-field="costo_unitario"
                                    data-product-id="${linea.producto_id}"
                                >
                            </td>
                            <td>${formatMoney(subtotal)}</td>
                            <td>
                                <button
                                    type="button"
                                    class="invoice-lines__remove"
                                    data-remove-line="${linea.producto_id}"
                                    aria-label="Quitar línea"
                                >
                                    ×
                                </button>
                            </td>
                        </tr>
                    `;
                })
                .join("");

            invoiceLinesBody.querySelectorAll("[data-line-field]").forEach((input) => {
                input.addEventListener("input", () => {
                    actualizarLinea(
                        Number(input.dataset.productId),
                        input.dataset.lineField,
                        input.value
                    );
                });
            });

            invoiceLinesBody.querySelectorAll("[data-remove-line]").forEach((button) => {
                button.addEventListener("click", () => {
                    quitarLinea(Number(button.dataset.removeLine));
                });
            });
        }

        actualizarTotales();
    }

    function actualizarTotales() {
        const neto = lineas.reduce(
            (acumulado, linea) => acumulado + linea.cantidad * linea.costo_unitario,
            0
        );

        const tasa = Number(taxRateInput?.value) || 0;
        const iva = Math.round(neto * (tasa / 100));
        const total = neto + iva;

        if (previewNet) previewNet.textContent = formatMoney(neto);
        if (previewTax) previewTax.textContent = formatMoney(iva);
        if (previewTotal) previewTotal.textContent = formatMoney(total);
    }

    taxRateInput?.addEventListener("input", actualizarTotales);

    // =====================================================
    // ENVÍO DEL FORMULARIO
    // =====================================================

    createForm?.addEventListener("submit", (event) => {
        if (lineas.length === 0) {
            event.preventDefault();
            alert("Agrega al menos un producto a la factura antes de guardarla.");
            return;
        }

        if (!createForm.reportValidity()) {
            event.preventDefault();
            return;
        }

        const payload = lineas.map((linea) => ({
            producto_id: linea.producto_id,
            cantidad: linea.cantidad,
            costo_unitario: linea.costo_unitario,
        }));

        if (lineasJsonInput) {
            lineasJsonInput.value = JSON.stringify(payload);
        }

        if (submitButton) {
            submitButton.disabled = true;
            submitButton.textContent = "Guardando...";
        }
        // No se hace preventDefault: el formulario sigue su envío
        // normal hacia POST /facturas/crear.
    });

    // =====================================================
    // CONFIRMAR ANULACIÓN (reemplaza el alert() de demo)
    // =====================================================

    document.querySelectorAll("[data-confirm-anular]").forEach((form) => {
        form.addEventListener("submit", (event) => {
            const numero = form.dataset.number ?? "";
            const confirmado = window.confirm(
                `¿Anular la factura Nº ${numero}? Esto revierte el stock que había ingresado por sus líneas.`
            );

            if (!confirmado) {
                event.preventDefault();
            }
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
                alert("No se pudo cargar el detalle de la factura.");
            }
        });
    });

    // Primer render (formulario siempre parte vacío).
    renderizarLineas();
});
