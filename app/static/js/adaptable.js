/*
 * Tablas que caben en cualquier pantalla. Si una no entra en su espacio, cada
 * fila pasa a verse como una tarjeta (css/adaptable.css) con el nombre de cada
 * dato al lado, en vez de quedar cortada y tener que deslizarla.
 */
document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".page-container table").forEach((tabla) => {
        const marco = tabla.parentElement;
        const titulos = [...tabla.querySelectorAll("thead th")].map((th) => th.textContent.trim());
        let necesita = 0; // ancho que pidió la última vez que no cupo

        const etiquetar = () => {
            tabla.querySelectorAll("tbody tr").forEach((fila) => {
                if (fila.cells.length !== titulos.length) return;
                [...fila.cells].forEach((celda, i) => { celda.dataset.etiqueta = titulos[i]; });
            });
        };

        const ajustar = () => {
            const estilo = getComputedStyle(marco);
            const espacio = marco.clientWidth
                - parseFloat(estilo.paddingLeft) - parseFloat(estilo.paddingRight);
            if (espacio <= 0) return; // dentro de una ventana cerrada

            if (!tabla.classList.contains("en-tarjetas")) {
                necesita = tabla.offsetWidth;
                tabla.classList.toggle("en-tarjetas", necesita > espacio + 1);
            } else if (espacio >= necesita) {
                tabla.classList.remove("en-tarjetas");
            }
        };

        etiquetar();
        new ResizeObserver(ajustar).observe(marco);
        // Las líneas de una factura se dibujan después de cargar la página.
        new MutationObserver(() => { etiquetar(); ajustar(); })
            .observe(tabla.tBodies[0], { childList: true });
    });
});
