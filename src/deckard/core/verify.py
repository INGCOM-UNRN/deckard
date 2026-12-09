"""deckard verify — valida la solución modelo de un ejercicio.

C: delegación pura en ripley; deckard no compila por su cuenta: invoca `ripley check` (ubicable vía
PATH o --ripley) sobre el directorio del ejercicio y traduce el resultado al estado del banco.

Java: ripley sólo tiene backend de C, así que la solución de solucion/ se compila con el starter y se
pasan las suites JUnit de tests/ (javac + JUnit Platform, Gradle o Maven; ver `deckard.core.java`).
"""

from __future__ import annotations

import json
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


@dataclass
class ResultadoVerify:
    ejercicio: str
    ok: bool
    detalle: str

    @property
    def marca(self) -> str:
        return "✓" if self.ok else "✗"


from deckard.core.bank import cargar_ejercicio
from deckard.core.function_runner import ejecutar_tests_funciones


def verificar_ejercicio(
    dir_ejercicio: Path,
    ruta_ripley: Optional[str] = None,
    timeout: int = 120,
) -> ResultadoVerify:
    """Valida la solución modelo ejecutando tests granulares de funciones y ripley check."""
    dir_ejercicio = Path(dir_ejercicio)

    # 1. Tests granulares de funciones (si están especificados en el ejercicio)
    try:
        ej = cargar_ejercicio(dir_ejercicio)
    except Exception:
        ej = None

    if ej is not None and ej.es_java:
        return _verificar_java(dir_ejercicio, ej, timeout)
    if ej is not None and ej.es_python:
        return _verificar_python(dir_ejercicio, ej, timeout)

    detalle_fn = ""
    if ej and ej.tests_funciones:
        res_fn = ejecutar_tests_funciones(ej, dir_ejercicio, timeout=min(timeout, 30))
        if not res_fn.ok:
            return ResultadoVerify(
                ejercicio=ej.id,
                ok=False,
                detalle=f"Fallo en tests de funciones: {res_fn.detalle}",
            )
        detalle_fn = f"Tests C: {res_fn.detalle}"

    # Si es un ejercicio puramente de funciones y no tiene tests I/O en tests/
    tests_io = list((dir_ejercicio / "tests").glob("*.in")) if (dir_ejercicio / "tests").is_dir() else []
    if ej and ej.tiene_funciones and not tests_io:
        return ResultadoVerify(dir_ejercicio.name, True, detalle_fn)

    # 2. Verificación estática / dinámica con Ripley (para ejercicios con main() o tests I/O)
    ripley = ruta_ripley or shutil.which("ripley")

    if not ripley:
        if detalle_fn:
            return ResultadoVerify(dir_ejercicio.name, True, detalle_fn)
        return ResultadoVerify(dir_ejercicio.name, False, "ripley no está disponible en PATH")

    if isinstance(ripley, str):
        cmd = shlex.split(ripley) + ["check", str(dir_ejercicio), "--format", "json"]
    else:
        cmd = [str(ripley), "check", str(dir_ejercicio), "--format", "json"]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return ResultadoVerify(dir_ejercicio.name, False, "tiempo límite de ripley")

    ok = False
    resumen = ""
    try:
        data = json.loads(proc.stdout)
        if isinstance(data, dict):
            errores = data.get("errors") or data.get("fallos") or []
            ok = (proc.returncode == 0) and not errores and data.get("ok", True)
            resumen = data.get("summary") or data.get("resumen") or ("✓ OK" if ok else "✗ Fallo en verificación")
    except Exception:
        salida = (proc.stdout + proc.stderr).strip()
        lineas = [l for l in salida.splitlines() if l.strip()]
        ultimo = lineas[-1] if lineas else ""
        ok = (proc.returncode == 0) and ("Fallo" not in salida) and ("✗" not in ultimo)
        resumen = ultimo if lineas else ("✓ OK" if ok else "✗ Fallo")

    if detalle_fn:
        resumen_final = f"{detalle_fn} · {resumen[:100]}"
    else:
        resumen_final = resumen[:160]

    return ResultadoVerify(dir_ejercicio.name, ok, resumen_final)


def _deckard_python() -> Optional[List[str]]:
    """El comando de deckard-python: `DECKARD_PYTHON` (con argumentos), el del PATH o el módulo instalado."""
    import importlib.util
    import os
    import sys

    if os.environ.get("DECKARD_PYTHON"):
        return shlex.split(os.environ["DECKARD_PYTHON"])
    if shutil.which("deckard-python"):
        return [shutil.which("deckard-python")]  # type: ignore[list-item]
    if importlib.util.find_spec("deckard_python") is not None:
        return [sys.executable, "-m", "deckard_python"]
    return None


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
    cmd = _deckard_python()
    if cmd is None:
        return ResultadoVerify(ej.id, False, "deckard-python no está disponible (instalalo o definí DECKARD_PYTHON)")
    try:
        proc = subprocess.run(cmd + ["casos", str(dir_ejercicio), "--ocultos", "--json"],
                              capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return ResultadoVerify(ej.id, False, "tiempo límite de deckard-python")
    try:
        datos = json.loads(proc.stdout)
    except ValueError:
        return ResultadoVerify(ej.id, False, f"deckard-python falló: {(proc.stderr or proc.stdout).strip()[:300]}")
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
