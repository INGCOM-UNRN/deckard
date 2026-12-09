"""Casos de verificación de un ejercicio Python (deckard-python, especificación §3.4).

El sitio los publica sin la salida: solo con la entrada en base64 y la huella de la salida
esperada, así hijitus dice si el programa pasa sin mostrar qué tenía que imprimir.

`huella` es copia de `deckard_python/comparar.py` (y hijitus la reimplementa en
`src/app/casos.ts`): las tres se prueban contra la misma conformidad
(`tests/fixtures/conformidad-casos-python.json`, copia de la de deckard-python).
"""

from __future__ import annotations

import base64
import hashlib
import math
import re
from pathlib import Path
from typing import Dict, List

CIFRAS = 9
_REPR = re.compile(r"^(-?)(\d+)(?:\.(\d+))?(?:e([+-]?\d+))?$")


def lineas(texto: str) -> List[str]:
    ls = [l.rstrip() for l in texto.replace("\r\n", "\n").split("\n")]
    while ls and not ls[-1]:
        ls.pop()
    return ls


def _numero(s: str):
    try:
        x = float(s)
    except ValueError:
        return None
    return x if math.isfinite(x) else None


def _redondeado(x: float) -> str:
    if abs(x) < 1e-12:
        return "0"
    m = _REPR.match(repr(x))
    assert m, repr(x)
    signo, entero, frac, exp = m.group(1), m.group(2), m.group(3) or "", int(m.group(4) or 0)
    digitos = entero + frac
    exp += len(entero)
    sin_ceros = digitos.lstrip("0")
    exp -= len(digitos) - len(sin_ceros)
    digitos = sin_ceros.rstrip("0") or "0"
    if len(digitos) > CIFRAS:
        resto = digitos[CIFRAS:]
        digitos = digitos[:CIFRAS]
        mitad = "5" + "0" * (len(resto) - 1)
        if resto > mitad or (resto == mitad and int(digitos[-1]) % 2 == 1):
            n = str(int(digitos) + 1)
            if len(n) > CIFRAS:
                exp += 1
            digitos = n[:CIFRAS]
        digitos = digitos.rstrip("0") or "0"
    mantisa = digitos[0] + ("." + digitos[1:] if len(digitos) > 1 else "")
    return f"{signo}{mantisa}e{exp - 1}"


def normalizar(salida: str, modo: str = "lineas") -> str:
    if modo == "exacto":
        return salida
    ls = lineas(salida)
    if modo == "lineas":
        return "\n".join(ls)
    if modo == "numeros":
        return "\n".join(" ".join(t if _numero(t) is None else _redondeado(_numero(t)) for t in l.split()) for l in ls)
    raise ValueError(f"modo de comparación desconocido: {modo!r} (exacto, lineas o numeros)")


def huella(salida: str, modo: str = "lineas") -> str:
    return hashlib.sha256(f"hijitus-verificacion\0{modo}\0{normalizar(salida, modo)}".encode("utf-8")).hexdigest()


def casos_verificacion(dir_ejercicio: Path, modo: str) -> List[Dict[str, str]]:
    """Los casos de `tests/verificacion/` como van en la ficha. Un `.out` sin `.in` no tiene entrada."""
    d = Path(dir_ejercicio) / "tests" / "verificacion"
    if not d.is_dir():
        return []
    leer = lambda p: p.read_text(encoding="utf-8") if p.is_file() else ""  # noqa: E731
    out = []
    for n in sorted({p.stem for p in d.iterdir() if p.suffix == ".out" and p.is_file()}):
        entrada = leer(d / f"{n}.in")
        out.append({"nombre": n, "entrada_b64": base64.b64encode(entrada.encode("utf-8")).decode("ascii"),
                    "huella": huella(leer(d / f"{n}.out"), modo)})
    return out
