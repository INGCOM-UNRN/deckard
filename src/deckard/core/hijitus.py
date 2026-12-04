"""Integración con hijitus, el entorno de Python con texto y bloques del ingreso.

Para cada ejercicio Python publicable, el sitio genera:

- `consignas/<tema>/<id>.hijitus.md`: la consigna para el panel de hijitus. Lleva un front matter de
  líneas `clave: valor` (no YAML completo) con `banco`, `id`, `titulo`, `pagina` y `repositorio`, y
  opcionalmente `entrega`. Las pistas van como `<details>`, la única etiqueta HTML que hijitus acepta,
  y nunca lleva la solución.
- El enlace «Abrir en hijitus»: `<hijitus>#consigna-url-texto=<url del .hijitus.md>&codigo=<starter>`.
  El código va comprimido como en `hijitus/src/app/share.ts`: deflate sin cabecera y base64url.
"""

from __future__ import annotations

import base64
import re
import zlib
from typing import Dict, List, Optional
from urllib.parse import quote

#: Claves del front matter que entiende hijitus (las demás las ignora).
CLAVES_FRONT_MATTER = ("banco", "sitio", "id", "titulo", "pagina", "repositorio", "entrega")


def codificar_texto(texto: str) -> str:
    """Texto → deflate (sin cabecera, como `CompressionStream('deflate-raw')`) → base64url sin relleno."""
    comp = zlib.compressobj(level=9, wbits=-15)
    datos = comp.compress(texto.encode("utf-8")) + comp.flush()
    return base64.urlsafe_b64encode(datos).decode("ascii").rstrip("=")


def decodificar_texto(dato: str) -> str:
    """Inverso de `codificar_texto` (para las pruebas)."""
    relleno = "=" * (-len(dato) % 4)
    return zlib.decompress(base64.urlsafe_b64decode(dato + relleno), wbits=-15).decode("utf-8")


def enlace_hijitus(base_hijitus: str, url_consigna: str, codigo: str = "") -> str:
    """Dirección que abre el ejercicio en hijitus: la consigna por dirección y el código inicial."""
    partes = [f"consigna-url-texto={quote(url_consigna, safe='')}"]
    if codigo:
        partes.append(f"codigo={codificar_texto(codigo)}")
    return f"{base_hijitus.split('#', 1)[0]}#{'&'.join(partes)}"


def enlace_guia_hijitus(base_hijitus: str, raiz_sitio: str, guia: str) -> str:
    """«Trabajar en hijitus» de una guía: la raíz del sitio (hijitus baja de ahí `paquetes/catalogo.json`)
    y el id de la guía, en texto plano."""
    return (f"{base_hijitus.split('#', 1)[0]}#banco={quote(raiz_sitio.rstrip('/') + '/', safe='')}"
            f"&guia={quote(guia, safe='')}")


def url_repositorio(repositorio: str, ruta: str, rama: str = "main") -> str:
    """Dirección de una carpeta del banco en su repositorio (GitHub o GitLab: `/tree/<rama>/<ruta>`)."""
    return f"{repositorio.rstrip('/')}/tree/{rama}/{ruta.strip('/')}"


_FIGURA = re.compile(r"^:::\{figure\} (?P<url>\S+)\n(?P<opciones>(?::\w+:[^\n]*\n)*)\n?(?P<caption>.*?)^:::[ \t]*$",
                     re.S | re.M)


def figuras_a_imagenes(md: str) -> str:
    """Las figuras MyST (`:::{figure} url`) como imagen Markdown con su epígrafe en cursiva: hijitus
    no entiende directivas MyST."""

    def cambiar(m: re.Match) -> str:
        opciones = dict(re.findall(r"^:(\w+): ?(.*)$", m.group("opciones"), re.M))
        caption = " ".join(m.group("caption").split())
        alt = re.sub(r"[\[\]]", "", opciones.get("alt") or caption or "Diagrama")
        return f"![{alt}]({m.group('url')})" + (f"\n\n*{caption}*" if caption else "")

    return _FIGURA.sub(cambiar, md)


def _valor_front_matter(v: str) -> str:
    # Una sola línea: hijitus lee `clave: valor` hasta el fin de línea.
    return " ".join(str(v).split())


def consigna_hijitus_md(titulo: str, enunciado: str, pistas: List[str], meta: Dict[str, Optional[str]]) -> str:
    """El Markdown de la consigna para hijitus: front matter, título, enunciado y pistas desplegables."""
    lineas = ["---"]
    for clave in CLAVES_FRONT_MATTER:
        v = meta.get(clave)
        if v:
            lineas.append(f"{clave}: {_valor_front_matter(v)}")
    lineas += ["---", "", f"# {titulo}", "", enunciado.strip(), ""]
    for i, p in enumerate(pistas, 1):
        lineas += ["<details>", f"<summary>Pista {i}</summary>", "", p.strip(), "", "</details>", ""]
    return "\n".join(lineas).rstrip("\n") + "\n"


__all__ = [
    "CLAVES_FRONT_MATTER", "codificar_texto", "consigna_hijitus_md", "decodificar_texto",
    "enlace_guia_hijitus", "enlace_hijitus", "figuras_a_imagenes", "url_repositorio",
]
