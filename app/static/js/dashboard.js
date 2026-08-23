document.addEventListener("DOMContentLoaded", () => {

    // ==========================================================
    // BARRAS DE PROGRESO DE MÉTODOS DE PAGO
    // ==========================================================

    /*
     * Busca todos los elementos <span> que se encuentran
     * dentro de un contenedor con la clase:
     *
     * .payment-item__progress
     *
     * Ejemplo esperado en el HTML:
     *
     * <div class="payment-item__progress">
     *     <span data-width="75"></span>
     * </div>
     */
    const progressBars = document.querySelectorAll(
        ".payment-item__progress span"
    );

    progressBars.forEach((bar) => {

        /*
         * Obtenemos el porcentaje almacenado en data-width.
         *
         * Ejemplo:
         * data-width="75"
         */
        const rawValue = Number(bar.dataset.width ?? 0);

        /*
         * Evitamos valores inválidos.
         *
         * Number.isFinite comprueba que realmente sea un número.
         */
        const numericValue = Number.isFinite(rawValue)
            ? rawValue
            : 0;

        /*
         * Limitamos el porcentaje entre 0 y 100.
         */
        const safeValue = Math.min(
            100,
            Math.max(0, numericValue)
        );

        /*
         * Aplicamos el ancho final.
         */
        bar.style.width = `${safeValue}%`;
    });


    // ==========================================================
    // MENÚ DE NAVEGACIÓN RESPONSIVE
    // ==========================================================

    /*
     * Busca el botón hamburguesa.
     */
    const navigationToggle = document.querySelector(
        "[data-nav-toggle]"
    );

    /*
     * Busca el contenedor del menú.
     */
    const navigation = document.querySelector(
        "[data-navigation]"
    );

    /*
     * Si alguno de los elementos no existe, no ejecutamos
     * la configuración del menú.
     *
     * Esto evita errores en páginas que no tengan navegación.
     */
    if (!navigationToggle || !navigation) {
        return;
    }

    /*
     * Cierra el menú.
     */
    const closeNavigation = () => {
        navigation.classList.remove("is-open");

        navigationToggle.setAttribute(
            "aria-expanded",
            "false"
        );
    };

    /*
     * Abre o cierra el menú al presionar el botón.
     */
    navigationToggle.addEventListener("click", () => {
        const willOpen = !navigation.classList.contains(
            "is-open"
        );

        navigation.classList.toggle(
            "is-open",
            willOpen
        );

        navigationToggle.setAttribute(
            "aria-expanded",
            String(willOpen)
        );
    });

    /*
     * Cierra el menú cuando se selecciona un enlace.
     */
    navigation
        .querySelectorAll("a")
        .forEach((link) => {
            link.addEventListener(
                "click",
                closeNavigation
            );
        });

    /*
     * Cierra el menú si se hace clic fuera.
     */
    document.addEventListener("click", (event) => {
        if (!navigation.classList.contains("is-open")) {
            return;
        }

        const clickedInsideNavigation =
            navigation.contains(event.target);

        const clickedToggle =
            navigationToggle.contains(event.target);

        if (
            clickedInsideNavigation ||
            clickedToggle
        ) {
            return;
        }

        closeNavigation();
    });

    /*
     * Si la pantalla vuelve a ser de escritorio,
     * cerramos el menú móvil.
     */
    window.addEventListener("resize", () => {
        if (window.innerWidth > 900) {
            closeNavigation();
        }
    });

});