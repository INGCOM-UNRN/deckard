"""Sitio HTML del banco sin MyST (`deckard export html`): páginas con themes, `.md`, `.json` y `.ripkg`.

Reemplaza a `deckard export myst` + `myst build --html`: genera un sitio estático autocontenido,
listo para GitHub Pages (`.nojekyll`, `404.html`, `--base-url`), con un theme Jinja2
(`deckard.core.themes`) y Markdown + directivas MyST convertidas en Python
(`deckard.core.markdown_html`). La carga del banco, las guías, los paquetes y el temario se
reutilizan de `deckard.core.sitio`, que sigue atendiendo a `export myst` y `export apunte`.

Salida:

    index.html, 404.html, .nojekyll, grafo_tematico.html
    consignas/<tema>/<id>.html | .md | .json, consignas/<tema>/tema-<tema>.html
    guias/<slug>.html
    assets/diagramas/<tipo>-<hash>.svg, assets/ejercicios/<id>/<archivo>, assets/static/…
    paquetes/<id>.ripkg, paquetes/catalogo.json

El build es atómico: se arma en un directorio hermano de la salida y sólo reemplaza a la salida
anterior si no hubo errores bloqueantes (o si se pidió `permitir_invalidos`).
"""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlsplit

import yaml

from deckard import __version__
from deckard.core.diagramas_sitio import (
    DiagramaFaltante,
    mensaje_faltantes_html,
    publicar_diagramas_html,
)
from deckard.core.export import renderizar_ejercicio_md
from deckard.core.export_plantillas import cargar_tests_ejercicio, desplegar_contratos
from deckard.core.huella_casos import casos_verificacion, pruebas_publicadas
from deckard.core.hijitus import consigna_hijitus_md, enlace_guia_hijitus, enlace_hijitus, figuras_a_imagenes, url_repositorio
from deckard.core.lenguajes import HerramientaFallo, HerramientaNoDisponible, llamar, perfil
from deckard.core.markdown_html import (
    ResultadoMarkdownHtml,
    hoja_pygments,
    renderizar_inline_html,
    renderizar_markdown_html,
    resaltar,
)
from deckard.core.models import NivelBloom
from deckard.core.relaciones import ayudas_locales, cadena_base, grafo_relaciones, normalizar_ruta
from deckard.core.sitio import (
    ARCHIVO_CATALOGO,
    BLOOM_NOMBRES,
    DIR_CONSIGNAS,
    DIR_GUIAS,
    DIR_PAQUETES,
    EjercicioSitio,
    GuiaSitio,
    SitioError,
    Temario,
    _bloque_teoria,
    _enlaces_apunte,
    _entrada_ejercicio,
    _por_tema,
    _rel,
    _validar_salida,
    cargar_banco_sitio,
    cargar_guias_sitio,
    cargar_temario,
    datos_grafo_tematico,
    empaquetar_publicables,
    verificar_paquetes,
)
from deckard.core.themes import Theme, cargar_theme
from deckard.core.trazabilidad import SitioApunte, archivos_del_toc, sitio_apunte, url_enunciados_html

FORMATO_CATALOGO_HTML = 2
FORMATO_FICHA = 1
SCHEMA_JSON = 1
TITULO_POR_OMISION = "Banco de ejercicios"

# Facetas del catálogo que se pueden configurar en temas.yaml (`facetas: [cursada, familia…]`),
# además de los filtros fijos (unidad, tema, Bloom, dificultad, etiqueta y prerrequisito).
FACETAS_SOPORTADAS: Dict[str, str] = {
    "cursada": "Cursada", "subtema": "Subtema", "familia": "Familia", "tipo": "Tipo",
    "tipo_entrega": "Entrega", "lenguaje": "Lenguaje", "modulo": "Módulo",
}

DIR_ASSETS = "assets"
DIR_DIAGRAMAS = f"{DIR_ASSETS}/diagramas"
DIR_ASSETS_EJERCICIOS = f"{DIR_ASSETS}/ejercicios"
DIR_STATIC = f"{DIR_ASSETS}/static"

CAMPOS_FUERA_DEL_CATALOGO = ("funciones", "origen", "apunte", "tema_titulo")

TIPOS_ADVERTENCIA = ("svg_faltante", "apunte_slug", "guia_vacia")


# ---------------------------------------------------------------------------
# Rutas y URL
# ---------------------------------------------------------------------------

def normalizar_base_url(base_url: Optional[str]) -> str:
    """`/enunciados/` → `/enunciados`; `""` o `/` → `""` (raíz, enlaces relativos)."""
    base = (base_url or "").strip()
    return base.rstrip("/")


def pagina_ejercicio_html(e: EjercicioSitio) -> str:
    return f"{DIR_CONSIGNAS}/{e.ejercicio.tema}/{e.ejercicio.id}.html"


def pagina_tema_html(tema: str) -> str:
    return f"{DIR_CONSIGNAS}/{tema}/tema-{tema}.html"


def pagina_guia_html(g: GuiaSitio) -> str:
    return f"{DIR_GUIAS}/{g.slug}.html"


def _sin_ext(ruta: str) -> str:
    return ruta.rsplit(".", 1)[0]


class Enlazador:
    """Arma los `href` del sitio: absolutos bajo `base_url` o, si no hay, relativos a la página."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url

    def url(self, destino: str, desde: str) -> str:
        """`destino` y `desde` son rutas relativas a la raíz de la salida."""
        destino, sep, ancla = destino.partition("#")
        if self.base_url:
            href = f"{self.base_url}/{destino}" if destino else f"{self.base_url}/"
        elif destino:
            href = _rel(destino, desde)
        else:
            href = _rel("index.html", desde)
        return href + (f"#{ancla}" if sep else "")

    def raiz(self, desde: str) -> str:
        """Prefijo para llegar a la raíz desde una página (`../../` o `<base_url>/`)."""
        if self.base_url:
            return f"{self.base_url}/"
        profundidad = len(Path(desde).parent.parts)
        return "../" * profundidad


def _es_externo(href: str) -> bool:
    partes = urlsplit(href)
    return bool(partes.scheme or partes.netloc) or href.startswith(("#", "/", "mailto:", "data:"))


# ---------------------------------------------------------------------------
# Resultado
# ---------------------------------------------------------------------------

@dataclass
class Advertencia:
    tipo: str        # svg_faltante | apunte_slug | guia_vacia | deckard_c_faltante
    origen: str
    mensaje: str

    def como_dict(self) -> Dict[str, str]:
        return {"tipo": self.tipo, "origen": self.origen, "mensaje": self.mensaje}


@dataclass
class ResumenHtml:
    salida: Path
    ejercicios: int = 0
    guias: List[GuiaSitio] = field(default_factory=list)
    guias_vacias: List[GuiaSitio] = field(default_factory=list)
    paquetes: int = 0
    no_publicados: int = 0
    invalidos: List[Tuple[Path, str]] = field(default_factory=list)
    fallidos_pack: List[Tuple[str, str]] = field(default_factory=list)
    paquetes_invalidos: List[Tuple[str, str]] = field(default_factory=list)
    advertencias: List[Advertencia] = field(default_factory=list)
    errores: List[Advertencia] = field(default_factory=list)  # svg_faltante / apunte_slug bloqueantes
    publicado: bool = False                                   # la salida se reemplazó
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.publicado and self.error is None

    def como_json(self) -> Dict[str, Any]:
        return {
            "schema_version": SCHEMA_JSON,
            "ok": self.ok,
            "error": self.error,
            "salida": os.fspath(self.salida),
            "ejercicios": self.ejercicios,
            "guias": len(self.guias),
            "paquetes": self.paquetes,
            "no_publicados": self.no_publicados,
            "invalidos": [{"ruta": os.fspath(r), "error": e} for r, e in self.invalidos],
            "fallidos_pack": [{"id": i, "error": e} for i, e in self.fallidos_pack],
            "paquetes_invalidos": [{"id": i, "error": e} for i, e in self.paquetes_invalidos],
            "advertencias": [a.como_dict() for a in self.errores + self.advertencias],
        }


# ---------------------------------------------------------------------------
# Utilidades de datos
# ---------------------------------------------------------------------------

_BLOOM_POR_NOMBRE = {n.name.lower(): int(n) for n in NivelBloom}
_BLOOM_POR_NOMBRE.update({"crear": 5, "evaluar / crear": 5, "evaluar_crear": 5})


def _clave_bloom(clave: Any) -> Optional[int]:
    if isinstance(clave, int) and 1 <= clave <= 5:
        return clave
    texto = str(clave).strip().lower()
    texto = texto[1:] if re.fullmatch(r"b[1-5]", texto) else texto
    if texto.isdigit() and 1 <= int(texto) <= 5:
        return int(texto)
    return _BLOOM_POR_NOMBRE.get(texto)


def distribucion_bloom(g: GuiaSitio) -> Dict[str, int]:
    """Siempre `{"1": n, …, "5": n}`: la de la guía (por número o nombre de nivel) o la de sus ejercicios."""
    dist = {str(i): 0 for i in range(1, 6)}
    declarada = g.datos.get("distribucion_bloom")
    usado = False
    if isinstance(declarada, dict):
        for clave, valor in declarada.items():
            nivel = _clave_bloom(clave)
            try:
                cantidad = int(valor)
            except (TypeError, ValueError):
                continue
            if nivel is not None:
                dist[str(nivel)] += cantidad
                usado = True
    if not usado:
        for e in g.ejercicios:
            dist[str(int(e.ejercicio.bloom))] += 1
    return dist


def _cabecera_h(e: EjercicioSitio) -> Optional[str]:
    """Los prototipos de un ejercicio C (la cabecera del ejercicio, o la generada desde `funciones`)."""
    ej = e.ejercicio
    if not ej.perfil.prototipos:
        return None
    if ej.header_c and ej.header_c.strip():
        return ej.header_c
    if ej.funciones:
        return ej.generar_cabecera_c()
    return None


def _solucion_visible(e: EjercicioSitio, incluir_soluciones: bool) -> bool:
    ej = e.ejercicio
    return bool(incluir_soluciones and ej.solucion_publicable and ej.tiene_solucion)


def _archivos_codigo(archivos: Dict[str, str], lenguaje: str) -> List[Dict[str, str]]:
    """`[{ruta, html}]` de las fuentes de un árbol (rutas de paquete), resaltadas con el lexer del archivo."""
    from deckard.core.java import ruta_paquete

    out = []
    for rel in sorted(archivos):
        ruta = ruta_paquete(rel)
        lexer = {".java": "java", ".c": "c", ".h": "c", ".gradle": "groovy", ".kts": "kotlin", ".xml": "xml",
                 ".md": "markdown", ".properties": "properties"}.get(Path(rel).suffix, lenguaje if rel.endswith(".java") else "text")
        out.append({"ruta": ruta, "html": resaltar(archivos[rel], lexer)})
    return out


def _visibilidad(e: EjercicioSitio) -> str:
    v = e.ejercicio.visibilidad_solucion
    return str(getattr(v, "value", v) or "desplegable")


def _valor(v: Any) -> Any:
    return getattr(v, "value", v)


_MENCION_CODIGO = re.compile(r"(?<![\[`])`(?P<ruta>\.{0,2}/?[\w./-]+)`(?![\]`(])")


def enlazar_menciones_de_ayuda(md: str, rutas: set) -> str:
    """`` `./documentacion/PATRONES.md` `` → enlace a esa ayuda, si es un archivo de ayuda del ejercicio."""
    if not rutas:
        return md

    def cambiar(m: re.Match) -> str:
        return f"[{m.group(0)}]({m.group('ruta')})" if normalizar_ruta(m.group("ruta")) in rutas else m.group(0)
    return _MENCION_CODIGO.sub(cambiar, md)


def leer_config_sitio(temas: Optional[Path]) -> Dict[str, Any]:
    """`titulo`, `descripcion`, `lenguaje` y `facetas` de la raíz de temas.yaml (los que estén)."""
    if temas is None or not temas.is_file():
        return {}
    try:
        datos = yaml.safe_load(temas.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError:
        return {}
    if not isinstance(datos, dict):
        return {}
    return {k: datos[k] for k in ("titulo", "descripcion", "lenguaje", "facetas", "repositorio", "rama")
            if datos.get(k) is not None}


def _raiz_git(banco: Path) -> Optional[Path]:
    """La raíz del repositorio git que contiene `banco` (para las rutas de «Ver en el repositorio»)."""
    try:
        res = subprocess.run(["git", "-C", os.fspath(banco), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=False, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return Path(res.stdout.strip()).resolve() if res.returncode == 0 and res.stdout.strip() else None


def facetas_configuradas(config: Dict[str, Any], origen: str = "temas.yaml") -> List[Dict[str, str]]:
    """`[{campo, titulo}]` de `facetas` (nombres sueltos o `{campo, titulo}`); `SitioError` si no se soporta."""
    facetas: List[Dict[str, str]] = []
    for item in config.get("facetas") or []:
        campo = item if isinstance(item, str) else (item or {}).get("campo") if isinstance(item, dict) else None
        if not campo or campo not in FACETAS_SOPORTADAS:
            raise SitioError(f"{origen}: faceta {item!r} no soportada (opciones: {', '.join(FACETAS_SOPORTADAS)}).")
        titulo = (item.get("titulo") if isinstance(item, dict) else None) or FACETAS_SOPORTADAS[campo]
        facetas.append({"campo": str(campo), "titulo": str(titulo)})
    return facetas



def calcular_hash_build(theme: Theme, ejercicios: Iterable[EjercicioSitio], extras: Iterable[Path] = ()) -> str:
    """SHA-1 corto y determinista de los assets del theme y de las fuentes publicadas (por ruta)."""
    h = hashlib.sha1()
    h.update(__version__.encode())
    for rel, origen in sorted(theme.archivos_estaticos().items()):
        h.update(rel.encode())
        h.update(origen.read_bytes())
    for e in sorted(ejercicios, key=lambda x: x.ejercicio.id):
        for p in sorted(x for x in e.dir.rglob("*") if x.is_file()):
            h.update(p.relative_to(e.dir).as_posix().encode())
            h.update(p.read_bytes())
    for p in sorted(extras):
        if p.is_file():
            h.update(p.read_bytes())
    for nombre in ("tokens", "css_extra", "footer_html"):
        h.update(json.dumps(theme.contexto()[nombre], sort_keys=True).encode())
    return h.hexdigest()[:10]


_SSH_SCP = re.compile(r"^(?:[^@]+@)?([^:/]+):(.+)$")


def _normalizar_url_repo(remoto: str) -> Optional[str]:
    """Convierte una URL de remoto git (HTTPS o SSH) en la URL HTTPS base del repositorio, sin credenciales."""
    remoto = remoto.strip()
    if not remoto:
        return None
    if remoto.startswith(("http://", "https://")):
        partes = urlsplit(remoto)
        host = partes.hostname
        if not host:
            return None
        puerto = f":{partes.port}" if partes.port else ""
        ruta = partes.path.rstrip("/")
        if ruta.endswith(".git"):
            ruta = ruta[:-4]
        return f"{partes.scheme}://{host}{puerto}{ruta}" if ruta else None
    if remoto.startswith("ssh://"):
        partes = urlsplit(remoto)
        host = partes.hostname
        ruta = partes.path.rstrip("/")
        if ruta.endswith(".git"):
            ruta = ruta[:-4]
        return f"https://{host}{ruta}" if host and ruta else None
    m = _SSH_SCP.match(remoto)
    if m:
        host, ruta = m.group(1), m.group(2).lstrip("/").rstrip("/")
        if ruta.endswith(".git"):
            ruta = ruta[:-4]
        return f"https://{host}/{ruta}" if ruta else None
    return None


def _info_ultimo_commit(banco: Path) -> Optional[Dict[str, Optional[str]]]:
    """Metadatos del último commit del repositorio que contiene `banco` (o `None` si no hay git)."""
    try:
        res = subprocess.run(
            ["git", "-C", os.fspath(banco), "log", "-1", "--format=%H%n%h%n%cI"],
            capture_output=True, text=True, check=False, timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    lineas = [l.strip() for l in res.stdout.splitlines() if l.strip()]
    if len(lineas) < 3:
        return None
    sha, corto, fecha_iso = lineas[0], lineas[1], lineas[2]
    try:
        fecha = datetime.fromisoformat(fecha_iso).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        fecha = fecha_iso[:10]

    repo_url: Optional[str] = None
    try:
        rem = subprocess.run(
            ["git", "-C", os.fspath(banco), "remote", "get-url", "origin"],
            capture_output=True, text=True, check=False, timeout=5,
        )
        if rem.returncode == 0:
            repo_url = _normalizar_url_repo(rem.stdout)
    except (OSError, subprocess.SubprocessError):
        repo_url = None

    if repo_url is None:
        servidor = os.environ.get("GITHUB_SERVER_URL", "").rstrip("/")
        repo_env = os.environ.get("GITHUB_REPOSITORY", "").strip("/")
        if servidor and repo_env:
            repo_url = f"{servidor}/{repo_env}"

    return {
        "sha": sha,
        "corto": corto,
        "fecha_iso": fecha_iso,
        "fecha": fecha,
        "url": f"{repo_url}/commit/{sha}" if repo_url else None,
    }


# ---------------------------------------------------------------------------
# Validación de `--apunte`
# ---------------------------------------------------------------------------

def validar_slugs_apunte(temario: Temario, dir_apunte: Path) -> List[Tuple[str, str]]:
    """(origen, mensaje) de cada página del apunte de temas.yaml que no está en el TOC de su myst.yml."""
    toc = set(archivos_del_toc(dir_apunte / "myst.yml"))
    problemas: List[Tuple[str, str]] = []
    for tema, rutas in sorted(temario.apunte.items()):
        for ruta in rutas:
            pagina = ruta.partition("#")[0]
            if pagina not in toc:
                problemas.append((f"temas.yaml: tema {tema}", f"`{ruta}` no está en el TOC de {dir_apunte / 'myst.yml'}"))
    for regla, info in sorted(temario.reglas.items()):
        ruta_regla = info.get("apunte")
        if ruta_regla and ruta_regla.partition("#")[0] not in toc:
            problemas.append((f"temas.yaml: regla {regla}", f"`{ruta_regla}` no está en el TOC de {dir_apunte / 'myst.yml'}"))
    return problemas


# ---------------------------------------------------------------------------
# `.md` publicable
# ---------------------------------------------------------------------------

_APERTURA = re.compile(r"^(?P<sangria>[ \t]*)(?P<valla>:{3,}|`{3,})[ \t]*\{(?P<nombre>dropdown|solution)\}[ \t]*(?P<args>[^\n]*)$")
_OPCION_MD = re.compile(r"^[ \t]*:(?P<clave>[\w-]+):(?:[ \t]+(?P<valor>.*?))?[ \t]*$")


def normalizar_desplegables_md(md: str) -> str:
    """Las directivas `dropdown` / `solution` (también anidadas) como `<details>` de HTML estándar.

    Así el `.md` publicado se lee bien en cualquier visor de Markdown (GitHub, editores); el resto
    de las directivas (`admonition`, `tab-set`…) quedan como MyST.
    """
    lineas = md.split("\n")
    salida: List[str] = []
    i = 0
    while i < len(lineas):
        m = _APERTURA.match(lineas[i])
        if not m:
            salida.append(lineas[i])
            i += 1
            continue
        valla, sangria = m.group("valla"), m.group("sangria")
        cierre = re.compile(rf"^[ \t]*{re.escape(valla[0])}{{{len(valla)},}}[ \t]*$")
        j = i + 1
        while j < len(lineas) and not cierre.match(lineas[j]):
            j += 1
        cuerpo = lineas[i + 1:j]
        opciones: Dict[str, str] = {}
        while cuerpo and (mo := _OPCION_MD.match(cuerpo[0])):
            opciones[mo.group("clave")] = mo.group("valor") or ""
            cuerpo = cuerpo[1:]
        nombre, args = m.group("nombre"), m.group("args").strip()
        titulo = "Solución" if nombre == "solution" else (args or "Detalles")
        abierto = " open" if "open" in opciones else ""
        interior = normalizar_desplegables_md("\n".join(cuerpo).strip("\n"))
        salida += [f"{sangria}<details{abierto}>", f"{sangria}<summary>{titulo}</summary>", "", interior, "",
                   f"{sangria}</details>"]
        i = j + 1
    return "\n".join(salida)


_IMAGEN_MD = re.compile(r"(!\[[^\]]*\]\()(?P<src>[^)\s]+)((?:\s+\"[^\"]*\")?\))")
_ADMONITION_RIPKG = re.compile(r"^::: \{admonition\} 📦[^\n]*\n.*?^:::[ \t]*\n", re.S | re.M)


# ---------------------------------------------------------------------------
# Constructor
# ---------------------------------------------------------------------------

@dataclass
class OpcionesHtml:
    banco: Path
    salida: Path
    dir_guias: Optional[Path] = None
    temas: Optional[Path] = None
    dir_apunte: Optional[Path] = None
    theme: str = "default"
    base_url: str = ""
    incluir_soluciones: bool = True
    agrupar_unidades: bool = False
    paquetes: bool = True
    md: bool = True
    permitir_invalidos: bool = False


class _Constructor:
    def __init__(self, op: OpcionesHtml, theme: Theme, temario: Temario, apunte: Optional[SitioApunte],
                 tmp: Path, resumen: ResumenHtml) -> None:
        self.op = op
        self.theme = theme
        self.temario = temario
        self.apunte = apunte
        self.tmp = tmp
        self.resumen = resumen
        self.enlaces = Enlazador(normalizar_base_url(op.base_url))
        self.env = theme.entorno()
        self.base_publica = temario.sitios.get("enunciados") or self.enlaces.base_url
        self.ejercicios: List[EjercicioSitio] = []
        self.guias: List[GuiaSitio] = []
        self.paquetes: Dict[str, Path] = {}
        self.suites_c: Dict[str, Dict[str, str]] = {}  # id → {framework: código}, de deckard-c
        self.por_dir: Dict[Path, EjercicioSitio] = {}
        self.por_id: Dict[str, EjercicioSitio] = {}
        self.sitio_ctx: Dict[str, Any] = {}
        self.relaciones: Dict[str, List[Any]] = {}
        self.todos: Dict[str, Any] = {}             # todos los ejercicios cargados (para relaciones y cadenas)
        self.facetas: List[Dict[str, str]] = []
        self.paginas_ayuda: Dict[Path, str] = {}   # archivo .md de ayuda → su página en el sitio
        self.repositorio: Optional[str] = None      # URL del repositorio del banco (temas.yaml `repositorio`)
        self.rama = "main"
        self.banco_id = ""                          # nombre del banco en hijitus (último tramo del repositorio)
        self.raiz_repo: Path = op.banco.resolve().parent  # contra qué se calculan las rutas del repositorio

    # ---- utilidades --------------------------------------------------------
    def _faltan_svgs(self, pagina: str, faltantes: List[DiagramaFaltante], fuentes: List[Path]) -> None:
        if not faltantes:
            return
        aviso = Advertencia("svg_faltante", pagina, mensaje_faltantes_html(pagina, faltantes, fuentes))
        (self.resumen.advertencias if self.op.permitir_invalidos else self.resumen.errores).append(aviso)

    def _copiar_asset_ejercicio(self, e: EjercicioSitio, origen: Path) -> str:
        """Copia un archivo del ejercicio a `assets/ejercicios/<id>/` y devuelve su ruta en el sitio."""
        raiz = self.por_id[e.ejercicio.id].dir if e.ejercicio.id in self.por_id else e.dir  # las ayudas usan subcarpetas
        try:
            rel = origen.resolve().relative_to(raiz.resolve()).as_posix()
        except ValueError:
            rel = origen.name
        destino_rel = f"{DIR_ASSETS_EJERCICIOS}/{e.ejercicio.id}/{rel}"
        destino = self.tmp / destino_rel
        if not destino.is_file():
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origen, destino)
        return destino_rel

    def _resolvedores(self, e: Optional[EjercicioSitio], pagina: str) -> Tuple[Callable[[str], str], Callable[[str], str]]:
        def enlace(href: str) -> str:
            if not href or _es_externo(href):
                return href
            ruta, sep, ancla = href.partition("#")
            sufijo = f"#{ancla}" if sep else ""
            if e is not None:
                objetivo = (e.dir / ruta).resolve()
                destino = self.por_dir.get(objetivo if objetivo.is_dir() else objetivo.parent)
                if destino is not None and (objetivo.is_dir() or objetivo.name == "enunciado.md"):
                    return self.enlaces.url(pagina_ejercicio_html(destino), pagina) + sufijo
                ayuda = self.paginas_ayuda.get(objetivo)
                if ayuda is not None:
                    return self.enlaces.url(ayuda, pagina) + sufijo
                if objetivo.is_file() and objetivo.suffix != ".md":
                    return self.enlaces.url(self._copiar_asset_ejercicio(e, objetivo), pagina) + sufijo
            if ruta.endswith(".md"):
                return _sin_ext(ruta) + ".html" + sufijo
            return href

        def imagen(src: str) -> str:
            if not src or _es_externo(src) or f"{DIR_DIAGRAMAS}/" in src:
                return src
            if e is not None:
                origen = (e.dir / src).resolve()
                if origen.is_file():
                    return self.enlaces.url(self._copiar_asset_ejercicio(e, origen), pagina)
            return src

        return enlace, imagen

    def _markdown(self, md: str, e: Optional[EjercicioSitio], pagina: str, prefijo_ids: str,
                  fuentes: Optional[List[Path]] = None) -> ResultadoMarkdownHtml:
        """Diagramas pre-generados + Markdown/MyST → HTML para `pagina`."""
        fuentes = fuentes if fuentes is not None else ([e.dir] if e else [])
        if e is not None:
            md = enlazar_menciones_de_ayuda(md, {rel for rel, _ in ayudas_locales(e.ejercicio, e.dir)})
        diag = publicar_diagramas_html(md, fuentes, self.tmp / DIR_DIAGRAMAS,
                                       self.enlaces.url(DIR_DIAGRAMAS, pagina))
        self._faltan_svgs(pagina, diag.faltantes, fuentes)
        enlace, imagen = self._resolvedores(e, pagina)
        return renderizar_markdown_html(diag.markdown, enlace, imagen, prefijo_ids=prefijo_ids)

    def _nav(self, activo: str, pagina: str) -> Dict[str, Any]:
        return {
            "activo": activo,
            "enlaces": [
                {"titulo": "Inicio", "href": self.enlaces.url("index.html", pagina), "id": "index"},
                {"titulo": "Grafo temático", "href": self.enlaces.url("grafo_tematico.html", pagina), "id": "grafo"},
                {"titulo": "Guías", "href": self.enlaces.url("index.html#guias", pagina), "id": "guia"},
            ],
        }

    def _comun(self, pagina: str, activo: str, titulo: str, tiene_mermaid: bool = False,
               tiene_math: bool = False) -> Dict[str, Any]:
        raiz = self.enlaces.raiz(pagina)
        return {
            "base_url": self.enlaces.base_url,
            "raiz": raiz,
            "static_url": f"{raiz}{DIR_STATIC}",
            "pagina": pagina,
            "titulo_pagina": titulo,
            "tiene_mermaid": tiene_mermaid,
            "tiene_math": tiene_math,
            "sitio": self.sitio_ctx,
            "theme": self.theme.contexto(),
            "nav": self._nav(activo, pagina),
            "catalogo_url": f"{raiz}{DIR_PAQUETES}/{ARCHIVO_CATALOGO}",
            "bloom_nombres": {str(k): v for k, v in BLOOM_NOMBRES.items()},
        }

    def _escribir(self, rel: str, plantilla: str, contexto: Dict[str, Any]) -> None:
        destino = self.tmp / rel
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(self.env.get_template(plantilla).render(**contexto), encoding="utf-8")

    def _resumen_ejercicio(self, e: EjercicioSitio, pagina: str) -> Dict[str, Any]:
        ej = e.ejercicio
        return {
            "id": ej.id,
            "titulo": ej.titulo,
            "tema": ej.tema,
            "tema_titulo": self.temario.titulo(ej.tema),
            "bloom": int(ej.bloom),
            "bloom_nombre": BLOOM_NOMBRES[int(ej.bloom)],
            "dificultad": _valor(ej.dificultad),
            "minutos_estimados": ej.minutos_estimados,
            "verificado": ej.verificado,
            "tags": list(ej.tags),
            "href": self.enlaces.url(pagina_ejercicio_html(e), pagina),
            "ripkg_href": self.enlaces.url(e.ripkg, pagina) if self.op.paquetes and ej.id in self.paquetes else None,
            "md_href": self.enlaces.url(_sin_ext(pagina_ejercicio_html(e)) + ".md", pagina) if self.op.md else None,
            "lenguaje": ej.lenguaje,
            "lenguaje_nombre": ej.lenguaje_nombre,
        }

    def preparar_suites_c(self) -> None:
        """Las suites .c descargables de los ejercicios C con casos, de una sola llamada a deckard-c."""
        dirs = {e.ejercicio.id: e.dir for e in self.ejercicios
                if e.ejercicio.perfil.suites_descargables and e.dir is not None
                and (e.ejercicio.tests_funciones or any((e.dir / "tests").glob("*.in")))}
        if not dirs:
            return
        try:
            datos = llamar(perfil("c"), ["suites", *map(str, dirs.values()), "--casos-es"], timeout=600)
        except (HerramientaNoDisponible, HerramientaFallo) as exc:
            aviso = Advertencia("deckard_c_faltante", os.fspath(self.op.banco),
                                f"{exc}: las consignas de C se publican sin las suites .c descargables.")
            (self.resumen.advertencias if self.op.permitir_invalidos else self.resumen.errores).append(aviso)
            return
        for informe in datos.get("ejercicios", []):
            if informe.get("id") in dirs and isinstance(informe.get("suites"), dict):
                self.suites_c[informe["id"]] = informe["suites"]

    def _hijitus_md(self, e: EjercicioSitio) -> Optional[str]:
        """Ruta (relativa a la salida) del `.hijitus.md` de un ejercicio Python que se trabaja en hijitus."""
        ej = e.ejercicio
        return _sin_ext(pagina_ejercicio_html(e)) + ".hijitus.md" if ej.perfil.hijitus and ej.hijitus else None

    def _repo_href(self, e: EjercicioSitio) -> Optional[str]:
        if not self.repositorio:
            return None
        try:
            rel = e.dir.resolve().relative_to(self.raiz_repo).as_posix()
        except ValueError:
            return None
        return url_repositorio(self.repositorio, rel, self.rama)

    def _hijitus_href(self, e: EjercicioSitio) -> Optional[str]:
        """«Abrir en hijitus»: necesita `sitios.hijitus` y la URL publicada del banco (`sitios.enunciados`),
        porque hijitus baja la consigna desde otra página."""
        md = self._hijitus_md(e)
        base_hijitus = self.temario.sitios.get("hijitus")
        base = self.temario.sitios.get("enunciados")
        if not (md and base_hijitus and base):
            return None
        starter = e.ejercicio.archivos_starter.get("starter.py", "")
        return enlace_hijitus(base_hijitus, f"{base.rstrip('/')}/{md}", starter)

    def _hijitus_guia_href(self, g: GuiaSitio) -> Optional[str]:
        """«Trabajar en hijitus» de una guía con algún ejercicio que se trabaja en hijitus."""
        base_hijitus = self.temario.sitios.get("hijitus")
        base = self.temario.sitios.get("enunciados")
        if not (base_hijitus and base and any(self._hijitus_md(e) for e in g.ejercicios)):
            return None
        return enlace_guia_hijitus(base_hijitus, base, g.slug)

    def hijitus_ejercicio(self, e: EjercicioSitio) -> None:
        """Escribe `<id>.hijitus.md`: la consigna para el panel de hijitus, con sus pistas y sin la solución."""
        md_rel = self._hijitus_md(e)
        if md_rel is None:
            return
        ej = e.ejercicio
        pagina = pagina_ejercicio_html(e)
        base = self.temario.sitios.get("enunciados")
        texto = consigna_hijitus_md(ej.titulo, desplegar_contratos(ej.enunciado_md), list(ej.pistas), {
            "banco": self.banco_id,
            "sitio": f"{base.rstrip('/')}/" if base else None,
            "id": ej.id,
            "titulo": ej.titulo,
            "pagina": url_enunciados_html(base, pagina) if base else None,
            "repositorio": self._repo_href(e),
        })
        # Diagramas (dibu, estructuras) como SVG; con la URL publicada, las imágenes van con dirección
        # absoluta, porque hijitus las resuelve desde otro origen.
        diag = publicar_diagramas_html(texto, [e.dir], self.tmp / DIR_DIAGRAMAS,
                                       f"{base.rstrip('/')}/{DIR_DIAGRAMAS}" if base else _rel(DIR_DIAGRAMAS, md_rel))
        texto = diag.markdown

        def imagen(m: re.Match) -> str:
            src = m.group("src")
            if _es_externo(src) or f"{DIR_DIAGRAMAS}/" in src:
                return m.group(0)
            origen = (e.dir / src).resolve()
            if not origen.is_file():
                return m.group(0)
            destino = self._copiar_asset_ejercicio(e, origen)
            url = f"{base.rstrip('/')}/{destino}" if base else _rel(destino, md_rel)
            return m.group(1) + url + m.group(3)

        texto = normalizar_desplegables_md(_IMAGEN_MD.sub(imagen, figuras_a_imagenes(texto)))
        destino = self.tmp / md_rel
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")

    def _ref_ejercicio(self, eid: str, pagina: str) -> Dict[str, Any]:
        destino = self.por_id.get(eid)
        if destino is None:
            return {"id": eid, "titulo": eid, "href": None}
        return {"id": eid, "titulo": destino.ejercicio.titulo, "href": self.enlaces.url(pagina_ejercicio_html(destino), pagina)}

    def _contrato(self, ej: Any) -> Optional[Dict[str, Any]]:
        if ej.contrato is None or not ej.contrato.tipos:
            return None
        from deckard.core.java import esqueleto_tipo

        return {
            "tipos": [{"nombre": s.nombre_completo, "ruta": s.ruta, "tipo": s.tipo, "descripcion": s.descripcion,
                       "html": resaltar(esqueleto_tipo(s), "java")} for s in ej.contrato.tipos],
            "reglas": list(ej.contrato.reglas),
        }

    def _relaciones_ctx(self, eid: str, pagina: str) -> List[Dict[str, Any]]:
        out = []
        for v in self.relaciones.get(eid, []):
            ref = self._ref_ejercicio(v.otro, pagina)
            out.append({**v.como_dict(), "titulo": ref["titulo"], "href": ref["href"]})
        return out

    def _ayuda_ctx(self, e: EjercicioSitio, pagina: str) -> List[Dict[str, Any]]:
        """Las ayudas del ejercicio: las declaradas y los archivos locales que enlaza la consigna."""
        ej = e.ejercicio
        out: List[Dict[str, Any]] = []
        vistas: set = set()
        for a in ej.ayuda:
            href: Optional[str]
            if a.url:
                href, tipo = a.url, "url"
            elif a.apunte:
                href, tipo = (self.apunte.url_de(a.apunte) if self.apunte else None), "apunte"
            else:
                rel = normalizar_ruta(a.ruta or "")
                vistas.add(rel)
                href, tipo = self._href_ayuda_local(e, rel, pagina), "archivo"
            out.append({"titulo": a.titulo, "descripcion": a.descripcion, "href": href, "tipo": tipo})
        for rel, _archivo in ayudas_locales(ej, e.dir):
            if rel not in vistas:
                out.append({"titulo": Path(rel).stem.replace("_", " ").replace("-", " ").capitalize(),
                            "descripcion": None, "href": self._href_ayuda_local(e, rel, pagina), "tipo": "archivo"})
        return out

    def _href_ayuda_local(self, e: EjercicioSitio, rel: str, pagina: str) -> Optional[str]:
        archivo = (e.dir / rel).resolve()
        if archivo in self.paginas_ayuda:
            return self.enlaces.url(self.paginas_ayuda[archivo], pagina)
        if archivo.is_file():
            return self.enlaces.url(self._copiar_asset_ejercicio(e, archivo), pagina)
        return None

    def preparar_ayudas(self) -> None:
        """Dónde va la página de cada ayuda `.md` (antes de renderizar, para resolver los enlaces)."""
        for e in self.ejercicios:
            for rel, archivo in ayudas_locales(e.ejercicio, e.dir):
                if archivo.suffix == ".md":
                    self.paginas_ayuda[archivo.resolve()] = (
                        f"{DIR_CONSIGNAS}/{e.ejercicio.tema}/{e.ejercicio.id}/ayuda/{_sin_ext(rel)}.html")

    def paginas_de_ayuda(self, e: EjercicioSitio) -> None:
        """Una página por cada ayuda `.md` del ejercicio, con su navegación de vuelta a la consigna."""
        for rel, archivo in ayudas_locales(e.ejercicio, e.dir):
            pagina = self.paginas_ayuda.get(archivo.resolve())
            if pagina is None:
                continue
            titulo = next((a.titulo for a in e.ejercicio.ayuda if a.ruta and normalizar_ruta(a.ruta) == rel),
                          Path(rel).stem.replace("_", " ").replace("-", " ").capitalize())
            # Los enlaces e imágenes de la ayuda son relativos a su propio archivo.
            sub = EjercicioSitio(dir=archivo.parent, ejercicio=e.ejercicio, pagina=e.pagina, ripkg=e.ripkg)
            res = self._markdown(archivo.read_text(encoding="utf-8"), sub, pagina, "ayuda", fuentes=[e.dir])
            ctx = self._comun(pagina, "ejercicio", titulo, res.tiene_mermaid, res.tiene_math)
            ctx["ayuda"] = {"titulo": titulo, "ruta": rel, "html": res.html}
            ctx["ejercicio"] = self._resumen_ejercicio(e, pagina) | {"tema_href": self.enlaces.url(pagina_tema_html(e.ejercicio.tema), pagina)}
            self._escribir(pagina, "ayuda.html", ctx)

    # ---- páginas -----------------------------------------------------------
    def pagina_ejercicio(self, e: EjercicioSitio) -> None:
        ej = e.ejercicio
        pagina = pagina_ejercicio_html(e)
        enunciado = self._markdown(desplegar_contratos(ej.enunciado_md), e, pagina, "enunciado")
        pistas = [self._markdown(p, e, pagina, f"pista{i}") for i, p in enumerate(ej.pistas, 1)]
        visible = _solucion_visible(e, self.op.incluir_soluciones)
        cabecera = _cabecera_h(e)
        codigo_reglas = (ej.codigo_solucion or "") + "\n" + (cabecera or "")
        reglas: List[Dict[str, Optional[str]]] = []
        if visible:
            for regla in self.temario.reglas_de(codigo_reglas, ej.lenguaje):
                ruta = self.temario.reglas[regla].get("apunte")
                url = (self.apunte.url_de(ruta) if self.apunte else ruta) if ruta else None
                reglas.append({"nombre": regla, "url": url})
        tiene_mermaid = enunciado.tiene_mermaid or any(p.tiene_mermaid for p in pistas)
        tiene_math = enunciado.tiene_math or any(p.tiene_math for p in pistas)
        tests_casos = cargar_tests_ejercicio(e.dir)
        tests_treadstone_ruta, tests_assert_ruta = self._tests_c_ejercicio(e, pagina, tests_casos)

        p = ej.perfil
        resumen_ej = self._resumen_ejercicio(e, pagina)
        ficha = {
            **resumen_ej,
            "subtema": ej.subtema,
            "unidad": ej.unidad,
            "tipo": _valor(ej.tipo),
            "tipo_entrega": ej.tipo_entrega,
            "visibilidad_solucion": _visibilidad(e),
            "cabecera_h": cabecera,
            "cabecera_h_html": resaltar(cabecera, "c") if cabecera else None,
            "header_name": ej.header_name or f"{ej.id}.h",
            "enunciado_html": enunciado.html,
            "tests_casos": tests_casos,
            "tests_funciones": [t.model_dump(exclude_none=True) for t in ej.tests_funciones] if p.prototipos else [],
            "tests_treadstone_href": self.enlaces.url(tests_treadstone_ruta, pagina) if tests_treadstone_ruta else None,
            "tests_assert_href": self.enlaces.url(tests_assert_ruta, pagina) if tests_assert_ruta else None,
            "funciones": [f.model_dump(exclude_none=True) | {"firma": f.firma} for f in ej.funciones] if p.prototipos else [],
            "rubrica": [r.model_dump() for r in (ej.rubrica or [])],
            "pistas_html": [p.html for p in pistas],
            "solucion_html": (resaltar(ej.solucion_c, ej.lexer) if (ej.solucion_c or "").strip() else None) if visible else None,
            # Multiarchivo (Java): una pestaña por archivo, con la ruta de paquete.
            "solucion_archivos": _archivos_codigo(ej.archivos_solucion, ej.lexer) if visible else [],
            "explicacion_html": self._markdown(ej.explicacion_md, e, pagina, "explicacion").html if visible and ej.explicacion_md.strip() else None,
            "starter_archivos": _archivos_codigo(ej.archivos_starter, ej.lexer) if p.multiarchivo else [],
            "contrato": self._contrato(ej) if p.contrato else None,
            "toolchain": ej.herramienta,
            "version_jdk": ej.version_jdk if p.contrato else None,
            "comando": p.comando(ej, con_ripkg=bool(resumen_ej["ripkg_href"])),
            "hijitus_href": self._hijitus_href(e),
            "repo_href": self._repo_href(e),
            "relaciones": self._relaciones_ctx(ej.id, pagina),
            "cadena_base": [self._ref_ejercicio(i, pagina) for i in cadena_base(ej.id, self.todos)],
            "ayuda": self._ayuda_ctx(e, pagina),
            "apunte_links": [{"titulo": t, "url": u} for t, u in _enlaces_apunte(ej.tema, self.temario, self.apunte)],
            "reglas_estilo": reglas,
            "json_href": self.enlaces.url(_sin_ext(pagina) + ".json", pagina),
            "tema_href": self.enlaces.url(pagina_tema_html(ej.tema), pagina),
            "prerrequisitos": list(ej.prerrequisitos),
            "siguiente_recomendado": [self._ref_ejercicio(i, pagina) for i in ej.siguiente_recomendado],
        }
        ctx = self._comun(pagina, "ejercicio", ej.titulo, tiene_mermaid, tiene_math)
        ctx["ejercicio"] = ficha
        self._escribir(pagina, "ejercicio.html", ctx)
        self.paginas_de_ayuda(e)
        if self.op.md:
            self.md_ejercicio(e)
        self.json_ejercicio(e, cabecera)
        self.hijitus_ejercicio(e)

    def _tests_c_ejercicio(
        self,
        e: EjercicioSitio,
        pagina: str,
        tests_casos: List[Dict[str, str]],
    ) -> Tuple[Optional[str], Optional[str]]:
        """Las suites .c descargables (Treadstone y assert.h) de un ejercicio C con casos; las genera
        deckard-c (`preparar_suites_c`)."""
        ej = e.ejercicio
        suites = self.suites_c.get(ej.id) if ej.perfil.suites_descargables else None
        if not suites:
            return None, None
        carpeta = posixpath.dirname(pagina)
        rutas: Dict[str, Optional[str]] = {"p1_test": None, "assert": None}
        for fw, nombre in (("p1_test", "treadstone"), ("assert", "assert")):
            if not suites.get(fw):
                continue
            ruta = f"{carpeta}/test_{ej.id}_{nombre}.c"
            destino = self.tmp / ruta
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(suites[fw], encoding="utf-8")
            rutas[fw] = ruta
        return rutas["p1_test"], rutas["assert"]

    def md_ejercicio(self, e: EjercicioSitio) -> None:
        ej = e.ejercicio
        pagina_md = _sin_ext(pagina_ejercicio_html(e)) + ".md"
        md, _ = renderizar_ejercicio_md(
            ej, dir_ejercicio=e.dir, incluir_meta=True,
            incluir_solucion=self.op.incluir_soluciones, incluir_pistas=True, incluir_tests=True,
            dir_banco=self.op.banco, rel_ripkg_path=_rel(e.ripkg, pagina_md),
        )
        if not (self.op.paquetes and ej.id in self.paquetes):
            md = _ADMONITION_RIPKG.sub("", md)
        teoria = _bloque_teoria(ej.tema, self.temario, self.apunte, f"tema-{ej.tema}.html",
                                self.temario.reglas_de((ej.codigo_solucion or "") + "\n" + (_cabecera_h(e) or ""), ej.lenguaje))
        md = md.rstrip("\n") + "\n" + "\n".join(teoria) + self._md_relaciones_y_ayuda(e, pagina_md)
        diag = publicar_diagramas_html(md, [e.dir], self.tmp / DIR_DIAGRAMAS, _rel(DIR_DIAGRAMAS, pagina_md))
        md = diag.markdown

        def imagen(m: re.Match) -> str:
            src = m.group("src")
            if _es_externo(src) or f"{DIR_DIAGRAMAS}/" in src:
                return m.group(0)
            origen = (e.dir / src).resolve()
            if not origen.is_file():
                return m.group(0)
            return m.group(1) + _rel(self._copiar_asset_ejercicio(e, origen), pagina_md) + m.group(3)

        md = _IMAGEN_MD.sub(imagen, md)
        md = normalizar_desplegables_md(md)
        destino = self.tmp / pagina_md
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(md.rstrip("\n") + "\n", encoding="utf-8")

    def _md_relaciones_y_ayuda(self, e: EjercicioSitio, pagina_md: str) -> str:
        lineas: List[str] = []
        relaciones = self._relaciones_ctx(e.ejercicio.id, pagina_md)
        if relaciones:
            lineas += ["", "## 🔗 Relación con otros enunciados", ""]
            for r in relaciones:
                destino = f"[{r['titulo']}]({_sin_ext(r['href'])}.md)" if r["href"] and self.op.md else (
                    f"[{r['titulo']}]({r['href']})" if r["href"] else f"`{r['ejercicio']}`")
                extra = f" ({', '.join(f'`{a}`' for a in r['artefactos'])})" if r["artefactos"] else ""
                desc = f": {r['descripcion']}" if r["descripcion"] else ""
                lineas.append(f"- **{r['etiqueta']}** {destino}{extra}{desc}")
        ayuda = self._ayuda_ctx(e, pagina_md)
        if ayuda:
            lineas += ["", "## 🧭 Ayuda adicional", ""]
            for a in ayuda:
                texto = f"[{a['titulo']}]({a['href']})" if a["href"] else a["titulo"]
                lineas.append(f"- {texto}" + (f": {a['descripcion']}" if a["descripcion"] else ""))
        return ("\n".join(lineas) + "\n") if lineas else ""

    def json_ejercicio(self, e: EjercicioSitio, cabecera: Optional[str]) -> None:
        pagina = pagina_ejercicio_html(e)
        entrada = _entrada_ejercicio(e, self.op.banco, self.temario, self.paquetes.get(e.ejercicio.id), self.apunte)
        visible = bool(self.op.incluir_soluciones and e.ejercicio.solucion_publicable)
        entrada.update({
            "formato": FORMATO_FICHA,
            "pagina": pagina,
            "url": url_enunciados_html(self.base_publica, pagina) if self.base_publica else None,
            "cabecera_h": cabecera,
            "enunciado_md": e.ejercicio.enunciado_md,
            "solucion_c": (e.ejercicio.solucion_c or None) if visible else None,
            "lenguaje": e.ejercicio.lenguaje,
            "toolchain": e.ejercicio.herramienta,
            "version_jdk": e.ejercicio.version_jdk,
            "archivos_solucion": dict(e.ejercicio.archivos_solucion) if visible else None,
            "archivos_starter": dict(e.ejercicio.archivos_starter),
            "contrato": e.ejercicio.contrato.model_dump(exclude_none=True) if e.ejercicio.contrato else None,
            "relaciones": [v.como_dict() for v in self.relaciones.get(e.ejercicio.id, [])],
            "ayuda": self._ayuda_ctx(e, pagina),
            "html": pagina,
            "md": _sin_ext(pagina) + ".md" if self.op.md else None,
            "hijitus_md": self._hijitus_md(e),
            "repositorio": self._repo_href(e),
        })
        p = e.ejercicio.perfil
        # Lo que no es del lenguaje del ejercicio no va en su ficha.
        fuera = ([] if p.prototipos else ["cabecera_h", "solucion_c", "funciones"]) + \
                ([] if p.contrato else ["version_jdk", "contrato"]) + \
                ([] if p.multiarchivo else ["archivos_solucion", "archivos_starter"]) + \
                ([] if p.hijitus else ["hijitus_md"]) + ([] if p.ripkg else ["ripkg"])
        for clave in fuera:
            entrada.pop(clave, None)
        if p.hijitus:
            # Los casos públicos con la semántica de deckard-python §3, y los de verificación sin
            # la salida (§3.4). Los de tests/ocultos/ no salen.
            entrada["comparar"] = e.ejercicio.comparar or "lineas"
            entrada["casos"] = [{"nombre": c["nombre"], "entrada": c["entrada"], "salida": c["salida"]}
                                for c in cargar_tests_ejercicio(e.dir)]
            verificacion = casos_verificacion(e.dir, entrada["comparar"]) if e.dir else []
            if verificacion:
                entrada["verificacion"] = verificacion
            pruebas = pruebas_publicadas(e.dir, entrada["comparar"], e.ejercicio.id) if e.dir else []
            if pruebas:
                entrada["pruebas"] = pruebas
        entrada = {"formato": FORMATO_FICHA, **{k: v for k, v in entrada.items() if k != "formato"}}
        destino = self.tmp / (_sin_ext(pagina) + ".json")
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(entrada, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def pagina_tema(self, tema: str, lista: List[EjercicioSitio], con_pagina: set[str]) -> None:
        pagina = pagina_tema_html(tema)
        unidad = self.temario.unidad_de(tema)
        ctx = self._comun(pagina, "tema", self.temario.titulo(tema))
        ctx["tema"] = {
            "id": tema,
            "titulo": self.temario.titulo(tema),
            "unidad": unidad.titulo if unidad else None,
            "carga": sum(e.ejercicio.minutos_estimados for e in lista),
            "requiere": [{"id": r, "titulo": self.temario.titulo(r),
                          "href": self.enlaces.url(pagina_tema_html(r), pagina) if r in con_pagina else None}
                         for r in self.temario.requisitos.get(tema, [])],
            "apunte": [{"titulo": t, "url": u} for t, u in _enlaces_apunte(tema, self.temario, self.apunte)],
        }
        ctx["ejercicios"] = [self._resumen_ejercicio(e, pagina) for e in lista]
        self._escribir(pagina, "tema.html", ctx)

    def pagina_guia(self, g: GuiaSitio) -> None:
        pagina = pagina_guia_html(g)
        ctx = self._comun(pagina, "guia", g.nombre)
        descripcion = g.datos.get("descripcion") or g.datos.get("objetivo")
        ctx["guia"] = {
            "id": g.slug,
            "nombre": g.nombre,
            "descripcion_html": self._markdown(str(descripcion), None, pagina, "guia").html if descripcion else None,
            "minutos_totales": sum(e.ejercicio.minutos_estimados for e in g.ejercicios),
            "distribucion_bloom": distribucion_bloom(g),
            "faltantes": list(g.faltantes),
            "hijitus_href": self._hijitus_guia_href(g),
        }
        ctx["ejercicios"] = [self._resumen_ejercicio(e, pagina) for e in g.ejercicios]
        self._escribir(pagina, "guia.html", ctx)

    def portada(self, por_tema: Dict[str, List[EjercicioSitio]]) -> None:
        pagina = "index.html"
        ctx = self._comun(pagina, "index", self.sitio_ctx["titulo"])

        def tema_ctx(t: str) -> Dict[str, Any]:
            return {"id": t, "titulo": self.temario.titulo(t), "href": self.enlaces.url(pagina_tema_html(t), pagina),
                    "cantidad": len(por_tema[t]), "carga": sum(e.ejercicio.minutos_estimados for e in por_tema[t])}

        temas = [tema_ctx(t) for t in por_tema]
        unidades: List[Dict[str, Any]] = []
        asignados: set[str] = set()
        for u in self.temario.unidades:
            propios = [tema_ctx(t) for t in u.temas if t in por_tema]
            asignados.update(u.temas)
            if propios:
                unidades.append({"id": u.id, "titulo": u.titulo, "temas": propios})
        resto = [tema_ctx(t) for t in por_tema if t not in asignados]
        if resto:
            unidades.append({"id": "complementarias", "titulo": "Consignas complementarias", "temas": resto})
        conteo = {str(b): 0 for b in BLOOM_NOMBRES}
        for e in self.ejercicios:
            conteo[str(int(e.ejercicio.bloom))] += 1
        ctx.update({
            "temas": temas,
            "unidades": unidades,
            "estadisticas": {
                "ejercicios": len(self.ejercicios),
                "guias": len(self.guias),
                "minutos": sum(e.ejercicio.minutos_estimados for e in self.ejercicios),
                "temas": len(por_tema),
                "bloom": conteo,
            },
            "guias": [{"id": g.slug, "nombre": g.nombre, "href": self.enlaces.url(pagina_guia_html(g), pagina),
                       "ejercicios": len(g.ejercicios),
                       "minutos": sum(e.ejercicio.minutos_estimados for e in g.ejercicios)} for g in self.guias],
            "agrupar_unidades": bool(self.op.agrupar_unidades and self.temario.unidades),
            "con_paquetes": self.op.paquetes,
        })
        self._escribir(pagina, "index.html", ctx)

    def grafo(self) -> None:
        pagina = "grafo_tematico.html"
        datos = datos_grafo_tematico(self.ejercicios, self.temario)
        ctx = self._comun(pagina, "grafo", "Grafo temático", tiene_mermaid=bool(self.temario.requisitos))
        con_pagina = set(_por_tema(self.ejercicios))
        ctx.update({
            "mermaid_source": datos.mermaid_source,
            "prerrequisitos": [p | {"href": self.enlaces.url(pagina_tema_html(p["tema"]), pagina) if p["tema"] in con_pagina else None}
                               for p in datos.prerrequisitos],
            "habilitaciones": datos.habilitaciones,
            "rutas": datos.rutas,
        })
        self._escribir(pagina, "grafo_tematico.html", ctx)

    def pagina_404(self) -> None:
        ctx = self._comun("404.html", "index", "Página no encontrada")
        raiz = f"{self.enlaces.base_url}/"   # 404.html se sirve en cualquier ruta: siempre absoluto
        ctx.update({"raiz": raiz, "static_url": f"{raiz}{DIR_STATIC}", "catalogo_url": f"{raiz}{DIR_PAQUETES}/{ARCHIVO_CATALOGO}"})
        ctx["nav"] = {"activo": "", "enlaces": [{"titulo": "Inicio", "href": raiz, "id": "index"},
                                                 {"titulo": "Grafo temático", "href": f"{raiz}grafo_tematico.html", "id": "grafo"},
                                                 {"titulo": "Guías", "href": f"{raiz}index.html#guias", "id": "guia"}]}
        self._escribir("404.html", "404.html", ctx)

    def estaticos(self) -> None:
        for rel, origen in self.theme.archivos_estaticos().items():
            destino = self.tmp / DIR_STATIC / rel
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origen, destino)
        pyg = self.tmp / DIR_STATIC / "pygments.css"
        if not pyg.is_file():
            pyg.write_text(hoja_pygments(), encoding="utf-8")
        (self.tmp / ".nojekyll").write_text("", encoding="utf-8")

    # ---- catálogo -----------------------------------------------------------
    def catalogo(self) -> Dict[str, Any]:
        por_tema = _por_tema(self.ejercicios)
        base = self.base_publica
        ejercicios = []
        for e in self.ejercicios:
            entrada = _entrada_ejercicio(e, self.op.banco, self.temario, self.paquetes.get(e.ejercicio.id), self.apunte)
            pagina = pagina_ejercicio_html(e)
            # Fuera del catálogo para que siga liviano (< 1.5 MB con más de mil ejercicios): `funciones` y
            # `origen` están en cada <id>.json; `apunte` y `tema_titulo` salen de `temas[]` por el id del tema.
            for clave in CAMPOS_FUERA_DEL_CATALOGO:
                entrada.pop(clave, None)
            entrada.update({
                "pagina": pagina,
                "url": url_enunciados_html(base, pagina) if base else None,
                "md": _sin_ext(pagina) + ".md" if self.op.md else None,
                "json": _sin_ext(pagina) + ".json",
            })
            ej = e.ejercicio
            for faceta in self.facetas:  # los campos de las facetas configuradas, para filtrar en el cliente
                entrada[faceta["campo"]] = _valor(getattr(ej, faceta["campo"], None))
            if ej.lenguaje != "c":
                entrada["lenguaje"] = ej.lenguaje
            if ej.perfil.hijitus:  # lo que hijitus necesita para sus guías (docs de hijitus, banco-ejercicios §4.1)
                entrada["hijitus"] = bool(ej.hijitus)
                if (md := self._hijitus_md(e)) is not None:
                    entrada["hijitus_md"] = md
            if ej.relaciones:  # sólo las declaradas; las inversas se derivan del mismo catálogo
                entrada["relaciones"] = [{"tipo": r.tipo, "ejercicio": r.ejercicio} for r in ej.relaciones]
            ejercicios.append(entrada)
        catalogo = {
            "formato": FORMATO_CATALOGO_HTML,
            "generado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            # Para hijitus (sus guías): el nombre del banco, el título del sitio y las unidades.
            "banco": self.banco_id,
            "titulo": self.sitio_ctx.get("titulo"),
            "unidades": [{"id": u.id, "titulo": u.titulo, "temas": list(u.temas)} for u in self.temario.unidades],
            "totales": {
                "ejercicios": len(self.ejercicios),
                "guias": len(self.guias),
                "minutos": sum(e.ejercicio.minutos_estimados for e in self.ejercicios),
            },
            "ejercicios": ejercicios,
            "temas": [
                {
                    "id": tema,
                    "titulo": self.temario.titulo(tema),
                    "pagina": pagina_tema_html(tema),
                    "url": url_enunciados_html(base, pagina_tema_html(tema)) if base else None,
                    "unidad": (u.id if (u := self.temario.unidad_de(tema)) else None),
                    "requiere": self.temario.requisitos.get(tema, []),
                    "apunte": [{"ruta": ruta, "url": self.apunte.url_de(ruta) if self.apunte else None}
                               for ruta in self.temario.apunte.get(tema, [])],
                    "ejercicios": [e.ejercicio.id for e in lista],
                }
                for tema, lista in por_tema.items()
            ],
            "guias": [
                {
                    "id": g.slug,
                    "nombre": g.nombre,
                    "minutos_totales": sum(e.ejercicio.minutos_estimados for e in g.ejercicios),
                    "distribucion_bloom": distribucion_bloom(g),
                    "pagina": pagina_guia_html(g),
                    "ejercicios": [e.ejercicio.id for e in g.ejercicios],
                    "faltantes": list(g.faltantes),
                }
                for g in self.guias
            ],
        }
        destino = self.tmp / DIR_PAQUETES / ARCHIVO_CATALOGO
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(catalogo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        return catalogo


# ---------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------

def _publicar(tmp: Path, salida: Path) -> None:
    """Cambia `salida` por `tmp` con un respaldo intermedio (y vuelta atrás si el renombre falla)."""
    respaldo: Optional[Path] = None
    if salida.exists():
        respaldo = salida.with_name(f".{salida.name}.respaldo-{os.getpid()}")
        if respaldo.exists():
            shutil.rmtree(respaldo)
        salida.rename(respaldo)
    try:
        tmp.rename(salida)
    except OSError:
        if respaldo is not None and not salida.exists():
            respaldo.rename(salida)
        raise
    if respaldo is not None:
        shutil.rmtree(respaldo, ignore_errors=True)


def construir_sitio_html(op: OpcionesHtml) -> ResumenHtml:
    """Genera el sitio HTML completo. Las fallas de configuración (`theme.yaml`, `temas.yaml`)
    se levantan como `SitioError` / `ThemeError`; los problemas de contenido se acumulan en el resumen
    y, si son bloqueantes, la salida anterior queda intacta."""
    resumen = ResumenHtml(salida=op.salida)
    if not op.banco.is_dir():
        raise SitioError(f"No existe el banco {op.banco}.")
    _validar_salida(op.salida, [p for p in (op.banco, op.dir_guias, op.dir_apunte) if p is not None])
    theme = cargar_theme(op.theme, op.banco)
    temario = cargar_temario(op.temas)

    if op.dir_apunte is not None:
        for origen, mensaje in validar_slugs_apunte(temario, op.dir_apunte):
            aviso = Advertencia("apunte_slug", origen, mensaje)
            (resumen.advertencias if op.permitir_invalidos else resumen.errores).append(aviso)
    apunte = sitio_apunte(temario.sitios["apunte"], op.dir_apunte) if temario.sitios.get("apunte") else None

    datos_banco = cargar_banco_sitio(op.banco)
    ejercicios = datos_banco.publicables
    todas = cargar_guias_sitio(op.dir_guias, ejercicios) if op.dir_guias and op.dir_guias.is_dir() else []
    guias = [g for g in todas if g.ejercicios]
    resumen.ejercicios = len(ejercicios)
    resumen.no_publicados = datos_banco.no_publicados
    resumen.invalidos = datos_banco.invalidos
    resumen.guias = guias
    resumen.guias_vacias = [g for g in todas if not g.ejercicios]
    for g in resumen.guias_vacias:
        resumen.advertencias.append(Advertencia(
            "guia_vacia", os.fspath(g.origen),
            f"guía {g.slug} sin página: ninguno de sus ejercicios está publicado ({', '.join(g.faltantes)})."))

    op.salida.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{op.salida.name}.tmp-", dir=op.salida.parent))
    try:
        c = _Constructor(op, theme, temario, apunte, tmp, resumen)
        c.ejercicios, c.guias = ejercicios, guias
        c.por_dir = {e.dir.resolve(): e for e in ejercicios}
        c.por_id = {e.ejercicio.id: e for e in ejercicios}
        config = leer_config_sitio(op.temas)
        c.facetas = facetas_configuradas(config)
        repositorio = config.get("repositorio")
        if repositorio:
            c.repositorio = str(repositorio).rstrip("/")
            c.rama = str(config.get("rama") or "main")
            c.raiz_repo = _raiz_git(op.banco) or op.banco.resolve().parent
        c.banco_id = (c.repositorio.rsplit("/", 1)[-1] if c.repositorio else c.raiz_repo.name)
        c.todos = {e.ejercicio.id: e.ejercicio for e in ejercicios}
        c.relaciones = grafo_relaciones(c.todos.values())
        conteo_lenguajes: Dict[str, int] = {}
        for e in ejercicios:
            conteo_lenguajes[e.ejercicio.lenguaje] = conteo_lenguajes.get(e.ejercicio.lenguaje, 0) + 1
        lenguaje = str(config.get("lenguaje") or (max(conteo_lenguajes, key=lambda k: conteo_lenguajes[k]) if conteo_lenguajes else "c"))
        p_sitio = perfil(lenguaje)
        descripcion = str(config.get("descripcion") or theme.descripcion_sitio or p_sitio.descripcion_sitio)
        c.sitio_ctx = {
            "titulo": str(config.get("titulo") or theme.titulo_sitio or TITULO_POR_OMISION),
            "descripcion": descripcion,
            "descripcion_html": renderizar_inline_html(descripcion),
            "lenguaje": lenguaje,
            "lenguaje_nombre": p_sitio.nombre if lenguaje == p_sitio.clave else lenguaje,
            # «Cómo practicar» de la portada: el de ripley con .ripkg, el de Gradle o el de hijitus.
            "practicar": {"titulo": p_sitio.practicar_titulo, "pasos": list(p_sitio.practicar_pasos),
                          "mostrar": bool(p_sitio.practicar_pasos) and (op.paquetes or not p_sitio.ripkg)},
            "facetas": c.facetas,
            "version": __version__,
            "hash_build": calcular_hash_build(theme, ejercicios, [p for p in (op.temas,) if p is not None]
                                              + [g.origen for g in guias]),
            "commit": _info_ultimo_commit(op.banco),
        }

        if op.paquetes:
            c.paquetes, resumen.fallidos_pack = empaquetar_publicables(ejercicios, tmp)
            resumen.paquetes = len(c.paquetes)

        c.estaticos()
        c.preparar_ayudas()
        c.preparar_suites_c()
        for e in ejercicios:
            c.pagina_ejercicio(e)
        por_tema = _por_tema(ejercicios)
        for tema, lista in por_tema.items():
            c.pagina_tema(tema, lista, set(por_tema))
        for g in guias:
            c.pagina_guia(g)
        c.portada(por_tema)
        c.grafo()
        c.pagina_404()
        datos_catalogo = c.catalogo()
        if op.paquetes:
            fallidos = {eid for eid, _ in resumen.fallidos_pack}
            resumen.paquetes_invalidos = [p for p in verificar_paquetes(datos_catalogo, tmp / DIR_PAQUETES)
                                          if p[0] not in fallidos]

        bloqueante = bool(resumen.errores or resumen.fallidos_pack or resumen.paquetes_invalidos
                          or (resumen.invalidos and not op.permitir_invalidos))
        if bloqueante:
            return resumen
        _publicar(tmp, op.salida)
        resumen.publicado = True
        return resumen
    finally:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)


# Para la documentación de las plantillas: las variables que recibe cada una.
VARIABLES_PLANTILLAS = {
    "comunes": ["base_url", "raiz", "static_url", "pagina", "titulo_pagina", "tiene_mermaid", "tiene_math",
                "sitio", "theme", "nav", "catalogo_url", "bloom_nombres"],
    "index.html": ["temas", "unidades", "estadisticas", "guias", "agrupar_unidades", "con_paquetes"],
    "tema.html": ["tema", "ejercicios"],
    "guia.html": ["guia", "ejercicios"],
    "ejercicio.html": ["ejercicio"],
    "grafo_tematico.html": ["mermaid_source", "prerrequisitos", "habilitaciones", "rutas"],
}

__all__ = [
    "Advertencia", "OpcionesHtml", "ResumenHtml", "construir_sitio_html", "distribucion_bloom",
    "normalizar_base_url", "normalizar_desplegables_md", "renderizar_inline_html", "validar_slugs_apunte",
]
