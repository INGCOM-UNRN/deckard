"""Diagnóstico de dependencias externas del sistema para Deckard."""

from __future__ import annotations

import shutil
import subprocess
from typing import Any, Dict, List, Optional, Set, Tuple

from rich.console import Console
from rich.table import Table


from pathlib import Path


def chequear_herramienta(comando: str, args_version: str = "--version") -> Dict[str, Any]:
    """Verifica si un comando está disponible en $PATH y obtiene su versión."""
    path = shutil.which(comando)
    if not path:
        return {"disponible": False, "version": None, "ruta": None}
    
    version = "Instalado"
    try:
        res = subprocess.run(
            [comando, args_version],
            capture_output=True,
            text=True,
            timeout=3,
        )
        salida = (res.stdout or res.stderr).strip().splitlines()
        if res.returncode == 0 and salida and not salida[0].startswith("Usage:"):
            version = salida[0]
        else:
            # Si el comando es un script de Python con shebang, intentar leer __version__
            try:
                p = Path(path)
                lineas = p.read_text(encoding="utf-8", errors="ignore").splitlines()
                if lineas and lineas[0].startswith("#!"):
                    shebang_py = lineas[0].lstrip("#!").strip()
                    if shutil.which(shebang_py):
                        proc_ver = subprocess.run(
                            [shebang_py, "-c", f"import {comando}; print(getattr({comando}, '__version__', 'Instalado'))"],
                            capture_output=True,
                            text=True,
                            timeout=2,
                        )
                        if proc_ver.returncode == 0 and proc_ver.stdout.strip():
                            version = proc_ver.stdout.strip()
            except Exception:
                pass
            if version == "Instalado" and salida and not salida[0].startswith("Usage:"):
                version = salida[0]
    except Exception:
        version = "Detectada"
        
    return {"disponible": True, "version": version, "ruta": path}


HERRAMIENTAS = [
    ("gcc", "Compilador GNU C (necesario para verificar ejercicios)", True, "sudo apt install build-essential"),
    ("javac", "Compilador Java (verificar ejercicios Java y compilar sus starters)", False, "sdk install java 21-tem (SDKMAN) o sudo apt install openjdk-21-jdk"),
    ("java", "Máquina virtual Java (correr las suites JUnit)", False, "sdk install java 21-tem (SDKMAN) o sudo apt install openjdk-21-jdk"),
    ("gradle", "Gradle (ejercicios Java con toolchain: gradle)", False, "sdk install gradle"),
    ("mvn", "Maven (ejercicios Java con toolchain: maven)", False, "sdk install maven"),
    ("typst", "Compilador Typst para PDFs de alta calidad", False, "cargo install typst-cli o descargar de github.com/typst/typst"),
    ("daedalus", "Compilador pedagógico con explicaciones en español", False, "uv tool install git+https://github.com/INGCOM-UNRN-P1/daedalus"),
    ("ripley", "Linter pedagógico de cátedra", False, "uv tool install git+https://github.com/INGCOM-UNRN-P1/ripley"),
    ("git", "Control de versiones para gestión de bancos descentralizados", False, "sudo apt install git"),
]


# Lo que exige cada lenguaje/toolchain del banco (el resto queda opcional).
REQUERIDAS_POR_LENGUAJE: Dict[str, Set[str]] = {"c": {"gcc"}, "java": {"javac", "java"}, "python": {"python3"}}
REQUERIDAS_POR_TOOLCHAIN: Dict[str, Set[str]] = {"gradle": {"gradle"}, "maven": {"mvn"}}


def perfil_banco(banco: Optional[Path]) -> Tuple[Set[str], Set[str]]:
    """(lenguajes, toolchains) de los ejercicios del banco; sin banco, C (lo de siempre)."""
    if banco is None or not banco.is_dir():
        return {"c"}, set()
    from deckard.core.bank import buscar_ejercicios

    ejercicios = [ej for _, ej in buscar_ejercicios(banco, recursivo=True)]
    if not ejercicios:
        return {"c"}, set()
    return {ej.lenguaje for ej in ejercicios}, {ej.herramienta for ej in ejercicios}


def requeridas(lenguajes: Set[str], toolchains: Set[str]) -> Set[str]:
    out: Set[str] = set()
    for lenguaje in lenguajes:
        out |= REQUERIDAS_POR_LENGUAJE.get(lenguaje, set())
    for tc in toolchains:
        out |= REQUERIDAS_POR_TOOLCHAIN.get(tc, set())
    return out


def diagnosticar(banco: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Estado de cada herramienta externa (sin imprimir nada).

    Lo requerido sale de los lenguajes del banco: gcc para C; javac y java para Java (y gradle o mvn
    si algún ejercicio los declara). Un banco sólo Java no exige gcc.
    """
    lenguajes, toolchains = perfil_banco(banco)
    exigidas = requeridas(lenguajes, toolchains)
    chequeos = []
    for cmd, desc, _obligatorio, fix in HERRAMIENTAS:
        obligatorio = cmd in exigidas
        if cmd == "java":
            info = chequear_herramienta(cmd, "-version")
        else:
            info = chequear_herramienta(cmd)
        chequeos.append({
            "nombre": cmd,
            "requerido": obligatorio,
            "ok": info["disponible"],
            "detalle": f"{info['version']} ({info['ruta']})" if info["disponible"] else "No encontrado en $PATH",
            "proposito": desc,
            "sugerencia": "" if info["disponible"] else fix,
        })
    if "java" in lenguajes:
        chequeos.append(chequeo_junit())
    chequeos += chequeos_herramientas_de_lenguaje(lenguajes)
    # Proveedor de IA de `deckard improve` (opcional): el mismo diagnóstico que el resto del ecosistema.
    from dataclasses import asdict

    from deckard.core.ia import configuracion
    from yutani import ia

    try:
        chequeos += [asdict(c) for c in ia.diagnostico(configuracion())]
    except ia.ErrorIA as exc:
        chequeos.append({"nombre": "ia", "requerido": False, "ok": False, "detalle": str(exc),
                         "proposito": "deckard improve", "sugerencia": f"Revisá {ia.ruta_configuracion()}"})
    return chequeos


def chequeos_herramientas_de_lenguaje(lenguajes: Set[str]) -> List[Dict[str, Any]]:
    """deckard-c y deckard-python: lo técnico de cada lenguaje (`deckard.core.lenguajes`). Requerida la del
    lenguaje del banco; sin banco, se informan como opcionales."""
    from deckard.core.lenguajes import PERFILES, comando_herramienta, variable_con_paquete

    out = []
    for clave, p in PERFILES.items():
        if not p.herramienta:
            continue
        aviso = variable_con_paquete(p)
        cmd = None if aviso else comando_herramienta(p)
        out.append({
            "nombre": p.herramienta,
            "requerido": clave in lenguajes,
            "ok": cmd is not None,
            "detalle": aviso or (" ".join(cmd) if cmd else f"No encontrado (PATH, ${p.variable} ni el módulo {p.modulo})"),
            "proposito": f"verify, lint y el sitio de los ejercicios {p.nombre}",
            "sugerencia": "" if cmd else p.instalar,
        })
    return out


def chequeo_junit() -> Dict[str, Any]:
    """El jar de JUnit Platform Console, para correr las suites con javac (sin Gradle)."""
    from deckard.core.java import ENV_JUNIT_JAR, JUNIT_PLATFORM_VERSION, buscar_junit_jar

    jar = buscar_junit_jar()
    url = ("https://repo1.maven.org/maven2/org/junit/platform/junit-platform-console-standalone/"
           f"{JUNIT_PLATFORM_VERSION}/junit-platform-console-standalone-{JUNIT_PLATFORM_VERSION}.jar")
    return {
        "nombre": "junit-console", "requerido": False, "ok": jar is not None,
        "detalle": str(jar) if jar else "No encontrado",
        "proposito": "Correr suites JUnit con javac (sin Gradle ni Maven)",
        "sugerencia": "" if jar else f"descargarlo en ~/.cache/deckard/ ({url}) o definir {ENV_JUNIT_JAR}",
    }


def informe_json(chequeos: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Sobre JSON común de `doctor --json` (schema_version 1.0.0)."""
    from deckard import __version__

    return {
        "schema_version": "1.0.0",
        "herramienta": "deckard",
        "version": __version__,
        "ok": all(c["ok"] for c in chequeos if c["requerido"]),
        "chequeos": chequeos,
    }


def ejecutar_diagnostico_doctor(console: Optional[Console] = None, banco: Optional[Path] = None) -> bool:
    """Ejecuta y muestra el diagnóstico integral de herramientas requeridas y opcionales."""
    cons = console or Console()
    tabla = Table(title="🏥 Diagnóstico del Entorno de Deckard (doctor)", border_style="cyan")
    tabla.add_column("Herramienta", style="bold white")
    tabla.add_column("Estado", justify="center")
    tabla.add_column("Versión / Ruta", style="dim")
    tabla.add_column("Propósito / Acción sugerida", style="yellow")

    todo_ok = True
    for chequeo in diagnosticar(banco):
        if chequeo["ok"]:
            estado = "[bold green]✓ OK[/bold green]"
            detalles = chequeo["detalle"]
            accion = chequeo["proposito"]
        else:
            if chequeo["requerido"]:
                estado = "[bold red]✗ Faltante (Crítico)[/bold red]"
                todo_ok = False
            else:
                estado = "[yellow]! Opcional[/yellow]"
            detalles = f"[dim]{chequeo['detalle'] or 'No encontrado en $PATH'}[/dim]"
            accion = f"{chequeo['proposito']} ↳ Instalar: {chequeo['sugerencia']}"
        tabla.add_row(chequeo["nombre"], estado, detalles, accion)

    cons.print(tabla)
    return todo_ok
