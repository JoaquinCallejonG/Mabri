"use strict";

/*
 * Revisión de un proveedor antes de guardarlo: pregunta al servidor si el RUT
 * es válido, si ya existe y qué falta, y muestra un resumen para confirmar.
 * Quien impide guardar algo incorrecto es ProveedorService, no este archivo.
 */
document.addEventListener("DOMContentLoaded", () => {
    const CAMPOS = ["nombre", "rut", "telefono", "email", "direccion"];

    document.querySelectorAll("form[data-revisar-proveedor]").forEach((form) => {
        const aviso = form.querySelector("[data-revision]");

        const revisar = async () => {
            const datos = new URLSearchParams();
            CAMPOS.forEach((campo) => datos.set(campo, form.elements[campo].value));
            if (form.dataset.revisarProveedor) {
                datos.set("proveedor_id", form.dataset.revisarProveedor);
            }
            const respuesta = await fetch(`/proveedores/revisar?${datos}`, { redirect: "error" });
            if (!respuesta.ok) throw new Error(respuesta.status);
            return respuesta.json();
        };

        const mostrarErrores = (errores) => {
            aviso.textContent = errores.join(" ");
            aviso.hidden = errores.length === 0;
        };

        // Al salir del RUT ya se sabe si está bien o repetido.
        form.elements.rut.addEventListener("change", async () => {
            if (!form.elements.rut.value.trim()) return mostrarErrores([]);
            try {
                const { datos, errores } = await revisar();
                mostrarErrores(errores.filter((error) => error.includes("RUT")));
                if (datos.rut) form.elements.rut.value = datos.rut;
            } catch {
                // Sin conexión no molesta: se revisa de nuevo al guardar.
            }
        });

        form.addEventListener("submit", async (evento) => {
            evento.preventDefault();
            let revision;
            try {
                revision = await revisar();
            } catch {
                Avisos.mostrar("No se pudo revisar. Comprueba la conexión e intenta de nuevo.", "error");
                return;
            }

            mostrarErrores(revision.errores);
            if (revision.errores.length) {
                Avisos.mostrar(revision.errores.join(" "));
                return;
            }

            const { datos, advertencias } = revision;
            const respuesta = await Avisos.confirmar({
                titulo: "Revisa antes de guardar",
                texto: [
                    `Nombre: ${datos.nombre}`,
                    `RUT: ${datos.rut}`,
                    `Contacto: ${[datos.telefono, datos.email].filter(Boolean).join(" · ") || "—"}`,
                    `Dirección: ${datos.direccion || "—"}`,
                    ...(advertencias.length ? ["", ...advertencias.map((a) => `⚠ ${a}`)] : []),
                ].join("\n"),
                boton: advertencias.length ? "Guardar igual" : "Guardar",
                peligro: false,
            });
            if (respuesta !== null) form.submit();
        });
    });
});
