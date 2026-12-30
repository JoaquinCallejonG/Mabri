/*
 * Avisos y confirmaciones propios de Mabri. Reemplazan alert(), confirm()
 * y prompt() del navegador, que muestran "127.0.0.1 dice…".
 *
 *   Avisos.mostrar("Solo quedan 3 unidades.");            // advertencia
 *   Avisos.mostrar("Venta registrada.", "exito");         // exito | error
 *   const r = await Avisos.confirmar({ titulo, texto, boton, campo });
 *   // `obligatorio: true` no deja aceptar con `campo` vacío.
 *   // `peligro: false` pinta el botón de verde: guardar, no borrar.
 *   // r es null si se canceló; si no, el texto de `campo` ("" sin campo).
 *
 * Un <form data-confirmar="¿Seguro?"> pide confirmación antes de enviarse, y
 * un <form data-validar> avisa qué falta con estos mismos avisos.
 */
window.Avisos = (() => {
    const TITULOS = { advertencia: "Atención", exito: "Listo", error: "No se pudo" };
    const DURACION = { advertencia: 7000, exito: 6000, error: 0 }; // 0: hasta cerrarlo

    const crear = (etiqueta, clase, texto) => {
        const nodo = document.createElement(etiqueta);
        if (clase) nodo.className = clase;
        if (texto) nodo.textContent = texto;
        return nodo;
    };

    const zona = crear("div", "notificaciones");
    zona.setAttribute("aria-live", "assertive");

    function mostrar(mensaje, tipo = "advertencia") {
        // Con una ventana abierta, el aviso va dentro para quedar encima.
        const abiertas = document.querySelectorAll("dialog[open]");
        (abiertas[abiertas.length - 1] || document.body).append(zona);

        // El mismo aviso repetido no se apila.
        zona.querySelectorAll(".notificacion").forEach((otro) => {
            if (otro.dataset.mensaje === mensaje) otro.remove();
        });

        const aviso = crear("div", `notificacion notificacion--${tipo}`);
        aviso.dataset.mensaje = mensaje;
        aviso.setAttribute("role", tipo === "exito" ? "status" : "alert");

        const icono = crear("span", "notificacion__icono", tipo === "exito" ? "✓" : "!");
        icono.setAttribute("aria-hidden", "true");

        const texto = crear("div", "notificacion__texto");
        texto.append(crear("strong", "", TITULOS[tipo]), crear("p", "", mensaje));

        const cerrar = crear("button", "notificacion__cerrar", "×");
        cerrar.type = "button";
        cerrar.setAttribute("aria-label", "Cerrar aviso");
        cerrar.addEventListener("click", () => aviso.remove());

        aviso.append(icono, texto, cerrar);
        zona.append(aviso);

        if (DURACION[tipo]) setTimeout(() => aviso.remove(), DURACION[tipo]);
    }

    function confirmar({ titulo, texto = "", boton = "Confirmar", campo = null, obligatorio = false, peligro = true }) {
        return new Promise((resolver) => {
            const ventana = crear("dialog", "confirmacion");
            const form = crear("form");
            form.method = "dialog";
            form.noValidate = true;
            form.addEventListener("submit", (evento) => {
                if (entrada) entrada.value = entrada.value.trim();
                if (!validar(form)) evento.preventDefault();
            });
            form.append(crear("h2", "", titulo));
            if (texto) form.append(crear("p", "", texto));

            let entrada = null;
            if (campo) {
                const etiqueta = crear("label", "", campo);
                entrada = crear("input");
                entrada.maxLength = 200;
                entrada.required = obligatorio;
                etiqueta.append(entrada);
                form.append(etiqueta);
            }

            const acciones = crear("div", "confirmacion__acciones");
            const cancelar = crear("button", "confirmacion__cancelar", "Cancelar");
            cancelar.type = "button";
            cancelar.addEventListener("click", () => ventana.close());
            const aceptar = crear("button", "confirmacion__aceptar", boton);
            aceptar.value = "si";
            aceptar.classList.toggle("confirmacion__aceptar--seguro", !peligro);
            acciones.append(cancelar, aceptar);
            form.append(acciones);

            ventana.append(form);
            ventana.addEventListener("close", () => {
                const acepto = ventana.returnValue === "si";
                if (ventana.contains(zona)) document.body.append(zona);
                ventana.remove();
                resolver(acepto ? (entrada?.value.trim() ?? "") : null);
            });
            document.body.append(ventana);
            ventana.showModal();
            (entrada || cancelar).focus();
        });
    }

    /* Devuelve true si está completo; si no, avisa y lleva al campo. */
    function validar(form) {
        const malo = [...form.elements].find((el) => el.willValidate && !el.checkValidity());
        if (!malo) return true;

        const nombre = (
            malo.dataset.nombre || malo.labels?.[0]?.textContent || "este dato"
        ).replace("*", "").replace(/\s+/g, " ").trim();
        const falta = malo.validity.valueMissing && !malo.validity.badInput;

        mostrar(falta ? `Falta completar: ${nombre}.` : `Revisa ${nombre}: ${
            malo.validity.rangeOverflow ? "el monto es demasiado alto"
                : malo.validity.rangeUnderflow ? `debe ser al menos ${malo.min}`
                : "usa solo números enteros"
        }.`);
        malo.focus();
        return false;
    }

    document.addEventListener("DOMContentLoaded", () => {
        // Lo que responde el servidor se muestra como aviso. Sin JavaScript
        // sigue viéndose el recuadro de siempre.
        const recuadros = document.querySelectorAll(
            ".page-container :is(.alert, .page-alert, .products-alert)"
        );
        recuadros.forEach((recuadro) => {
            mostrar(
                recuadro.textContent.trim().replace(/\s+/g, " "),
                recuadro.className.includes("success") ? "exito" : "error"
            );
            recuadro.remove();
        });

        // Al recargar no debe repetirse el aviso anterior.
        const url = new URL(location.href);
        if (url.searchParams.has("mensaje") || url.searchParams.has("error")) {
            url.searchParams.delete("mensaje");
            url.searchParams.delete("error");
            history.replaceState(null, "", url);
        }

        document.querySelectorAll("form[data-validar]").forEach((form) => {
            form.noValidate = true;
            form.addEventListener("submit", (evento) => {
                if (!validar(form)) {
                    evento.preventDefault();
                    evento.stopImmediatePropagation();
                }
            });
        });

        document.querySelectorAll("form[data-confirmar]").forEach((form) => {
            form.addEventListener("submit", async (evento) => {
                evento.preventDefault();
                const respuesta = await confirmar({
                    titulo: form.dataset.confirmar,
                    texto: form.dataset.confirmarTexto,
                    boton: form.dataset.confirmarBoton,
                });
                if (respuesta !== null) form.submit();
            });
        });
    });

    return { mostrar, confirmar, validar };
})();
