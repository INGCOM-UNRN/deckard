"""Un perfil por lenguaje: qué ofrece su sitio y quién hace lo técnico (deckard-c, deckard-python).

deckard publica bancos de C, Java y Python. Lo que corresponde a un solo lenguaje (los `.ripkg` de
ripley, los prototipos y las suites `.c`, el contrato OOP, hijitus) se decide acá, en un solo lugar,
y el sitio, el lint y `verify` le preguntan al perfil del ejercicio en lugar de comparar lenguajes.
Así un banco de Python no explica cómo correr un `.ripkg` y la ficha de un ejercicio Java no lleva
`solucion_c`.

Lo técnico de cada lenguaje (compilar, correr, revisar el código, generar código) no es de deckard:

- C: [deckard-c](https://github.com/INGCOM-UNRN-P1/deckard-c) (`verificar`, `lint`, `suites`…).
- Python: [deckard-python](https://github.com/INGCOM-UNRN/deckard-python) (`casos`).
- Java: el núcleo arma el proyecto y corre JUnit (`core/java.py`); el plugin de Gradle es
  [deckard-java](https://github.com/INGCOM-UNRN-PII/deckard-java).

Se los llama como subproceso, con `--json`: el comando sale de la variable de entorno (`DECKARD_C`,
`DECKARD_PYTHON`, con argumentos), del PATH o del módulo instalado junto a deckard.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence, Tuple

if TYPE_CHECKING:  # pragma: no cover
    from deckard.core.models import Ejercicio


@dataclass(frozen=True)
class PerfilLenguaje:
    clave: str
    nombre: str
    lexer: str
    extension: str
    toolchains: Tuple[str, ...]            # el primero es el de omisión
    archivo_solucion: str                  # dónde va la solución de la cátedra (para los mensajes)
    # Qué ofrece el sitio para este lenguaje.
    ripkg: bool = False                    # un .ripkg por ejercicio y «Cómo practicar con ripley»
    prototipos: bool = False               # `funciones`, `tests_funciones` y la cabecera .h
    suites_descargables: bool = False      # las suites .c (Treadstone y assert.h) de cada consigna
    contrato: bool = False                 # el contrato OOP y la versión del JDK
    multiarchivo: bool = False             # solución y código inicial como árboles de archivos
    hijitus: bool = False                  # .hijitus.md, «Abrir en hijitus» y los casos en la ficha
    descripcion_sitio: str = ""
    practicar_titulo: str = "Cómo practicar"
    practicar_pasos: Tuple[str, ...] = ()  # HTML
    # Quién hace lo técnico: el comando, su variable de entorno y su módulo de Python.
    herramienta: Optional[str] = None
    variable: Optional[str] = None
    modulo: Optional[str] = None
    instalar: str = ""

    @property
    def toolchain(self) -> str:
        return self.toolchains[0]

    def comando(self, ej: "Ejercicio", con_ripkg: bool = True) -> Optional[str]:
        """El comando que corre las pruebas en la máquina del alumno. El de C corre el .ripkg: sin el
        paquete (`--sin-paquetes`) no hay comando que ofrecer."""
        if self.clave == "c":
            return f"ripley run {ej.id}.ripkg" if con_ripkg else None
        if self.clave == "java":
            return "mvn test" if ej.herramienta == "maven" else "gradle test"
        if self.clave == "python":
            return f"python3 {ej.id}.py"
        return None


_PASOS_RIPLEY = (
    "Descargá el paquete <code>.ripkg</code> del ejercicio que quieras resolver.",
    "Corré las pruebas en tu máquina: <code>ripley run &lt;ejercicio&gt;.ripkg</code>",
    "Seguí el ciclo rojo-verde-refactor hasta que pasen todas.",
)

PERFILES: Dict[str, PerfilLenguaje] = {
    "c": PerfilLenguaje(
        clave="c", nombre="C", lexer="c", extension=".c", toolchains=("gcc",), archivo_solucion="solucion.c",
        ripkg=True, prototipos=True, suites_descargables=True,
        descripcion_sitio=("Ejercicios prácticos de C con sus casos de prueba, pistas progresivas y paquetes `.ripkg` "
                           "para verificarlos en tu máquina con `ripley`."),
        practicar_titulo="Cómo practicar con ripley", practicar_pasos=_PASOS_RIPLEY,
        herramienta="deckard-c", variable="DECKARD_C", modulo="deckard_c",
        instalar="uv tool install git+https://github.com/INGCOM-UNRN-P1/deckard-c",
    ),
    "java": PerfilLenguaje(
        clave="java", nombre="Java", lexer="java", extension=".java", toolchains=("javac", "gradle", "maven"),
        archivo_solucion="solucion/ (*.java)", ripkg=True, contrato=True, multiarchivo=True,
        descripcion_sitio=("Ejercicios prácticos de Java y programación orientada a objetos, con sus suites JUnit, "
                           "pistas progresivas y el código inicial de cada práctica."),
        practicar_pasos=(
            "Descargá el código inicial de la práctica (el paquete <code>.ripkg</code> trae el proyecto con "
            "<code>src/main/java</code>, <code>src/test/java</code> y su <code>build.gradle</code>).",
            "Corré las pruebas en tu máquina: <code>gradle test</code>",
            "Seguí el ciclo rojo-verde-refactor hasta que pasen todas.",
        ),
    ),
    "python": PerfilLenguaje(
        clave="python", nombre="Python", lexer="python", extension=".py", toolchains=("python",),
        archivo_solucion="solucion.py", multiarchivo=True, hijitus=True,
        descripcion_sitio=("Ejercicios de Python con pistas progresivas, para resolver en el navegador con hijitus, "
                           "en texto o con bloques."),
        practicar_titulo="Cómo practicar con hijitus",
        practicar_pasos=(
            "Abrí el ejercicio con <strong>▶ Abrir en hijitus</strong>: la consigna y el código inicial se cargan "
            "en el navegador, sin instalar nada.",
            "Probá tu programa con los casos de la consigna antes de entregarlo.",
            "Para trabajar una guía entera, usá <strong>▶ Trabajar en hijitus</strong> desde su página.",
        ),
        herramienta="deckard-python", variable="DECKARD_PYTHON", modulo="deckard_python",
        instalar="uv tool install git+https://github.com/INGCOM-UNRN/deckard-python",
    ),
}

LENGUAJES: Dict[str, Dict[str, str]] = {
    k: {"nombre": p.nombre, "lexer": p.lexer, "extension": p.extension, "toolchain": p.toolchain}
    for k, p in PERFILES.items()
}
TOOLCHAINS_POR_LENGUAJE: Dict[str, tuple] = {k: p.toolchains for k, p in PERFILES.items()}


def perfil(lenguaje: Optional[str]) -> PerfilLenguaje:
    """El perfil de un lenguaje (el de C si no se conoce: es el lenguaje por omisión de un ejercicio)."""
    return PERFILES.get(lenguaje or "c", PERFILES["c"])


# ---------------------------------------------------------------------------- herramientas externas

class HerramientaNoDisponible(RuntimeError):
    """La herramienta del lenguaje (deckard-c, deckard-python) no está instalada."""

    def __init__(self, p: PerfilLenguaje) -> None:
        super().__init__(f"{p.herramienta} no está disponible (instalalo con `{p.instalar}` o definí {p.variable})")
        self.perfil = p


class HerramientaFallo(RuntimeError):
    """La herramienta corrió pero no devolvió el JSON esperado."""


RE_REQUISITO = re.compile(r"^(git\+|https?://)|\s@\s*git\+")


def variable_con_paquete(p: PerfilLenguaje) -> Optional[str]:
    """Un aviso si la variable de la herramienta trae el paquete (`git+https://…`) en lugar del comando:
    el error típico de un workflow que la usa también para `uvx --with`."""
    valor = os.environ.get(p.variable or "", "")
    if p.variable and RE_REQUISITO.search(valor):
        return (f"{p.variable} tiene un paquete ({valor}), no el comando de {p.herramienta}: en el CI, "
                f"poné el paquete en otra variable ({p.variable}_PKG) para `uvx --with` y no definas {p.variable}")
    return None


def comando_herramienta(p: PerfilLenguaje) -> Optional[List[str]]:
    """El comando de la herramienta del lenguaje: su variable de entorno (con argumentos), el del PATH
    o el módulo instalado junto a deckard. None si no hay ninguno (o el lenguaje no tiene)."""
    if not p.herramienta:
        return None
    if p.variable and os.environ.get(p.variable):
        return shlex.split(os.environ[p.variable])
    ruta = shutil.which(p.herramienta)
    if ruta:
        return [ruta]
    if p.modulo and importlib.util.find_spec(p.modulo) is not None:
        return [sys.executable, "-m", p.modulo]
    return None


def llamar(p: PerfilLenguaje, argumentos: Sequence[str], timeout: Optional[float] = None) -> Dict[str, Any]:
    """Corre `<herramienta> <argumentos> --json` y devuelve el JSON. `HerramientaNoDisponible` si no está;
    `HerramientaFallo` si no responde JSON (o se pasa del tiempo)."""
    aviso = variable_con_paquete(p)
    if aviso:
        raise HerramientaFallo(aviso)
    cmd = comando_herramienta(p)
    if cmd is None:
        raise HerramientaNoDisponible(p)
    try:
        proc = subprocess.run([*cmd, *argumentos, "--json"], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise HerramientaFallo(f"tiempo límite de {p.herramienta}") from None
    except OSError as exc:
        raise HerramientaFallo(f"{p.herramienta} no se pudo ejecutar: {exc}") from None
    try:
        datos = json.loads(proc.stdout)
    except ValueError:
        raise HerramientaFallo(f"{p.herramienta} falló: {(proc.stderr or proc.stdout).strip()[:300]}") from None
    if not isinstance(datos, dict):
        raise HerramientaFallo(f"{p.herramienta} no devolvió un objeto JSON")
    return datos
