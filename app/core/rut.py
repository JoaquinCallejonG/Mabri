"""RUT chileno: un mismo RUT se reconoce aunque se escriba distinto."""

import re


def limpiar(rut: str | None) -> str:
    """Solo cuerpo y dígito verificador: ' 76.123.456-k ' -> '76123456K'."""
    return re.sub(r"[\s.\-]", "", rut or "").upper().lstrip("0")


def digito_verificador(cuerpo: str) -> str:
    suma = sum(
        int(cifra) * (2 + posicion % 6)
        for posicion, cifra in enumerate(reversed(cuerpo))
    )
    resto = 11 - suma % 11
    return {11: "0", 10: "K"}.get(resto, str(resto))


def es_valido(rut: str | None) -> bool:
    limpio = limpiar(rut)
    return bool(re.fullmatch(r"[0-9]{6,8}[0-9K]", limpio)) and (
        digito_verificador(limpio[:-1]) == limpio[-1]
    )


def formatear(rut: str) -> str:
    """'761234560' -> '76.123.456-0'. Lanza ValueError si no es válido."""
    if not es_valido(rut):
        raise ValueError(
            f"El RUT {rut.strip() or 'vacío'} no es válido. Revisa los números y "
            "el dígito después del guion."
        )
    limpio = limpiar(rut)
    return f"{int(limpio[:-1]):,}".replace(",", ".") + f"-{limpio[-1]}"
