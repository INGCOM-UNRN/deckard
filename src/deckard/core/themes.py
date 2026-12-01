"""Themes del sitio HTML (`deckard export html --theme <nombre>`).

Un theme es un directorio con `theme.yaml`, `templates/` (Jinja2) y `static/` (se copia a
`<salida>/assets/static/`). Todo theme hereda implícitamente de `default`: la plantilla o el
archivo estático que no tenga se toma, archivo por archivo, del theme `default` incluido en deckard.

Orden de búsqueda de `--theme <nombre>`: la ruta directa (si tiene `/` o es un directorio que
existe) → `./themes/<nombre>/` → `<banco>/../themes/<nombre>/` → `~/.config/deckard/themes/<nombre>/`
→ el built-in `deckard/themes/<nombre>/`.

`themes/` sólo lo usa `deckard export html`; las plantillas de `deckard export <objetivo>
--type=pdf|html` siguen en `templates/`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import jinja2
import markupsafe
import yaml

DIR_BUILTIN_THEMES = Path(__file__).resolve().parent.parent / "themes"
THEME_BASE = "default"
ARCHIVO_THEME = "theme.yaml"
SCHEMA_VERSION = 1


class ThemeError(Exception):
    """Base de los errores de themes."""


class ThemeNoEncontrado(ThemeError):
    """`--theme` no corresponde a ningún directorio (error de uso: código 2)."""


class ThemeInvalido(ThemeError):
    """`theme.yaml` ausente, malformado o con un esquema que no se entiende (código 1)."""


@dataclass
class Theme:
    nombre: str
    version: str
    dir: Path
    cadena: List[Path]                        # el theme y, detrás, `default` (sin repetir)
    tokens_default: Dict[str, str] = field(default_factory=dict)
    assets: List[str] = field(default_factory=list)
    css_extra: List[str] = field(default_factory=list)
    footer_html: Optional[str] = None
    titulo_sitio: Optional[str] = None
    descripcion_sitio: Optional[str] = None

    def plantilla(self, nombre: str) -> Path:
        """La plantilla `templates/<nombre>` del theme o, si no la tiene, la de `default`."""
        for d in self.cadena:
            cand = d / "templates" / nombre
            if cand.is_file():
                return cand
        raise ThemeInvalido(f"Ningún theme de la cadena ({', '.join(map(str, self.cadena))}) tiene templates/{nombre}.")

    def entorno(self) -> jinja2.Environment:
        """Entorno Jinja2 (con autoescape) que resuelve cada plantilla, `{% extends %}` incluido, en la cadena."""
        loader = jinja2.ChoiceLoader([jinja2.FileSystemLoader(str(d / "templates")) for d in self.cadena
                                      if (d / "templates").is_dir()])
        env = jinja2.Environment(loader=loader, autoescape=jinja2.select_autoescape(["html", "xml"], default=True),
                                 trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True)
        env.filters["css"] = valor_css
        return env

    def archivos_estaticos(self) -> Dict[str, Path]:
        """`{ruta relativa en assets/static: origen}`: lo de `default` pisado por lo del theme,
        más los `assets` extra que declare `theme.yaml` (rutas relativas al directorio del theme)."""
        archivos: Dict[str, Path] = {}
        for d in reversed(self.cadena):
            estatico = d / "static"
            if estatico.is_dir():
                for p in sorted(estatico.rglob("*")):
                    if p.is_file():
                        archivos[p.relative_to(estatico).as_posix()] = p
        for extra in self.assets:
            origen = (self.dir / extra)
            if not origen.is_file():
                raise ThemeInvalido(f"{self.dir / ARCHIVO_THEME}: el asset `{extra}` no existe.")
            rel = Path(extra)
            if rel.parts and rel.parts[0] == "static":
                rel = Path(*rel.parts[1:])
            archivos[rel.as_posix()] = origen
        return archivos

    def contexto(self) -> Dict[str, Any]:
        """La variable `theme` de las plantillas."""
        return {"nombre": self.nombre, "version": self.version, "tokens": dict(self.tokens_default),
                "css_extra": list(self.css_extra), "footer_html": self.footer_html}


def valor_css(valor: object) -> markupsafe.Markup:
    """Un token de `tokens_default` seguro dentro de `<style>`: sin `<`, `>`, llaves ni `;`."""
    return markupsafe.Markup(re.sub(r"[<>{};\\]", "", str(valor)))


def _candidatos(nombre: str, dir_banco: Optional[Path]) -> List[Path]:
    candidatos: List[Path] = []
    directa = Path(nombre).expanduser()
    if "/" in nombre or directa.is_dir():
        candidatos.append(directa)
    candidatos.append(Path("themes") / nombre)
    if dir_banco is not None:
        candidatos.append(Path(dir_banco).parent / "themes" / nombre)
    candidatos.append(Path.home() / ".config" / "deckard" / "themes" / nombre)
    candidatos.append(DIR_BUILTIN_THEMES / nombre)
    return candidatos


def resolver_theme(nombre: str, dir_banco: Optional[Path] = None) -> Path:
    """El directorio del theme `nombre` según el orden de búsqueda; `ThemeNoEncontrado` si no hay."""
    for cand in _candidatos(nombre, dir_banco):
        if cand.is_dir():
            return cand
    raise ThemeNoEncontrado(f"No existe el theme «{nombre}» (se buscó en: "
                            + ", ".join(str(c) for c in _candidatos(nombre, dir_banco)) + ").")


def _lista_str(datos: Dict[str, Any], clave: str, archivo: Path) -> List[str]:
    valor = datos.get(clave)
    if valor is None:
        return []
    if not isinstance(valor, list) or not all(isinstance(v, str) for v in valor):
        raise ThemeInvalido(f"{archivo}: `{clave}` tiene que ser una lista de textos.")
    return list(valor)


def leer_theme_yaml(dir_theme: Path) -> Dict[str, Any]:
    """Lee y valida `theme.yaml` (`schema_version: 1`)."""
    archivo = dir_theme / ARCHIVO_THEME
    if not archivo.is_file():
        raise ThemeInvalido(f"{dir_theme}: no tiene {ARCHIVO_THEME}.")
    try:
        datos = yaml.safe_load(archivo.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ThemeInvalido(f"{archivo}: no es YAML válido: {exc}") from None
    if not isinstance(datos, dict):
        raise ThemeInvalido(f"{archivo}: tiene que ser un mapa.")
    if datos.get("schema_version") != SCHEMA_VERSION:
        raise ThemeInvalido(f"{archivo}: `schema_version` tiene que ser {SCHEMA_VERSION} "
                            f"(tiene {datos.get('schema_version')!r}).")
    for clave in ("nombre", "version"):
        if not isinstance(datos.get(clave), (str, int, float)) or str(datos.get(clave)).strip() == "":
            raise ThemeInvalido(f"{archivo}: falta `{clave}` (texto obligatorio).")
    tokens = datos.get("tokens_default") or {}
    if not isinstance(tokens, dict) or not all(isinstance(k, str) and k.startswith("--") for k in tokens):
        raise ThemeInvalido(f"{archivo}: `tokens_default` tiene que ser un mapa de `--propiedad: valor`.")
    for clave in ("footer_html", "titulo_sitio", "descripcion_sitio"):
        if datos.get(clave) is not None and not isinstance(datos.get(clave), str):
            raise ThemeInvalido(f"{archivo}: `{clave}` tiene que ser texto.")
    footer = datos.get("footer_html")
    return {
        "nombre": str(datos["nombre"]),
        "version": str(datos["version"]),
        "tokens_default": {str(k): str(v) for k, v in tokens.items()},
        "assets": _lista_str(datos, "assets", archivo),
        "css_extra": _lista_str(datos, "css_extra", archivo),
        "footer_html": footer,
        "titulo_sitio": datos.get("titulo_sitio"),
        "descripcion_sitio": datos.get("descripcion_sitio"),
    }


def cargar_theme(nombre: str = THEME_BASE, dir_banco: Optional[Path] = None) -> Theme:
    """Resuelve y carga un theme, con `default` como respaldo archivo por archivo."""
    dir_theme = resolver_theme(nombre, dir_banco)
    datos = leer_theme_yaml(dir_theme)
    cadena = [dir_theme]
    base = DIR_BUILTIN_THEMES / THEME_BASE
    if dir_theme.resolve() != base.resolve():
        cadena.append(base)
    return Theme(dir=dir_theme, cadena=cadena, **datos)
