"use strict";

document.addEventListener("DOMContentLoaded", () => {
    const buscador = document.querySelector("[data-buscar-cliente]");
    const filas = [...document.querySelectorAll("[data-cliente]")];
    const vacio = document.querySelector("[data-sin-resultados]");

    // "76.123" encuentra "76123", y "jose" encuentra "José".
    const normalizar = (texto) => texto.toLowerCase().normalize("NFD")
        .replace(/[\u0300-\u036f.\-]/g, "").trim();

    buscador?.addEventListener("input", () => {
        const buscado = normalizar(buscador.value);
        filas.forEach((fila) => {
            fila.hidden = !normalizar(fila.dataset.cliente).includes(buscado);
        });
        if (vacio) vacio.hidden = filas.some((fila) => !fila.hidden);
    });
});
