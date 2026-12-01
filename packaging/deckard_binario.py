"""Punto de entrada del binario de deckard (PyInstaller): el mismo CLI que `deckard` instalado con uv."""

import sys

from deckard.cli import app

if __name__ == "__main__":
    sys.exit(app())
