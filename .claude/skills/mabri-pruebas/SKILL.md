---
name: mabri-pruebas
description: Usar al escribir o correr pruebas de Mabri, antes de entregar un cambio, o cuando Joaquín pide probar un módulo o reporta un error.
---

# Probar Mabri

## Correr

`TEST_DATABASE_URL=... pytest`. La base debe terminar en `_test`; nunca uses la
base de trabajo. Si no hay PostgreSQL disponible, dilo: no lo cambies por SQLite.

`tests/conftest.py` ya entrega `db` (se revierte sola), `usuario`,
`crear_producto`, `caja_abierta`, `cliente` y `cliente_autenticado`.

## Qué probar

Primero lo que mueve dinero o stock. Para cada operación:

1. Funciona y deja todos sus registros: movimiento, caja, estado.
2. Si se rechaza, no deja nada a medias: haz `db.rollback()` y cuenta filas.
3. Se puede anular, y anular dos veces se rechaza.
4. Límites: cero, negativos, stock justo, producto repetido.
5. La ruta sin sesión manda a `/auth/login`.

Los importes esperados se escriben a mano, no se calculan con el mismo código.

## Cuando aparece un error

Escribe una prueba que lo reproduzca, comprueba que falla, corrige y compruébala
de nuevo. Si no se corrige ahora, déjala `xfail(strict=True)` con el código de
su tarea y agrégala al Tablero.

## Informar

Di cuántas pasaron, cuáles fallaron y qué significa cada falla en el mostrador.
Aclara qué no se probó, por ejemplo la pantalla en el navegador.
