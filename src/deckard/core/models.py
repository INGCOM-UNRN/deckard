"""Modelos de dominio de deckard: ejercicios, guías y taxonomía de Bloom."""

from __future__ import annotations

import re
from enum import IntEnum
from pathlib import Path
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class NivelBloom(IntEnum):
    """Taxonomía de Bloom recortada a la cátedra."""

    RECORDAR = 1
    COMPRENDER = 2
    APLICAR = 3
    ANALIZAR = 4
    EVALUAR = 5


class FuncionSpec(BaseModel):
    """Especificación de una función C requerida en el ejercicio."""

    model_config = ConfigDict(validate_assignment=True)

    nombre: str
    retorno: str = "void"
    parametros: str = ""
    descripcion: Optional[str] = None

    @property
    def firma(self) -> str:
        params = self.parametros.strip() if self.parametros else "void"
        return f"{self.retorno.strip()} {self.nombre.strip()}({params});"

    @classmethod
    def parse(cls, firma_str: str, descripcion: Optional[str] = None) -> FuncionSpec:
        """Parsea un string de prototipo C tipo 'int contar_pares(const int* v, size_t n);'"""
        limpia = firma_str.strip().rstrip(";").strip()
        match = re.match(r"^([\w\s\*]+?)\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\((.*)\)$", limpia, re.DOTALL)
        if match:
            ret, nom, params = match.groups()
            return cls(nombre=nom.strip(), retorno=ret.strip(), parametros=params.strip(), descripcion=descripcion)
        return cls(nombre=limpia, retorno="void", parametros="", descripcion=descripcion)


class CasoTestFuncion(BaseModel):
    """Caso de prueba granular sobre la invocación directa de una función C."""

    model_config = ConfigDict(validate_assignment=True)

    nombre: str
    funcion: str
    descripcion: Optional[str] = None
    codigo: Optional[str] = None            # Bloque de código o aserción en C
    args: Optional[str] = None              # Argumentos pasados (si no se especifica bloque C)
    retorno_esperado: Optional[str] = None  # Valor de retorno esperado (ej: "42", "true")
    postcondiciones: Optional[str] = None   # Aserción sobre efectos colaterales (ej: "vec[0] == 5")


class ReferenciasTeoria(BaseModel):
    """Dónde está la teoría del ejercicio: página del apunte, sección y bibliografía."""

    model_config = ConfigDict(validate_assignment=True)

    apunte: Optional[str] = None            # URL o ruta de la página del apunte
    seccion: Optional[str] = None
    bibliografia: List[str] = Field(default_factory=list)


class CriterioRubrica(BaseModel):
    """Un criterio de la rúbrica y su peso en porcentaje."""

    model_config = ConfigDict(validate_assignment=True)

    criterio: str
    peso: float


Dificultad = Literal["inicial", "intermedia", "avanzada", "desafio"]
TipoEjercicio = Literal["concepto", "practica_guiada", "laboratorio", "desafio", "parcial_previo"]
VisibilidadSolucion = Literal["publica", "desplegable", "protegida", "oculta"]


class DiagramaSpec(BaseModel):
    """Diagrama o esquema de estructura de datos asociado al enunciado."""

    model_config = ConfigDict(validate_assignment=True)

    nombre: str = "Diagrama"
    tipo: str = "lista"                     # lista, lista_doble, arbol, pila, cola, matriz, punteros_dobles
    formato: str = "ascii"                  # ascii, mermaid, plantuml
    contenido: Optional[str] = None         # Código o representación textual del diagrama



# ---------------------------------------------------------------------------
# Lenguajes y contratos OOP (Programación 2: Java)
# ---------------------------------------------------------------------------

Lenguaje = Literal["c", "java", "python"]
Comparar = Literal["exacto", "lineas", "numeros"]
Toolchain = Literal["gcc", "javac", "gradle", "maven", "python"]
TipoDeclaracion = Literal["class", "abstract class", "interface", "enum", "record"]
Visibilidad = Literal["public", "protected", "package", "private"]
ReglaArquitectura = Literal["dominio-sin-consola", "excepciones-catedra", "contratos-javadoc"]

LENGUAJES: Dict[str, Dict[str, str]] = {
    "c": {"nombre": "C", "lexer": "c", "extension": ".c", "toolchain": "gcc"},
    "java": {"nombre": "Java", "lexer": "java", "extension": ".java", "toolchain": "javac"},
    "python": {"nombre": "Python", "lexer": "python", "extension": ".py", "toolchain": "python"},
}
TOOLCHAINS_POR_LENGUAJE: Dict[str, tuple] = {"c": ("gcc",), "java": ("javac", "gradle", "maven"), "python": ("python",)}


def _visibilidad_java(v: str) -> str:
    return "" if v == "package" else f"{v} "


class MetodoSpec(BaseModel):
    """Firma de un método de un tipo Java, con su contrato (precondición y postcondición)."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    nombre: str = Field(..., pattern=r"^[A-Za-z_$][\w$]*$")
    retorno: str = "void"
    parametros: str = ""
    visibilidad: Visibilidad = "public"
    modificadores: List[str] = Field(default_factory=list, description="static, abstract, default, final, synchronized…")
    genericos: Optional[str] = Field(default=None, description="Parámetros de tipo del método, p. ej. `<T extends Comparable<T>>`.")
    throws: List[str] = Field(default_factory=list)
    descripcion: Optional[str] = None
    pre: Optional[str] = Field(default=None, description="Precondición: el Javadoc lleva `@contract.pre`.")
    post: Optional[str] = Field(default=None, description="Postcondición: el Javadoc lleva `@contract.post`.")

    @property
    def firma(self) -> str:
        mods = "".join(f"{m} " for m in self.modificadores)
        gen = f"{self.genericos} " if self.genericos else ""
        throws = f" throws {', '.join(self.throws)}" if self.throws else ""
        return f"{_visibilidad_java(self.visibilidad)}{mods}{gen}{self.retorno} {self.nombre}({self.parametros}){throws}"


class ConstructorSpec(BaseModel):
    """Un constructor de una clase Java."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    parametros: str = ""
    visibilidad: Visibilidad = "public"
    throws: List[str] = Field(default_factory=list)
    descripcion: Optional[str] = None
    pre: Optional[str] = None
    post: Optional[str] = None


class TipoSpec(BaseModel):
    """Una clase, interfaz, enum o record que el ejercicio pide (o provee) con su API pública."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    nombre: str = Field(..., pattern=r"^[A-Za-z_$][\w$]*$")
    paquete: str = ""
    tipo: TipoDeclaracion = "class"
    genericos: Optional[str] = Field(default=None, description="Parámetros de tipo, p. ej. `<T>`.")
    extiende: List[str] = Field(default_factory=list, description="Superclase (o superinterfaces de una interfaz).")
    implementa: List[str] = Field(default_factory=list)
    constructores: List[ConstructorSpec] = Field(default_factory=list)
    metodos: List[MetodoSpec] = Field(default_factory=list)
    constantes: List[str] = Field(default_factory=list, description="Constantes de un enum.")
    componentes: Optional[str] = Field(default=None, description="Componentes de un record: `int x, int y`.")
    descripcion: Optional[str] = None

    @field_validator("extiende", "implementa", mode="before")
    @classmethod
    def _lista(cls, v):
        return [v] if isinstance(v, str) else v

    @property
    def nombre_completo(self) -> str:
        return f"{self.paquete}.{self.nombre}" if self.paquete else self.nombre

    @property
    def ruta(self) -> str:
        """Archivo fuente donde vive el tipo: `ar/unrn/Cuenta.java`."""
        return "/".join([*filter(None, self.paquete.split(".")), f"{self.nombre}.java"])

    @property
    def declaracion(self) -> str:
        gen = self.genericos or ""
        comp = f"({self.componentes or ''})" if self.tipo == "record" else ""
        partes = [f"public {self.tipo} {self.nombre}{gen}{comp}"]
        if self.extiende:
            partes.append("extends " + ", ".join(self.extiende))
        if self.implementa:
            partes.append("implements " + ", ".join(self.implementa))
        return " ".join(partes)


class ContratoOOP(BaseModel):
    """Contrato de tipos de un ejercicio orientado a objetos (el equivalente Java de `funciones`).

    `reglas` son reglas de arquitectura que el lint revisa sobre la solución:
    - `dominio-sin-consola`: sólo las clases con `main` (o de `paquetes_consola`) usan `System.out`/`System.err`;
    - `excepciones-catedra`: las excepciones propias extienden las de cátedra (`excepciones_base`) y no se
      lanzan `Exception`/`RuntimeException` genéricas;
    - `contratos-javadoc`: los métodos con `pre`/`post` documentan `@contract.pre` / `@contract.post`.
    """

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    tipos: List[TipoSpec] = Field(default_factory=list)
    reglas: List[ReglaArquitectura] = Field(default_factory=list)
    paquetes_consola: List[str] = Field(default_factory=list, description="Paquetes donde se permite usar la consola (p. ej. `ar.unrn.app`).")
    excepciones_base: List[str] = Field(default_factory=lambda: ["UNRNException", "UNRNRuntimeException"])



# ---------------------------------------------------------------------------
# Relaciones entre enunciados y ayuda adicional
# ---------------------------------------------------------------------------

TipoRelacion = Literal["amplia", "reutiliza", "anexo_de", "requiere", "variante_de", "alternativa_a"]

# tipo → (cómo se lee desde el ejercicio, cómo se lee desde el otro extremo)
RELACIONES: Dict[str, tuple] = {
    "amplia": ("Amplía", "Lo amplía"),
    "reutiliza": ("Reutiliza", "Lo reutiliza"),
    "anexo_de": ("Anexo de", "Anexos"),
    "requiere": ("Requiere", "Lo requiere"),
    "variante_de": ("Variante de", "Variantes"),
    "alternativa_a": ("Alternativa a", "Alternativa a"),
}


class RelacionEjercicio(BaseModel):
    """Vínculo con otro enunciado del banco.

    - `amplia`: este trabajo extiende el código o el modelo del otro (el TP8 amplía el TP7);
    - `reutiliza`: usa artefactos del otro sin cambiarlos (`artefactos`: `ArregloDinamico<T>`…);
    - `anexo_de`: es la parte específica de una consigna general (el anexo de dominio de un TPI);
    - `requiere`: hay que haber resuelto el otro antes (más fuerte que `prerrequisitos`, que son temas);
    - `variante_de` / `alternativa_a`: otra versión de la misma consigna, o una opción equivalente.
    """

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    tipo: TipoRelacion
    ejercicio: str = Field(..., pattern=r"^[a-z0-9][a-z0-9_-]*$", description="id del otro ejercicio.")
    descripcion: Optional[str] = None
    artefactos: List[str] = Field(default_factory=list, description="Clases, archivos o módulos que pasan de uno al otro.")


class RecursoAyuda(BaseModel):
    """Una página concreta de ayuda adicional: un archivo del ejercicio, una página del apunte o una URL.

    `ruta` es relativa a la carpeta del ejercicio (`documentacion/PATRONES.md`); en el sitio, un `.md`
    se publica como página y el resto como archivo descargable. `apunte` es una página del repositorio
    del apunte (como en temas.yaml, con `#ancla` opcional).
    """

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    titulo: str
    ruta: Optional[str] = None
    apunte: Optional[str] = None
    url: Optional[str] = None
    descripcion: Optional[str] = None

    @model_validator(mode="after")
    def _un_destino(self) -> "RecursoAyuda":
        destinos = [d for d in (self.ruta, self.apunte, self.url) if d]
        if len(destinos) != 1:
            raise ValueError(f"la ayuda «{self.titulo}» tiene que tener exactamente uno de ruta, apunte o url")
        if self.ruta and (self.ruta.startswith("/") or ".." in Path(self.ruta.partition("#")[0]).parts):
            raise ValueError(f"la ruta de ayuda «{self.ruta}» tiene que estar dentro de la carpeta del ejercicio")
        return self


class Ejercicio(BaseModel):
    """Un ejercicio práctico versionado como unidad atómica de cátedra."""

    model_config = ConfigDict(validate_assignment=True, populate_by_name=True)

    id: str = Field(..., pattern=r"^[a-z0-9][a-z0-9_-]*$")
    titulo: str
    tema: str                       # p.ej. "punteros", "memoria_dinamica"
    bloom: NivelBloom
    minutos_estimados: int = Field(..., ge=1, le=600, alias="minutos")
    enunciado_md: str = Field(default="", alias="enunciado")          # markdown del enunciado
    solucion_c: str = ""            # solución modelo (verificada con ripley)
    starter_code: str = ""          # código inicial o prototipo
    pistas: List[str] = Field(default_factory=list)  # progresivas, ordenadas
    tags: List[str] = Field(default_factory=list)
    verificado: bool = False        # lo setea `deckard verify`
    funciones: List[FuncionSpec] = Field(default_factory=list)
    tests_funciones: List[CasoTestFuncion] = Field(default_factory=list)
    tests_ocultos: List[CasoTestFuncion] = Field(default_factory=list, description="Casos de prueba ocultos para autograding ciego.")
    benchmarks: Dict[str, str] = Field(default_factory=dict, description="Límites o benchmarks de rendimiento de tiempo y memoria.")
    rubrica: Optional[List[CriterioRubrica]] = Field(default=None, description="Criterios de evaluación con su peso en porcentaje ([{criterio, peso}]; también se acepta {criterio: peso}).")
    acsl_contratos: List[str] = Field(default_factory=list, description="Especificaciones formales ACSL.")
    archivos_prueba: Dict[str, str] = Field(default_factory=dict, description="Archivos de prueba requeridos (ej. binarios, csv, stdin/stdout fixtures).")
    diagramas: List[DiagramaSpec] = Field(default_factory=list, description="Diagramas de estructuras de datos (ascii, mermaid, plantuml).")
    tipo_entrega: str = Field(default="archivos_individuales", description="Tipo de entrega / modo de construcción: 'archivos_individuales', 'makefile', 'libreria', 'proyecto'")
    familia: Optional[str] = Field(default=None, description="Identificador de la familia o grupo de ejercicios relacionados (ej. 'tda_lista', 'lib_string').")
    rol_familia: Optional[str] = Field(default=None, description="Rol dentro de la familia: 'libreria' (TDA/módulo), 'tests' (pruebas unitarias), 'uso'/'app' (aplicación cliente).")
    dependencias: List[str] = Field(default_factory=list, description="IDs de ejercicios requeridos previamente.")
    archivos_adicionales: List[str] = Field(default_factory=list, description="Archivos de cabecera, Makefile o datos adicionales.")
    archivos: Dict[str, str] = Field(default_factory=dict, description="Mapeo de nombre de archivo a contenido.")

    # Metadatos pedagógicos de las plantillas de enunciados (ejercicio.md / guia.md): todos opcionales.
    unidad: Optional[int | str] = Field(default=None, description="Unidad del programa.")
    modulo: Optional[str] = Field(default=None, description="Bloque curricular.")
    subtema: Optional[str] = Field(default=None, description="Foco específico dentro del tema.")
    dificultad: Optional[Dificultad] = None
    esfuerzo_lineas_codigo: Optional[int] = Field(default=None, ge=1, description="Líneas de código estimadas de la solución.")
    tipo: Optional[TipoEjercicio] = Field(default=None, description="Rol didáctico: concepto, practica_guiada, laboratorio, desafio o parcial_previo.")
    obligatorio: Optional[bool] = None
    prerrequisitos: List[str] = Field(default_factory=list, description="Temas (del grafo temático) o ids de ejercicios que hay que saber antes.")
    correquisitos: List[str] = Field(default_factory=list, description="Temas o ids que se trabajan en paralelo.")
    siguiente_recomendado: List[str] = Field(default_factory=list, description="Ids de ejercicios para seguir.")
    referencias_teoria: Optional[ReferenciasTeoria] = None
    visibilidad_solucion: Optional[VisibilidadSolucion] = Field(default=None, description="publica, desplegable (por omisión), protegida u oculta (la solución nunca se exporta).")
    publicar: bool = Field(default=True, description="False deja el ejercicio en el banco pero fuera del sitio, los .ripkg y el catálogo (prototipos sin tests reales).")
    cursada: Optional[int | str] = Field(default=None, description="Año o cursada del ejercicio (faceta del catálogo).")
    relaciones: List[RelacionEjercicio] = Field(default_factory=list, description="Vínculos con otros enunciados (amplia, reutiliza, anexo_de, requiere…).")
    ayuda: List[RecursoAyuda] = Field(default_factory=list, description="Páginas concretas de ayuda adicional (archivo del ejercicio, apunte o URL).")

    # Lenguaje y toolchain (Programación 2: Java). Sin `lenguaje`, el cargador lo infiere de los
    # archivos (`.java` en solucion/, starter/ o tests/) y si no hay, es C.
    lenguaje: Lenguaje = Field(default="c", description="c (por omisión), java o python.")
    toolchain: Optional[Toolchain] = Field(default=None, description="gcc (C), javac, gradle o maven (Java), python (Python); por omisión el del lenguaje.")
    hijitus: bool = Field(default=True, description="Python: si el sitio ofrece «Abrir en hijitus» (false para pseudocódigo o ejercicios de papel).")
    comparar: Optional[Comparar] = Field(default=None, description="Python: cómo se compara la salida de los casos (exacto, lineas por omisión, numeros). Lo aplica deckard-python.")
    version_jdk: Optional[int] = Field(default=None, ge=8, le=99, description="Versión de Java (`--release`), p. ej. 21.")
    contrato: Optional[ContratoOOP] = Field(default=None, description="Tipos, métodos y reglas de arquitectura (ejercicios OOP).")

    # Cabecera <id>.h del banco: la carga `bank.cargar_ejercicio`; no va al ejercicio.yaml.
    header_c: str = Field(default="", exclude=True)
    header_name: str = Field(default="", exclude=True)
    # Árboles de archivos del ejercicio ({ruta relativa: texto}), los carga `bank.cargar_ejercicio`
    # desde solucion/, starter/ y tests/ (fuentes Java); no van al ejercicio.yaml.
    archivos_solucion: Dict[str, str] = Field(default_factory=dict, exclude=True)
    archivos_starter: Dict[str, str] = Field(default_factory=dict, exclude=True)
    archivos_tests: Dict[str, str] = Field(default_factory=dict, exclude=True)
    # explicacion.md: la explicación de la solución (una tabla completa, por qué falla el código…).
    # Va con la solución en el sitio y nunca en el .hijitus.md; no va al ejercicio.yaml.
    explicacion_md: str = Field(default="", exclude=True)

    @model_validator(mode="after")
    def _toolchain_del_lenguaje(self) -> "Ejercicio":
        if self.toolchain is not None and self.toolchain not in TOOLCHAINS_POR_LENGUAJE[self.lenguaje]:
            raise ValueError(f"toolchain {self.toolchain!r} no corresponde a lenguaje {self.lenguaje!r} "
                             f"(opciones: {', '.join(TOOLCHAINS_POR_LENGUAJE[self.lenguaje])})")
        return self

    @property
    def es_java(self) -> bool:
        return self.lenguaje == "java"

    @property
    def es_python(self) -> bool:
        return self.lenguaje == "python"

    @property
    def herramienta(self) -> str:
        """El toolchain efectivo: el declarado o el del lenguaje (gcc / javac)."""
        return self.toolchain or LENGUAJES[self.lenguaje]["toolchain"]

    @property
    def lenguaje_nombre(self) -> str:
        return LENGUAJES[self.lenguaje]["nombre"]

    @property
    def lexer(self) -> str:
        return LENGUAJES[self.lenguaje]["lexer"]

    @property
    def tiene_solucion(self) -> bool:
        if self.explicacion_md.strip():
            return True
        return bool((self.solucion_c or "").strip()) or any(
            r.endswith(LENGUAJES[self.lenguaje]["extension"]) for r in self.archivos_solucion)

    @property
    def codigo_solucion(self) -> str:
        """Todo el código de la solución en un texto (para reglas por regex): solucion.c o los archivos de solucion/."""
        if (self.solucion_c or "").strip():
            return self.solucion_c
        return "\n".join(self.archivos_solucion[r] for r in sorted(self.archivos_solucion))

    @property
    def pruebas_java(self) -> List[str]:
        """Las suites JUnit del ejercicio (`*Test.java`)."""
        return sorted(r for r in self.archivos_tests if r.endswith("Test.java") or r.endswith("Tests.java"))

    @property
    def nivel(self) -> NivelBloom:
        return self.bloom

    @property
    def minutos(self) -> int:
        return self.minutos_estimados

    @property
    def tiempo_estimado(self) -> int:
        return self.minutos_estimados

    @property
    def enunciado(self) -> str:
        return self.enunciado_md

    @property
    def starter(self) -> str:
        return self.starter_code

    @property
    def solucion(self) -> str:
        return self.solucion_c

    @property
    def pesos_rubrica(self) -> Optional[Dict[str, float]]:
        """La rúbrica como {criterio: peso}, la forma que usan la calibración y la calificación."""
        if not self.rubrica:
            return None
        return {c.criterio: c.peso for c in self.rubrica}

    @property
    def solucion_publicable(self) -> bool:
        """False si la solución no se exporta nunca (`visibilidad_solucion: oculta`)."""
        return self.visibilidad_solucion != "oculta"

    @property
    def tiene_funciones(self) -> bool:
        return bool(self.funciones or self.tests_funciones)

    @property
    def tipo_ejercicio(self) -> str:
        """Determina el tipo de ejercicio (funciones vs io vs makefile/proyecto)."""
        if self.tipo_entrega in ("makefile", "proyecto", "libreria"):
            return self.tipo_entrega
        return "funciones" if self.tiene_funciones else "io"

    def ruta_categoria(self, criterio: str = "bloom/tipo") -> Path:
        """Calcula el directorio relativo dentro del banco según el criterio indicado."""
        c = criterio.lower().replace("-", "/").strip()
        bloom_slug = f"b{int(self.bloom)}-{self.bloom.name.lower()}"
        tipo_slug = self.tipo_ejercicio
        tema_slug = re.sub(r"[^a-z0-9_-]+", "-", self.tema.lower()).strip("-") or "general"

        if c in ("bloom", "b"):
            return Path(bloom_slug) / self.id
        elif c in ("tipo", "t"):
            return Path(tipo_slug) / self.id
        elif c in ("tema",):
            return Path(tema_slug) / self.id
        elif c in ("bloom/tipo", "bloom-tipo"):
            return Path(bloom_slug) / tipo_slug / self.id
        elif c in ("tipo/bloom", "tipo-bloom"):
            return Path(tipo_slug) / bloom_slug / self.id
        elif c in ("tema/bloom", "tema-bloom"):
            return Path(tema_slug) / bloom_slug / self.id
        elif c in ("bloom/tema", "bloom-tema"):
            return Path(bloom_slug) / tema_slug / self.id
        elif c in ("tema/tipo", "tema-tipo"):
            return Path(tema_slug) / tipo_slug / self.id
        elif c in ("plano", "flat", "root"):
            return Path(self.id)
        else:
            tokens = [t.strip() for t in c.split("/") if t.strip()]
            partes = []
            for token in tokens:
                if token in ("bloom", "b"):
                    partes.append(bloom_slug)
                elif token in ("tipo", "type", "t"):
                    partes.append(tipo_slug)
                elif token in ("tema", "topic"):
                    partes.append(tema_slug)
            if not partes:
                partes = [bloom_slug, tipo_slug]
            return Path(*partes) / self.id

    @field_validator("bloom", mode="before")
    @classmethod
    def parse_bloom(cls, v):
        if isinstance(v, str):
            v_clean = v.strip().upper()
            if v_clean in NivelBloom.__members__:
                return NivelBloom[v_clean]
            if v_clean.isdigit():
                return NivelBloom(int(v_clean))
        return v

    @field_validator("rubrica", mode="before")
    @classmethod
    def rubrica_desde_mapa(cls, v):
        # Forma anterior del banco: {criterio: peso}.
        if isinstance(v, dict):
            return [{"criterio": str(k), "peso": peso} for k, peso in v.items()]
        return v

    @field_validator("pistas")
    @classmethod
    def pistas_ordenadas_sin_vacias(cls, v: List[str]) -> List[str]:
        limpias = [p.strip() for p in v if p and p.strip()]
        return limpias

    def generar_cabecera_c(self) -> str:
        """Genera el código de cabecera C (.h) con las firmas declaradas."""
        guard = f"EJERCICIO_{self.id.upper().replace('-', '_')}_H"
        lineas = [
            f"#ifndef {guard}",
            f"#define {guard}",
            "",
            "#include <stddef.h>",
            "#include <stdbool.h>",
            "#include <stdint.h>",
            "",
        ]
        for fn in self.funciones:
            if fn.descripcion:
                lineas.append(f"/* {fn.descripcion} */")
            lineas.append(fn.firma)
        lineas.extend(["", f"#endif /* {guard} */", ""])
        return "\n".join(lineas)

    def generar_esqueleto_c(self) -> str:
        """Genera un esqueleto de implementación en C a partir de las funciones."""
        lineas = [
            f'#include "{self.id}.h"',
            "#include <stdio.h>",
            "#include <stdlib.h>",
            "#include <stdbool.h>",
            "",
        ]
        for fn in self.funciones:
            params = fn.parametros.strip() if fn.parametros else "void"
            ret_val = " 0;" if fn.retorno == "int" else " false;" if fn.retorno == "bool" else " NULL;" if "*" in fn.retorno else ";"
            if fn.retorno == "void":
                body = "    /* TODO: implementar */\n    (void)0;"
            else:
                body = f"    /* TODO: implementar */\n    return{ret_val}"
            lineas.append(f"{fn.retorno} {fn.nombre}({params}) {{\n{body}\n}}\n")
        return "\n".join(lineas)

    def to_yaml_dict(self) -> dict:
        datos = self.model_dump(exclude_none=True)
        datos["bloom"] = int(self.bloom)
        if not self.funciones:
            datos.pop("funciones", None)
        if not self.tests_funciones:
            datos.pop("tests_funciones", None)
        if not self.tests_ocultos:
            datos.pop("tests_ocultos", None)
        if not self.benchmarks:
            datos.pop("benchmarks", None)
        if not self.rubrica:
            datos.pop("rubrica", None)
        for vacio in ("prerrequisitos", "correquisitos", "siguiente_recomendado", "relaciones", "ayuda"):
            if not datos.get(vacio):
                datos.pop(vacio, None)
        if datos.get("referencias_teoria") is not None and not datos["referencias_teoria"].get("bibliografia"):
            datos["referencias_teoria"].pop("bibliografia", None)
        if not self.acsl_contratos:
            datos.pop("acsl_contratos", None)
        if not self.archivos_prueba:
            datos.pop("archivos_prueba", None)
        if self.publicar:
            datos.pop("publicar", None)
        if self.lenguaje == "c":
            datos.pop("lenguaje", None)
        return datos


_REF_FIJADA = re.compile(r"^(?:[0-9a-f]{40}|v\d+\.\d+\.\d+)$")
PLANTILLA_LIBRERIA = "https://github.com/INGCOM-UNRN-P1/plantilla-libreria"


class LibreriaGuia(BaseModel):
    """Una librería de la práctica (Ola 30).

    - `catedra`: de la cátedra, con su repositorio y un commit (o tag vX.Y.Z) fijado; se copia en
      `libs/<nombre>` con un `.catedra` y no la edita el alumno (p1_test, bitmaps, sonido…).
    - `crear`: la escribe el alumno en esta práctica; `plana` (`.c`/`.h` sueltos, `./tp.sh add-lib`)
      o `estructurada` (desde `plantilla-libreria`). Con `ejercicio`, su API y sus pruebas salen de
      ese ejercicio del banco (con `rol_familia = "libreria"`).
    - `reutilizar`: la escribió el alumno en una guía anterior (`guia`); la trae desde su repositorio.
    """

    model_config = ConfigDict(extra="forbid")

    nombre: str = Field(..., pattern=r"^[a-z_][a-z0-9_]*$")
    origen: Literal["catedra", "crear", "reutilizar"]
    descripcion: str = ""
    repositorio: Optional[str] = None
    commit: Optional[str] = None
    forma: Literal["plana", "estructurada"] = "plana"
    ejercicio: Optional[str] = None
    guia: Optional[str] = None

    @model_validator(mode="after")
    def _por_origen(self) -> "LibreriaGuia":
        if self.origen == "catedra":
            if not self.repositorio or not self.commit:
                raise ValueError(f"la librería de la cátedra «{self.nombre}» necesita `repositorio` y `commit`")
            if not _REF_FIJADA.match(self.commit):
                raise ValueError(f"«{self.nombre}»: `commit` tiene que ser un commit completo (40 hex) o un tag vX.Y.Z")
        if self.origen == "reutilizar" and not self.guia:
            raise ValueError(f"la librería «{self.nombre}» se reutiliza: falta `guia` (la guía donde se creó)")
        if self.origen != "catedra" and self.commit:
            raise ValueError(f"«{self.nombre}»: `commit` es sólo para las librerías de la cátedra")
        return self


class TargetDocente(BaseModel):
    """Un target de la corrección (`make dredd-<nombre>`) que dredd agrega con `dredd.mk` (Ola 30).

    `tipo`: `comando` (la `receta` dada), `memcheck` y `fallos` (los targets de la plantilla),
    `bench` (`ripley check --bench <cota>`) o `pruebas_ocultas` (los `tests_ocultos` del ejercicio,
    compilados contra el código del alumno). `produce` dice qué lee dredd: el código de salida o un
    archivo JSON o Markdown (`archivo`, relativo al ejercicio).
    """

    model_config = ConfigDict(extra="forbid")

    nombre: str = Field(..., pattern=r"^[a-z0-9][a-z0-9-]*$")
    descripcion: str
    tipo: Literal["comando", "memcheck", "fallos", "bench", "pruebas_ocultas"] = "comando"
    receta: List[str] = Field(default_factory=list)
    cota: Optional[str] = None
    ejercicios: List[str] = Field(default_factory=list)   # vacío: todos los de la guía
    produce: Literal["codigo", "json", "markdown"] = "codigo"
    archivo: Optional[str] = None
    peso: float = Field(0.0, ge=0, le=100)
    visible: bool = False

    @model_validator(mode="after")
    def _por_tipo(self) -> "TargetDocente":
        if self.tipo == "comando" and not self.receta:
            raise ValueError(f"el target «{self.nombre}» es un comando: falta `receta`")
        if self.tipo != "comando" and self.receta:
            raise ValueError(f"el target «{self.nombre}» es de tipo {self.tipo}: `receta` es sólo para `comando`")
        if self.tipo == "bench" and not self.cota:
            raise ValueError(f"el target «{self.nombre}» mide una cota: falta `cota` (p. ej. O(n))")
        if self.produce != "codigo" and not self.archivo:
            raise ValueError(f"el target «{self.nombre}» produce {self.produce}: falta `archivo`")
        return self

    @property
    def target_make(self) -> str:
        return f"dredd-{self.nombre}"


class GuiaSpec(BaseModel):
    """Definición declarativa de una guía o parcial (`deckard compose`)."""

    nombre: str
    duracion_min: int = Field(..., ge=10, le=480)
    margen_carga: float = Field(0.8, ge=0.3, le=1.0)   # presupuesto útil de la duración
    temas: List[str] = Field(default_factory=list)      # filtro opcional por tema
    bloom_min: NivelBloom = NivelBloom.RECORDAR
    bloom_max: NivelBloom = NivelBloom.EVALUAR
    cantidad_maxima: Optional[int] = None
    tipo_entrega: Optional[str] = Field(default=None, description="Tipo de entrega / modo de construcción: 'archivos_individuales', 'makefile', 'libreria', 'proyecto'")
    familias: List[str] = Field(default_factory=list, description="Familias de ejercicios requeridas o incluidas.")
    librerias: List[LibreriaGuia] = Field(default_factory=list, description="Librerías de la práctica (cátedra, a crear, reutilizadas).")
    targets_docente: List[TargetDocente] = Field(default_factory=list, description="Targets de la corrección (dredd.mk).")


class Seleccion(BaseModel):
    """Resultado de `compose`: ejercicios elegidos + métricas de balanceo."""

    guia: str
    ejercicios: List[Ejercicio]
    minutos_totales: int
    tipo_entrega: Optional[str] = None
    familias: List[str] = Field(default_factory=list)

    @property
    def distribucion_bloom(self) -> dict:
        conteo: dict = {}
        for e in self.ejercicios:
            conteo[e.bloom.name] = conteo.get(e.bloom.name, 0) + 1
        return conteo
