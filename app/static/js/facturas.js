"use strict";


document.addEventListener("DOMContentLoaded", () => {
    const createModal = document.getElementById(
        "invoice-create-modal"
    );

    const detailModal = document.getElementById(
        "invoice-detail-modal"
    );

    const netInput = document.getElementById("invoice-net");
    const taxRateInput = document.getElementById(
        "invoice-tax-rate"
    );
    const taxInput = document.getElementById("invoice-tax");
    const totalInput = document.getElementById("invoice-total");

    const previewNet = document.getElementById("preview-net");
    const previewTax = document.getElementById("preview-tax");
    const previewTotal = document.getElementById("preview-total");

    const fileInput = document.getElementById("invoice-file");
    const fileName = document.getElementById("invoice-file-name");

    const searchInput = document.getElementById("invoice-search");
    const statusFilter = document.getElementById(
        "invoice-status-filter"
    );

    const rows = Array.from(
        document.querySelectorAll("[data-invoice-row]")
    );

    const resultCount = document.getElementById(
        "invoice-result-count"
    );

    const filteredEmpty = document.getElementById(
        "invoice-filtered-empty"
    );


    const formatMoney = (amount) => {
        return new Intl.NumberFormat("es-CL", {
            style: "currency",
            currency: "CLP",
            maximumFractionDigits: 0,
        }).format(Number(amount) || 0);
    };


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


    document
        .querySelectorAll("[data-open-invoice-modal]")
        .forEach((button) => {
            button.addEventListener("click", () => {
                openModal(createModal);
            });
        });


    document
        .querySelectorAll("[data-close-invoice-modal]")
        .forEach((button) => {
            button.addEventListener("click", () => {
                closeModal(button.closest("dialog"));
            });
        });


    document.querySelectorAll(".invoice-modal").forEach((modal) => {
        modal.addEventListener("click", (event) => {
            if (event.target === modal) {
                closeModal(modal);
            }
        });
    });


    const calculateInvoice = () => {
        const net = Number(netInput?.value) || 0;
        const taxRate = Number(taxRateInput?.value) || 0;

        const tax = Math.round(net * (taxRate / 100));
        const total = net + tax;

        if (taxInput) {
            taxInput.value = tax;
        }

        if (totalInput) {
            totalInput.value = total;
        }

        if (previewNet) {
            previewNet.textContent = formatMoney(net);
        }

        if (previewTax) {
            previewTax.textContent = formatMoney(tax);
        }

        if (previewTotal) {
            previewTotal.textContent = formatMoney(total);
        }
    };


    netInput?.addEventListener("input", calculateInvoice);
    taxRateInput?.addEventListener("change", calculateInvoice);


    fileInput?.addEventListener("change", () => {
        const selectedFile = fileInput.files?.[0];

        if (!selectedFile) {
            fileName.textContent = "Ningún archivo seleccionado";
            return;
        }

        fileName.textContent = selectedFile.name;
    });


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

            const matchesSearch =
                !search || rowText.includes(search);

            const matchesStatus =
                !status || rowStatus === status;

            const shouldShow =
                matchesSearch && matchesStatus;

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


    document
        .querySelectorAll("[data-view-invoice]")
        .forEach((button) => {
            button.addEventListener("click", () => {
                document.getElementById(
                    "detail-invoice-title"
                ).textContent = `Factura Nº ${button.dataset.number}`;

                document.getElementById(
                    "detail-provider"
                ).textContent = button.dataset.provider ?? "—";

                document.getElementById(
                    "detail-status"
                ).textContent = button.dataset.status ?? "—";

                document.getElementById(
                    "detail-net"
                ).textContent = formatMoney(button.dataset.net);

                document.getElementById(
                    "detail-tax"
                ).textContent = formatMoney(button.dataset.tax);

                document.getElementById(
                    "detail-total"
                ).textContent = formatMoney(button.dataset.total);

                openModal(detailModal);
            });
        });


    document
        .querySelectorAll("[data-delete-invoice]")
        .forEach((button) => {
            button.addEventListener("click", () => {
                const number = button.dataset.number ?? "";

                alert(
                    `La eliminación de la factura Nº ${number} ` +
                    "se conectará cuando creemos la base de datos."
                );
            });
        });


    document
        .querySelectorAll("[data-demo-form]")
        .forEach((form) => {
            form.addEventListener("submit", (event) => {
                event.preventDefault();

                if (!form.reportValidity()) {
                    return;
                }

                alert(
                    "La factura fue validada correctamente. " +
                    "El guardado se habilitará al conectar PostgreSQL."
                );
            });
        });


    calculateInvoice();
});