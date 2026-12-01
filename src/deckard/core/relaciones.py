"""Relaciones entre enunciados y ayuda adicional.

Un enunciado puede apoyarse en otros (`relaciones` en ejercicio.yaml):

    relaciones:
      - tipo: amplia            # el TP8 extiende lo hecho en el TP7
        ejercicio: tp7-2026-arreglos-genericos
        artefactos: ["ArregloDinamico<T>"]
      - tipo: anexo_de          # el anexo de dominio de un TPI y su consigna general
        ejercicio: tpi-2026-consigna-unificada

y apuntar a páginas concretas de ayuda (`ayuda`): un archivo del ejercicio
(`documentacion/PATRONES.md`), una página del apunte o una URL.

Este módulo arma el grafo con los dos sentidos de cada vínculo (el TP7 sabe que el TP8 lo amplía),
la cadena de trabajos sobre la que se construye uno, y los problemas que revisa el lint: ejercicios
que no existen, ciclos, ayudas que no están y archivos que la consigna menciona pero no se publican.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from deckard.core.models import RELACIONES, Ejercicio

# Relaciones que no pueden formar ciclos (A amplía B amplía A no tiene sentido).
ACICLICAS = ("amplia", "anexo_de", "requiere", "variante_de")
# Relaciones que forman la «base» de un trabajo: lo que hay que traer resuelto.
DE_BASE = ("amplia", "reutiliza", "requiere", "anexo_de")


@dataclass
class Vinculo:
    tipo: str
    otro: str                   # id del otro ejercicio
    inversa: bool               # True: la declaró el otro ejercicio
    etiqueta: str               # «Amplía», «Lo amplía»…
    descripcion: Optional[str] = None
    artefactos: List[str] = field(default_factory=list)

    def como_dict(self) -> Dict[str, object]:
        return {"tipo": self.tipo, "ejercicio": self.otro, "sentido": "inversa" if self.inversa else "directa",
                "etiqueta": self.etiqueta, "descripcion": self.descripcion, "artefactos": list(self.artefactos)}


def grafo_relaciones(ejercicios: Iterable[Ejercicio]) -> Dict[str, List[Vinculo]]:
    """`{id: vínculos}` con las relaciones declaradas y sus inversas (sólo entre ejercicios presentes)."""
    por_id = {e.id: e for e in ejercicios}
    grafo: Dict[str, List[Vinculo]] = {eid: [] for eid in por_id}
    for e in por_id.values():
        for r in e.relaciones:
            directa, inversa = RELACIONES[r.tipo]
            grafo[e.id].append(Vinculo(r.tipo, r.ejercicio, False, directa, r.descripcion, list(r.artefactos)))
            if r.ejercicio in grafo and r.ejercicio != e.id:
                grafo[r.ejercicio].append(Vinculo(r.tipo, e.id, True, inversa, r.descripcion, list(r.artefactos)))
    for vinculos in grafo.values():
        vinculos.sort(key=lambda v: (v.inversa, list(RELACIONES).index(v.tipo), v.otro))
    return grafo


def cadena_base(eid: str, ejercicios: Dict[str, Ejercicio]) -> List[str]:
    """Los trabajos sobre los que se construye `eid`, del más lejano al más cercano (TP7 → TP8 para el TP9)."""
    cadena: List[str] = []
    visitados = {eid}

    def subir(actual: str) -> None:
        ej = ejercicios.get(actual)
        if ej is None:
            return
        for r in ej.relaciones:
            if r.tipo in DE_BASE and r.ejercicio not in visitados:
                visitados.add(r.ejercicio)
                subir(r.ejercicio)
                cadena.append(r.ejercicio)

    subir(eid)
    return cadena


def _ciclos(ejercicios: Dict[str, Ejercicio]) -> List[List[str]]:
    # Las relaciones consigo mismo ya se informan aparte (relacion-desconocida).
    aristas: Dict[str, List[str]] = {eid: [r.ejercicio for r in e.relaciones if r.tipo in ACICLICAS and r.ejercicio != eid]
                                      for eid, e in ejercicios.items()}
    ciclos: List[List[str]] = []
    estado: Dict[str, int] = {}
    pila: List[str] = []

    def dfs(n: str) -> None:
        estado[n] = 1
        pila.append(n)
        for m in aristas.get(n, []):
            if estado.get(m) == 1:
                ciclo = pila[pila.index(m):] + [m]
                if sorted(ciclo[:-1]) not in [sorted(c[:-1]) for c in ciclos]:
                    ciclos.append(ciclo)
            elif m in aristas and estado.get(m) is None:
                dfs(m)
        pila.pop()
        estado[n] = 2

    for n in sorted(aristas):
        if estado.get(n) is None:
            dfs(n)
    return ciclos


@dataclass
class ProblemaRelacion:
    ejercicio: str
    nivel: str        # error | aviso
    regla: str
    mensaje: str


def problemas_relaciones(ejercicios: Dict[str, Ejercicio], no_cargan: Iterable[str] = ()) -> List[ProblemaRelacion]:
    """Relaciones a ejercicios inexistentes, a sí mismos, repetidas, a no publicados o en ciclo."""
    rotos = set(no_cargan)
    out: List[ProblemaRelacion] = []
    for eid, e in sorted(ejercicios.items()):
        vistos: set = set()
        for r in e.relaciones:
            clave = (r.tipo, r.ejercicio)
            if r.ejercicio == eid:
                out.append(ProblemaRelacion(eid, "error", "relacion-desconocida", f"{r.tipo}: se relaciona consigo mismo"))
            elif r.ejercicio not in ejercicios:
                motivo = "su ejercicio.yaml no carga" if r.ejercicio in rotos else "no está en el banco"
                out.append(ProblemaRelacion(eid, "error", "relacion-desconocida", f"{r.tipo} {r.ejercicio}, que {motivo}"))
            elif e.publicar and not ejercicios[r.ejercicio].publicar:
                out.append(ProblemaRelacion(eid, "aviso", "relacion-no-publicada",
                                            f"{r.tipo} {r.ejercicio}, que tiene publicar: false (el enlace no se publica)"))
            if clave in vistos:
                out.append(ProblemaRelacion(eid, "aviso", "relacion-repetida", f"{r.tipo} {r.ejercicio} está dos veces"))
            vistos.add(clave)
    for ciclo in _ciclos(ejercicios):
        out.append(ProblemaRelacion(ciclo[0], "error", "relacion-ciclo", "relaciones en ciclo: " + " → ".join(ciclo)))
    return out


# ---------------------------------------------------------------------------
# Ayuda adicional
# ---------------------------------------------------------------------------

# Rutas locales que la consigna menciona: en enlaces Markdown, o como texto/código explícitamente relativo
# (`./documentacion/X.md`). Sin `./` no se toman: suelen ser archivos que produce el alumno (informes/…).
_ENLACE_MD = re.compile(r"\]\((?P<ruta>[^)\s#]+)(?:#[^)\s]*)?(?:\s+\"[^\"]*\")?\)")
_RUTA_TEXTO = re.compile(r"(?<![\w/(])(?P<ruta>\.\.?/(?:[\w.-]+/)*[\w.-]+\.(?:md|pdf|txt|csv|json|puml|plantuml|png|svg))\b")


def _es_local(ruta: str) -> bool:
    return not re.match(r"^[a-z][a-z0-9+.-]*:", ruta) and not ruta.startswith(("/", "#"))


_BLOQUE_CODIGO = re.compile(r"^(`{3,}|~{3,}).*?^\1", re.S | re.M)
_CODIGO_EN_LINEA = re.compile(r"(`+)(?P<cuerpo>.+?)\1")


def rutas_mencionadas(texto: str) -> List[str]:
    """Las rutas locales que menciona un enunciado (enlaces y referencias en texto o código), sin repetir."""
    vistas: Dict[str, None] = {}
    sin_bloques = _BLOQUE_CODIGO.sub("", texto)
    # Los enlaces dentro de código (`[texto](url)`) son ejemplos, no enlaces; el texto del código sí
    # puede nombrar una ruta (`./documentacion/PATRONES.md`).
    solo_enlaces = _CODIGO_EN_LINEA.sub(lambda m: " " * len(m.group(0)), sin_bloques)
    for m in _ENLACE_MD.finditer(solo_enlaces):
        if _es_local(m.group("ruta")):
            vistas.setdefault(m.group("ruta"), None)
    sin_enlaces = _ENLACE_MD.sub("", _CODIGO_EN_LINEA.sub(lambda m: m.group("cuerpo"), sin_bloques))
    for m in _RUTA_TEXTO.finditer(sin_enlaces):
        vistas.setdefault(m.group("ruta"), None)
    return list(vistas)


def normalizar_ruta(ruta: str) -> str:
    return Path(ruta.partition("#")[0]).as_posix().removeprefix("./")


@dataclass
class ProblemaAyuda:
    nivel: str
    regla: str
    mensaje: str


def problemas_ayuda(ej: Ejercicio, dir_ej: Path, banco: Optional[Path] = None) -> List[ProblemaAyuda]:
    """Ayudas declaradas que no existen y archivos que la consigna menciona y no están en el ejercicio."""
    out: List[ProblemaAyuda] = []
    for a in ej.ayuda:
        if a.ruta and not (dir_ej / normalizar_ruta(a.ruta)).is_file():
            out.append(ProblemaAyuda("error", "ayuda-faltante", f"la ayuda «{a.titulo}» apunta a {a.ruta}, que no existe en el ejercicio"))
    declaradas = {normalizar_ruta(a.ruta) for a in ej.ayuda if a.ruta}
    # Un enlace a src/main/java/… (o a la ruta de paquete) es un archivo del starter, la solución o los tests.
    from deckard.core.java import ruta_paquete

    del_proyecto = {ruta_paquete(r) for arbol in (ej.archivos_starter, ej.archivos_solucion, ej.archivos_tests) for r in arbol}
    for ruta in rutas_mencionadas(ej.enunciado_md or ""):
        rel = normalizar_ruta(ruta)
        destino = (dir_ej / rel)
        if destino.name == "enunciado.md" or rel.startswith("../"):
            if banco is not None and destino.name == "enunciado.md" and not destino.resolve().is_file():
                out.append(ProblemaAyuda("aviso", "ayuda-faltante", f"la consigna enlaza {ruta}, que no existe"))
            continue
        if not destino.is_file() and rel not in declaradas and ruta_paquete(rel) not in del_proyecto:
            out.append(ProblemaAyuda("aviso", "ayuda-faltante",
                                     f"la consigna menciona {ruta}, que no está en el ejercicio (agregalo o declaralo en `ayuda`)"))
    return out


def ayudas_locales(ej: Ejercicio, dir_ej: Path) -> List[Tuple[str, Path]]:
    """`(ruta normalizada, archivo)` de las ayudas locales que existen: las declaradas y las que la consigna enlaza."""
    rutas: Dict[str, Path] = {}
    for a in ej.ayuda:
        if a.ruta:
            rel = normalizar_ruta(a.ruta)
            if (dir_ej / rel).is_file():
                rutas[rel] = dir_ej / rel
    for ruta in rutas_mencionadas(ej.enunciado_md or ""):
        rel = normalizar_ruta(ruta)
        f = dir_ej / rel
        if not rel.startswith("../") and f.name != "enunciado.md" and f.is_file():
            rutas.setdefault(rel, f)
    return sorted(rutas.items())
