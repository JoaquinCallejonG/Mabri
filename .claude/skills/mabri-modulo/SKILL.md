---
name: mabri-modulo
description: Usar cuando Joaquín dicta cómo quiere que funcione un módulo de Mabri, o pide crear, conectar o ampliar uno (Clientes, Dashboard, Caja, Facturas, etc.).
---

# Construir un módulo de Mabri

Joaquín dicta en sus palabras; tú lo conviertes en una ficha, él la aprueba y
recién entonces se programa.

## 1. Del dictado a la ficha

Lee el código del módulo y, si hay acceso, su nota en el vault
(`02_MODULOS/<Módulo>/`). Copia `docs/fichas/_plantilla.md` a
`docs/fichas/<código>-<nombre>.md` y complétala.

- Conserva sus palabras en "Lo que pidió Joaquín".
- Lo que no dijo y tuviste que decidir va marcado `SUPUESTO`.
- Pregunta solo lo que cambia los datos o el dinero, todo en un mensaje y con
  tu recomendación. El resto, supónlo y márcalo.
- Escribe los casos de prueba en lenguaje de almacén: "vendo 3 panes con 2 en
  stock: se rechaza y el stock sigue en 2".

Muéstrale la ficha y espera su aprobación. No programes antes.

## 2. Construir de abajo hacia arriba

1. Modelo, registrado en `app/models/__init__.py`, y migración.
2. Repository.
3. Prueba del service que falla, luego el service.
4. Schema y ruta con `UsuarioActual`, registrada en `app/main.py`.
5. Plantilla, CSS y JS, reutilizando los estilos de los módulos existentes.

Si el dictado pide varias cosas, entrega primero la más chica que sirva en el
mostrador y deja el resto como tareas nuevas.

## 3. Comprobar

- Pasa las pruebas con la skill `mabri-pruebas`.
- Levanta la app y recorre el flujo en el navegador, incluido un caso de error.
- Pide una revisión al agente `revisor-mabri` y corrige lo que confirme.

## 4. Entregar

Abre un pull request con qué puede hacer ahora Joaquín, cómo probarlo paso a
paso y qué quedó fuera. Después usa la skill `mabri-cierre`.
