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
                document.getElementById("edit-price").value =
                    button.dataset.price ?? "0";
                document.getElementById("edit-stock").value =
                    button.dataset.stock ?? "0";
                document.getElementById("edit-minimum").value =
                    button.dataset.minimum ?? "0";
                document.getElementById("edit-description").value =
                    button.dataset.description ?? "";

                const editForm = document.getElementById(
                    "edit-product-form"
                );

                editForm.action = `/productos/${productId}/editar`;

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


    searchInput?.addEventListener("input", filterProducts);
    categoryFilter?.addEventListener("change", filterProducts);
    stockFilter?.addEventListener("change", filterProducts);


    // =====================================================
    // MODO TEMPORAL SIN BASE DE DATOS
    // =====================================================

    document
        .querySelectorAll("[data-demo-product-form]")
        .forEach((form) => {
            form.addEventListener("submit", (event) => {
                event.preventDefault();

                alert(
                    "La vista funciona correctamente. " +
                    "El guardado quedará disponible cuando conectemos " +
                    "las rutas y la base de datos de productos."
                );
            });
        });
});