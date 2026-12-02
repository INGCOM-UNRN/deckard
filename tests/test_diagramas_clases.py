"""Pruebas de los diagramas de clases PlantUML de los enunciados Java."""

import shutil
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from deckard.cli import app
from deckard.core.bank import cargar_ejercicio
from deckard.core.diagramas_clases import diagrama_clases, insertar_diagrama, tiene_diagrama
from deckard.core.diagramas_sitio import bloques_diagrama
from deckard.core.models import Ejercicio

runner = CliRunner()


def _ej(enunciado: str, starter: dict = None, solucion: dict = None, tests: dict = None) -> Ejercicio:
    return Ejercicio(id="x", titulo="X", tema="t", bloom=3, minutos_estimados=10, lenguaje="java", enunciado_md=enunciado,
                     archivos_starter=starter or {}, archivos_solucion=solucion or {}, archivos_tests=tests or {})


VEHICULO = "package ar.unrn;\npublic abstract class Vehiculo {\n  public Vehiculo(String p) {}\n  public abstract double tarifa();\n}\n"
MOTO = "package ar.unrn;\npublic class Moto extends Vehiculo {\n  public Moto(String p) { super(p); }\n  public double tarifa() { return 1; }\n}\n"
AYUDANTE = "package ar.unrn;\nclass Redondeo {\n  public static double redondear(double x) { return x; }\n}\n"
ESTAC = "package ar.unrn;\npublic class Estacionamiento {\n  public double cobrar(Vehiculo v, int horas) { return 0; }\n}\n"


def test_desde_el_codigo_sin_revelar_la_solucion():
    ej = _ej("Implementá `Vehiculo` y `Moto`, y `Estacionamiento`.",
             starter={"ar/unrn/Vehiculo.java": VEHICULO},
             solucion={"ar/unrn/Moto.java": MOTO, "ar/unrn/Redondeo.java": AYUDANTE, "ar/unrn/Estacionamiento.java": ESTAC})
    d = diagrama_clases(ej)
    assert d is not None and d.origen == "codigo" and d.tipos == 3
    assert "abstract class Vehiculo" in d.fuente and "Vehiculo <|-- Moto" in d.fuente
    assert "+ {abstract} tarifa() : double" in d.fuente and "+ <<create>> Moto(String)" in d.fuente
    assert "Estacionamiento ..> Vehiculo" in d.fuente
    assert "Redondeo" not in d.fuente  # clase auxiliar de la solución que la consigna no pide


def test_tipos_usados_por_las_pruebas_publicas_entran():
    ej = _ej("Consigna.", solucion={"ar/unrn/Estacionamiento.java": ESTAC, "ar/unrn/Vehiculo.java": VEHICULO},
             tests={"ar/unrn/ETest.java": "new Estacionamiento(); Vehiculo v;", "hidden/ar/unrn/O.java": "Secreta s;"})
    assert {"Estacionamiento", "Vehiculo"} <= set(diagrama_clases(ej).fuente.split())


def test_una_clase_utilitaria_no_tiene_diagrama():
    ej = _ej("Usá `Redondeo`.", starter={"ar/unrn/Redondeo.java": AYUDANTE})
    assert diagrama_clases(ej) is None
    assert diagrama_clases(_ej("Nada.")) is None
    assert diagrama_clases(_ej("x", starter={"A.java": VEHICULO}).model_copy(update={"lenguaje": "c"})) is None


DOMINIO = """# Anexo

Intro.

## Modelo del dominio

- `MultiGestorReservas`: administra multiples aerolíneas.
- `Aerolinea`: unidad operativa con código IATA.
- `Vuelo`: item operativo con número.
- `Pasajero`: actor principal (DNI único).
- `EventoVuelo`: historial inmutable del vuelo.

Cada `Aerolinea` debe incorporar una agenda reutilizada de TP9.

## Casos de uso

1. Crear.
"""


def test_desde_el_modelo_del_dominio():
    d = diagrama_clases(_ej(DOMINIO))
    assert d.origen == "dominio" and d.tipos == 5
    for rel in ('MultiGestorReservas "1" o-- "*" Aerolinea : administra', 'Aerolinea "1" *-- "*" Vuelo',
                'Vuelo "*" --> "1" Pasajero', 'Vuelo "1" *-- "*" EventoVuelo : historial', "Aerolinea *-- Agenda"):
        assert rel in d.fuente
    md = insertar_diagrama(DOMINIO, d)
    assert md.index("## Modelo del dominio") < md.index("### 🧩 Diagrama de clases") < md.index("## Casos de uso")


def test_insertar_y_regenerar_es_idempotente():
    ej = _ej("# T\n\nIntro con `Vehiculo` y `Moto`.\n\n## Entrega\n\nAlgo.\n",
             starter={"ar/unrn/Vehiculo.java": VEHICULO, "ar/unrn/Moto.java": MOTO})
    d = diagrama_clases(ej)
    md = insertar_diagrama(ej.enunciado_md, d)
    assert md.index("Intro") < md.index("## 🧩 Diagrama de clases") < md.index("## Entrega")
    assert tiene_diagrama(md) and md.count(":name: diagrama-clases") == 1
    otra = diagrama_clases(ej.model_copy(update={"enunciado_md": md}))  # el propio bloque no cambia el resultado
    assert insertar_diagrama(md, otra) == md
    [b] = [b for b in bloques_diagrama(md) if b.tipo == "plantuml"]
    assert b.opciones["name"] == "diagrama-clases" and "@startuml" not in b.fuente


def test_cli_escribe_y_es_idempotente(tmp_path):
    d = tmp_path / "banco" / "t" / "est"
    d.mkdir(parents=True)
    (d / "ejercicio.yaml").write_text(yaml.safe_dump({"id": "est", "titulo": "E", "tema": "t", "bloom": 3, "minutos_estimados": 10}))
    (d / "enunciado.md").write_text("Implementá `Vehiculo` y `Moto`.\n")
    for rel, txt in {"starter/ar/unrn/Vehiculo.java": VEHICULO, "starter/ar/unrn/Moto.java": MOTO}.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(txt)
    banco = str(tmp_path / "banco")
    r = runner.invoke(app, ["exercise", "diagrama-clases", "--banco", banco])
    assert "1 diagramas nuevos" in r.output and not tiene_diagrama((d / "enunciado.md").read_text())
    assert runner.invoke(app, ["exercise", "diagrama-clases", "--banco", banco, "--escribir"]).exit_code == 0
    assert tiene_diagrama((d / "enunciado.md").read_text())
    r = runner.invoke(app, ["exercise", "diagrama-clases", "--banco", banco])
    assert "1 al día" in r.output


@pytest.mark.skipif(shutil.which("plantuml") is None, reason="sin plantuml")
def test_cli_svg_y_reemplazo(tmp_path):
    d = tmp_path / "banco" / "t" / "est"
    d.mkdir(parents=True)
    (d / "ejercicio.yaml").write_text(yaml.safe_dump({"id": "est", "titulo": "E", "tema": "t", "bloom": 3, "minutos_estimados": 10}))
    (d / "enunciado.md").write_text("Implementá `Vehiculo` y `Moto`.\n")
    for rel, txt in {"starter/ar/unrn/Vehiculo.java": VEHICULO, "starter/ar/unrn/Moto.java": MOTO}.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(txt)
    args = ["exercise", "diagrama-clases", "--banco", str(tmp_path / "banco"), "--escribir", "--svg"]
    assert runner.invoke(app, args).exit_code == 0
    primero = list((d / "diagramas").glob("plantuml-*.svg"))
    assert len(primero) == 1 and primero[0].read_text().lstrip().startswith("<")
    (d / "starter/ar/unrn/Moto.java").write_text(MOTO.replace("public double tarifa()", "public double tarifa() { return 2; }\n  public int ruedas()").replace("{ return 1; }\n}", "{ return 2; }\n}"))
    assert runner.invoke(app, args).exit_code == 0
    segundo = list((d / "diagramas").glob("plantuml-*.svg"))
    assert len(segundo) == 1 and segundo != primero  # el SVG del diagrama anterior se borró
    assert cargar_ejercicio(d).lenguaje == "java"


def test_otros_diagramas_no_se_tocan_ni_cuentan_como_consigna():
    """Un PlantUML de algoritmo (o un {dibu}) antes del diagrama de clases sobrevive a la regeneración, y lo
    que nombra no cambia qué tipos pide la consigna."""
    algoritmo = ("## 🔍 Cómo funciona\n\n```plantuml\n:caption: grafo\n:name: algoritmo\n@startdot\ngraph G { Redondeo -- B; }\n@enddot\n```\n\n"
                 "```{dibu}\n:caption: x\ntype: array\nvalues: [Redondeo]\n```\n\n")
    base = "# T\n\nIntro con `Vehiculo` y `Moto`.\n\n" + algoritmo + "## Entrega\n\nAlgo.\n"
    ej = _ej(base, starter={"ar/unrn/Vehiculo.java": VEHICULO, "ar/unrn/Moto.java": MOTO},
             solucion={"ar/unrn/Redondeo.java": AYUDANTE})
    d = diagrama_clases(ej)
    assert "Redondeo" not in d.fuente  # nombrarla en un diagrama no la vuelve parte de la consigna
    md = insertar_diagrama(base, d)
    assert algoritmo in md and md.count(":name: diagrama-clases") == 1
    md2 = insertar_diagrama(md, diagrama_clases(ej.model_copy(update={"enunciado_md": md})))
    assert md2 == md and algoritmo in md2
