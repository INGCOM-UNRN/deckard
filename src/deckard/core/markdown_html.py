"""Markdown + directivas MyST → HTML para `deckard export html` (sin MyST ni Node).

Conversor puro (sin I/O a disco) sobre `markdown-it-py`:

- `html=False`: el HTML crudo del enunciado se escapa (`#include <stdio.h>` fuera de backticks
  no rompe la página);
- tablas GFM, `$...$` / `$$...$$` (`dollarmath`), el rol `` {doc}`ruta` `` / `` {doc}`Texto <ruta>` ``
  y `` {ref}`etiqueta` ``;
- los bloques ```` ```mermaid ```` (y la directiva `{mermaid}`) salen como `<pre class="mermaid">`
  para que los dibuje `mermaid.js` en el navegador;
- el código se resalta con Pygments (`<div class="highlight"><pre>…`, estilos en `pygments.css`);
- las 14 directivas MyST que usa el banco, con vallas `:::{x}`, `::: {x}` o ```` ```{x} ````,
  sus opciones (`:class:`, `:open:`, `:linenos:`, `:label:`, `:caption:`…) y anidadas
  (`::::{dropdown}` con `:::{hint}` adentro): `tab-set`/`tab-item`, `hint`, `tip`, `note`, `warning`,
  `danger`, `important`, `seealso`, `admonition`, `dropdown`, `solution`, `exercise` y `code-block`.

Los enlaces y las imágenes pasan por `resolver_enlace` / `resolver_imagen`: quien llama decide
cómo se reescriben (`.md` → `.html`, copia de imágenes a `assets/`…).
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, MutableMapping, Optional, Sequence, Tuple

from markdown_it import MarkdownIt
from markdown_it.rules_inline import StateInline
from markdown_it.token import Token
from mdit_py_plugins.anchors import anchors_plugin
from mdit_py_plugins.colon_fence import colon_fence_plugin
from mdit_py_plugins.dollarmath import dollarmath_plugin
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.lexers.special import TextLexer
from pygments.util import ClassNotFound

Resolver = Callable[[str], str]

DIRECTIVAS = (
    "tab-set", "tab-item",
    "hint", "tip", "note", "warning", "danger", "important", "seealso", "admonition",
    "dropdown", "solution", "exercise", "code-block",
)

TITULOS_ADMONITION: Dict[str, str] = {
    "hint": "Pista",
    "tip": "Consejo",
    "note": "Nota",
    "warning": "Advertencia",
    "danger": "Peligro",
    "important": "Importante",
    "seealso": "Ver también",
    "admonition": "Nota",
    "attention": "Atención",
    "caution": "Precaución",
    "error": "Error",
}

# Bloques de diagramas que se cambian por imágenes antes de llegar acá; si alguno queda (SVG faltante
# con --permitir-invalidos) se muestra como código, nunca se interpreta como Markdown.
DIAGRAMAS_CRUDOS = {"estructura", "statics", "plantuml", "puml", "dibu"}

_DIRECTIVA = re.compile(r"^\s*\{(?P<nombre>[A-Za-z][\w:-]*)\}\s*(?P<args>.*?)\s*$")
_OPCION = re.compile(r"^:(?P<clave>[\w-]+):(?:\s+(?P<valor>.*?))?\s*$")
_ROL = re.compile(r"\{(?P<nombre>[a-z][\w:-]*)\}(?P<valla>`+)(?P<cuerpo>.+?)(?P=valla)", re.S)
_TEXTO_DESTINO = re.compile(r"^(?P<texto>.*?)\s*<(?P<destino>[^<>]+)>\s*$", re.S)


@dataclass
class ResultadoMarkdownHtml:
    html: str
    tiene_mermaid: bool = False
    tiene_math: bool = False


# ---------------------------------------------------------------------------
# Opciones de una directiva
# ---------------------------------------------------------------------------

def separar_opciones(contenido: str) -> Tuple[Dict[str, str], str]:
    """(`:clave: valor` del principio, cuerpo). También acepta el bloque YAML `---`…`---` de MyST."""
    lineas = contenido.split("\n")
    opciones: Dict[str, str] = {}
    i = 0
    if lineas and lineas[0].strip() == "---":
        for j in range(1, len(lineas)):
            if lineas[j].strip() == "---":
                for linea in lineas[1:j]:
                    clave, sep, valor = linea.partition(":")
                    if sep and clave.strip():
                        opciones[clave.strip()] = valor.strip()
                i = j + 1
                break
    while i < len(lineas):
        m = _OPCION.match(lineas[i])
        if not m:
            break
        opciones[m.group("clave")] = m.group("valor") or ""
        i += 1
    return opciones, "\n".join(lineas[i:]).lstrip("\n")


def nombre_directiva(info: str) -> Optional[Tuple[str, str]]:
    """`{tab-item} Pista 1` → (`tab-item`, `Pista 1`); None si la valla no es una directiva."""
    m = _DIRECTIVA.match(info or "")
    return (m.group("nombre"), m.group("args")) if m else None


# ---------------------------------------------------------------------------
# Resaltado
# ---------------------------------------------------------------------------

_ALIAS_LEXER = {"": "text", "txt": "text", "plain": "text", "shell": "bash", "sh": "bash", "console": "bash", "h": "c"}


@lru_cache(maxsize=64)
def _lexer(lenguaje: str) -> Any:
    nombre = _ALIAS_LEXER.get(lenguaje.lower(), lenguaje.lower())
    try:
        return get_lexer_by_name(nombre, stripnl=False, ensurenl=True)
    except ClassNotFound:
        return TextLexer(stripnl=False, ensurenl=True)


def resaltar(codigo: str, lenguaje: str = "", linenos: bool = False) -> str:
    """`<div class="highlight"><pre>…</pre></div>` con Pygments (estilos en `pygments.css`)."""
    formateador = HtmlFormatter(cssclass="highlight", linenos="inline" if linenos else False, wrapcode=True)
    return highlight(codigo, _lexer(lenguaje.strip().split()[0] if lenguaje.strip() else ""), formateador)


def hoja_pygments(estilo: str = "default") -> str:
    """La hoja de estilos de Pygments para `.highlight` (la que va en `static/pygments.css`)."""
    return HtmlFormatter(style=estilo, cssclass="highlight").get_style_defs(".highlight")


# ---------------------------------------------------------------------------
# Rol inline {doc}`...` / {ref}`...`
# ---------------------------------------------------------------------------

def _regla_rol(state: StateInline, silent: bool) -> bool:
    if state.src[state.pos] != "{":
        return False
    m = _ROL.match(state.src, state.pos)
    if not m:
        return False
    if not silent:
        token = state.push("myst_role", "", 0)
        token.meta = {"nombre": m.group("nombre"), "cuerpo": m.group("cuerpo").strip()}
        token.content = m.group(0)
    state.pos = m.end()
    return True


def slug_titulo(texto: str) -> str:
    """El `id` de un título, como lo arma MyST: `1. Claridad y expresividad` → `1-claridad-y-expresividad`."""
    slug = re.sub(r"[^\w\s-]", "", texto.strip().lower())
    return re.sub(r"[\s]+", "-", slug).strip("-")


def _texto_por_omision(destino: str) -> str:
    base = Path(destino.partition("#")[0]).stem or destino
    return base.replace("_", " ").replace("-", " ").strip().capitalize() or destino


# ---------------------------------------------------------------------------
# Conversor
# ---------------------------------------------------------------------------

def _attr_clases(*clases: str) -> str:
    return " ".join(c for c in (" ".join(clases)).split() if c)


def _crear_parser() -> MarkdownIt:
    md = MarkdownIt("commonmark", {"html": False, "typographer": False})
    md.enable(["table", "strikethrough"])
    md.use(colon_fence_plugin)
    md.use(dollarmath_plugin, allow_space=False, allow_digits=False, double_inline=True)
    md.inline.ruler.before("backticks", "myst_role", _regla_rol)
    md.use(anchors_plugin, min_level=1, max_level=4, slug_func=slug_titulo)

    def env_de(env: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
        env.setdefault("_estado", {"mermaid": False, "math": False, "tabsets": 0})
        return env

    def renderizar_sub(texto: str, env: MutableMapping[str, Any]) -> str:
        return md.render(texto, env)

    def renderizar_inline(texto: str, env: MutableMapping[str, Any]) -> str:
        return md.renderInline(texto, env)

    # ---- vallas y directivas ------------------------------------------------
    def bloque_mermaid(codigo: str, env: MutableMapping[str, Any]) -> str:
        env_de(env)["_estado"]["mermaid"] = True
        return f'<pre class="mermaid">{html.escape(codigo.strip())}\n</pre>\n'

    def directiva(nombre: str, args: str, contenido: str, env: MutableMapping[str, Any]) -> str:
        opciones, cuerpo = separar_opciones(contenido)
        clases = opciones.get("class", "")
        etiqueta = opciones.get("label") or opciones.get("name")
        id_attr = f' id="{html.escape(etiqueta)}"' if etiqueta else ""

        if nombre == "tab-set":
            return tab_set(cuerpo, clases, env)
        if nombre == "tab-item":  # suelto, fuera de un tab-set
            return (f'<div class="{_attr_clases("tab-item", clases)}"><p class="tab-item-titulo">'
                    f'{renderizar_inline(args, env)}</p>{renderizar_sub(cuerpo, env)}</div>\n')
        if nombre in ("dropdown", "solution") or (nombre in TITULOS_ADMONITION and "dropdown" in clases.split()):
            if nombre == "solution":
                titulo = "Solución"
            elif nombre == "dropdown":
                titulo = args or "Detalles"
            else:
                titulo = args if nombre == "admonition" and args else (args or TITULOS_ADMONITION[nombre])
            abierto = " open" if "open" in opciones else ""
            extra = "" if nombre in ("dropdown", "solution") else f" admonition {nombre}"
            return (f'<details class="{_attr_clases(nombre if nombre in ("dropdown", "solution") else "", extra, clases.replace("dropdown", ""))}"'
                    f'{id_attr}{abierto}><summary>{renderizar_inline(titulo, env)}</summary>\n'
                    f'<div class="details-cuerpo">{renderizar_sub(cuerpo, env)}</div></details>\n')
        if nombre in TITULOS_ADMONITION:
            titulo = args or TITULOS_ADMONITION[nombre]
            return (f'<aside class="{_attr_clases("admonition", nombre, clases)}"{id_attr}>'
                    f'<p class="admonition-title">{renderizar_inline(titulo, env)}</p>\n'
                    f'{renderizar_sub(cuerpo, env)}</aside>\n')
        if nombre == "exercise":
            titulo = "Ejercicio" + (f" — {args}" if args else "")
            return (f'<section class="{_attr_clases("exercise", clases)}"{id_attr}>'
                    f'<p class="exercise-title">{renderizar_inline(titulo, env)}</p>\n'
                    f'{renderizar_sub(cuerpo, env)}</section>\n')
        if nombre in ("code-block", "code", "sourcecode", "code-cell"):
            caption = opciones.get("caption")
            resaltado = resaltar(cuerpo, args, linenos="linenos" in opciones)
            if caption:
                return (f'<figure class="code-block"{id_attr}><figcaption>{renderizar_inline(caption, env)}</figcaption>'
                        f'{resaltado}</figure>\n')
            return resaltado if not id_attr else f'<div class="code-block"{id_attr}>{resaltado}</div>\n'
        if nombre == "mermaid":
            return bloque_mermaid(cuerpo, env)
        if nombre in ("figure", "image"):
            resolver = env.get("resolver_imagen")
            src = resolver(args) if resolver else args
            alt = opciones.get("alt") or ""
            estilo = f' style="width:{html.escape(opciones["width"])}"' if opciones.get("width") else ""
            img = f'<img src="{html.escape(src)}" alt="{html.escape(alt)}" loading="lazy"{estilo}>'
            if nombre == "image":
                return f"<p>{img}</p>\n"
            caption = renderizar_inline(cuerpo.strip(), env) if cuerpo.strip() else ""
            return (f'<figure class="{_attr_clases("figura", clases)}"{id_attr}>{img}'
                    + (f"<figcaption>{caption}</figcaption>" if caption else "") + "</figure>\n")
        if nombre in DIAGRAMAS_CRUDOS:
            return resaltar(cuerpo, "yaml" if nombre in ("dibu", "estructura", "statics") else "text")
        if nombre in ("math",):
            env_de(env)["_estado"]["math"] = True
            return f'<div class="math">\\[{html.escape(cuerpo.strip())}\\]</div>\n'
        # Directiva desconocida: su contenido como Markdown, marcado para que el theme lo pueda estilar.
        titulo_html = f'<p class="directive-title">{renderizar_inline(args, env)}</p>' if args else ""
        return (f'<div class="{_attr_clases("directive", "directive-" + nombre, clases)}"{id_attr}>'
                f'{titulo_html}{renderizar_sub(cuerpo, env)}</div>\n')

    def tab_set(cuerpo: str, clases: str, env: MutableMapping[str, Any]) -> str:
        estado = env_de(env)["_estado"]
        estado["tabsets"] += 1
        prefijo = f"{env.get('prefijo_ids') or 'md'}-tabs-{estado['tabsets']}"
        items: List[Tuple[str, str]] = []
        resto: List[str] = []
        for token in md.parse(cuerpo, env):
            if token.type in ("fence", "colon_fence") and token.level == 0:
                d = nombre_directiva(token.info)
                if d and d[0] == "tab-item":
                    _, sub = separar_opciones(token.content)
                    items.append((d[1] or f"Pestaña {len(items) + 1}", sub))
                    continue
            if token.map is not None and token.level == 0:
                resto.append("\n".join(cuerpo.split("\n")[token.map[0]:token.map[1]]))
        botones: List[str] = []
        paneles: List[str] = []
        for i, (titulo, sub) in enumerate(items):
            activo = i == 0
            botones.append(
                f'<button type="button" role="tab" id="{prefijo}-tab-{i}" aria-controls="{prefijo}-panel-{i}" '
                f'aria-selected="{"true" if activo else "false"}" tabindex="{0 if activo else -1}">'
                f'{renderizar_inline(titulo, env)}</button>')
            paneles.append(
                f'<div role="tabpanel" id="{prefijo}-panel-{i}" aria-labelledby="{prefijo}-tab-{i}"'
                f'{"" if activo else " hidden"}>\n{renderizar_sub(sub, env)}</div>')
        extra = renderizar_sub("\n\n".join(r for r in resto if r.strip()), env) if any(r.strip() for r in resto) else ""
        return (f'<div class="{_attr_clases("tab-set", clases)}"><div class="tab-lista" role="tablist">'
                + "".join(botones) + "</div>\n" + "\n".join(paneles) + "\n" + extra + "</div>\n")

    def regla_fence(self: Any, tokens: Sequence[Token], idx: int, options: Any, env: MutableMapping[str, Any]) -> str:
        token = tokens[idx]
        d = nombre_directiva(token.info)
        if d is not None:
            return directiva(d[0], d[1], token.content, env)
        lenguaje = (token.info or "").strip().split()[0] if (token.info or "").strip() else ""
        if lenguaje == "mermaid":
            return bloque_mermaid(token.content, env)
        if token.type == "colon_fence":  # `:::` sin directiva: un contenedor genérico
            return f'<div class="{_attr_clases("container", lenguaje)}">{renderizar_sub(token.content, env)}</div>\n'
        return resaltar(token.content, lenguaje)

    def regla_code_block(self: Any, tokens: Sequence[Token], idx: int, options: Any, env: MutableMapping[str, Any]) -> str:
        return resaltar(tokens[idx].content, "")

    # ---- enlaces, imágenes y roles -----------------------------------------
    def regla_link_open(self: Any, tokens: Sequence[Token], idx: int, options: Any, env: MutableMapping[str, Any]) -> str:
        token = tokens[idx]
        resolver = env.get("resolver_enlace")
        href = token.attrGet("href")
        if resolver and isinstance(href, str):
            token.attrSet("href", resolver(href))
        return self.renderToken(tokens, idx, options, env)

    def regla_image(self: Any, tokens: Sequence[Token], idx: int, options: Any, env: MutableMapping[str, Any]) -> str:
        token = tokens[idx]
        resolver = env.get("resolver_imagen")
        src = token.attrGet("src")
        if resolver and isinstance(src, str):
            token.attrSet("src", resolver(src))
        token.attrSet("loading", "lazy")
        return self.image(tokens, idx, options, env)

    def regla_rol(self: Any, tokens: Sequence[Token], idx: int, options: Any, env: MutableMapping[str, Any]) -> str:
        meta = tokens[idx].meta
        nombre, cuerpo = meta["nombre"], meta["cuerpo"]
        m = _TEXTO_DESTINO.match(cuerpo)
        texto, destino = (m.group("texto"), m.group("destino").strip()) if m else ("", cuerpo)
        if nombre == "doc":
            resolver = env.get("resolver_enlace")
            ruta = destino if destino.endswith(".md") or "#" in destino else destino + ".md"
            href = resolver(ruta) if resolver else ruta
            return f'<a href="{html.escape(href)}">{html.escape(texto or _texto_por_omision(destino))}</a>'
        if nombre in ("ref", "numref", "prf:ref", "eq"):
            return f'<a href="#{html.escape(destino)}">{html.escape(texto or destino)}</a>'
        if nombre in ("math",):
            env_de(env)["_estado"]["math"] = True
            return f'<span class="math">\\({html.escape(cuerpo)}\\)</span>'
        return f'<code class="role role-{html.escape(nombre)}">{html.escape(texto or cuerpo)}</code>'

    # ---- matemática ---------------------------------------------------------
    def regla_math_inline(self: Any, tokens: Sequence[Token], idx: int, options: Any, env: MutableMapping[str, Any]) -> str:
        env_de(env)["_estado"]["math"] = True
        return f'<span class="math">\\({html.escape(tokens[idx].content)}\\)</span>'

    def regla_math_block(self: Any, tokens: Sequence[Token], idx: int, options: Any, env: MutableMapping[str, Any]) -> str:
        env_de(env)["_estado"]["math"] = True
        return f'<div class="math">\\[{html.escape(tokens[idx].content.strip())}\\]</div>\n'

    def regla_table_open(self: Any, tokens: Sequence[Token], idx: int, options: Any, env: MutableMapping[str, Any]) -> str:
        return '<div class="tabla"><table>\n'

    def regla_table_close(self: Any, tokens: Sequence[Token], idx: int, options: Any, env: MutableMapping[str, Any]) -> str:
        return "</table></div>\n"

    md.add_render_rule("fence", regla_fence)
    md.add_render_rule("colon_fence", regla_fence)
    md.add_render_rule("code_block", regla_code_block)
    md.add_render_rule("link_open", regla_link_open)
    md.add_render_rule("image", regla_image)
    md.add_render_rule("myst_role", regla_rol)
    md.add_render_rule("math_inline", regla_math_inline)
    md.add_render_rule("math_inline_double", regla_math_block)
    md.add_render_rule("math_block", regla_math_block)
    md.add_render_rule("math_block_label", regla_math_block)
    md.add_render_rule("table_open", regla_table_open)
    md.add_render_rule("table_close", regla_table_close)
    return md


@lru_cache(maxsize=1)
def _parser() -> MarkdownIt:
    return _crear_parser()


def renderizar_markdown_html(
    texto: str,
    resolver_enlace: Optional[Resolver] = None,
    resolver_imagen: Optional[Resolver] = None,
    prefijo_ids: str = "md",
) -> ResultadoMarkdownHtml:
    """Markdown (con directivas MyST) → HTML; informa si hace falta cargar mermaid.js o KaTeX.

    `prefijo_ids` distingue los `id` de las pestañas cuando una página junta varios fragmentos.
    """
    env: Dict[str, Any] = {
        "resolver_enlace": resolver_enlace,
        "resolver_imagen": resolver_imagen,
        "prefijo_ids": prefijo_ids,
        "_estado": {"mermaid": False, "math": False, "tabsets": 0},
    }
    salida = _parser().render(texto or "", env)
    estado = env["_estado"]
    return ResultadoMarkdownHtml(html=salida, tiene_mermaid=bool(estado["mermaid"]), tiene_math=bool(estado["math"]))


def renderizar_inline_html(texto: str) -> str:
    """Una línea de Markdown inline (un título, una pista corta) sin `<p>` alrededor."""
    env: Dict[str, Any] = {"_estado": {"mermaid": False, "math": False, "tabsets": 0}}
    return _parser().renderInline(texto or "", env)
