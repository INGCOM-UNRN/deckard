"""Prácticas Java como proyectos Gradle (`deckard practica`, ver docs/deckard-java.md).

(Las prácticas de C sobre plantilla-TP son otra cosa: `deckard guide practica`, en `deckard.core.practica`.)

Una práctica es un build multiproyecto de Gradle con un subproyecto por ejercicio del banco:

    <practica>/
    ├── settings.gradle.kts        # bloque generado: include de cada subproyecto
    ├── build.gradle.kts           # bloque generado: dependencias entre ejercicios (`relaciones`) y con la cátedra
    ├── gradle/libs.versions.toml  # versiones de JUnit y ArchUnit
    ├── config/                    # Checkstyle / PMD de los starters
    ├── catedra/                   # librería de la cátedra (si se pidió como directorio)
    ├── ejercicios/<id>/           # starter, tests públicos, README, docs/ (ayuda), ArquitecturaTest
    └── .deckard/practica.toml     # qué se generó desde qué (hashes), para sincronizar sin pisar

Lo habitual es un repositorio por práctica: `deckard practica nueva tp08 --guia guias/tp08.yaml`. Un
ejercicio que `amplia` o `reutiliza` otro trae a la práctica la cadena de trabajos de base como
subproyectos, y depende de ellos (`implementation(project(":<base>"))`): el TP8 compila contra el
`ArregloDinamico<T>` del TP7 tal como lo dejó el alumno. Con `copiar_base`, en cambio, las fuentes
de la base se copian en el subproyecto. Las soluciones nunca entran, salvo en la variante docente
(`con_soluciones`), que es otra práctica.

Lo común de la cátedra entra de dos formas: como librería (`catedra`: un directorio que pasa a ser el
subproyecto `:catedra`, o coordenadas Maven `grupo:artefacto:versión`) o como plantilla de repositorio
(`plantilla`: archivos que se copian a la raíz, para lo común que no amerita una librería).

Sincronizar vuelve a generar todo desde el banco: un archivo se actualiza sólo si nadie lo tocó desde la
última vez (su hash es el registrado); si cambió de los dos lados, queda el de la práctica y se escribe
`<archivo>.banco` al lado.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from deckard import __version__
from deckard.core.bank import buscar_ejercicios
from deckard.core.diagramas_sitio import DIR_SVGS, publicar_diagramas_html
from deckard.core.java import (
    ARCHUNIT_VERSION,
    JDK_POR_OMISION,
    JUNIT_VERSION,
    armar_proyecto,
    esqueleto_tipo,
    generar_test_arquitectura,
    leer_informes_junit,
)
from deckard.core.models import RELACIONES, Ejercicio
from deckard.core.relaciones import ayudas_locales, normalizar_ruta

FORMATO_PRACTICA = 1
ARCHIVO_REGISTRO = ".deckard/practica.toml"
DIR_EJERCICIOS = "ejercicios"
DIR_CATEDRA = "catedra"
SUFIJO_CONFLICTO = ".banco"
MARCA_INICIO = "deckard practica: inicio (generado; no editar entre estas marcas)"
MARCA_FIN = "deckard practica: fin"
# Archivos de la raíz con un bloque generado entre marcas: lo de afuera es de la cátedra y no se toca.
CON_BLOQUE = ("settings.gradle.kts", "build.gradle.kts", "README.md")
# De los starters no se toman los archivos de un build independiente: la práctica es un solo build.
_NO_SUBPROYECTO = re.compile(r"^(settings\.gradle(\.kts)?|gradlew(\.bat)?|gradle/wrapper/.*|pom\.xml|\.mvn/.*|mvnw(\.cmd)?)$")
_COORDENADAS = re.compile(r"^[\w.-]+:[\w.-]+:[\w.+-]+$")


class PracticaError(Exception):
    """La práctica no se puede crear o modificar (destino inválido, ejercicio que no es Java…)."""


# ---------------------------------------------------------------------------
# Registro (.deckard/practica.toml)
# ---------------------------------------------------------------------------

def _sha(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _toml_valor(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if v is None:
        return '""'
    if isinstance(v, list):
        return "[" + ", ".join(_toml_valor(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{_toml_clave(k)} = {_toml_valor(x)}" for k, x in v.items()) + " }"
    return json.dumps(str(v), ensure_ascii=False)


def _toml_clave(k: str) -> str:
    return k if re.fullmatch(r"[A-Za-z0-9_-]+", k) else json.dumps(k, ensure_ascii=False)


def serializar_registro(registro: Dict[str, Any]) -> str:
    """TOML del registro: `[practica]`, `[ejercicios."<id>"]` y `[archivos]` (ruta → {sha256, origen})."""
    lineas = ["# Generado por deckard practica: qué salió del banco y con qué hash (no editar a mano).", "", "[practica]"]
    lineas += [f"{_toml_clave(k)} = {_toml_valor(v)}" for k, v in registro["practica"].items()]
    for eid, info in sorted(registro.get("ejercicios", {}).items()):
        lineas += ["", f"[ejercicios.{_toml_clave(eid)}]"]
        lineas += [f"{_toml_clave(k)} = {_toml_valor(v)}" for k, v in info.items()]
    lineas += ["", "[archivos]"]
    lineas += [f"{_toml_clave(r)} = {_toml_valor(v)}" for r, v in sorted(registro.get("archivos", {}).items())]
    return "\n".join(lineas) + "\n"


def leer_registro(destino: Path) -> Dict[str, Any]:
    archivo = destino / ARCHIVO_REGISTRO
    if not archivo.is_file():
        raise PracticaError(f"{destino} no es una práctica de deckard (falta {ARCHIVO_REGISTRO}): creala con `deckard practica nueva`.")
    try:
        datos = tomllib.loads(archivo.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise PracticaError(f"{archivo}: no es TOML válido: {exc}") from None
    if (datos.get("practica") or {}).get("version_formato") != FORMATO_PRACTICA:
        raise PracticaError(f"{archivo}: versión de formato desconocida.")
    datos.setdefault("ejercicios", {})
    datos.setdefault("archivos", {})
    return datos


def _escribir_registro(destino: Path, registro: Dict[str, Any]) -> None:
    archivo = destino / ARCHIVO_REGISTRO
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text(serializar_registro(registro), encoding="utf-8")


# ---------------------------------------------------------------------------
# Resultado
# ---------------------------------------------------------------------------

@dataclass
class ResultadoPractica:
    destino: Path
    ejercicios: List[str] = field(default_factory=list)       # los de la práctica después de la operación
    agregados: List[str] = field(default_factory=list)
    quitados: List[str] = field(default_factory=list)
    creados: List[str] = field(default_factory=list)
    actualizados: List[str] = field(default_factory=list)
    borrados: List[str] = field(default_factory=list)
    conflictos: List[str] = field(default_factory=list)       # quedó el de la práctica; el del banco en <ruta>.banco
    avisos: List[str] = field(default_factory=list)
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None and not self.conflictos

    def como_json(self) -> Dict[str, Any]:
        return {"schema_version": 1, "ok": self.ok, "error": self.error, "destino": str(self.destino),
                "ejercicios": self.ejercicios, "agregados": self.agregados, "quitados": self.quitados,
                "creados": self.creados, "actualizados": self.actualizados, "borrados": self.borrados,
                "conflictos": self.conflictos, "avisos": self.avisos}


# ---------------------------------------------------------------------------
# Banco
# ---------------------------------------------------------------------------

def indice_banco(banco: Path) -> Dict[str, Tuple[Path, Ejercicio]]:
    if not banco.is_dir():
        raise PracticaError(f"No existe el banco {banco}.")
    return {ej.id: (d, ej) for d, ej in buscar_ejercicios(banco, recursivo=True)}


def commit_banco(banco: Path) -> str:
    try:
        proc = subprocess.run(["git", "-C", str(banco), "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return proc.stdout.strip() if proc.returncode == 0 else ""


def _tiene_codigo(ej: Ejercicio) -> bool:
    return bool(ej.archivos_starter or ej.archivos_tests or ej.archivos_solucion or (ej.contrato and ej.contrato.tipos))


def bases_de(eid: str, indice: Dict[str, Tuple[Path, Ejercicio]]) -> List[Tuple[str, str]]:
    """`(id, tipo)` de los trabajos de base de `eid` (transitivos), del más lejano al más cercano."""
    salida: List[Tuple[str, str]] = []
    vistos = {eid}

    def subir(actual: str) -> None:
        if actual not in indice:
            return
        for r in indice[actual][1].relaciones:
            if r.tipo in ("amplia", "reutiliza", "requiere", "anexo_de") and r.ejercicio not in vistos:
                vistos.add(r.ejercicio)
                subir(r.ejercicio)
                salida.append((r.ejercicio, r.tipo))

    subir(eid)
    return salida


def ids_de_guia(guia: Path) -> List[str]:
    from deckard.core.guides import cargar_yaml_guia, resolver_ruta_guia

    ruta = resolver_ruta_guia(guia)
    if not ruta.is_file():
        raise PracticaError(f"No existe la guía {guia}.")
    datos = cargar_yaml_guia(ruta)
    ids = [str(i.get("id") or "") if isinstance(i, dict) else str(i) for i in datos.get("ejercicios") or []]
    if not ids:
        raise PracticaError(f"La guía {ruta} no tiene ejercicios.")
    return ids


# ---------------------------------------------------------------------------
# Plantillas de archivos
# ---------------------------------------------------------------------------

def _versiones_toml() -> str:
    return f"""# Versiones de la práctica (catálogo de Gradle). Generado por deckard practica.
[versions]
junit = "{JUNIT_VERSION}"
archunit = "{ARCHUNIT_VERSION}"

[libraries]
junit-bom = {{ module = "org.junit:junit-bom", version.ref = "junit" }}
junit-jupiter = {{ module = "org.junit.jupiter:junit-jupiter" }}
junit-launcher = {{ module = "org.junit.platform:junit-platform-launcher" }}
archunit = {{ module = "com.tngtech.archunit:archunit-junit5", version.ref = "archunit" }}
"""


def _build_subproyecto(jdk: int, arquitectura: bool, libreria: bool = False) -> str:
    plugin = "`java-library`" if libreria else "java"
    arch = '    testImplementation(libs.archunit)\n' if arquitectura else ""
    return f"""// Generado por deckard practica: convenciones del subproyecto (las dependencias entre ejercicios
// están en el build.gradle.kts de la raíz).
plugins {{
    {plugin}
}}

tasks.withType<JavaCompile>().configureEach {{
    options.release = {jdk}
    options.encoding = "UTF-8"
}}

dependencies {{
    testImplementation(platform(libs.junit.bom))
    testImplementation(libs.junit.jupiter)
    testRuntimeOnly(libs.junit.launcher)
{arch}}}

tasks.test {{
    useJUnitPlatform()
    testLogging {{
        events("passed", "failed", "skipped")
    }}
}}
"""


def _bloque(contenido: str, comentario: str = "//") -> str:
    return f"{comentario} {MARCA_INICIO}\n{contenido.rstrip()}\n{comentario} {MARCA_FIN}\n"


def _con_bloque(actual: Optional[str], nuevo_bloque: str, inicial: str) -> str:
    """El archivo con su bloque generado reemplazado; si no tiene marcas, el bloque va al final."""
    if actual is None:
        return inicial.replace("{{BLOQUE}}", nuevo_bloque.rstrip("\n"))
    patron = re.compile(rf"^[^\n]*{re.escape(MARCA_INICIO)}[^\n]*\n.*?^[^\n]*{re.escape(MARCA_FIN)}[^\n]*\n?", re.S | re.M)
    if patron.search(actual):
        return patron.sub(lambda _m: nuevo_bloque, actual, count=1)
    return actual.rstrip("\n") + "\n\n" + nuevo_bloque


def _workflow() -> str:
    return """# Pruebas de la práctica en cada push (generado por deckard practica).
name: Pruebas
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: "21"
      - uses: gradle/actions/setup-gradle@v4
      - run: gradle test --continue
"""


def _readme_ejercicio(dir_ej: Path, ej: Ejercicio, indice: Dict[str, Tuple[Path, Ejercicio]], con_soluciones: bool,
                      en_practica: Iterable[str], docs: Dict[str, str]) -> str:
    """El README del subproyecto: consigna, pistas y casos, relaciones, ayuda y la consigna general si es un anexo."""
    from deckard.core.export import renderizar_ejercicio_md
    from deckard.core.sitio_html import normalizar_desplegables_md

    md, _ = renderizar_ejercicio_md(ej, dir_ejercicio=dir_ej, incluir_meta=True, incluir_solucion=con_soluciones,
                                    incluir_pistas=True, incluir_tests=True)
    md = re.sub(r"^::: \{admonition\} 📦[^\n]*\n.*?^:::[ \t]*\n", "", md, flags=re.S | re.M)  # sin .ripkg en la práctica
    # Las rutas de ayuda (./documentacion/X.md) pasan a docs/…
    for rel in docs:
        md = re.sub(rf"(?<![\w/])\.?/?{re.escape(rel)}", f"docs/{rel}", md)
    presentes = set(en_practica)
    lineas: List[str] = []
    if ej.relaciones:
        lineas += ["", "## 🔗 Relación con otros enunciados", ""]
        for r in ej.relaciones:
            directa, _ = RELACIONES[r.tipo]
            otro = indice.get(r.ejercicio)
            titulo = otro[1].titulo if otro else r.ejercicio
            destino = f"[{titulo}](../{r.ejercicio}/README.md)" if r.ejercicio in presentes else f"{titulo} (`{r.ejercicio}`)"
            extra = f" ({', '.join(f'`{a}`' for a in r.artefactos)})" if r.artefactos else ""
            desc = f": {r.descripcion}" if r.descripcion else ""
            lineas.append(f"- **{directa}** {destino}{extra}{desc}")
    if ej.ayuda:
        lineas += ["", "## 🧭 Ayuda adicional", ""]
        for a in ej.ayuda:
            href = f"docs/{normalizar_ruta(a.ruta)}" if a.ruta else (a.url or a.apunte)
            lineas.append(f"- [{a.titulo}]({href})" + (f": {a.descripcion}" if a.descripcion else ""))
    for r in ej.relaciones:
        if r.tipo == "anexo_de" and r.ejercicio in indice:
            general = indice[r.ejercicio][1]
            lineas += ["", f"## 📜 Consigna general: {general.titulo}", "", general.enunciado_md.strip()]
    md = md.rstrip("\n") + "\n" + ("\n".join(lineas) + "\n" if lineas else "")
    # Diagramas: SVG pre-generados en docs/diagramas/ (los copia el plan) y como imagen Markdown
    # (GitHub no entiende {figure}).
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        md = publicar_diagramas_html(md, [dir_ej], Path(tmp), f"docs/{DIR_SVGS}").markdown
    md = re.sub(r":::\{figure\} (?P<src>\S+)\n:alt: (?P<alt>[^\n]*)\n(?::width: [^\n]*\n)?\n?(?P<caption>.*?)\n?:::",
                lambda m: f"![{m.group('alt')}]({m.group('src')})" + (f"\n\n*{m.group('caption').strip()}*" if m.group("caption").strip() else ""),
                md, flags=re.S)
    return normalizar_desplegables_md(md)


# ---------------------------------------------------------------------------
# Plan: todo lo que la práctica tiene que tener, archivo por archivo
# ---------------------------------------------------------------------------

@dataclass
class Plan:
    archivos: Dict[str, Tuple[bytes, str]] = field(default_factory=dict)   # ruta → (contenido, origen)
    bloques: Dict[str, str] = field(default_factory=dict)                  # archivo con marcas → bloque
    iniciales: Dict[str, str] = field(default_factory=dict)                # su contenido si no existe todavía
    avisos: List[str] = field(default_factory=list)

    def poner(self, ruta: str, contenido: bytes, origen: str, pisar: bool = True) -> None:
        if ruta in self.archivos and not pisar:
            if self.archivos[ruta][0] != contenido:
                self.avisos.append(f"{ruta}: dos fuentes con contenido distinto ({self.archivos[ruta][1]} y {origen}); queda el de {self.archivos[ruta][1]}")
            return
        self.archivos[ruta] = (contenido, origen)


def _subproyecto(eid: str) -> str:
    return f":{eid}"


def construir_plan(registro: Dict[str, Any], indice: Dict[str, Tuple[Path, Ejercicio]]) -> Plan:
    cfg = registro["practica"]
    jdk = int(cfg.get("jdk") or JDK_POR_OMISION)
    con_soluciones = bool(cfg.get("con_soluciones"))
    copiar_base = bool(cfg.get("copiar_base"))
    ejercicios: Dict[str, Dict[str, Any]] = registro["ejercicios"]
    plan = Plan()

    # Plantilla de repositorio: primero, para que lo generado por deckard no la pise.
    plantilla = cfg.get("plantilla")
    if plantilla:
        raiz = Path(plantilla)
        if not raiz.is_dir():
            plan.avisos.append(f"la plantilla {plantilla} no existe: no se copió")
        else:
            for f in sorted(raiz.rglob("*")):
                rel = f.relative_to(raiz).as_posix()
                if f.is_file() and not rel.startswith((".git/", ".deckard/")) and rel not in CON_BLOQUE:
                    plan.poner(rel, f.read_bytes(), "plantilla")
            for nombre in CON_BLOQUE:  # su settings/build/README es la parte de afuera del bloque
                if (raiz / nombre).is_file():
                    plan.iniciales[nombre] = (raiz / nombre).read_text(encoding="utf-8").rstrip("\n") + "\n\n{{BLOQUE}}\n"

    # Raíz de la práctica
    plan.poner("gradle/libs.versions.toml", _versiones_toml().encode(), "practica", pisar=False)
    plan.poner(".gitignore", b"build/\n.gradle/\n.idea/\nout/\n*.class\n*.banco\n", "practica", pisar=False)
    plan.poner(".github/workflows/pruebas.yml", _workflow().encode(), "practica", pisar=False)

    # Librería de la cátedra
    catedras: List[str] = list(cfg.get("catedra") or [])
    coordenadas = [c for c in catedras if _COORDENADAS.match(c)]
    dirs_catedra = [Path(c) for c in catedras if not _COORDENADAS.match(c)]
    if dirs_catedra:
        for d in dirs_catedra:
            if not d.is_dir():
                plan.avisos.append(f"la librería de cátedra {d} no existe: no se copió")
                continue
            raiz_fuentes = d / "src" / "main" / "java" if (d / "src" / "main" / "java").is_dir() else d
            for f in sorted(raiz_fuentes.rglob("*.java")):
                plan.poner(f"{DIR_CATEDRA}/src/main/java/{f.relative_to(raiz_fuentes).as_posix()}", f.read_bytes(), "catedra")
        plan.poner(f"{DIR_CATEDRA}/build.gradle.kts", _build_subproyecto(jdk, False, libreria=True).encode(), "catedra")

    hay_catedra = any(r.startswith(f"{DIR_CATEDRA}/src/") for r in plan.archivos)
    settings: List[str] = []
    dependencias: List[str] = []
    if hay_catedra:
        settings.append(f'include("{_subproyecto(DIR_CATEDRA)}")')

    for eid in sorted(ejercicios):
        if eid not in indice:
            plan.avisos.append(f"{eid} ya no está en el banco: se conserva lo que había")
            continue
        dir_ej, ej = indice[eid]
        base_dir = f"{DIR_EJERCICIOS}/{eid}"
        proyecto = armar_proyecto(dir_ej, ej, con_solucion=con_soluciones, con_tests=True, incluir_ocultos=False,
                                  build_por_omision=False)
        propio_build = False
        for rel, datos in proyecto.archivos.items():
            if _NO_SUBPROYECTO.match(rel):
                continue
            if rel.split("/")[0] == "config":
                plan.poner(rel, datos, f"ejercicio:{eid}", pisar=False)  # config/ es común a la práctica
                continue
            if rel in ("build.gradle", "build.gradle.kts"):
                propio_build = True
            plan.poner(f"{base_dir}/{rel}", datos, f"ejercicio:{eid}")
        # Tipos del contrato que el starter no trae: su esqueleto, para que compile desde el principio.
        for spec in (ej.contrato.tipos if ej.contrato else []):
            rel = f"{base_dir}/src/main/java/{spec.ruta}"
            if rel not in plan.archivos:
                plan.poner(rel, esqueleto_tipo(spec).encode(), f"ejercicio:{eid}")
        arquitectura = generar_test_arquitectura(ej)
        if arquitectura:
            plan.poner(f"{base_dir}/src/test/java/{arquitectura[0]}", arquitectura[1].encode(), f"ejercicio:{eid}")
        if not propio_build:
            plan.poner(f"{base_dir}/build.gradle.kts", _build_subproyecto(jdk, arquitectura is not None).encode(), f"ejercicio:{eid}")
        elif arquitectura:
            dependencias.append(f'project("{_subproyecto(eid)}") {{ plugins.withId("java") {{ dependencies {{ "testImplementation"(libs.archunit) }} }} }}')
        # Ayuda y diagramas
        docs: Dict[str, str] = {}
        for rel, archivo in ayudas_locales(ej, dir_ej):
            plan.poner(f"{base_dir}/docs/{rel}", archivo.read_bytes(), f"ejercicio:{eid}")
            docs[rel] = rel
        if (dir_ej / DIR_SVGS).is_dir():
            for svg in sorted((dir_ej / DIR_SVGS).glob("*.svg")):
                plan.poner(f"{base_dir}/docs/{DIR_SVGS}/{svg.name}", svg.read_bytes(), f"ejercicio:{eid}")
        from deckard.core.pack import primer_plantuml

        uml = primer_plantuml(ej.enunciado_md)
        if uml:
            plan.poner(f"{base_dir}/diagrama.plantuml", (uml + "\n").encode(), f"ejercicio:{eid}")
        readme = _readme_ejercicio(dir_ej, ej, indice, con_soluciones, ejercicios, docs)
        plan.poner(f"{base_dir}/README.md", readme.encode(), f"ejercicio:{eid}")

        # Relaciones → dependencias (o copia de la base).
        settings.append(f'include("{_subproyecto(eid)}")')
        settings.append(f'project("{_subproyecto(eid)}").projectDir = file("{base_dir}")')
        deps: List[str] = []
        for base, tipo in bases_de(eid, indice):
            if base not in ejercicios:
                continue
            if tipo in ("amplia", "reutiliza"):
                if copiar_base:
                    _, ej_base = indice[base]
                    for rel_b, datos_b in armar_proyecto(indice[base][0], ej_base, con_solucion=con_soluciones,
                                                         con_tests=False, build_por_omision=False).archivos.items():
                        if rel_b.startswith("src/main/"):
                            plan.poner(f"{base_dir}/{rel_b}", datos_b, f"ejercicio:{eid}", pisar=False)
                else:
                    deps.append(f'"implementation"(project("{_subproyecto(base)}"))')
            elif tipo == "requiere":
                dependencias.append(f'project("{_subproyecto(eid)}") {{ tasks.matching {{ it.name == "test" }}.configureEach '
                                    f'{{ mustRunAfter("{_subproyecto(base)}:test") }} }}')
        if hay_catedra:
            deps.append(f'"implementation"(project("{_subproyecto(DIR_CATEDRA)}"))')
        deps += [f'"implementation"("{c}")' for c in coordenadas]
        if deps:
            cuerpo = "\n".join(f"            {d}" for d in deps)
            dependencias.append(f'project("{_subproyecto(eid)}") {{\n    plugins.withId("java") {{\n        dependencies {{\n{cuerpo}\n        }}\n    }}\n}}')

    nombre = cfg.get("nombre") or "practica"
    plan.bloques["settings.gradle.kts"] = _bloque("\n".join(settings) or "// (sin ejercicios todavía)")
    plan.iniciales.setdefault("settings.gradle.kts", f"""rootProject.name = "{nombre}"

dependencyResolutionManagement {{
    repositories {{
        mavenCentral()
    }}
}}

{{{{BLOQUE}}}}
""")
    plan.bloques["build.gradle.kts"] = _bloque("\n\n".join(dependencias) or "// (sin dependencias entre ejercicios)")
    plan.iniciales.setdefault("build.gradle.kts", """// Práctica armada con deckard practica (docs/deckard-java.md). Con el plugin de Gradle:
//   plugins { id("ar.unrn.deckard") version "0.1.0" }
plugins {
    base
}

{{BLOQUE}}
""")
    lista = []
    for eid in sorted(ejercicios):
        ej_titulo = indice[eid][1].titulo if eid in indice else eid
        motivo = ejercicios[eid].get("motivo")
        extra = f" — base de {', '.join(ejercicios[eid].get('traido_por') or [])}" if motivo == "base" else ""
        lista.append(f"- [{ej_titulo}]({DIR_EJERCICIOS}/{eid}/README.md) (`{eid}`){extra}")
    plan.bloques["README.md"] = _bloque("## Ejercicios\n\n" + ("\n".join(lista) or "_Todavía ninguno._") +
                                        "\n\nPara correr las pruebas: `gradle test` (o `gradle :<ejercicio>:test`).", "<!--").replace(
        f"<!-- {MARCA_FIN}", f"<!-- {MARCA_FIN} -->").replace(f"<!-- {MARCA_INICIO}", f"<!-- {MARCA_INICIO} -->")
    plan.iniciales.setdefault("README.md", f"# {nombre}\n\n{{{{BLOQUE}}}}\n")
    return plan


# ---------------------------------------------------------------------------
# Aplicar el plan
# ---------------------------------------------------------------------------

def aplicar_plan(destino: Path, registro: Dict[str, Any], plan: Plan, forzar: bool, res: ResultadoPractica) -> None:
    previos: Dict[str, Dict[str, str]] = registro.get("archivos", {})
    nuevos: Dict[str, Dict[str, str]] = {}
    res.avisos += plan.avisos

    for rel, (contenido, origen) in sorted(plan.archivos.items()):
        f = destino / rel
        sha_nuevo = _sha(contenido)
        registrado = previos.get(rel, {}).get("sha256")
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(contenido)
            res.creados.append(rel)
            nuevos[rel] = {"sha256": sha_nuevo, "origen": origen}
            continue
        actual = f.read_bytes()
        sha_actual = _sha(actual)
        if sha_actual == sha_nuevo:
            nuevos[rel] = {"sha256": sha_nuevo, "origen": origen}
            conflicto = f.with_name(f.name + SUFIJO_CONFLICTO)
            if conflicto.exists():
                conflicto.unlink()
            continue
        if not forzar and registrado is not None and sha_nuevo == registrado:
            nuevos[rel] = {"sha256": registrado, "origen": origen}  # sólo cambió en la práctica: se respeta
            continue
        if forzar or (registrado is not None and sha_actual == registrado):
            f.write_bytes(contenido)
            f.with_name(f.name + SUFIJO_CONFLICTO).unlink(missing_ok=True)
            res.actualizados.append(rel)
            nuevos[rel] = {"sha256": sha_nuevo, "origen": origen}
            continue
        # Cambió en la práctica (o no es de deckard) y el banco trae otra cosa: no se pisa.
        f.with_name(f.name + SUFIJO_CONFLICTO).write_bytes(contenido)
        res.conflictos.append(rel)
        nuevos[rel] = {"sha256": registrado or sha_actual, "origen": origen}

    # Lo que deckard generó antes y ya no corresponde: se borra si nadie lo tocó.
    for rel, info in sorted(previos.items()):
        if rel in nuevos or rel in CON_BLOQUE:
            continue
        f = destino / rel
        if not f.exists():
            continue
        if forzar or _sha(f.read_bytes()) == info.get("sha256"):
            f.unlink()
            res.borrados.append(rel)
            _limpiar_vacios(f.parent, destino)
        else:
            res.avisos.append(f"{rel}: ya no sale del banco pero fue modificado; se conserva")

    for nombre, bloque in plan.bloques.items():
        archivo = destino / nombre
        texto_actual = archivo.read_text(encoding="utf-8") if archivo.exists() else None
        texto_nuevo = _con_bloque(texto_actual, bloque, plan.iniciales.get(nombre, "{{BLOQUE}}\n"))
        if texto_actual != texto_nuevo:
            archivo.write_text(texto_nuevo, encoding="utf-8")
            (res.creados if texto_actual is None else res.actualizados).append(nombre)

    registro["archivos"] = nuevos


def _limpiar_vacios(d: Path, tope: Path) -> None:
    while d != tope and d.is_dir() and not any(d.iterdir()):
        d.rmdir()
        d = d.parent


# ---------------------------------------------------------------------------
# Operaciones
# ---------------------------------------------------------------------------

def nueva_practica(destino: Path, banco: Path, nombre: Optional[str] = None, jdk: int = JDK_POR_OMISION,
                   catedra: Iterable[str] = (), plantilla: Optional[Path] = None, con_soluciones: bool = False,
                   copiar_base: bool = False) -> ResultadoPractica:
    """Crea el esqueleto de la práctica (sin ejercicios)."""
    if (destino / ARCHIVO_REGISTRO).exists():
        raise PracticaError(f"{destino} ya es una práctica: usá `deckard practica agregar`.")
    if destino.exists() and any(p for p in destino.iterdir() if p.name != ".git") and plantilla is None:
        raise PracticaError(f"{destino} existe y no está vacío.")
    catedras = [c if _COORDENADAS.match(c) else str(Path(c).resolve()) for c in catedra]
    for c in catedras:
        if not _COORDENADAS.match(c) and not Path(c).is_dir():
            raise PracticaError(f"--catedra {c}: no es un directorio ni coordenadas Maven (grupo:artefacto:versión).")
    if plantilla is not None and not plantilla.is_dir():
        raise PracticaError(f"No existe la plantilla {plantilla}.")
    destino.mkdir(parents=True, exist_ok=True)
    registro: Dict[str, Any] = {
        "practica": {
            "nombre": nombre or destino.resolve().name,
            "banco": str(banco.resolve()),
            "commit_banco": commit_banco(banco),
            "deckard": __version__,
            "version_formato": FORMATO_PRACTICA,
            "jdk": jdk,
            "con_soluciones": con_soluciones,
            "copiar_base": copiar_base,
            "catedra": catedras,
            "plantilla": str(plantilla.resolve()) if plantilla else "",
        },
        "ejercicios": {},
        "archivos": {},
    }
    res = ResultadoPractica(destino=destino)
    aplicar_plan(destino, registro, construir_plan(registro, indice_banco(banco)), False, res)
    _escribir_registro(destino, registro)
    res.creados.append(ARCHIVO_REGISTRO)
    return res


def _banco_de(registro: Dict[str, Any], banco: Optional[Path]) -> Path:
    return banco if banco is not None else Path(registro["practica"]["banco"])


def agregar_ejercicios(destino: Path, ids: Iterable[str], banco: Optional[Path] = None, sin_base: bool = False,
                       forzar: bool = False) -> ResultadoPractica:
    """Suma ejercicios (y, salvo `sin_base`, la cadena de trabajos de base de sus `relaciones`)."""
    registro = leer_registro(destino)
    banco_real = _banco_de(registro, banco)
    indice = indice_banco(banco_real)
    res = ResultadoPractica(destino=destino)
    ejercicios = registro["ejercicios"]
    for eid in ids:
        if eid not in indice:
            raise PracticaError(f"No hay ningún ejercicio «{eid}» en {banco_real}.")
        dir_ej, ej = indice[eid]
        if not ej.es_java:
            raise PracticaError(f"{eid} es un ejercicio de {ej.lenguaje_nombre}: las prácticas Gradle son de Java.")
        variantes = [r.ejercicio for r in ej.relaciones if r.tipo in ("variante_de", "alternativa_a")]
        if variantes:
            res.avisos.append(f"{eid} tiene variantes o alternativas ({', '.join(variantes)}): no se suman")
        candidatos = [] if sin_base else bases_de(eid, indice)
        for base, tipo in candidatos:
            if base not in indice:
                res.avisos.append(f"{eid}: {tipo} {base}, que no está en el banco")
                continue
            if not _tiene_codigo(indice[base][1]):
                continue  # p. ej. una consigna general sin código (anexo_de): va en el README del anexo
            info = ejercicios.setdefault(base, {"subproyecto": _subproyecto(base), "motivo": "base", "traido_por": []})
            if eid not in info["traido_por"] and info["motivo"] == "base":
                info["traido_por"].append(eid)
            if base not in res.agregados:
                res.agregados.append(base)
        if eid in ejercicios and ejercicios[eid]["motivo"] == "base":
            ejercicios[eid]["motivo"] = "pedido"
        ejercicios.setdefault(eid, {"subproyecto": _subproyecto(eid), "motivo": "pedido", "traido_por": []})
        ejercicios[eid]["origen"] = str(dir_ej)
        ejercicios[eid]["relaciones"] = [{"tipo": r.tipo, "ejercicio": r.ejercicio} for r in ej.relaciones]
        if eid not in res.agregados:
            res.agregados.append(eid)
    for base in res.agregados:
        ejercicios[base].setdefault("origen", str(indice[base][0]))
        ejercicios[base].setdefault("relaciones", [{"tipo": r.tipo, "ejercicio": r.ejercicio} for r in indice[base][1].relaciones])
    registro["practica"]["commit_banco"] = commit_banco(banco_real)
    aplicar_plan(destino, registro, construir_plan(registro, indice), forzar, res)
    _escribir_registro(destino, registro)
    res.ejercicios = sorted(ejercicios)
    return res


def quitar_ejercicio(destino: Path, eid: str, banco: Optional[Path] = None) -> ResultadoPractica:
    """Saca un subproyecto; se niega si otro de la práctica depende de él (amplia/reutiliza)."""
    registro = leer_registro(destino)
    ejercicios = registro["ejercicios"]
    if eid not in ejercicios:
        raise PracticaError(f"{eid} no está en la práctica.")
    dependientes = sorted(o for o, info in ejercicios.items() if o != eid and any(
        r.get("ejercicio") == eid and r.get("tipo") in ("amplia", "reutiliza") for r in info.get("relaciones") or []))
    if dependientes:
        raise PracticaError(f"No se puede quitar {eid}: {', '.join(dependientes)} depende(n) de él (amplia/reutiliza).")
    del ejercicios[eid]
    for info in ejercicios.values():
        if eid in (info.get("traido_por") or []):
            info["traido_por"].remove(eid)
    res = ResultadoPractica(destino=destino, quitados=[eid])
    aplicar_plan(destino, registro, construir_plan(registro, indice_banco(_banco_de(registro, banco))), False, res)
    _escribir_registro(destino, registro)
    res.ejercicios = sorted(ejercicios)
    return res


def sincronizar(destino: Path, banco: Optional[Path] = None, forzar: bool = False) -> ResultadoPractica:
    """Vuelve a generar todo desde el banco (y la plantilla), sin pisar lo modificado en la práctica."""
    registro = leer_registro(destino)
    banco_real = _banco_de(registro, banco)
    indice = indice_banco(banco_real)
    for eid, info in registro["ejercicios"].items():
        if eid in indice:
            info["relaciones"] = [{"tipo": r.tipo, "ejercicio": r.ejercicio} for r in indice[eid][1].relaciones]
    registro["practica"]["commit_banco"] = commit_banco(banco_real)
    registro["practica"]["deckard"] = __version__
    res = ResultadoPractica(destino=destino)
    aplicar_plan(destino, registro, construir_plan(registro, indice), forzar, res)
    _escribir_registro(destino, registro)
    res.ejercicios = sorted(registro["ejercicios"])
    return res


def estado_practica(destino: Path, banco: Optional[Path] = None) -> Dict[str, Any]:
    """Qué ejercicios tiene, de qué commit del banco, qué se modificó en la práctica y qué cambió en el banco."""
    registro = leer_registro(destino)
    banco_real = _banco_de(registro, banco)
    indice = indice_banco(banco_real)
    plan = construir_plan(registro, indice)
    modificados, en_banco, faltantes, conflictos = [], [], [], []
    for rel, info in sorted(registro["archivos"].items()):
        f = destino / rel
        if not f.exists():
            faltantes.append(rel)
            continue
        if _sha(f.read_bytes()) != info.get("sha256"):
            modificados.append(rel)
        if rel in plan.archivos and _sha(plan.archivos[rel][0]) != info.get("sha256"):
            en_banco.append(rel)
        if f.with_name(f.name + SUFIJO_CONFLICTO).exists():
            conflictos.append(rel)
    nuevos = sorted(r for r in plan.archivos if r not in registro["archivos"])
    return {
        "schema_version": 1,
        "ok": True,
        "error": None,
        "destino": str(destino),
        "practica": registro["practica"],
        "commit_banco_actual": commit_banco(banco_real),
        "ejercicios": {eid: {**info, "en_banco": eid in indice} for eid, info in sorted(registro["ejercicios"].items())},
        "modificados_en_practica": modificados,
        "cambiados_en_banco": en_banco,
        "nuevos_en_banco": nuevos,
        "faltantes": faltantes,
        "conflictos_pendientes": conflictos,
        "avisos": plan.avisos,
    }


@dataclass
class ResultadoVerificacion:
    ok: bool
    detalle: str
    por_ejercicio: Dict[str, Dict[str, int]] = field(default_factory=dict)

    def como_json(self) -> Dict[str, Any]:
        return {"schema_version": 1, "ok": self.ok, "error": None if self.ok else self.detalle,
                "detalle": self.detalle, "ejercicios": self.por_ejercicio}


def verificar_practica(destino: Path, ids: Iterable[str] = (), timeout: int = 900) -> ResultadoVerificacion:
    """`gradle test` de la práctica (o de los subproyectos pedidos), con el resultado por caso de cada uno."""
    registro = leer_registro(destino)
    ids = list(ids)
    for eid in ids:
        if eid not in registro["ejercicios"]:
            raise PracticaError(f"{eid} no está en la práctica.")
    gradlew = destino / "gradlew"
    if gradlew.is_file():
        cmd = [str(gradlew)]
    elif shutil.which("gradle"):
        cmd = [str(shutil.which("gradle"))]
    else:
        from deckard.core.java import HerramientaFaltante

        raise HerramientaFaltante("No está `gradle` en el PATH (ni un ./gradlew en la práctica).")
    tareas = [f"{_subproyecto(e)}:test" for e in ids] or ["test"]
    proc = subprocess.run(cmd + ["--console=plain", "--continue", "-q", *tareas], cwd=destino, capture_output=True,
                          text=True, timeout=timeout, check=False)
    por: Dict[str, Dict[str, int]] = {}
    for eid in ids or sorted(registro["ejercicios"]):
        casos = leer_informes_junit(destino / DIR_EJERCICIOS / eid / "build" / "test-results")
        por[eid] = {"total": len(casos), "exitosos": sum(c.estado == "ok" for c in casos),
                    "fallidos": sum(c.estado in ("falla", "error") for c in casos),
                    "omitidos": sum(c.estado == "omitido" for c in casos)}
    total = sum(v["total"] for v in por.values())
    fallidos = sum(v["fallidos"] for v in por.values())
    ok = proc.returncode == 0 and fallidos == 0
    detalle = f"{total - fallidos}/{total} pruebas pasan" if total else "no corrió ninguna prueba"
    if proc.returncode != 0 and not fallidos:
        detalle += " · gradle: " + (proc.stderr or proc.stdout).strip()[-400:]
    return ResultadoVerificacion(ok, detalle, por)
