"""deckard verify — valida la solución modelo de un ejercicio.

deckard no compila ni corre código por su cuenta: cada lenguaje delega en su herramienta
(`deckard.core.lenguajes`).

- C: `deckard-c verificar --json` (los `tests_funciones` y `ripley check`).
- Python: `deckard-python casos --ocultos --json` (los casos de tests/, sin los mensajes de input()).
- Java: ripley sólo tiene backend de C, así que la solución de solucion/ se compila con el starter y
  se pasan las suites JUnit de tests/ (javac + JUnit Platform, Gradle o Maven; ver `deckard.core.java`).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class ResultadoVerify:
    ejercicio: str
    ok: bool
    detalle: str

    @property
    def marca(self) -> str:
        return "✓" if self.ok else "✗"


from deckard.core.bank import cargar_ejercicio  # noqa: E402
from deckard.core.lenguajes import HerramientaFallo, HerramientaNoDisponible, llamar, perfil  # noqa: E402


def verificar_ejercicio(
    dir_ejercicio: Path,
    ruta_ripley: Optional[str] = None,
    timeout: int = 120,
) -> ResultadoVerify:
    """Valida la solución de la cátedra con la herramienta del lenguaje del ejercicio."""
    dir_ejercicio = Path(dir_ejercicio)
    try:
        ej = cargar_ejercicio(dir_ejercicio)
    except Exception as exc:
        return ResultadoVerify(dir_ejercicio.name, False, f"no se pudo cargar: {exc}")

    if ej.es_java:
        return _verificar_java(dir_ejercicio, ej, timeout)
    if ej.es_python:
        return _verificar_python(dir_ejercicio, ej, timeout)
    return _verificar_c(dir_ejercicio, ej, ruta_ripley, timeout)


def _verificar_c(dir_ejercicio: Path, ej, ruta_ripley: Optional[str], timeout: int) -> ResultadoVerify:
    """`deckard-c verificar`: los tests_funciones contra solucion.c y `ripley check`."""
    argumentos = ["verificar", str(dir_ejercicio), "--tiempo", str(timeout)]
    if ruta_ripley:
        argumentos += ["--ripley", ruta_ripley]
    try:
        datos = llamar(perfil("c"), argumentos, timeout=timeout + 30)
    except (HerramientaNoDisponible, HerramientaFallo) as exc:
        return ResultadoVerify(ej.id, False, str(exc))
    if datos.get("error"):
        return ResultadoVerify(ej.id, False, str(datos["error"]))
    return ResultadoVerify(ej.id, bool(datos.get("ok")), str(datos.get("detalle") or ""))


def _verificar_python(dir_ejercicio: Path, ej, timeout: int) -> ResultadoVerify:
    """Los casos de tests/ contra solucion.py, con la semántica de deckard-python (sin los mensajes
    de input()). Un ejercicio que no se resuelve en Python (`hijitus: false`, sin solucion.py) no
    tiene nada que correr."""

    tests = dir_ejercicio / "tests"
    hay_casos = tests.is_dir() and (any(tests.glob("*.out")) or any(tests.glob("verificacion/*.out")))
    if not (dir_ejercicio / "solucion.py").is_file():
        if not ej.hijitus and not hay_casos:
            return ResultadoVerify(ej.id, True, "sin código: se resuelve en el sitio")
        return ResultadoVerify(ej.id, False, "sin solución de la cátedra (solucion.py)")
    if not hay_casos:
        return ResultadoVerify(ej.id, False, "sin casos en tests/ (NN_<nombre>.in y .out)")
    try:
        datos = llamar(perfil("python"), ["casos", str(dir_ejercicio), "--ocultos"], timeout=timeout)
    except (HerramientaNoDisponible, HerramientaFallo) as exc:
        return ResultadoVerify(ej.id, False, str(exc))
    if datos.get("error"):
        return ResultadoVerify(ej.id, False, datos["error"])
    malos = [f"{c['nombre']}: {c['veredicto']}" + (f" ({c['error']})" if c.get("error") else "")
             for c in datos.get("casos", []) if c.get("veredicto") != "ok"]
    if malos:
        return ResultadoVerify(ej.id, False, "; ".join(malos))
    return ResultadoVerify(ej.id, bool(datos.get("ok")), f"{datos.get('bien')}/{datos.get('total')} casos (deckard-python)")


def _verificar_java(dir_ejercicio: Path, ej, timeout: int) -> ResultadoVerify:
    from deckard.core.java import HerramientaFaltante, ejecutar_tests_java

    if not ej.tiene_solucion:
        return ResultadoVerify(ej.id, False, "sin solución de la cátedra en solucion/ (*.java)")
    if not ej.pruebas_java:
        return ResultadoVerify(ej.id, False, "sin suites JUnit en tests/ (*Test.java)")
    try:
        res = ejecutar_tests_java(dir_ejercicio, ej, timeout=max(timeout, 300))
    except HerramientaFaltante as exc:
        return ResultadoVerify(ej.id, False, str(exc))
    return ResultadoVerify(ej.id, res.ok, res.detalle)
