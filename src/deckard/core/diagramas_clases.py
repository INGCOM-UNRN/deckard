"""Diagramas de clases PlantUML para los enunciados Java (`deckard exercise diagrama-clases`).

El diagrama se arma con lo que el alumno ve o tiene que construir, nunca con el diseño privado de la
solución:

- desde el código: todos los tipos del `starter/` y, de la solución, sólo los que la consigna nombra o
  usan las pruebas públicas; de cada uno, su API pública (constructores y métodos), la herencia y las
  dependencias entre ellos;
- desde la consigna, para los anexos de dominio de los TPI (`## Modelo del dominio` con la lista
  `` - `Clase`: rol``): los roles de la plantilla (gestor, unidad operativa, ítem operativo, actor,
  historial inmutable y la agenda reutilizada) dan las relaciones.

El bloque va en el enunciado como ```` ```plantuml ```` con `:name: diagrama-clases` (así se reconoce y
se regenera) y su SVG se pre-genera con `deckard exercise diagramas-plantuml`, como cualquier otro.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from deckard.core.java import MetodoEncontrado, TipoEncontrado, analizar_fuentes, fuentes_principales, ruta_paquete
from deckard.core.models import Ejercicio

NOMBRE_BLOQUE = "diagrama-clases"
TITULO_SECCION = "🧩 Diagrama de clases"
MAX_METODOS = 10
MAX_TIPOS_CON_MIEMBROS = 16
_OBJETO = {"toString", "equals", "hashCode", "main"}
_IDENT = re.compile(r"[A-Z][A-Za-z0-9_$]*")


@dataclass
class Diagrama:
    fuente: str          # PlantUML, sin @startuml
    caption: str
    origen: str          # codigo | dominio
    tipos: int
    despues_de: Optional[str] = None   # título de la sección tras la cual va (si no, antes del primer ##)


# ---------------------------------------------------------------------------
# Desde el código
# ---------------------------------------------------------------------------

def _palabras(texto: str) -> Set[str]:
    return set(re.findall(r"[A-Za-z_$][\w$]*", texto))


_BLOQUE_DIAGRAMA = re.compile(
    r"^(?P<valla>`{3,}|~{3,}|:{3,})[ \t]*(?:plantuml|puml|mermaid|estructura|statics|\{(?:plantuml|dibu|mermaid|estructura|figure)\})[^\n]*\n.*?^(?P=valla)[ \t]*$",
    re.S | re.M)


def _consigna(ej: Ejercicio) -> str:
    """El texto de la consigna sin los bloques de diagramas (el propio, generado antes, y los de algoritmos
    o estructuras): lo que nombran no es lo que pide la consigna, y si no el resultado cambiaría al agregarlos."""
    return _BLOQUE_DIAGRAMA.sub("", _BLOQUE.sub("", ej.enunciado_md or ""))


def _es_excepcion(t: TipoEncontrado) -> bool:
    return t.nombre.endswith(("Exception", "Error")) or any(
        re.sub(r"<.*>", "", e).endswith(("Exception", "Error", "Throwable")) for e in t.extiende)


def _solo_main(t: TipoEncontrado) -> bool:
    return t.tiene_main and all(m.nombre == "main" for m in t.metodos) and not t.constructores


def _publico(m: MetodoEncontrado, t: TipoEncontrado) -> bool:
    if t.tipo == "interface":
        return "private" not in m.modificadores
    return "public" in m.modificadores


def _tipos_visibles(ej: Ejercicio) -> List[TipoEncontrado]:
    """Los tipos del starter y los de la solución que pide la consigna o usan las pruebas públicas."""
    starter = {ruta_paquete(r): x for r, x in ej.archivos_starter.items() if r.endswith(".java") and not r.startswith("src/test/")}
    de_starter = analizar_fuentes(starter)
    todos = analizar_fuentes(fuentes_principales(ej))
    publicas = " ".join(x for r, x in ej.archivos_tests.items() if not {"hidden", "ocultos"} & set(r.split("/")))
    pedidas = _palabras(_consigna(ej)) | _palabras(publicas)
    visibles = []
    for nombre, t in sorted(todos.items()):
        if _solo_main(t):
            continue
        if nombre in de_starter or t.nombre in pedidas:
            visibles.append(t)
    return visibles


def _alias(nombre: str) -> str:
    ascii_ = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    return re.sub(r"\W", "_", ascii_)


def _tipo_uml(t: TipoEncontrado) -> str:
    gen = t.genericos.replace(",", ", ") if t.genericos else ""
    if t.tipo == "interface":
        return f"interface {t.nombre}{gen}"
    if t.tipo == "abstract class":
        return f"abstract class {t.nombre}{gen}"
    if t.tipo == "enum":
        return f"enum {t.nombre}"
    if t.tipo == "record":
        return f"class {t.nombre}{gen} <<record>>"
    if _es_excepcion(t):
        return f"class {t.nombre} <<exception>>"
    return f"class {t.nombre}{gen}"


def _miembro(m: MetodoEncontrado, es_constructor: bool) -> str:
    params = ", ".join(m.parametros)
    mods = []
    if "static" in m.modificadores:
        mods.append("{static} ")
    if "abstract" in m.modificadores:
        mods.append("{abstract} ")
    gen = f"{m.genericos} " if m.genericos else ""
    if es_constructor:
        return f"  + {''.join(mods)}<<create>> {m.nombre}({params})"
    return f"  + {''.join(mods)}{gen}{m.nombre}({params}) : {m.retorno}"


def _referencias(texto: str) -> Set[str]:
    return set(_IDENT.findall(texto))


def diagrama_desde_codigo(ej: Ejercicio) -> Optional[Diagrama]:
    tipos = _tipos_visibles(ej)
    if not tipos:
        return None
    por_nombre = {t.nombre: t for t in tipos}
    relaciones: List[str] = []
    externos: Dict[str, str] = {}
    hay_relacion = False
    for t in tipos:
        for sup in t.extiende:
            base = re.sub(r"<.*>", "", sup)
            if base not in por_nombre:
                externos.setdefault(base, "interface" if t.tipo == "interface" else "class")
            relaciones.append(f"{_alias(base)} <|-- {_alias(t.nombre)}")
            hay_relacion = True
        for itf in t.implementa:
            base = re.sub(r"<.*>", "", itf)
            if base not in por_nombre:
                externos.setdefault(base, "interface")
            relaciones.append(f"{_alias(base)} <|.. {_alias(t.nombre)}")
            hay_relacion = True
    jerarquia = {(r.split()[0], r.split()[2]) for r in relaciones}
    dependencias: Set[Tuple[str, str]] = set()
    for t in tipos:
        usados: Set[str] = set()
        for m in [*t.metodos, *t.constructores]:
            if _publico(m, t) or m in t.constructores:
                usados |= _referencias(" ".join([m.retorno, *m.parametros]))
        for otro in usados & set(por_nombre):
            if otro != t.nombre and (_alias(otro), _alias(t.nombre)) not in jerarquia and not _es_excepcion(por_nombre[otro]):
                dependencias.add((t.nombre, otro))
    hay_relacion = hay_relacion or bool(dependencias)
    instancia = any(not ("static" in m.modificadores) for t in tipos for m in t.metodos if _publico(m, t)) or any(
        t.constructores for t in tipos)
    if len(tipos) < 2 and not hay_relacion and not instancia:
        return None  # una clase utilitaria (sólo métodos estáticos): el diagrama no agrega nada

    pedidas = _palabras(_consigna(ej))
    con_miembros = len(tipos) <= MAX_TIPOS_CON_MIEMBROS
    lineas = ["hide empty members", "set separator none", "skinparam classAttributeIconSize 0", "skinparam shadowing false"]
    por_paquete: Dict[str, List[TipoEncontrado]] = {}
    for t in tipos:
        por_paquete.setdefault(t.paquete, []).append(t)
    for paquete, lista in sorted(por_paquete.items()):
        sangria = "  " if paquete else ""
        if paquete:
            lineas.append(f"package {paquete} {{")
        for t in sorted(lista, key=lambda x: (x.tipo != "interface", _es_excepcion(x), x.nombre)):
            cabecera = _tipo_uml(t)
            nombre_ascii = _alias(t.nombre)
            if nombre_ascii != t.nombre:
                cabecera = cabecera.replace(f" {t.nombre}", f' "{t.nombre}" as {nombre_ascii}', 1)
            mostrar = (con_miembros or t.nombre in pedidas) and not _es_excepcion(t)
            miembros: List[str] = []
            if t.tipo == "enum":
                miembros += [f"  {c}" for c in t.constantes]
            if mostrar:
                ctors = [c for c in t.constructores if "private" not in c.modificadores and t.tipo != "enum"]
                metodos = [m for m in t.metodos if _publico(m, t) and m.nombre not in _OBJETO]
                miembros += [_miembro(c, True) for c in ctors]
                miembros += [_miembro(m, False) for m in metodos[:MAX_METODOS]]
                if len(metodos) > MAX_METODOS:
                    miembros.append(f"  .. y {len(metodos) - MAX_METODOS} métodos más ..")
            if miembros:
                lineas.append(f"{sangria}{cabecera} {{")
                lineas += [f"{sangria}{m}" for m in miembros]
                lineas.append(f"{sangria}}}")
            else:
                lineas.append(f"{sangria}{cabecera}")
        if paquete:
            lineas.append("}")
    for nombre, clase in sorted(externos.items()):
        lineas.append(f"{clase} {_alias(nombre)} #f4f4f4")
    lineas += sorted(dict.fromkeys(relaciones))
    lineas += [f"{_alias(a)} ..> {_alias(b)}" for a, b in sorted(dependencias)]
    caption = ("Tipos del ejercicio y su API pública: los del código inicial y los que pide la consigna. "
               "Las flechas llenas son herencia (o implementación, punteadas) y las punteadas finas, dependencias.")
    return Diagrama("\n".join(lineas), caption, "codigo", len(tipos))


# ---------------------------------------------------------------------------
# Desde el modelo del dominio (anexos de los TPI)
# ---------------------------------------------------------------------------

_SECCION_DOMINIO = re.compile(r"^#{2,4}\s*Modelo del dominio\s*\n(?P<cuerpo>.*?)(?=^#{1,4}\s|\Z)", re.S | re.M | re.I)
_ITEM_DOMINIO = re.compile(r"^\s*[-*]\s+`(?P<nombre>[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚáéíóúñÑ]*)`\s*:\s*(?P<desc>.+?)\s*$", re.M)
ROLES = (
    ("gestor", re.compile(r"administra\s+m[uú]ltiples", re.I)),
    ("unidad", re.compile(r"unidad operativa", re.I)),
    ("item", re.compile(r"[ií]tem operativo", re.I)),
    ("historial", re.compile(r"historial", re.I)),
    ("actor", re.compile(r"\bactor\b", re.I)),
)


def _rol(desc: str) -> Optional[str]:
    return next((rol for rol, patron in ROLES if patron.search(desc)), None)


def diagrama_desde_dominio(ej: Ejercicio) -> Optional[Diagrama]:
    m = _SECCION_DOMINIO.search(ej.enunciado_md or "")
    if not m:
        return None
    clases = [(x.group("nombre"), x.group("desc").rstrip(".")) for x in _ITEM_DOMINIO.finditer(m.group("cuerpo"))]
    if len(clases) < 2:
        return None
    roles: Dict[str, List[str]] = {}
    lineas = ["hide empty members", "set separator none", "skinparam shadowing false", "skinparam classAttributeIconSize 0"]
    for nombre, desc in clases:
        rol = _rol(desc) or "otro"
        roles.setdefault(rol, []).append(nombre)
        alias = _alias(nombre)
        cabecera = f'class "{nombre}" as {alias}' if alias != nombre else f"class {nombre}"
        estereotipo = {"gestor": " <<gestor>>", "unidad": " <<unidad>>", "item": " <<ítem>>", "actor": " <<actor>>",
                       "historial": " <<evento>>"}.get(rol, "")
        lineas.append(f"{cabecera}{estereotipo}")  # la descripción de cada rol ya está en la lista de la consigna
    g, u, i, a, h = (roles.get(r, []) for r in ("gestor", "unidad", "item", "actor", "historial"))
    for gestor in g:
        for unidad in u:
            lineas.append(f'{_alias(gestor)} "1" o-- "*" {_alias(unidad)} : administra')
    for unidad in u:
        for item in i:
            lineas.append(f'{_alias(unidad)} "1" *-- "*" {_alias(item)}')
    for item in i:
        for actor in a:
            lineas.append(f'{_alias(item)} "*" --> "1" {_alias(actor)}')
        for evento in h:
            lineas.append(f'{_alias(item)} "1" *-- "*" {_alias(evento)} : historial')
    if re.search(r"agenda reutilizada", ej.enunciado_md or "", re.I) and u:
        lineas.append('class "Agenda (TP9)" as Agenda #f4f4f4')
        lineas += [f"{_alias(unidad)} *-- Agenda" for unidad in u]
    if not any(r in roles for r in ("gestor", "unidad", "item")):
        return None
    caption = ("Modelo del dominio del anexo, según los roles de la consigna unificada: el gestor administra las "
               "unidades, cada unidad tiene sus ítems operativos y cada ítem su historial de eventos.")
    return Diagrama("\n".join(lineas), caption, "dominio", len(clases), despues_de="Modelo del dominio")


def diagrama_clases(ej: Ejercicio) -> Optional[Diagrama]:
    """El diagrama del ejercicio Java (desde el código o, si no hay, desde el modelo del dominio)."""
    if not ej.es_java:
        return None
    return diagrama_desde_codigo(ej) or diagrama_desde_dominio(ej)


# ---------------------------------------------------------------------------
# En el enunciado
# ---------------------------------------------------------------------------

_BLOQUE = re.compile(
    rf"(?P<titulo>^#{{2,4}} {re.escape(TITULO_SECCION)}[ \t]*\n+)?^```plantuml[ \t]*\n(?::[\w-]+:[^\n]*\n)*?:name: {NOMBRE_BLOQUE}[ \t]*\n.*?^```[ \t]*\n?",
    re.S | re.M)


def bloque(d: Diagrama) -> str:
    return f"```plantuml\n:caption: {d.caption}\n:name: {NOMBRE_BLOQUE}\n{d.fuente}\n```\n"


def tiene_diagrama(md: str) -> bool:
    return bool(_BLOQUE.search(md))


def insertar_diagrama(md: str, d: Diagrama) -> str:
    """El enunciado con el diagrama: reemplaza el generado antes o, la primera vez, lo agrega como sección
    antes del primer título de nivel 2 después de la introducción (o al final)."""
    nivel = "##" if re.search(r"^## ", md, re.M) else "###"
    seccion = f"{nivel} {TITULO_SECCION}\n\n{bloque(d)}"
    if _BLOQUE.search(md):
        return _BLOQUE.sub(lambda m: (m.group("titulo") or "") + bloque(d), md, count=1)
    if d.despues_de:
        sec = re.search(rf"^(?P<n>#{{2,4}})\s*{re.escape(d.despues_de)}\s*\n.*?(?=^#{{1,4}}\s|\Z)", md, re.S | re.M | re.I)
        if sec:
            nivel_sub = sec.group("n") + "#"
            sub = f"{nivel_sub} {TITULO_SECCION}\n\n{bloque(d)}"
            return md[:sec.end()].rstrip("\n") + "\n\n" + sub + "\n" + md[sec.end():]
    titulos = [m for m in re.finditer(r"^## ", md, re.M)]
    if titulos and titulos[0].start() > 0:
        # Después de la introducción: antes del primer ## (si hay texto antes); si el primero es Entrega/Requisitos, igual.
        pos = titulos[0].start()
        return md[:pos] + seccion + "\n" + md[pos:]
    return md.rstrip("\n") + "\n\n" + seccion
