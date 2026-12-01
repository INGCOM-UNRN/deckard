"""Construye `deckard` como binario autocontenido con PyInstaller (docs/deckard-java.md, §8).

El binario lo usa el plugin de Gradle `deckard-java` en máquinas sin Python (laboratorios):

    uv run --with pyinstaller python packaging/construir_binario.py     # → dist/deckard[.exe]

Incluye los themes, las plantillas y los datos de yutani; los comandos importan módulos de deckard
de forma diferida, así que se recolectan todos los submódulos.
"""

from __future__ import annotations

import platform
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def argumentos(salida: Path) -> list[str]:
    return [
        str(RAIZ / "packaging" / "deckard_binario.py"),
        "--name", "deckard",
        "--onefile",
        "--noconfirm",
        "--clean",
        "--distpath", str(salida),
        "--workpath", str(RAIZ / "build" / "pyinstaller"),
        "--specpath", str(RAIZ / "build" / "pyinstaller"),
        "--collect-submodules", "deckard",
        "--collect-data", "deckard",
        "--collect-submodules", "yutani",
        "--collect-data", "yutani",
        "--collect-data", "pygments",
        "--collect-submodules", "pygments",
        "--collect-submodules", "mdit_py_plugins",
        # Opcionales pesados que no hacen falta para `practica`, `export` ni `bank`.
        "--exclude-module", "weasyprint",
        "--exclude-module", "tkinter",
    ]


def main() -> int:
    import PyInstaller.__main__

    salida = RAIZ / "dist"
    PyInstaller.__main__.run(argumentos(salida))
    binario = salida / ("deckard.exe" if platform.system() == "Windows" else "deckard")
    print(f"✓ {binario} ({binario.stat().st_size // (1024 * 1024)} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
