document.addEventListener("DOMContentLoaded", () => {
    const searchInput = document.querySelector(
        "#buscador-productos"
    );

    const productCards = document.querySelectorAll(
        ".caja-product-card"
    );

    const paymentMethod = document.querySelector(
        "#metodo_pago"
    );

    const cashPaymentSection = document.querySelector(
        "[data-cash-payment]"
    );

    const closeModal = document.querySelector(
        "#modal-cierre-caja"
    );

    const openCloseModalButton = document.querySelector(
        "[data-open-close-modal]"
    );

    const closeModalButtons = document.querySelectorAll(
        "[data-close-close-modal]"
    );


    // =====================================================
    // BÚSQUEDA DE PRODUCTOS
    // =====================================================

    if (searchInput) {
        searchInput.addEventListener("input", () => {
            const searchValue = searchInput.value
                .trim()
                .toLowerCase();

            productCards.forEach((card) => {
                const productName =
                    card.dataset.productName || "";

                const productCode =
                    card.dataset.productCode || "";

                const matches =
                    productName.includes(searchValue) ||
                    productCode.includes(searchValue);

                card.hidden = !matches;
            });
        });
    }


    // =====================================================
    // MÉTODO DE PAGO
    // =====================================================

    if (paymentMethod && cashPaymentSection) {
        paymentMethod.addEventListener("change", () => {
            const isCash =
                paymentMethod.value === "efectivo";

            cashPaymentSection.hidden = !isCash;

            const cashInput = cashPaymentSection.querySelector(
                "input"
            );

            if (cashInput) {
                cashInput.required = isCash;
            }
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

    closeModalButtons.forEach((button) => {
        button.addEventListener("click", () => {
            if (closeModal) {
                closeModal.close();
            }
        });
    });
});