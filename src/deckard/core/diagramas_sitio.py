"""Diagramas de los enunciados en el sitio MyST (`deckard export myst`) y en el HTML (`deckard export html`).

Los enunciados se escriben como texto:

- un diagrama de estructura de datos es un bloque ```estructura (o ```statics) con el bloque de
  statics en YAML/JSON, el formato que dibuja alucarD;
- un diagrama mermaid es un bloque ```mermaid.

deckard no dibuja las estructuras: el hook de pre-commit `alucard-diagramas` de alucarD
(`alucard diagramas-md`) las deja versionadas junto al ejercicio, en
`<ejercicio>/diagramas/estructura-<hash>.svg`, con `<hash>` = los 12 primeros dígitos del SHA-1 del
cuerpo del bloque sin espacios al principio ni al final. Acá cada bloque se cambia por esa imagen
(copiada junto a la página) y cada mermaid por la directiva `{mermaid}` de MyST. Un bloque sin su
SVG es un error: el sitio no publica el YAML en crudo.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List

DIR_SVGS = "diagramas"

# Mismas expresiones que `generador_examenes.diagramas` (alucarD): el bloque empieza en la columna 0.
_FENCE_ESTRUCTURA = re.compile(
    r"^(?P<valla>`{3,}|~{3,})[ \t]*(?:estructura|statics)[ \t]*\n(?P<cuerpo>.*?)^(?P=valla)[ \t]*$", re.S | re.M)
_FENCE_MERMAID = re.compile(r"^(?P<valla>`{3,}|~{3,})[ \t]*mermaid[ \t]*\n(?P<cuerpo>.*?)^(?P=valla)[ \t]*$",
                            re.S | re.M)


def nombre_svg(cuerpo: str) -> str:
    """El nombre que `alucard diagramas-md` le da al SVG de un bloque ```estructura."""
    return f"estructura-{hashlib.sha1(cuerpo.strip().encode('utf-8')).hexdigest()[:12]}.svg"


@dataclass
class DiagramasPagina:
    markdown: str
    faltantes: List[str] = field(default_factory=list)   # SVG que el hook todavía no generó


def publicar_diagramas(markdown: str, fuentes: Iterable[Path], pagina: Path) -> DiagramasPagina:
    """Cambia los bloques de diagramas de `markdown` por imágenes para la página `pagina`.

    `fuentes` son los directorios de ejercicio donde buscar `diagramas/<nombre>.svg` (uno para la
    página de un ejercicio; los de todos sus ejercicios para una guía). El SVG se copia a
    `<dir de pagina>/diagramas/`.
    """
    fuentes = list(fuentes)
    res = DiagramasPagina(markdown)

    def estructura(m: re.Match) -> str:
        nombre = nombre_svg(m.group("cuerpo"))
        origen = next((d / DIR_SVGS / nombre for d in fuentes if (d / DIR_SVGS / nombre).is_file()), None)
        if origen is None:
            res.faltantes.append(nombre)
            return m.group(0)
        destino = pagina.parent / DIR_SVGS / nombre
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origen, destino)
        return f"![Diagrama de la estructura]({DIR_SVGS}/{nombre})"

    def mermaid(m: re.Match) -> str:
        return f"{m.group('valla')}{{mermaid}}\n{m.group('cuerpo')}{m.group('valla')}"

    texto = _FENCE_ESTRUCTURA.sub(estructura, markdown)
    res.markdown = _FENCE_MERMAID.sub(mermaid, texto)
    return res


def svgs_faltantes(markdown: str, dir_ejercicio: Path) -> List[str]:
    """Los SVG de los ```estructura de `markdown` que no están en `dir_ejercicio/diagramas/`."""
    return [n for n in (nombre_svg(m.group("cuerpo")) for m in _FENCE_ESTRUCTURA.finditer(markdown))
            if not (dir_ejercicio / DIR_SVGS / n).is_file()]


def mensaje_faltantes(pagina: str, faltantes: List[str], fuentes: Iterable[Path]) -> str:
    dirs = ", ".join(os.fspath(d) for d in fuentes)
    return (f"{pagina}: {len(faltantes)} diagrama(s) ```estructura sin su SVG ({', '.join(faltantes)}) en "
            f"{dirs}. Generalos con `alucard diagramas-md` (hook de pre-commit `alucard-diagramas`) y "
            f"versionalos.")


# ---------------------------------------------------------------------------
# Sitio HTML (`deckard export html`): estructura, {dibu} y PlantUML como SVG pre-generados
# ---------------------------------------------------------------------------
#
# En el sitio HTML no hay plugins de MyST que dibujen nada al construir: cada diagrama tiene que
# estar ya dibujado y versionado junto al ejercicio, en `<ejercicio>/diagramas/`:
#
# - ```estructura / ```statics → `estructura-<hash>.svg` (`alucard diagramas-md` / `dibu sync-md`);
# - la directiva ```{dibu} → `dibu-<hash>.svg` (`deckard exercise diagramas-dibu`);
# - ```plantuml / ```puml / ```{plantuml} → `plantuml-<hash>.svg` (`deckard exercise diagramas-plantuml`).
#
# `<hash>` son los 12 primeros dígitos del SHA-1 del cuerpo del bloque (sin sus opciones `:clave:`)
# sin espacios al principio ni al final. Los ```mermaid quedan intactos: los dibuja mermaid.js en
# el navegador.

_VALLA = r"(?P<valla>`{3,}|~{3,}|:{3,})"
_FENCE_PLANTUML = re.compile(
    rf"^{_VALLA}[ \t]*(?:plantuml|puml|\{{plantuml\}}|\{{uml\}})[^\n]*\n(?P<cuerpo>.*?)^(?P=valla)[ \t]*$", re.S | re.M)
_FENCE_DIBU = re.compile(rf"^{_VALLA}[ \t]*\{{dibu\}}[^\n]*\n(?P<cuerpo>.*?)^(?P=valla)[ \t]*$", re.S | re.M)
_FENCE_ESTRUCTURA_HTML = re.compile(
    rf"^{_VALLA}[ \t]*(?:estructura|statics|\{{estructura\}})[ \t]*\n(?P<cuerpo>.*?)^(?P=valla)[ \t]*$", re.S | re.M)
_OPCION_DIAGRAMA = re.compile(r"^:(?P<clave>[\w-]+):(?:[ \t]+(?P<valor>.*?))?[ \t]*$")


def separar_opciones_diagrama(cuerpo: str) -> tuple[dict[str, str], str]:
    """(`:caption:`, `:width:`… del principio del bloque, fuente del diagrama)."""
    lineas = cuerpo.split("\n")
    opciones: dict[str, str] = {}
    i = 0
    while i < len(lineas) and (m := _OPCION_DIAGRAMA.match(lineas[i])):
        opciones[m.group("clave")] = m.group("valor") or ""
        i += 1
    return opciones, "\n".join(lineas[i:])


def hash_diagrama(fuente: str) -> str:
    return hashlib.sha1(fuente.strip().encode("utf-8")).hexdigest()[:12]


def nombre_svg_tipo(tipo: str, fuente: str) -> str:
    """`estructura-<hash>.svg`, `dibu-<hash>.svg` o `plantuml-<hash>.svg`."""
    return f"{tipo}-{hash_diagrama(fuente)}.svg"


@dataclass
class BloqueDiagrama:
    tipo: str        # estructura | dibu | plantuml
    fuente: str      # cuerpo sin opciones
    opciones: dict[str, str]
    nombre: str      # <tipo>-<hash>.svg


def bloques_diagrama(markdown: str) -> List[BloqueDiagrama]:
    """Los bloques de diagramas que necesitan SVG pre-generado, en orden de aparición."""
    encontrados: List[tuple[int, BloqueDiagrama]] = []
    for tipo, patron in (("estructura", _FENCE_ESTRUCTURA_HTML), ("dibu", _FENCE_DIBU), ("plantuml", _FENCE_PLANTUML)):
        for m in patron.finditer(markdown):
            opciones, fuente = separar_opciones_diagrama(m.group("cuerpo"))
            if tipo == "estructura":  # alucarD hashea el cuerpo entero (sin opciones MyST)
                opciones, fuente = {}, m.group("cuerpo")
            encontrados.append((m.start(), BloqueDiagrama(tipo, fuente, opciones, nombre_svg_tipo(tipo, fuente))))
    return [b for _, b in sorted(encontrados, key=lambda x: x[0])]


@dataclass
class DiagramaFaltante:
    tipo: str
    nombre: str


@dataclass
class DiagramasPaginaHtml:
    markdown: str
    faltantes: List[DiagramaFaltante] = field(default_factory=list)
    copiados: List[str] = field(default_factory=list)


def _figura(url: str, opciones: dict[str, str], alt: str) -> str:
    caption = opciones.get("caption") or opciones.get("alt") or ""
    lineas = [f":::{{figure}} {url}", f":alt: {opciones.get('alt') or caption or alt}"]
    if opciones.get("width"):
        lineas.append(f":width: {opciones['width']}")
    lineas.append("")
    if caption:
        lineas.append(caption)
    lineas.append(":::")
    return "\n".join(lineas)


def publicar_diagramas_html(
    markdown: str,
    fuentes: Iterable[Path],
    dir_assets_diagramas: Path,
    prefijo_url: str,
) -> DiagramasPaginaHtml:
    """Cambia los bloques de estructura, `{dibu}` y PlantUML por figuras con su SVG pre-generado.

    El SVG se busca en `<fuente>/diagramas/` y se copia a `dir_assets_diagramas` (uno solo por hash
    para todo el sitio); la figura apunta a `<prefijo_url>/<nombre>.svg`. Un bloque sin su SVG queda
    como estaba y se informa en `faltantes`. Los ```mermaid no se tocan.
    """
    fuentes = list(fuentes)
    res = DiagramasPaginaHtml(markdown)
    prefijo = prefijo_url.rstrip("/")

    def reemplazar(tipo: str, alt: str):
        def _sub(m: re.Match) -> str:
            opciones: dict[str, str]
            if tipo == "estructura":
                opciones, fuente = {}, m.group("cuerpo")
            else:
                opciones, fuente = separar_opciones_diagrama(m.group("cuerpo"))
            nombre = nombre_svg_tipo(tipo, fuente)
            origen = next((d / DIR_SVGS / nombre for d in fuentes if (d / DIR_SVGS / nombre).is_file()), None)
            if origen is None:
                res.faltantes.append(DiagramaFaltante(tipo, nombre))
                return m.group(0)
            destino = dir_assets_diagramas / nombre
            if not destino.is_file():
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(origen, destino)
            res.copiados.append(nombre)
            return _figura(f"{prefijo}/{nombre}" if prefijo else nombre, opciones, alt)
        return _sub

    texto = _FENCE_ESTRUCTURA_HTML.sub(reemplazar("estructura", "Diagrama de la estructura"), markdown)
    texto = _FENCE_DIBU.sub(reemplazar("dibu", "Diagrama"), texto)
    res.markdown = _FENCE_PLANTUML.sub(reemplazar("plantuml", "Diagrama PlantUML"), texto)
    return res


def mensaje_faltantes_html(pagina: str, faltantes: List[DiagramaFaltante], fuentes: Iterable[Path]) -> str:
    dirs = ", ".join(os.fspath(d) for d in fuentes)
    comandos = {
        "estructura": "`alucard diagramas-md` (hook `alucard-diagramas`)",
        "dibu": "`deckard exercise diagramas-dibu`",
        "plantuml": "`deckard exercise diagramas-plantuml`",
    }
    tipos = sorted({f.tipo for f in faltantes})
    return (f"{pagina}: {len(faltantes)} diagrama(s) sin su SVG pre-generado "
            f"({', '.join(f.nombre for f in faltantes)}) en {dirs}/{DIR_SVGS}. Generalos con "
            + " y ".join(comandos[t] for t in tipos) + " y versionalos.")


class RenderDiagramaError(Exception):
    """El programa que dibuja un diagrama no está instalado o falló."""

    def __init__(self, mensaje: str, falta_programa: bool = False) -> None:
        super().__init__(mensaje)
        self.falta_programa = falta_programa


def _fuente_plantuml(fuente: str) -> str:
    texto = fuente.strip("\n")
    if re.search(r"^\s*@start\w+", texto, re.M):
        return texto + "\n"
    return f"@startuml\n{texto}\n@enduml\n"


def renderizar_plantuml_local(fuente: str, destino: Path) -> Path:
    """Dibuja un bloque PlantUML con `plantuml -tsvg -pipe` (stdin → stdout) en `destino`."""
    import subprocess

    if shutil.which("plantuml") is None:
        raise RenderDiagramaError("No está `plantuml` en el PATH.", falta_programa=True)
    proc = subprocess.run(["plantuml", "-tsvg", "-pipe", "-charset", "UTF-8"], input=_fuente_plantuml(fuente).encode("utf-8"),
                          capture_output=True, check=False, timeout=120)
    if proc.returncode != 0 or not proc.stdout.lstrip().startswith(b"<"):
        raise RenderDiagramaError(f"plantuml falló ({proc.returncode}): {proc.stderr.decode('utf-8', 'replace').strip()[:500]}")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(proc.stdout)
    return destino


def renderizar_dibu_local(fuente: str, destino: Path) -> Path:
    """Dibuja un bloque `{dibu}` (YAML/JSON de dibu) en `destino`.

    Usa `dibu sync-md` sobre un bloque ```estructura temporal: así una lista de bloques sale apilada en
    un solo SVG, como la dibujan dibu-myst y dibu-typst (`dibu render` escribe un archivo por bloque).
    """
    import subprocess
    import tempfile

    if shutil.which("dibu") is None:
        raise RenderDiagramaError("No está `dibu` en el PATH.", falta_programa=True)
    with tempfile.TemporaryDirectory() as tmp:
        documento = Path(tmp) / "bloque.md"
        documento.write_text(f"```estructura\n{fuente.strip()}\n```\n", encoding="utf-8")
        proc = subprocess.run(["dibu", "sync-md", str(documento)], capture_output=True, check=False, timeout=120)
        svgs = sorted((Path(tmp) / DIR_SVGS).glob("*.svg"))
        # Como hook de pre-commit, sync-md sale con 1 cuando escribe un SVG nuevo: vale si lo escribió.
        if not svgs:
            salida = (proc.stderr or proc.stdout).decode("utf-8", "replace").strip()
            raise RenderDiagramaError(f"dibu falló ({proc.returncode}): {salida[:500]}")
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(svgs[0], destino)
    return destino
