"use strict";

/*
 * Campana de avisos, en todas las pantallas. Pregunta a /avisos qué necesita
 * atención hoy, muestra cuántos hay y abre la lista. Si aparece algo que no
 * estaba, además lo anuncia una vez con Avisos.mostrar.
 */
document.addEventListener("DOMContentLoaded", async () => {
    const campana = document.querySelector("[data-campana]");
    const cuenta = document.querySelector("[data-campana-cuenta]");
    const panel = document.getElementById("panel-avisos");
    const lista = document.querySelector("[data-lista-avisos]");
    if (!campana || !panel) return;

    const abrir = (visible) => {
        panel.hidden = !visible;
        campana.setAttribute("aria-expanded", String(visible));
    };
    campana.addEventListener("click", () => abrir(panel.hidden));
    document.addEventListener("click", (evento) => {
        if (!panel.contains(evento.target) && !campana.contains(evento.target)) abrir(false);
    });
    document.addEventListener("keydown", (evento) => {
        if (evento.key === "Escape") abrir(false);
    });

    const linea = (texto) => {
        const item = document.createElement("li");
        item.className = "panel-avisos__vacio";
        item.textContent = texto;
        return item;
    };

    let avisos;
    try {
        const respuesta = await fetch("/avisos", { redirect: "error" });
        if (!respuesta.ok) throw new Error(respuesta.status);
        ({ avisos } = await respuesta.json());
    } catch {
        lista.replaceChildren(linea("No se pudieron cargar los avisos. Recarga la página."));
        return;
    }

    if (!avisos.length) {
        lista.replaceChildren(linea("Todo en orden. No hay nada pendiente."));
    } else {
        lista.replaceChildren(...avisos.map((aviso) => {
            const item = document.createElement("li");
            item.className = `lista-avisos__item lista-avisos__item--${aviso.nivel}`;
            const enlace = document.createElement("a");
            enlace.href = aviso.enlace;
            const titulo = document.createElement("strong");
            titulo.textContent = aviso.titulo;
            const detalle = document.createElement("span");
            detalle.textContent = aviso.detalle;
            enlace.append(titulo, detalle);
            item.append(enlace);
            return item;
        }));
        cuenta.textContent = avisos.length;
        cuenta.hidden = false;
        campana.setAttribute("aria-label", `Avisos: ${avisos.length}`);
    }

    // Solo se anuncia lo urgente que no estaba en la pantalla anterior.
    const urgentes = avisos.filter((a) => a.nivel === "urgente").map((a) => a.titulo);
    let vistos = [];
    try {
        vistos = JSON.parse(sessionStorage.getItem("mabri-avisos") ?? "[]");
        sessionStorage.setItem("mabri-avisos", JSON.stringify(urgentes));
    } catch {
        // Sin almacenamiento se anuncian igual.
    }
    const nuevos = urgentes.filter((titulo) => !vistos.includes(titulo));
    // En el Dashboard ya se leen en la propia pantalla.
    if (nuevos.length && location.pathname !== "/dashboard") {
        Avisos.mostrar(`${nuevos.join(". ")}. Mira la campana de arriba.`);
    }
});
