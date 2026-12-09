"""Los comandos sueltos de deckard, agrupados en sub-apps (N-DECKARD-02).

deckard tenía 64 comandos en el primer nivel (`deckard --help` era una lista de una pantalla y
media). Cada uno pasa a su grupo: `bank`, `verify`, `export`, `quality` y `exercise`. El nombre
anterior sigue andando, oculto en la ayuda y con un aviso en stderr, hasta que se retire.

La tabla se aplica después de registrar todos los comandos (el import de cada módulo los registra
con sus decoradores), así que los módulos no cambian.
"""

from __future__ import annotations

import functools
import sys
from typing import Dict, Tuple

import typer

from deckard.cli import _shared

quality_app = typer.Typer(name="quality", help="Calidad de consignas y bancos: terminología, tono, ambigüedad, ortografía, duplicados.", no_args_is_help=True)
exercise_app = typer.Typer(name="exercise", help="Crear y completar ejercicios: esqueletos, variantes, pruebas, rúbricas y diagramas.", no_args_is_help=True)
_shared.app.add_typer(quality_app, name="quality")
_shared.app.add_typer(exercise_app, name="exercise")

GRUPOS = {
    "bank": _shared.bank_app, "verify": _shared.verify_app, "export": _shared.export_app,
    "quality": quality_app, "exercise": exercise_app,
}

# nombre en el primer nivel → (grupo, nombre en el grupo)
REUBICACION: Dict[str, Tuple[str, str]] = {
    # bank
    "stats": ("bank", "stats"), "lint": ("bank", "lint"), "duplicate": ("bank", "duplicate"),
    "deps": ("bank", "deps"), "index": ("bank", "index"), "browse": ("bank", "browse"),
    "organize": ("bank", "organize"), "show": ("bank", "show"), "sync": ("bank", "sync"),
    "graph": ("bank", "graph"), "cache": ("bank", "cache"), "select-prereqs": ("bank", "select-prereqs"),
    "license-manager": ("bank", "license-manager"),
    # verify
    "fuzz": ("verify", "fuzz"), "audit": ("verify", "audit"), "test-harness": ("verify", "test-harness"),
    "multiplex": ("verify", "multiplex"),
    # export
    "export-classroom": ("export", "classroom"), "publish-classroom": ("export", "publish-classroom"),
    "export-moodle": ("export", "moodle"),
    "export-web": ("export", "web"), "export-anki": ("export", "anki"), "anki": ("export", "anki"),
    "export-hints": ("export", "hints"), "hints": ("export", "hints"), "to-md": ("export", "to-md"),
    "from-md": ("export", "from-md"), "bundle-offline": ("export", "bundle-offline"),
    "pack": ("export", "pack"), "pack-zip": ("export", "pack-zip"), "export-zip": ("export", "pack-zip"),
    "unpack": ("export", "unpack"),
    # quality
    "check-terms": ("quality", "terms"), "lint-consigna": ("quality", "consigna"), "check-tone": ("quality", "tone"),
    "check-ambiguity": ("quality", "ambiguity"), "audit-statements": ("quality", "statements"),
    "spellcheck": ("quality", "spellcheck"), "grammar": ("quality", "grammar"),
    "languagetool": ("quality", "languagetool"), "find-duplicates": ("quality", "duplicates"),
    "checklist": ("quality", "checklist"),
    "audit-guide": ("quality", "guide"), "check-load": ("quality", "load"),
    # exercise
    "new": ("exercise", "new"), "variant": ("exercise", "variant"),
    "compose-variant": ("exercise", "compose-variant"),
    "rubric": ("exercise", "rubric"), "failure-hints": ("exercise", "failure-hints"),
    "diagram": ("exercise", "diagram"),
    "ascii-diagram": ("exercise", "ascii-diagram"), "diagram-ascii": ("exercise", "ascii-diagram"),
}


# Lo técnico de C pasó a deckard-c (`deckard.core.lenguajes`). Los nombres viejos (sueltos y en su grupo)
# quedan ocultos y sólo dicen qué comando usar: nombre en deckard → comando de deckard-c.
MOVIDOS_A_DECKARD_C: Dict[Tuple[str, ...], str] = {
    ("init-tests",): "init-tests", ("exercise", "init-tests"): "init-tests",
    ("init-io-files",): "init-io", ("exercise", "init-io-files"): "init-io",
    ("acsl-tests",): "acsl", ("exercise", "acsl-tests"): "acsl",
    ("scaffold",): "scaffold", ("exercise", "scaffold"): "scaffold",
    ("diagram-memory",): "memoria", ("exercise", "diagram-memory"): "memoria",
    ("exercise", "cubrir"): "cubrir",
    ("sanitizers",): "sanitizers", ("audit-sanitizers",): "sanitizers", ("verify", "sanitizers"): "sanitizers",
    ("check-signatures",): "firmas", ("quality", "signatures"): "firmas",
    ("export-notebook",): "notebook", ("export", "notebook"): "notebook",
}


def _movido(ruta: Tuple[str, ...], nuevo: str):
    def comando(ctx: typer.Context) -> None:
        sugerido = " ".join(["deckard-c", nuevo, *ctx.args])
        print(f"`deckard {' '.join(ruta)}` pasó a deckard-c: `{sugerido}` "
              "(lo técnico de C es de deckard-c: https://github.com/INGCOM-UNRN-P1/deckard-c).", file=sys.stderr)
        raise typer.Exit(code=2)
    return comando


def registrar_movidos() -> None:
    for ruta, nuevo in MOVIDOS_A_DECKARD_C.items():
        app = _shared.app if len(ruta) == 1 else GRUPOS[ruta[0]]
        app.command(ruta[-1], hidden=True, add_help_option=False,
                    context_settings={"allow_extra_args": True, "ignore_unknown_options": True})(_movido(ruta, nuevo))


def _con_aviso(callback, viejo: str, nuevo: str):
    @functools.wraps(callback)
    def envoltorio(*args, **kwargs):
        print(f"Aviso: `deckard {viejo}` pasa a `deckard {nuevo}`; el nombre anterior se va a retirar.",
              file=sys.stderr)
        return callback(*args, **kwargs)
    return envoltorio


def aplicar() -> None:
    for info in list(_shared.app.registered_commands):
        destino = REUBICACION.get(info.name or "")
        if destino is None:
            continue
        grupo_nombre, nuevo = destino
        if info.callback is None:
            continue
        grupo = GRUPOS[grupo_nombre]
        if all(c.name != nuevo for c in grupo.registered_commands):
            grupo.command(nuevo, help=info.help)(info.callback)
        info.callback = _con_aviso(info.callback, info.name or "", f"{grupo_nombre} {nuevo}")
        info.hidden = True


aplicar()
registrar_movidos()
