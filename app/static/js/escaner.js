/*
 * Escáner con la cámara del celular o la webcam: códigos de barras y QR.
 *
 *   Escaner.abrir({ titulo, alLeer(codigo) { … }, continuo: true });
 *
 * `alLeer` devuelve { ok, texto } para mostrarlo bajo la imagen. Con `continuo`
 * la cámara sigue abierta y cada producto se cuenta una vez hasta que sale de
 * la imagen; sin `continuo` se cierra con la primera lectura.
 *
 * Un botón con data-escanear-en="#campo" escribe el código en ese campo.
 *
 * El navegador solo presta la cámara con https:// o en localhost. Si no se
 * puede, queda "Usar una foto", que funciona siempre. La imagen se lee en el
 * mismo equipo: no se envía ni se guarda.
 */
window.Escaner = (() => {
    const LECTOR = new URL("../vendor/zxing/", document.currentScript.src);
    const LINEALES = ["EAN13", "EAN8", "UPCA", "UPCE", "Code128"];
    const OPCIONES = { formats: [...LINEALES, "QRCode"], maxNumberOfSymbols: 4 };
    const ANCHO_MAXIMO = 1280;
    const PAUSA = 90; // ms entre una imagen y la siguiente
    const FUERA_DE_VISTA = 1000; // ms sin verlo para poder contarlo de nuevo
    const LARGO_MAXIMO = 50; // el de productos.codigo_barras
    const CAMARA_ELEGIDA = "mabri-camara";

    const ERRORES = {
        NotAllowedError: "No hay permiso para usar la cámara. Actívalo en el candado de la barra de direcciones y vuelve a abrir el escáner.",
        NotFoundError: "Este equipo no tiene una cámara conectada.",
        NotReadableError: "Otra aplicación está usando la cámara. Ciérrala y vuelve a intentar.",
    };

    let ventana, video, estado, botonCamara, botonLuz, entradaFoto;
    let cargando = null;
    let pedido = null; // { alLeer, continuo }; null con la ventana cerrada
    let flujo = null;
    let sonido = null;
    const lienzo = document.createElement("canvas");
    const pincel = lienzo.getContext("2d", { willReadFrequently: true });

    // El mismo código UPC se lee a veces con 12 cifras y a veces con un 0 delante.
    const normalizar = (codigo) =>
        String(codigo ?? "").trim().replace(/^0(\d{12})$/, "$1");

    function cargarLector() {
        cargando ??= new Promise((listo, fallo) => {
            const script = document.createElement("script");
            script.src = new URL("zxing_reader.js", LECTOR);
            script.onload = listo;
            script.onerror = () => {
                script.remove();
                fallo(new Error("No se pudo cargar el lector."));
            };
            document.head.append(script);
        }).then(() => ZXingWASM.prepareZXingModule({
            overrides: { locateFile: (archivo) => new URL(archivo, LECTOR).href },
            fireImmediately: true,
        })).catch((error) => {
            cargando = null; // se reintenta al abrir de nuevo
            throw error;
        });
        return cargando;
    }

    function decir(texto, tipo = "") {
        estado.textContent = texto;
        estado.className = `escaner__estado ${tipo && `escaner__estado--${tipo}`}`;
    }

    function crearVentana() {
        ventana = document.createElement("dialog");
        ventana.className = "escaner";
        ventana.setAttribute("aria-labelledby", "escaner-titulo");
        ventana.innerHTML = `
            <div class="escaner__encabezado">
                <h2 id="escaner-titulo"></h2>
                <button type="button" class="escaner__cerrar" aria-label="Cerrar escáner">×</button>
            </div>
            <div class="escaner__imagen">
                <video playsinline muted></video>
                <span class="escaner__guia" aria-hidden="true"></span>
            </div>
            <p class="escaner__estado" role="status"></p>
            <div class="escaner__acciones">
                <button type="button" data-luz aria-pressed="false" hidden>Luz</button>
                <button type="button" data-camara hidden>Cambiar cámara</button>
                <label>Usar una foto<input type="file" accept="image/*" capture="environment"></label>
                <button type="button" data-listo>Listo</button>
            </div>
        `;
        video = ventana.querySelector("video");
        estado = ventana.querySelector(".escaner__estado");
        botonCamara = ventana.querySelector("[data-camara]");
        botonLuz = ventana.querySelector("[data-luz]");
        entradaFoto = ventana.querySelector("input[type='file']");

        ventana.querySelector(".escaner__cerrar").addEventListener("click", () => ventana.close());
        ventana.querySelector("[data-listo]").addEventListener("click", () => ventana.close());
        ventana.addEventListener("close", alCerrar);
        botonCamara.addEventListener("click", cambiarCamara);
        botonLuz.addEventListener("click", cambiarLuz);
        entradaFoto.addEventListener("change", leerFoto);

        // Con la pantalla apagada o en otra aplicación, la cámara no queda prendida.
        document.addEventListener("visibilitychange", () => {
            if (document.hidden) apagar();
            else if (pedido && !flujo) encender();
        });
        document.body.append(ventana);
    }

    function alCerrar() {
        pedido = null;
        apagar();
        // Los avisos que se mostraron aquí siguen a la vista al cerrar.
        const avisos = ventana.querySelector(".notificaciones");
        const abiertas = document.querySelectorAll("dialog[open]");
        if (avisos) (abiertas[abiertas.length - 1] || document.body).append(avisos);
    }

    function apagar() {
        flujo?.getTracks().forEach((pista) => pista.stop());
        flujo = null;
        if (video) video.srcObject = null;
        ventana?.classList.remove("escaner--activo");
    }

    async function encender(camara = localStorage.getItem(CAMARA_ELEGIDA)) {
        const actual = pedido;
        apagar();
        botonCamara.hidden = botonLuz.hidden = true;

        if (!navigator.mediaDevices?.getUserMedia) {
            decir("La cámara en vivo necesita una dirección https://. Mientras tanto, toca «Usar una foto».", "error");
            return;
        }

        decir("Abriendo la cámara…");
        try {
            const calidad = { width: { ideal: 1280 }, height: { ideal: 720 } };
            const pedir = (origen) => navigator.mediaDevices.getUserMedia({
                audio: false, video: { ...calidad, ...origen },
            });
            const trasera = { facingMode: { ideal: "environment" } };
            // La cámara guardada puede haberse desconectado.
            const nuevo = camara
                ? await pedir({ deviceId: { exact: camara } }).catch((error) => {
                    if (error.name !== "OverconstrainedError" && error.name !== "NotFoundError") throw error;
                    localStorage.removeItem(CAMARA_ELEGIDA);
                    return pedir(trasera);
                })
                : await pedir(trasera);

            // Se cerró, se apagó la pantalla o se pidió otra mientras abría.
            if (pedido !== actual || !pedido || flujo || document.hidden) {
                nuevo.getTracks().forEach((pista) => pista.stop());
                return;
            }
            flujo = nuevo;
            video.srcObject = flujo;
            await video.play();
            await cargarLector();
        } catch (error) {
            if (pedido !== actual || error.name === "AbortError") return;
            apagar();
            decir(ERRORES[error.name] || "No se pudo abrir el escáner. Revisa la conexión y vuelve a intentar.", "error");
            return;
        }
        if (!flujo || pedido !== actual) return;

        ventana.classList.add("escaner--activo");
        decir("Apunta al código de barras o QR.");

        const pista = flujo.getVideoTracks()[0];
        botonLuz.hidden = !pista.getCapabilities?.().torch;
        botonLuz.setAttribute("aria-pressed", "false");
        const equipos = await navigator.mediaDevices.enumerateDevices();
        botonCamara.hidden = equipos.filter((e) => e.kind === "videoinput").length < 2;

        mirar(flujo);
    }

    async function cambiarCamara() {
        const camaras = (await navigator.mediaDevices.enumerateDevices())
            .filter((equipo) => equipo.kind === "videoinput");
        const usada = flujo?.getVideoTracks()[0].getSettings().deviceId;
        const siguiente = camaras[(camaras.findIndex((c) => c.deviceId === usada) + 1) % camaras.length];
        if (!siguiente) return;
        localStorage.setItem(CAMARA_ELEGIDA, siguiente.deviceId);
        encender(siguiente.deviceId);
    }

    async function cambiarLuz() {
        const prender = botonLuz.getAttribute("aria-pressed") !== "true";
        try {
            await flujo.getVideoTracks()[0].applyConstraints({ advanced: [{ torch: prender }] });
            botonLuz.setAttribute("aria-pressed", String(prender));
        } catch {
            botonLuz.hidden = true;
        }
    }

    /* Devuelve el código de la imagen, o "" si no hay ninguno. */
    async function leer(origen, ancho, alto) {
        const escala = Math.min(1, ANCHO_MAXIMO / Math.max(ancho, alto));
        lienzo.width = Math.round(ancho * escala);
        lienzo.height = Math.round(alto * escala);
        pincel.drawImage(origen, 0, 0, lienzo.width, lienzo.height);
        const encontrados = (await ZXingWASM.readBarcodes(
            pincel.getImageData(0, 0, lienzo.width, lienzo.height), OPCIONES
        )).filter((codigo) => codigo.isValid && codigo.text.trim());

        // Muchos envases traen también un QR con publicidad: manda el de barras.
        const elegido = encontrados.find((c) => LINEALES.includes(c.format)) || encontrados[0];
        return normalizar(elegido?.text);
    }

    async function mirar(propio) {
        let candidato = ""; // debe leerse igual dos veces seguidas
        let contado = "";
        let vistoEn = 0;

        while (flujo === propio && pedido) {
            if (video.readyState >= 2 && video.videoWidth) {
                let codigo = "";
                try {
                    codigo = await leer(video, video.videoWidth, video.videoHeight);
                } catch (error) {
                    console.error(error);
                    if (flujo !== propio) return;
                    apagar();
                    decir("El lector dejó de funcionar. Cierra el escáner y ábrelo de nuevo.", "error");
                    return;
                }
                if (flujo !== propio || !pedido) return;

                const ahora = performance.now();
                if (contado && ahora - vistoEn > FUERA_DE_VISTA) contado = "";
                if (codigo && codigo === contado) {
                    vistoEn = ahora;
                } else if (codigo && codigo === candidato) {
                    contado = codigo;
                    vistoEn = ahora;
                    entregar(codigo);
                }
                candidato = codigo;
            }
            await new Promise((seguir) => setTimeout(seguir, PAUSA));
        }
    }

    function entregar(codigo) {
        if (codigo.length > LARGO_MAXIMO || /^https?:/i.test(codigo)) {
            decir("Ese QR es un enlace o un texto, no un producto. Apunta al código de barras.", "error");
            return;
        }
        const { alLeer, continuo } = pedido;
        const respuesta = alLeer(codigo) || { ok: true, texto: `Código ${codigo}` };
        avisar(respuesta.ok);
        decir(respuesta.texto, respuesta.ok ? "ok" : "error");
        if (!continuo) ventana.close();
    }

    /* Un pitido corto como el de una pistola; grave si no se encontró. */
    function avisar(ok) {
        navigator.vibrate?.(ok ? 60 : [60, 60, 60]);
        if (sonido?.state !== "running") return;
        const tono = sonido.createOscillator();
        const volumen = sonido.createGain();
        tono.frequency.value = ok ? 1250 : 280;
        volumen.gain.value = 0.08;
        tono.connect(volumen).connect(sonido.destination);
        tono.start();
        tono.stop(sonido.currentTime + (ok ? 0.09 : 0.22));
    }

    async function leerFoto() {
        const archivo = entradaFoto.files[0];
        entradaFoto.value = "";
        if (!archivo) return;

        const actual = pedido;
        decir("Leyendo la foto…");
        try {
            await cargarLector();
            const foto = await createImageBitmap(archivo);
            const codigo = await leer(foto, foto.width, foto.height);
            foto.close();
            if (!pedido || pedido !== actual) return;
            if (codigo) entregar(codigo);
            else decir("No se ve ningún código en la foto. Acércate más y que quede nítido.", "error");
        } catch {
            if (pedido && pedido === actual) decir("No se pudo leer esa foto. Prueba con otra.", "error");
        }
    }

    function abrir({ titulo = "Escanear código", alLeer, continuo = false }) {
        if (!ventana) crearVentana();
        // El sonido solo se permite si nace de un toque: este.
        const Sonido = window.AudioContext || window.webkitAudioContext;
        if (Sonido) sonido ??= new Sonido();
        sonido?.resume();

        pedido = { alLeer, continuo };
        ventana.querySelector("h2").textContent = titulo;
        ventana.querySelector("[data-listo]").hidden = !continuo;
        ventana.showModal();
        encender();
    }

    document.addEventListener("click", (evento) => {
        const boton = evento.target.closest?.("[data-escanear-en]");
        if (!boton) return;
        const campo = document.querySelector(boton.dataset.escanearEn);
        abrir({
            alLeer(codigo) {
                campo.value = codigo;
                campo.dispatchEvent(new Event("input", { bubbles: true }));
            },
        });
    });

    return { abrir, normalizar };
})();
