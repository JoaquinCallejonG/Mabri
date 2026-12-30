"use strict";


document.addEventListener("DOMContentLoaded", () => {
    const createModal = document.getElementById("create-product-modal");
    const editModal = document.getElementById("edit-product-modal");
    const deleteModal = document.getElementById("delete-product-modal");

    const searchInput = document.getElementById("products-search");
    const categoryFilter = document.getElementById(
        "products-category-filter"
    );
    const stockFilter = document.getElementById(
        "products-stock-filter"
    );

    const productCards = Array.from(
        document.querySelectorAll("[data-product-card]")
    );

    const resultCount = document.getElementById(
        "products-result-count"
    );

    const filteredEmpty = document.getElementById(
        "products-filtered-empty"
    );


    // =====================================================
    // CALCULO EN VIVO DEL PRECIO (costo + % ganancia)
    // =====================================================

    const createCost = document.getElementById("create-cost");
    const createMargin = document.getElementById("create-margin");
    const createPreview = document.getElementById(
        "create-price-preview"
    );

    const editCost = document.getElementById("edit-cost");
    const editMargin = document.getElementById("edit-margin");
    const editPreview = document.getElementById(
        "edit-price-preview"
    );

    const actualizarPrecioPreview = (
        costInput,
        marginInput,
        previewInput
    ) => {
        if (!costInput || !marginInput || !previewInput) {
            return;
        }

        const costo = Number(costInput.value) || 0;
        const margen = Number(marginInput.value) || 0;
        const precio = Math.round(costo * (1 + margen / 100));

        previewInput.value = precio.toLocaleString("es-CL");
    };

    [createCost, createMargin].forEach((input) => {
        input?.addEventListener("input", () => {
            actualizarPrecioPreview(
                createCost,
                createMargin,
                createPreview
            );
        });
    });

    [editCost, editMargin].forEach((input) => {
        input?.addEventListener("input", () => {
            actualizarPrecioPreview(editCost, editMargin, editPreview);
        });
    });


    // =====================================================
    // FUNCIONES DE MODALES
    // =====================================================

    const openModal = (modal) => {
        if (!modal) {
            return;
        }

        if (typeof modal.showModal === "function") {
            modal.showModal();
        }
    };


    const closeModal = (modal) => {
        if (!modal || !modal.open) {
            return;
        }

        modal.close();
    };


    document
        .querySelectorAll("[data-open-create-product]")
        .forEach((button) => {
            button.addEventListener("click", () => {
                openModal(createModal);
            });
        });


    document
        .querySelectorAll("[data-close-product-modal]")
        .forEach((button) => {
            button.addEventListener("click", () => {
                const modal = button.closest("dialog");
                closeModal(modal);
            });
        });


    document.querySelectorAll(".product-modal").forEach((modal) => {
        modal.addEventListener("click", (event) => {
            if (event.target === modal) {
                closeModal(modal);
            }
        });
    });


    // =====================================================
    // MODIFICAR PRODUCTO
    // =====================================================

    document
        .querySelectorAll("[data-open-edit-product]")
        .forEach((button) => {
            button.addEventListener("click", () => {
                const productId = button.dataset.id ?? "";

                document.getElementById("edit-id").value = productId;
                document.getElementById("edit-name").value =
                    button.dataset.name ?? "";
                document.getElementById("edit-code").value =
                    button.dataset.code ?? "";
                document.getElementById("edit-category").value =
                    button.dataset.category ?? "";
                document.getElementById("edit-cost").value =
                    button.dataset.cost ?? "0";
                document.getElementById("edit-margin").value =
                    button.dataset.margin ?? "0";
                document.getElementById("edit-stock").textContent =
                    button.dataset.stock ?? "0";
                document.getElementById("edit-minimum").value =
                    button.dataset.minimum ?? "0";
                document.getElementById("edit-description").value =
                    button.dataset.description ?? "";

                const editForm = document.getElementById(
                    "edit-product-form"
                );

                editForm.action = `/productos/${productId}/editar`;

                actualizarPrecioPreview(editCost, editMargin, editPreview);

                openModal(editModal);
            });
        });


    // =====================================================
    // ELIMINAR PRODUCTO
    // =====================================================

    document
        .querySelectorAll("[data-open-delete-product]")
        .forEach((button) => {
            button.addEventListener("click", () => {
                const productId = button.dataset.id ?? "";
                const productName =
                    button.dataset.name ?? "este producto";

                document.getElementById(
                    "delete-product-id"
                ).value = productId;

                document.getElementById(
                    "delete-product-name"
                ).textContent = productName;

                const deleteForm = document.getElementById(
                    "delete-product-form"
                );

                deleteForm.action = `/productos/${productId}/eliminar`;

                openModal(deleteModal);
            });
        });


    // =====================================================
    // BUSCADOR Y FILTROS
    // =====================================================

    const normalizeText = (value) => {
        return String(value ?? "")
            .toLocaleLowerCase("es")
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .trim();
    };


    const filterProducts = () => {
        const searchValue = normalizeText(searchInput?.value);
        const categoryValue = normalizeText(
            categoryFilter?.value
        );
        const stockValue = stockFilter?.value ?? "";

        let visibleProducts = 0;

        productCards.forEach((card) => {
            const productName = normalizeText(
                card.dataset.productName
            );
            const productCode = normalizeText(
                card.dataset.productCode
            );
            const productCategory = normalizeText(
                card.dataset.productCategory
            );

            const productStock = Number(
                card.dataset.productStock ?? 0
            );

            const productMinimum = Number(
                card.dataset.productMinimum ?? 0
            );

            const matchesSearch =
                !searchValue ||
                productName.includes(searchValue) ||
                productCode.includes(searchValue) ||
                productCategory.includes(searchValue);

            const matchesCategory =
                !categoryValue ||
                productCategory === categoryValue;

            let matchesStock = true;

            if (stockValue === "available") {
                matchesStock = productStock > 0;
            }

            if (stockValue === "low") {
                matchesStock =
                    productStock > 0 &&
                    productStock <= productMinimum;
            }

            if (stockValue === "empty") {
                matchesStock = productStock === 0;
            }

            const isVisible =
                matchesSearch &&
                matchesCategory &&
                matchesStock;

            card.hidden = !isVisible;

            if (isVisible) {
                visibleProducts += 1;
            }
        });

        if (resultCount) {
            resultCount.textContent =
                `${visibleProducts} productos`;
        }

        if (filteredEmpty) {
            filteredEmpty.hidden =
                visibleProducts !== 0;
        }
    };


    // =====================================================
    // ESCANEAR (cámara o lector): si el producto existe se muestra; si no,
    // se abre el registro con el código ya puesto.
    // =====================================================

    const conCodigo = (codigo) => productCards.find(
        (card) => card.dataset.productCode
            && Escaner.normalizar(card.dataset.productCode)
                === Escaner.normalizar(codigo).toLowerCase()
    );
    const nombreDe = (card) => card.querySelector("h3").textContent.trim();

    document.getElementById("escanear-producto")?.addEventListener("click", () => {
        Escaner.abrir({
            titulo: "Buscar o registrar un producto",
            alLeer(codigo) {
                const existe = conCodigo(codigo);
                searchInput.value = existe ? existe.dataset.productCode : "";
                categoryFilter.value = stockFilter.value = "";
                filterProducts();
                if (existe) return { ok: true, texto: nombreDe(existe) };

                // Solo el administrador registra productos.
                if (!document.querySelector("[data-open-create-product]")) {
                    return { ok: false, texto: `Ningún producto tiene el código ${codigo}.` };
                }

                document.getElementById("create-code").value = codigo;
                openModal(createModal);
                Avisos.mostrar(`El código ${codigo} es nuevo. Completa los datos para registrarlo.`);
                return { ok: true, texto: `Código nuevo: ${codigo}` };
            },
        });
    });

    // Avisa antes de guardar si el código ya es de otro producto.
    ["create-code", "edit-code"].forEach((id) => {
        document.getElementById(id)?.addEventListener("change", (event) => {
            const otro = event.target.value.trim() && conCodigo(event.target.value);
            const propio = id === "edit-code" ? document.getElementById("edit-id").value : "";
            const idOtro = otro && otro.querySelector("[data-open-edit-product]")?.dataset.id;
            if (otro && idOtro !== propio) {
                Avisos.mostrar(`Ese código ya lo tiene "${nombreDe(otro)}".`);
            }
        });
    });


    searchInput?.addEventListener("input", filterProducts);
    categoryFilter?.addEventListener("change", filterProducts);
    stockFilter?.addEventListener("change", filterProducts);
});