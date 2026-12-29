"use strict";


document.addEventListener("DOMContentLoaded", () => {
    const modal = document.getElementById("movement-modal");

    const productSelect = document.getElementById(
        "movement-product"
    );

    const quantityInput = document.getElementById(
        "movement-quantity"
    );

    const currentStockPreview = document.getElementById(
        "current-stock-preview"
    );

    const resultStockPreview = document.getElementById(
        "result-stock-preview"
    );

    const quantityHelp = document.getElementById(
        "movement-quantity-help"
    );

    const searchInput = document.getElementById(
        "inventory-product-search"
    );

    const stockFilter = document.getElementById(
        "inventory-stock-filter"
    );

    const productCards = Array.from(
        document.querySelectorAll("[data-inventory-product]")
    );

    // Los avisos llevan a la lista ya filtrada: /inventario?stock=low
    const pedido = new URLSearchParams(location.search).get("stock");
    if (stockFilter && ["low", "empty"].includes(pedido)) {
        stockFilter.value = pedido;
    }

    const emptyMessage = document.getElementById(
        "inventory-product-empty"
    );


    const openModal = () => {
        if (modal && typeof modal.showModal === "function") {
            modal.showModal();
        }
    };


    const closeModal = () => {
        if (modal?.open) {
            modal.close();
        }
    };


    document
        .querySelectorAll("[data-open-movement-modal]")
        .forEach((button) => {
            button.addEventListener("click", openModal);
        });


    document
        .querySelectorAll("[data-close-movement-modal]")
        .forEach((button) => {
            button.addEventListener("click", closeModal);
        });


    modal?.addEventListener("click", (event) => {
        if (event.target === modal) {
            closeModal();
        }
    });


    const getSelectedMovementType = () => {
        return document.querySelector(
            'input[name="tipo"]:checked'
        )?.value ?? "";
    };


    const calculateResultingStock = () => {
        const selectedOption =
            productSelect?.selectedOptions?.[0];

        const currentStock = Number(
            selectedOption?.dataset.currentStock ?? 0
        );

        const quantity = Number(quantityInput?.value) || 0;
        const movementType = getSelectedMovementType();

        let resultingStock = currentStock;

        if (movementType === "entrada") {
            resultingStock = currentStock + quantity;

            quantityHelp.textContent =
                "Las unidades se sumarán al stock actual.";
        }

        if (movementType === "salida") {
            resultingStock = Math.max(
                currentStock - quantity,
                0
            );

            quantityHelp.textContent =
                "Las unidades se descontarán del stock actual.";
        }

        if (movementType === "ajuste") {
            resultingStock = quantity;

            quantityHelp.textContent =
                "La cantidad ingresada reemplazará el stock actual.";
        }

        currentStockPreview.textContent = currentStock;
        resultStockPreview.textContent = resultingStock;
    };


    productSelect?.addEventListener(
        "change",
        calculateResultingStock
    );

    quantityInput?.addEventListener(
        "input",
        calculateResultingStock
    );

    document
        .querySelectorAll('input[name="tipo"]')
        .forEach((radio) => {
            radio.addEventListener(
                "change",
                calculateResultingStock
            );
        });


    const normalizeText = (value) => {
        return String(value ?? "")
            .toLocaleLowerCase("es")
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .trim();
    };


    const filterProducts = () => {
        const search = normalizeText(searchInput?.value);
        const stockOption = stockFilter?.value ?? "";

        let visible = 0;

        productCards.forEach((card) => {
            const productText = normalizeText(
                card.dataset.search
            );

            const stock = Number(card.dataset.stock ?? 0);
            const minimum = Number(card.dataset.minimum ?? 0);

            const matchesSearch =
                !search || productText.includes(search);

            let matchesStock = true;

            if (stockOption === "available") {
                matchesStock = stock > minimum;
            }

            if (stockOption === "low") {
                matchesStock = stock > 0 && stock <= minimum;
            }

            if (stockOption === "empty") {
                matchesStock = stock === 0;
            }

            const shouldShow =
                matchesSearch && matchesStock;

            card.hidden = !shouldShow;

            if (shouldShow) {
                visible += 1;
            }
        });

        if (emptyMessage) {
            emptyMessage.hidden = visible !== 0;
        }
    };


    searchInput?.addEventListener("input", filterProducts);
    stockFilter?.addEventListener("change", filterProducts);


    document
        .querySelectorAll("[data-demo-movement-form]")
        .forEach((form) => {
            form.addEventListener("submit", (event) => {
                event.preventDefault();

                if (!form.reportValidity()) {
                    return;
                }

                const selectedOption =
                    productSelect?.selectedOptions?.[0];

                const currentStock = Number(
                    selectedOption?.dataset.currentStock ?? 0
                );

                const quantity =
                    Number(quantityInput?.value) || 0;

                const movementType =
                    getSelectedMovementType();

                if (
                    movementType === "salida" &&
                    quantity > currentStock
                ) {
                    Avisos.mostrar(
                        "No puedes retirar más unidades que " +
                        "el stock disponible."
                    );

                    return;
                }

                form.submit();
            });
        });


    calculateResultingStock();
});