"""Soporte de ejercicios Java / OOP (Programación 2): análisis de fuentes, contratos y JUnit.

Un ejercicio Java es multiarchivo:

- `solucion/` — la solución de la cátedra (paquetes directos `ar/unrn/...` o `src/main/java/...`);
- `starter/`  — lo que recibe el alumno: esqueletos, interfaces y excepciones provistas y, si hay,
  `build.gradle` / `settings.gradle` / `pom.xml` y `config/` (Checkstyle, PMD);
- `tests/`    — suites JUnit 5 (`*Test.java`, incluidas las de arquitectura y de contrato) y archivos
  de datos (`.txt`, `.csv`…); también se acepta `src/test/java/` en la carpeta del ejercicio.

Este módulo:

- analiza las fuentes sin compilar (`analizar_fuentes`): paquetes, clases/interfaces/enums/records,
  herencia, constructores, métodos (genéricos, `throws`, Javadoc) y uso de la consola;
- compara la API con el `contrato` del ejercicio (`verificar_contrato`) y revisa sus reglas de
  arquitectura (`verificar_arquitectura`);
- compila el starter (`compilar_starter`) y corre las suites JUnit sobre la solución
  (`ejecutar_tests_java`) con `javac` + JUnit Platform Console, Gradle o Maven, leyendo los
  informes XML de cada caso.

deckard no evalúa entregas de alumnos: esto valida el material de la cátedra.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from deckard.core.models import ContratoOOP, Ejercicio, MetodoSpec, TipoSpec

PREFIJOS_FUENTES = ("src/main/java/", "src/test/java/")
ARCHIVOS_BUILD = ("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts", "pom.xml",
                  "gradle.properties", "gradlew", "gradlew.bat")
DIRS_BUILD = ("config", "gradle", ".mvn")
JDK_POR_OMISION = 21
JUNIT_VERSION = "5.11.4"
JUNIT_PLATFORM_VERSION = "1.11.4"
ENV_JUNIT_JAR = "DECKARD_JUNIT_JAR"


class HerramientaFaltante(RuntimeError):
    """El toolchain Java pedido (javac, java, gradle, mvn o el jar de JUnit) no está disponible."""


# ---------------------------------------------------------------------------
# Rutas
# ---------------------------------------------------------------------------

def ruta_paquete(rel: str) -> str:
    """`src/main/java/ar/unrn/X.java` → `ar/unrn/X.java` (la ruta relativa al paquete raíz)."""
    for prefijo in PREFIJOS_FUENTES:
        if rel.startswith(prefijo):
            return rel[len(prefijo):]
    if rel.startswith("src/test/resources/") or rel.startswith("src/main/resources/"):
        return rel.split("/", 3)[3]
    return rel


def es_archivo_build(rel: str) -> bool:
    partes = rel.split("/")
    return rel in ARCHIVOS_BUILD or partes[0] in DIRS_BUILD


def fuentes_principales(ej: Ejercicio) -> Dict[str, str]:
    """Las fuentes `.java` principales: el starter pisado por la solución, por ruta de paquete."""
    fuentes: Dict[str, str] = {}
    for arbol in (ej.archivos_starter, ej.archivos_solucion):
        for rel, texto in arbol.items():
            if rel.endswith(".java") and not rel.startswith("src/test/"):
                fuentes[ruta_paquete(rel)] = texto
    return fuentes


# ---------------------------------------------------------------------------
# Análisis de fuentes (sin compilar)
# ---------------------------------------------------------------------------

_COMENTARIO_O_TEXTO = re.compile(
    r'/\*.*?\*/|//[^\n]*|"""(?:.|\n)*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', re.S)
_PAQUETE = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.M)
_MODIFICADORES = r"(?:(?:public|protected|private|static|final|abstract|sealed|non-sealed|strictfp)\s+)*"
_DECL_TIPO = re.compile(
    rf"(?P<mods>{_MODIFICADORES})(?P<tipo>class|interface|enum|record|@interface)\s+(?P<nombre>[A-Za-z_$][\w$]*)")
_PALABRAS_NO_TIPO = {"if", "for", "while", "switch", "catch", "return", "new", "throw", "else", "do", "try",
                     "synchronized", "super", "this", "case", "assert"}
_METODO = re.compile(
    r"(?P<mods>(?:(?:public|protected|private|static|final|abstract|default|synchronized|native|strictfp)\s+)*)"
    r"(?P<gen><[^;{}()=]*>\s+)?"
    r"(?P<ret>[A-Za-z_$][\w$.]*(?:\s*<[^;{}()=]*>)?(?:\s*\[\s*\])*)\s+"
    r"(?P<nombre>[A-Za-z_$][\w$]*)\s*\((?P<params>[^()]*)\)\s*(?:\[\s*\]\s*)*"
    r"(?:throws\s+(?P<throws>[\w$.,\s<>]+?))?\s*(?P<fin>[{;])")


def _enmascarar(texto: str) -> str:
    """El texto con comentarios y literales cambiados por espacios (mismas posiciones)."""
    return _COMENTARIO_O_TEXTO.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), texto)


def _cerrar_llave(enmascarado: str, abre: int) -> int:
    nivel = 0
    for i in range(abre, len(enmascarado)):
        c = enmascarado[i]
        if c == "{":
            nivel += 1
        elif c == "}":
            nivel -= 1
            if nivel == 0:
                return i
    return len(enmascarado) - 1


def _separar_nivel_cero(texto: str, sep: str = ",") -> List[str]:
    partes: List[str] = []
    actual: List[str] = []
    nivel = 0
    for c in texto:
        if c in "<([":
            nivel += 1
        elif c in ">)]":
            nivel -= 1
        if c == sep and nivel == 0:
            partes.append("".join(actual))
            actual = []
        else:
            actual.append(c)
    if "".join(actual).strip():
        partes.append("".join(actual))
    return [p.strip() for p in partes if p.strip()]


def normalizar_tipo(tipo: str) -> str:
    """`java.util.List< T >` → `List<T>`; `int []` → `int[]`."""
    t = re.sub(r"\s+", " ", tipo.strip())
    t = re.sub(r"\s*([<>,\[\]?&])\s*", r"\1", t)
    t = t.replace(",", ", ")
    t = re.sub(r"\b(?:[a-z_][\w$]*\.)+([A-Z][\w$]*)", r"\1", t)  # sin calificar paquetes
    return t


def tipos_de_parametros(parametros: str) -> List[str]:
    """`final int a, List<String> xs, String... resto` → `["int", "List<String>", "String..."]`."""
    tipos = []
    for p in _separar_nivel_cero(parametros):
        p = re.sub(r"@[\w$.]+(?:\([^)]*\))?\s*", "", p)
        p = re.sub(r"\bfinal\s+", "", p).strip()
        if not p:
            continue
        m = re.match(r"^(?P<tipo>.+?)(?P<varargs>\.\.\.)?\s+[A-Za-z_$][\w$]*(?P<arr>(?:\s*\[\s*\])*)$", p, re.S)
        if m:
            tipos.append(normalizar_tipo(m.group("tipo") + (m.group("arr") or "").replace(" ", "")) + (m.group("varargs") or ""))
        else:
            tipos.append(normalizar_tipo(p))
    return tipos


def _normalizar_genericos(texto: str) -> str:
    """`< T extends  Comparable<T> >` → `<T extends Comparable<T>>`."""
    t = re.sub(r"\s+", " ", texto.strip())
    return re.sub(r"\s*([<>,&])\s*", lambda m: ", " if m.group(1) == "," else (" & " if m.group(1) == "&" else m.group(1)), t)


def _sin_genericos(tipo: str) -> str:
    return re.sub(r"<.*>", "", normalizar_tipo(tipo))


@dataclass
class MetodoEncontrado:
    nombre: str
    retorno: str
    parametros: List[str]
    modificadores: List[str]
    throws: List[str]
    javadoc: str = ""
    genericos: str = ""


@dataclass
class TipoEncontrado:
    nombre: str
    paquete: str
    tipo: str                     # class | abstract class | interface | enum | record
    ruta: str
    extiende: List[str] = field(default_factory=list)
    implementa: List[str] = field(default_factory=list)
    genericos: str = ""
    metodos: List[MetodoEncontrado] = field(default_factory=list)
    constructores: List[MetodoEncontrado] = field(default_factory=list)
    constantes: List[str] = field(default_factory=list)
    tiene_main: bool = False
    usa_consola: bool = False
    lanza_genericas: List[str] = field(default_factory=list)

    @property
    def nombre_completo(self) -> str:
        return f"{self.paquete}.{self.nombre}" if self.paquete else self.nombre


def _javadoc_previo(original: str, inicio: int) -> str:
    """El `/** … */` que precede a la posición `inicio` (salteando anotaciones y espacios)."""
    previo = original[:inicio].rstrip()
    previo = re.sub(r"(?:@[\w$.]+(?:\([^()]*\))?\s*)+$", "", previo).rstrip()
    if previo.endswith("*/"):
        abre = previo.rfind("/**")
        if abre != -1:
            return previo[abre:]
    return ""


def _cabecera_tipo(enm: str, desde: int) -> Tuple[str, int]:
    """El texto entre el nombre del tipo y su `{`, y la posición de la llave."""
    abre = enm.find("{", desde)
    return (enm[desde:abre] if abre != -1 else enm[desde:]), abre


def _genericos_al_inicio(texto: str) -> Tuple[str, str]:
    texto = texto.lstrip()
    if not texto.startswith("<"):
        return "", texto
    nivel = 0
    for i, c in enumerate(texto):
        nivel += c == "<"
        nivel -= c == ">"
        if nivel == 0:
            return texto[: i + 1], texto[i + 1:]
    return texto, ""


def analizar_fuente(rel: str, texto: str) -> List[TipoEncontrado]:
    """Los tipos declarados en un archivo `.java` (incluidos los anidados)."""
    enm = _enmascarar(texto)
    m_paq = _PAQUETE.search(enm)
    paquete = m_paq.group(1) if m_paq else ""
    tipos: List[Tuple[TipoEncontrado, int, int]] = []  # (tipo, inicio cuerpo, fin cuerpo)

    for m in _DECL_TIPO.finditer(enm):
        if m.group("tipo") == "@interface":
            continue
        cabecera, abre = _cabecera_tipo(enm, m.end())
        if abre == -1:
            continue
        genericos, resto = _genericos_al_inicio(cabecera)
        if m.group("tipo") == "record":
            resto = re.sub(r"^\s*\([^)]*\)", "", resto)
        extiende = re.search(r"\bextends\s+(.+?)(?=\bimplements\b|\bpermits\b|$)", resto, re.S)
        implementa = re.search(r"\bimplements\s+(.+?)(?=\bpermits\b|$)", resto, re.S)
        tipo = m.group("tipo")
        if tipo == "class" and re.search(r"\babstract\b", m.group("mods")):
            tipo = "abstract class"
        cierra = _cerrar_llave(enm, abre)
        encontrado = TipoEncontrado(
            nombre=m.group("nombre"), paquete=paquete, tipo=tipo, ruta=rel, genericos=_normalizar_genericos(genericos),
            extiende=[normalizar_tipo(x) for x in _separar_nivel_cero(extiende.group(1))] if extiende else [],
            implementa=[normalizar_tipo(x) for x in _separar_nivel_cero(implementa.group(1))] if implementa else [],
        )
        if tipo == "enum":
            cuerpo = enm[abre + 1:cierra]
            fin_constantes = re.search(r";", cuerpo)
            bloque = cuerpo[:fin_constantes.start()] if fin_constantes else cuerpo
            encontrado.constantes = [c for c in re.findall(r"(?:^|,)\s*([A-Z_$][\w$]*)", bloque)]
        tipos.append((encontrado, abre, cierra))

    def tipo_de(pos: int) -> Optional[TipoEncontrado]:
        candidatos = [(t, a, c) for t, a, c in tipos if a < pos < c]
        return min(candidatos, key=lambda x: x[2] - x[1])[0] if candidatos else None

    def nivel_directo(t: TipoEncontrado, pos: int) -> bool:
        """`pos` está en el cuerpo de `t` y no dentro de un método o bloque anidado."""
        _, abre, _ = next(x for x in tipos if x[0] is t)
        return enm[abre + 1:pos].count("{") == enm[abre + 1:pos].count("}")

    for m in _METODO.finditer(enm):
        nombre, ret = m.group("nombre"), m.group("ret")
        if ret.split(".")[-1] in _PALABRAS_NO_TIPO or nombre in _PALABRAS_NO_TIPO or ret in ("else", "return", "new"):
            continue
        dueño = tipo_de(m.start())
        if dueño is None or not nivel_directo(dueño, m.start()):
            continue
        mods = m.group("mods").split()
        metodo = MetodoEncontrado(
            nombre=nombre, retorno=normalizar_tipo(ret), parametros=tipos_de_parametros(m.group("params")),
            modificadores=mods, throws=[normalizar_tipo(x) for x in _separar_nivel_cero(m.group("throws") or "")],
            javadoc=_javadoc_previo(texto, m.start() + len(m.group(0)) - len(m.group(0).lstrip())),
            genericos=_normalizar_genericos(m.group("gen") or ""),
        )
        dueño.metodos.append(metodo)
        if nombre == "main" and "static" in mods and metodo.retorno == "void":
            dueño.tiene_main = True

    for t, abre, cierra in tipos:
        patron = re.compile(
            rf"(?P<mods>(?:(?:public|protected|private)\s+)?){re.escape(t.nombre)}\s*\((?P<params>[^()]*)\)\s*"
            r"(?:throws\s+(?P<throws>[\w$.,\s<>]+?))?\s*\{")
        for m in patron.finditer(enm, abre, cierra):
            if tipo_de(m.start()) is not t or not nivel_directo(t, m.start()):
                continue
            previo = enm[:m.start()].rstrip()
            if previo.endswith("new"):
                continue
            t.constructores.append(MetodoEncontrado(
                nombre=t.nombre, retorno="", parametros=tipos_de_parametros(m.group("params")),
                modificadores=m.group("mods").split(),
                throws=[normalizar_tipo(x) for x in _separar_nivel_cero(m.group("throws") or "")],
                javadoc=_javadoc_previo(texto, m.start()),
            ))
        cuerpo = enm[abre:cierra]
        t.usa_consola = bool(re.search(r"\bSystem\s*\.\s*(?:out|err)\b|\.printStackTrace\s*\(", cuerpo))
        t.lanza_genericas = sorted(set(re.findall(r"\bthrow\s+new\s+((?:java\.lang\.)?(?:Exception|RuntimeException|Throwable))\s*\(", cuerpo)))
    return [t for t, _, _ in tipos]


def analizar_fuentes(archivos: Dict[str, str]) -> Dict[str, TipoEncontrado]:
    """`{nombre completo: tipo}` de todos los `.java` de `archivos` (`{ruta: texto}`)."""
    tipos: Dict[str, TipoEncontrado] = {}
    for rel, texto in sorted(archivos.items()):
        if rel.endswith(".java"):
            for t in analizar_fuente(rel, texto):
                tipos[t.nombre_completo] = t
    return tipos


# ---------------------------------------------------------------------------
# Contrato y reglas de arquitectura
# ---------------------------------------------------------------------------

@dataclass
class DiscrepanciaJava:
    tipo: str        # TIPO_FALTANTE, CLASE_DISTINTA, HERENCIA, METODO_FALTANTE, RETORNO_DISPAR, THROWS, CONSTRUCTOR_FALTANTE,
                     # CONSTANTE_FALTANTE, ARQUITECTURA
    donde: str
    detalle: str


def _buscar_tipo(spec: TipoSpec, tipos: Dict[str, TipoEncontrado]) -> Optional[TipoEncontrado]:
    if spec.nombre_completo in tipos:
        return tipos[spec.nombre_completo]
    return next((t for t in tipos.values() if t.nombre == spec.nombre), None)


def _contiene_tipo(declarados: Iterable[str], buscado: str) -> bool:
    b = normalizar_tipo(buscado)
    return any(normalizar_tipo(d) == b or _sin_genericos(d) == _sin_genericos(b) for d in declarados)


def _metodo_coincide(spec: MetodoSpec, encontrado: MetodoEncontrado) -> bool:
    return [_sin_genericos(x) for x in tipos_de_parametros(spec.parametros)] == [_sin_genericos(x) for x in encontrado.parametros]


def verificar_contrato(contrato: ContratoOOP, archivos: Dict[str, str]) -> List[DiscrepanciaJava]:
    """La API de `archivos` (solución + starter) contra los tipos del contrato."""
    tipos = analizar_fuentes(archivos)
    out: List[DiscrepanciaJava] = []
    for spec in contrato.tipos:
        t = _buscar_tipo(spec, tipos)
        donde = spec.nombre_completo
        if t is None:
            out.append(DiscrepanciaJava("TIPO_FALTANTE", donde, f"falta el {spec.tipo} {donde} ({spec.ruta})"))
            continue
        if spec.paquete and t.paquete != spec.paquete:
            out.append(DiscrepanciaJava("PAQUETE", donde, f"{spec.nombre} está en el paquete {t.paquete or '(sin paquete)'}, no en {spec.paquete}"))
        if t.tipo != spec.tipo:
            out.append(DiscrepanciaJava("CLASE_DISTINTA", donde, f"{spec.nombre} es {t.tipo}, el contrato pide {spec.tipo}"))
        for sup in spec.extiende:
            if not _contiene_tipo(t.extiende, sup):
                out.append(DiscrepanciaJava("HERENCIA", donde, f"{spec.nombre} no extiende {sup}"))
        for itf in spec.implementa:
            if not _contiene_tipo(t.implementa, itf):
                out.append(DiscrepanciaJava("HERENCIA", donde, f"{spec.nombre} no implementa {itf}"))
        for c in spec.constantes:
            if c not in t.constantes:
                out.append(DiscrepanciaJava("CONSTANTE_FALTANTE", donde, f"al enum {spec.nombre} le falta la constante {c}"))
        for ctor in spec.constructores:
            buscados = [_sin_genericos(x) for x in tipos_de_parametros(ctor.parametros)]
            if not any([_sin_genericos(x) for x in e.parametros] == buscados for e in t.constructores) and not (
                    not buscados and not t.constructores and t.tipo in ("class", "abstract class")):
                out.append(DiscrepanciaJava("CONSTRUCTOR_FALTANTE", donde, f"falta el constructor {spec.nombre}({ctor.parametros})"))
        for metodo in spec.metodos:
            candidatos = [e for e in t.metodos if e.nombre == metodo.nombre]
            iguales = [e for e in candidatos if _metodo_coincide(metodo, e)]
            if not iguales:
                detalle = f"falta {spec.nombre}.{metodo.nombre}({metodo.parametros})"
                if candidatos:
                    detalle += " (hay " + ", ".join(f"{e.nombre}({', '.join(e.parametros)})" for e in candidatos) + ")"
                out.append(DiscrepanciaJava("METODO_FALTANTE", donde, detalle))
                continue
            e = iguales[0]
            if _sin_genericos(e.retorno) != _sin_genericos(metodo.retorno):
                out.append(DiscrepanciaJava("RETORNO_DISPAR", donde,
                                            f"{spec.nombre}.{metodo.nombre} devuelve {e.retorno}, el contrato dice {metodo.retorno}"))
            for exc in metodo.throws:
                if not _contiene_tipo(e.throws, exc):
                    out.append(DiscrepanciaJava("THROWS", donde, f"{spec.nombre}.{metodo.nombre} no declara throws {exc}"))
            if "static" in metodo.modificadores and "static" not in e.modificadores:
                out.append(DiscrepanciaJava("MODIFICADOR", donde, f"{spec.nombre}.{metodo.nombre} tiene que ser static"))
    return out


def _es_excepcion(t: TipoEncontrado) -> bool:
    return t.tipo in ("class", "abstract class") and (t.nombre.endswith("Exception") or t.nombre.endswith("Error"))


def verificar_arquitectura(contrato: ContratoOOP, solucion: Dict[str, str]) -> List[DiscrepanciaJava]:
    """Las reglas de arquitectura del contrato sobre la solución de la cátedra."""
    tipos = analizar_fuentes({ruta_paquete(r): x for r, x in solucion.items()})
    out: List[DiscrepanciaJava] = []
    reglas = set(contrato.reglas)
    if "dominio-sin-consola" in reglas:
        for t in tipos.values():
            permitido = t.tiene_main or any(t.paquete == p or t.paquete.startswith(p + ".") for p in contrato.paquetes_consola)
            if t.usa_consola and not permitido:
                out.append(DiscrepanciaJava("ARQUITECTURA", t.nombre_completo,
                                            f"{t.nombre} usa la consola (System.out/err) sin ser una clase de aplicación"))
    if "excepciones-catedra" in reglas:
        bases = {b.split(".")[-1] for b in contrato.excepciones_base}
        propias = {t.nombre: t for t in tipos.values() if _es_excepcion(t)}

        def deriva_de_catedra(nombre: str, vistos: frozenset = frozenset()) -> bool:
            if nombre in bases:
                return True
            t = propias.get(nombre)
            if t is None or nombre in vistos or not t.extiende:
                return False
            return deriva_de_catedra(_sin_genericos(t.extiende[0]), vistos | {nombre})

        for nombre, t in sorted(propias.items()):
            if nombre in bases:
                continue
            if not deriva_de_catedra(nombre):
                out.append(DiscrepanciaJava("ARQUITECTURA", t.nombre_completo,
                                            f"la excepción {nombre} no extiende {' ni '.join(sorted(bases))}"))
        for t in tipos.values():
            for generica in t.lanza_genericas:
                out.append(DiscrepanciaJava("ARQUITECTURA", t.nombre_completo,
                                            f"{t.nombre} lanza {generica} genérica en vez de una excepción de cátedra"))
    if "contratos-javadoc" in reglas:
        for spec in contrato.tipos:
            encontrado = _buscar_tipo(spec, tipos)
            if encontrado is None:
                continue
            for metodo in spec.metodos:
                e = next((x for x in encontrado.metodos if x.nombre == metodo.nombre and _metodo_coincide(metodo, x)), None)
                if e is None:
                    continue
                for etiqueta, pedido in (("@contract.pre", metodo.pre), ("@contract.post", metodo.post)):
                    if pedido and etiqueta not in e.javadoc:
                        out.append(DiscrepanciaJava("ARQUITECTURA", spec.nombre_completo,
                                                    f"el Javadoc de {spec.nombre}.{metodo.nombre} no documenta {etiqueta}"))
    return out


def discrepancias_ejercicio(ej: Ejercicio) -> List[DiscrepanciaJava]:
    """Contrato (contra solución + starter) y reglas de arquitectura (contra la solución)."""
    if not ej.es_java or ej.contrato is None:
        return []
    fuentes = fuentes_principales(ej)
    if not fuentes:
        return []
    out = verificar_contrato(ej.contrato, fuentes)
    if ej.archivos_solucion:
        out += verificar_arquitectura(ej.contrato, ej.archivos_solucion)
    return out


def esqueleto_tipo(spec: TipoSpec) -> str:
    """Código Java de un tipo del contrato, con los métodos sin implementar (starter o vista del contrato)."""
    lineas = [f"package {spec.paquete};", ""] if spec.paquete else []
    if spec.descripcion:
        lineas += ["/**", f" * {spec.descripcion}", " */"]
    lineas.append(spec.declaracion + " {")
    if spec.tipo == "enum" and spec.constantes:
        lineas += ["    " + ", ".join(spec.constantes) + ";", ""]
    for c in spec.constructores:
        throws = f" throws {', '.join(c.throws)}" if c.throws else ""
        lineas += _javadoc(c.descripcion, c.pre, c.post)
        vis = "" if c.visibilidad == "package" else f"{c.visibilidad} "
        lineas += [f"    {vis}{spec.nombre}({c.parametros}){throws} {{", "        throw new UnsupportedOperationException(\"TODO\");", "    }", ""]
    for m in spec.metodos:
        lineas += _javadoc(m.descripcion, m.pre, m.post)
        abstracto = spec.tipo == "interface" and "default" not in m.modificadores and "static" not in m.modificadores
        if abstracto or "abstract" in m.modificadores:
            firma = m.firma.replace("public ", "", 1) if spec.tipo == "interface" else m.firma
            lineas += [f"    {firma};", ""]
        else:
            lineas += [f"    {m.firma} {{", "        throw new UnsupportedOperationException(\"TODO\");", "    }", ""]
    lineas.append("}")
    return "\n".join(lineas).rstrip() + "\n"


def _javadoc(descripcion: Optional[str], pre: Optional[str], post: Optional[str]) -> List[str]:
    if not (descripcion or pre or post):
        return []
    lineas = ["    /**"]
    if descripcion:
        lineas.append(f"     * {descripcion}")
    if pre:
        lineas.append(f"     * @contract.pre {pre}")
    if post:
        lineas.append(f"     * @contract.post {post}")
    return lineas + ["     */"]


# ---------------------------------------------------------------------------
# Proyecto de trabajo (para compilar y correr)
# ---------------------------------------------------------------------------

def plantilla_build_gradle(ej: Ejercicio) -> str:
    jdk = ej.version_jdk or JDK_POR_OMISION
    return f"""plugins {{
    id 'java'
}}

group = 'ar.unrn'
version = '1.0'

java {{
    toolchain {{
        languageVersion = JavaLanguageVersion.of({jdk})
    }}
}}

repositories {{
    mavenCentral()
}}

dependencies {{
    testImplementation platform('org.junit:junit-bom:{JUNIT_VERSION}')
    testImplementation 'org.junit.jupiter:junit-jupiter'
    testRuntimeOnly 'org.junit.platform:junit-platform-launcher'
}}

test {{
    useJUnitPlatform()
    testLogging {{
        events 'passed', 'failed', 'skipped'
    }}
}}
"""


def plantilla_settings_gradle(ej: Ejercicio) -> str:
    return f"rootProject.name = '{ej.id}'\n"


def plantilla_pom(ej: Ejercicio) -> str:
    jdk = ej.version_jdk or JDK_POR_OMISION
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0 https://maven.apache.org/xsd/maven-4.0.0.xsd">
  <modelVersion>4.0.0</modelVersion>
  <groupId>ar.unrn</groupId>
  <artifactId>{ej.id}</artifactId>
  <version>1.0</version>
  <properties>
    <maven.compiler.release>{jdk}</maven.compiler.release>
    <project.build.sourceEncoding>UTF-8</project.build.sourceEncoding>
  </properties>
  <dependencyManagement>
    <dependencies>
      <dependency>
        <groupId>org.junit</groupId>
        <artifactId>junit-bom</artifactId>
        <version>{JUNIT_VERSION}</version>
        <type>pom</type>
        <scope>import</scope>
      </dependency>
    </dependencies>
  </dependencyManagement>
  <dependencies>
    <dependency>
      <groupId>org.junit.jupiter</groupId>
      <artifactId>junit-jupiter</artifactId>
      <scope>test</scope>
    </dependency>
  </dependencies>
  <build>
    <plugins>
      <plugin>
        <groupId>org.apache.maven.plugins</groupId>
        <artifactId>maven-surefire-plugin</artifactId>
        <version>3.5.2</version>
      </plugin>
    </plugins>
  </build>
</project>
"""


@dataclass
class ProyectoJava:
    """Archivos de un proyecto Gradle/Maven estándar armado desde las carpetas del ejercicio."""

    archivos: Dict[str, bytes]       # ruta en el proyecto → contenido

    def escribir(self, destino: Path) -> None:
        for rel, datos in self.archivos.items():
            f = destino / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(datos)
            if f.name == "gradlew":
                f.chmod(0o755)


def _leer_bytes(raiz: Path) -> Dict[str, bytes]:
    if not raiz.is_dir():
        return {}
    ignorados = {".git", ".gradle", "build", "target", "out", ".idea"}
    return {f.relative_to(raiz).as_posix(): f.read_bytes() for f in sorted(raiz.rglob("*"))
            if f.is_file() and not any(p in ignorados for p in f.relative_to(raiz).parts[:-1])}


def armar_proyecto(dir_ej: Path, ej: Ejercicio, con_solucion: bool = True, con_tests: bool = True,
                   incluir_ocultos: bool = True, build_por_omision: bool = True) -> ProyectoJava:
    """El proyecto estándar (`src/main/java`, `src/test/java`, `src/test/resources`, archivos de build).

    El starter va primero y la solución lo pisa archivo por archivo. Los archivos de build y `config/`
    del starter se conservan; si no hay, se agrega el `build.gradle`/`pom.xml` de la cátedra.
    """
    archivos: Dict[str, bytes] = {}
    fuentes = [_leer_bytes(dir_ej / "starter")]
    if con_solucion:
        fuentes.append(_leer_bytes(dir_ej / "solucion"))
    for arbol in fuentes:
        for rel, datos in arbol.items():
            if es_archivo_build(rel):
                archivos[rel] = datos
            elif rel.startswith(("src/main/", "src/test/")):
                archivos[rel] = datos
            elif rel.endswith(".java"):
                archivos[f"src/main/java/{rel}"] = datos
            else:
                archivos[f"src/main/resources/{rel}"] = datos
    if con_tests:
        pruebas = _leer_bytes(dir_ej / "tests")
        for rel, datos in pruebas.items():
            partes = rel.split("/")
            if not incluir_ocultos and ("hidden" in partes or "ocultos" in partes):
                continue
            if rel.startswith("src/test/"):
                archivos[rel] = datos
            elif rel.endswith(".java"):
                archivos[f"src/test/java/{rel}"] = datos
            elif not rel.endswith((".in", ".out")):
                archivos[f"src/test/resources/{rel}"] = datos
        for rel, datos in _leer_bytes(dir_ej / "src" / "test").items():
            archivos[f"src/test/{rel}"] = datos
    if build_por_omision:
        tiene_build = any(r in archivos for r in ("build.gradle", "build.gradle.kts", "pom.xml"))
        if not tiene_build:
            if ej.herramienta == "maven":
                archivos["pom.xml"] = plantilla_pom(ej).encode()
            else:
                archivos["build.gradle"] = plantilla_build_gradle(ej).encode()
                archivos.setdefault("settings.gradle", plantilla_settings_gradle(ej).encode())
    return ProyectoJava(archivos)


# ---------------------------------------------------------------------------
# Compilación del starter
# ---------------------------------------------------------------------------

def _herramienta(nombre: str) -> str:
    ruta = shutil.which(nombre)
    if ruta is None:
        raise HerramientaFaltante(f"No está `{nombre}` en el PATH.")
    return ruta


def _javac(fuentes: List[Path], salida: Path, classpath: Optional[str], ej: Ejercicio, timeout: int) -> subprocess.CompletedProcess:
    cmd = [_herramienta("javac"), "-encoding", "UTF-8", "-proc:none", "-nowarn", "-d", str(salida)]
    if ej.version_jdk:
        cmd += ["--release", str(ej.version_jdk)]
    if classpath:
        cmd += ["-cp", classpath]
    return subprocess.run(cmd + [str(f) for f in fuentes], capture_output=True, text=True, timeout=timeout, check=False)


def compilar_starter(dir_ej: Path, ej: Ejercicio, timeout: int = 120) -> Optional[str]:
    """None si el starter compila (todas sus fuentes principales juntas); si no, el diagnóstico.

    Con Gradle/Maven (declarado y en el PATH) usa `gradle compileJava` / `mvn compile`; si no, `javac`.
    """
    proyecto = armar_proyecto(dir_ej, ej, con_solucion=False, con_tests=False)
    if not any(r.endswith(".java") for r in proyecto.archivos):
        return None
    with tempfile.TemporaryDirectory(prefix="deckard-java-") as tmp:
        raiz = Path(tmp)
        proyecto.escribir(raiz)
        try:
            if ej.herramienta == "gradle" and shutil.which("gradle"):
                proc = subprocess.run([_herramienta("gradle"), "-q", "--console=plain", "-p", str(raiz), "compileJava"],
                                      capture_output=True, text=True, timeout=timeout * 3, check=False)
                herramienta = "gradle"
            elif ej.herramienta == "maven" and shutil.which("mvn"):
                proc = subprocess.run([_herramienta("mvn"), "-q", "-f", str(raiz / "pom.xml"), "compile"],
                                      capture_output=True, text=True, timeout=timeout * 3, check=False)
                herramienta = "mvn"
            else:
                fuentes = sorted((raiz / "src" / "main" / "java").rglob("*.java"))
                proc = _javac(fuentes, raiz / "out", None, ej, timeout)
                herramienta = "javac"
        except subprocess.TimeoutExpired:
            return "tiempo límite al compilar el starter"
        if proc.returncode == 0:
            return None
        salida = (proc.stderr or proc.stdout).replace(str(raiz) + os.sep, "")
        return f"{herramienta}: {salida.strip()[:300]}"


# ---------------------------------------------------------------------------
# JUnit
# ---------------------------------------------------------------------------

@dataclass
class CasoJUnit:
    clase: str
    nombre: str
    estado: str          # ok | falla | error | omitido
    mensaje: str = ""


@dataclass
class ResultadoJUnit:
    ok: bool
    total: int
    exitosos: int
    fallidos: int
    omitidos: int
    detalle: str
    herramienta: str = ""
    casos: List[CasoJUnit] = field(default_factory=list)


def leer_informes_junit(directorio: Path) -> List[CasoJUnit]:
    """Los casos de los informes XML de JUnit (formato «legacy» de Gradle, Surefire y la consola)."""
    casos: List[CasoJUnit] = []
    for archivo in sorted(directorio.rglob("*.xml")) if directorio.is_dir() else []:
        try:
            raiz = ET.parse(archivo).getroot()
        except ET.ParseError:
            continue
        for tc in raiz.iter("testcase"):
            estado, mensaje = "ok", ""
            for hijo, nombre in (("failure", "falla"), ("error", "error"), ("skipped", "omitido")):
                nodo = tc.find(hijo)
                if nodo is not None:
                    estado = nombre
                    mensaje = (nodo.get("message") or (nodo.text or "")).strip().splitlines()[0][:200] if (
                        nodo.get("message") or nodo.text) else ""
                    break
            casos.append(CasoJUnit(clase=tc.get("classname", ""), nombre=tc.get("name", ""), estado=estado, mensaje=mensaje))
    return casos


def buscar_junit_jar() -> Optional[Path]:
    """El `junit-platform-console-standalone` para correr sin Gradle: `$DECKARD_JUNIT_JAR`,
    `~/.cache/deckard/` o los repositorios locales de Maven/Gradle."""
    env = os.environ.get(ENV_JUNIT_JAR)
    if env and Path(env).is_file():
        return Path(env)
    candidatos: List[Path] = []
    for base in (Path.home() / ".cache" / "deckard",
                 Path.home() / ".m2" / "repository" / "org" / "junit" / "platform" / "junit-platform-console-standalone",
                 Path.home() / ".gradle" / "caches" / "modules-2" / "files-2.1" / "org.junit.platform" / "junit-platform-console-standalone"):
        if base.is_dir():
            candidatos += [p for p in base.rglob("junit-platform-console-standalone-*.jar") if "sources" not in p.name]
    return sorted(candidatos)[-1] if candidatos else None


def _resumen(casos: List[CasoJUnit], herramienta: str, salida: str, returncode: int) -> ResultadoJUnit:
    exitosos = sum(c.estado == "ok" for c in casos)
    omitidos = sum(c.estado == "omitido" for c in casos)
    fallidos = len(casos) - exitosos - omitidos
    if not casos:
        ultimo = [l for l in salida.strip().splitlines() if l.strip()][-3:]
        return ResultadoJUnit(False, 0, 0, 0, 0, f"{herramienta}: no corrió ninguna prueba (código {returncode}): "
                              + " | ".join(ultimo)[:300], herramienta)
    ok = fallidos == 0
    detalle = f"JUnit ({herramienta}): {exitosos}/{len(casos) - omitidos} pruebas pasan"
    if omitidos:
        detalle += f", {omitidos} omitidas"
    if not ok:
        primeras = [f"{c.clase.rsplit('.', 1)[-1]}.{c.nombre}: {c.mensaje}" for c in casos if c.estado in ("falla", "error")][:3]
        detalle += " · " + " · ".join(primeras)
    return ResultadoJUnit(ok, len(casos), exitosos, fallidos, omitidos, detalle[:500], herramienta, casos)


def ejecutar_tests_java(dir_ej: Path, ej: Ejercicio, timeout: int = 300, con_solucion: bool = True) -> ResultadoJUnit:
    """Compila starter + solución + tests y corre JUnit 5; devuelve el resultado por caso.

    Toolchain: `gradle test` o `mvn test` si el ejercicio los declara y están instalados; si no, `javac`
    con el `junit-platform-console-standalone` (ver `buscar_junit_jar`). Levanta `HerramientaFaltante`
    si no hay con qué compilar o correr.
    """
    proyecto = armar_proyecto(dir_ej, ej, con_solucion=con_solucion, con_tests=True)
    if not any(r.startswith("src/test/java/") for r in proyecto.archivos):
        return ResultadoJUnit(False, 0, 0, 0, 0, "el ejercicio no tiene suites JUnit (tests/*Test.java)")
    with tempfile.TemporaryDirectory(prefix="deckard-junit-") as tmp:
        raiz = Path(tmp)
        proyecto.escribir(raiz)
        try:
            if ej.herramienta == "gradle" and shutil.which("gradle"):
                proc = subprocess.run([_herramienta("gradle"), "--console=plain", "-q", "-p", str(raiz), "test"],
                                      capture_output=True, text=True, timeout=timeout, check=False)
                return _resumen(leer_informes_junit(raiz / "build" / "test-results"), "gradle", proc.stdout + proc.stderr, proc.returncode)
            if ej.herramienta == "maven" and shutil.which("mvn"):
                proc = subprocess.run([_herramienta("mvn"), "-q", "-f", str(raiz / "pom.xml"), "test"],
                                      capture_output=True, text=True, timeout=timeout, check=False)
                return _resumen(leer_informes_junit(raiz / "target" / "surefire-reports"), "maven", proc.stdout + proc.stderr, proc.returncode)
            return _con_consola_junit(raiz, ej, timeout)
        except subprocess.TimeoutExpired:
            return ResultadoJUnit(False, 0, 0, 0, 0, f"tiempo límite ({timeout} s) al compilar o correr las pruebas")


def _con_consola_junit(raiz: Path, ej: Ejercicio, timeout: int) -> ResultadoJUnit:
    jar = buscar_junit_jar()
    if jar is None:
        raise HerramientaFaltante(
            "Falta junit-platform-console-standalone para correr JUnit con javac: definí "
            f"{ENV_JUNIT_JAR}, dejalo en ~/.cache/deckard/ o declará `toolchain: gradle` en el ejercicio.")
    _herramienta("java")
    principal, pruebas = raiz / "out" / "main", raiz / "out" / "test"
    principal.mkdir(parents=True)
    pruebas.mkdir(parents=True)
    fuentes = sorted((raiz / "src" / "main" / "java").rglob("*.java"))
    if fuentes:
        proc = _javac(fuentes, principal, None, ej, timeout)
        if proc.returncode != 0:
            return ResultadoJUnit(False, 0, 0, 0, 0, "javac (fuentes): " + proc.stderr.replace(str(raiz) + os.sep, "").strip()[:400], "javac")
    cp = os.pathsep.join([str(principal), str(jar)])
    proc = _javac(sorted((raiz / "src" / "test" / "java").rglob("*.java")), pruebas, cp, ej, timeout)
    if proc.returncode != 0:
        return ResultadoJUnit(False, 0, 0, 0, 0, "javac (pruebas): " + proc.stderr.replace(str(raiz) + os.sep, "").strip()[:400], "javac")
    recursos = raiz / "src" / "test" / "resources"
    for d in (recursos, raiz / "src" / "main" / "resources"):
        if d.is_dir():
            shutil.copytree(d, pruebas, dirs_exist_ok=True)
            shutil.copytree(d, raiz, dirs_exist_ok=True)  # datos leídos con rutas relativas al directorio de trabajo
    informes = raiz / "informes"
    cp_ejec = os.pathsep.join([str(principal), str(pruebas)])
    cmd = [_herramienta("java"), "-jar", str(jar), "execute", "--disable-banner", "--details=none",
           "--class-path", cp_ejec, "--scan-class-path", "--reports-dir", str(informes)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=raiz, check=False)
    if "Unknown" in proc.stderr and "execute" in proc.stderr:  # consola < 1.10: sin subcomandos
        cmd.remove("execute")
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=raiz, check=False)
    return _resumen(leer_informes_junit(informes), "javac", proc.stdout + proc.stderr, proc.returncode)


# ---------------------------------------------------------------------------
# Tests de arquitectura (ArchUnit) desde el contrato
# ---------------------------------------------------------------------------

ARCHUNIT_VERSION = "1.4.1"  # 1.4+: lee las clases de JDK 24/25


def paquete_base(ej: Ejercicio) -> str:
    """El paquete común de los tipos del contrato (o de las fuentes), p. ej. `ar.unrn.banco`; `ar.unrn` si no hay."""
    paquetes = [t.paquete for t in (ej.contrato.tipos if ej.contrato else []) if t.paquete]
    if not paquetes:
        paquetes = [t.paquete for t in analizar_fuentes(fuentes_principales(ej)).values() if t.paquete]
    if not paquetes:
        return "ar.unrn"
    partes = [p.split(".") for p in paquetes]
    comun: List[str] = []
    for nivel in zip(*partes, strict=False):
        if len(set(nivel)) != 1:
            break
        comun.append(nivel[0])
    return ".".join(comun) or "ar.unrn"


def _cadena_java(texto: str) -> str:
    return '"' + texto.replace("\\", "\\\\").replace('"', '\\"') + '"'


def generar_test_arquitectura(ej: Ejercicio) -> Optional[Tuple[str, str]]:
    """`(ruta en src/test/java, código)` del `ArquitecturaTest` (ArchUnit) de las reglas del contrato.

    `dominio-sin-consola` y `excepciones-catedra` se traducen a reglas de ArchUnit que corren en el build
    del alumno; `contratos-javadoc` no (es sobre el Javadoc: lo revisa `deckard bank lint`). None si no
    hay reglas traducibles.
    """
    reglas = set(ej.contrato.reglas) if ej.contrato else set()
    if not reglas & {"dominio-sin-consola", "excepciones-catedra"}:
        return None
    assert ej.contrato is not None
    base = paquete_base(ej)
    consola = ", ".join(_cadena_java(p + "..") for p in ej.contrato.paquetes_consola)
    bases = ", ".join(_cadena_java(b.split(".")[-1]) for b in ej.contrato.excepciones_base)
    reglas_java: List[str] = []
    if "dominio-sin-consola" in reglas:
        afuera = f".and().resideOutsideOfPackages({consola})" if consola else ""
        reglas_java.append(f"""    /** dominio-sin-consola: sólo las clases de aplicación (con main{' o de ' + ', '.join(ej.contrato.paquetes_consola) if consola else ''}) usan la consola. */
    @ArchTest
    static final ArchRule dominioSinConsola = noClasses()
            .that(NO_TIENEN_MAIN){afuera}
            .should().accessField(System.class, "out")
            .orShould().accessField(System.class, "err")
            .because("el dominio no escribe en la consola: devuelve resultados o lanza excepciones")
            .allowEmptyShould(true);
""")
    if "excepciones-catedra" in reglas:
        reglas_java.append(f"""    /** excepciones-catedra: las excepciones propias derivan de las de cátedra ({', '.join(ej.contrato.excepciones_base)}). */
    @ArchTest
    static final ArchRule excepcionesDeCatedra = classes()
            .that().areAssignableTo(Throwable.class)
            .and().resideInAPackage({_cadena_java(base + "..")})
            .and(new DescribedPredicate<JavaClass>("no son las excepciones base") {{
                @Override
                public boolean test(JavaClass c) {{
                    return !BASES.contains(c.getSimpleName());
                }}
            }})
            .should(new ArchCondition<JavaClass>("derivar de una excepción de cátedra") {{
                @Override
                public void check(JavaClass c, ConditionEvents eventos) {{
                    boolean deriva = c.getAllRawSuperclasses().stream().anyMatch(s -> BASES.contains(s.getSimpleName()));
                    if (!deriva) {{
                        eventos.add(SimpleConditionEvent.violated(c, c.getName() + " no extiende " + String.join(" ni ", BASES)));
                    }}
                }}
            }})
            .allowEmptyShould(true);
""")
    codigo = f"""package {base};

import com.tngtech.archunit.base.DescribedPredicate;
import com.tngtech.archunit.core.domain.JavaClass;
import com.tngtech.archunit.core.domain.JavaModifier;
import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.junit.AnalyzeClasses;
import com.tngtech.archunit.junit.ArchTest;
import com.tngtech.archunit.lang.ArchCondition;
import com.tngtech.archunit.lang.ArchRule;
import com.tngtech.archunit.lang.ConditionEvents;
import com.tngtech.archunit.lang.SimpleConditionEvent;

import java.util.Set;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.classes;
import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

/**
 * Reglas de arquitectura del contrato de «{ej.titulo}».
 * Generado por deckard desde el banco de la cátedra: no editar (se regenera con `deckard practica sincronizar`).
 */
@AnalyzeClasses(packages = {_cadena_java(base)}, importOptions = ImportOption.DoNotIncludeTests.class)
class ArquitecturaTest {{

    static final Set<String> BASES = Set.of({bases});

    static final DescribedPredicate<JavaClass> NO_TIENEN_MAIN = new DescribedPredicate<>("no tienen main") {{
        @Override
        public boolean test(JavaClass c) {{
            return c.getMethods().stream().noneMatch(m -> m.getName().equals("main")
                    && m.getModifiers().contains(JavaModifier.STATIC));
        }}
    }};

{chr(10).join(reglas_java)}}}
"""
    return f"{base.replace('.', '/')}/ArquitecturaTest.java", codigo
