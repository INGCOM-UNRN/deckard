"""Tests para las 4 mejoras QoL implementadas ahora en Deckard:
1. checklist (listas de autoevaluación en Markdown)
2. check-signatures (consistencia de firmas de funciones)
3. license-manager (gestión de autoría y licencias)
4. failure-hints (pistas pedagógicas ante fallas)
"""

from pathlib import Path
import pytest
from typer.testing import CliRunner

from deckard.cli import app
from deckard.core.bank import guardar_ejercicio
from deckard.core.checklist import generar_checklist_ejercicio, generar_checklist_guia
from deckard.core.failure_hints import obtener_pista_falla
from deckard.core.license_manager import inyectar_creditos_ejercicio, obtener_creditos_ejercicio
from deckard.core.models import Ejercicio, FuncionSpec, NivelBloom

runner = CliRunner()


def test_checklist(tmp_path: Path):
    ej = Ejercicio(
        id="ej-chk",
        titulo="Ordenar Vector Dinámico",
        tema="memoria_dinamica",
        bloom=NivelBloom.APLICAR,
        minutos_estimados=30,
        enunciado_md="Ordenar un vector asignado en el heap.",
    )
    guardar_ejercicio(ej, tmp_path)

    md = generar_checklist_ejercicio(ej)
    assert "Lista de Autoevaluación previa a la Entrega" in md
    assert "Validación de punteros" in md
    assert "Liberación completa" in md

    # CLI test
    res = runner.invoke(app, ["checklist", "ej-chk", "--banco", str(tmp_path)])
    assert res.exit_code == 0
    assert "Lista de Autoevaluación" in res.stdout


def test_license_manager(tmp_path: Path):
    dir_ej = tmp_path / "ej-lic"
    dir_ej.mkdir()
    (dir_ej / "main.c").write_text("int main(void) { return 0; }\n", encoding="utf-8")
    ej = Ejercicio(
        id="ej-lic",
        titulo="Ejercicio con Licencia",
        tema="variables",
        bloom=NivelBloom.RECORDAR,
        minutos_estimados=10,
    )
    guardar_ejercicio(ej, tmp_path)

    meta = inyectar_creditos_ejercicio(ej, dir_ej, autor="Docente Cátedra", licencia="MIT", anio=2026)
    assert meta.autor == "Docente Cátedra"
    assert (dir_ej / "creditos.yaml").is_file()

    # CLI test
    res = runner.invoke(app, ["license-manager", "ej-lic", "--banco", str(tmp_path)])
    assert res.exit_code == 0
    assert "Docente Cátedra" in res.stdout


def test_failure_hints():
    pista_segv = obtener_pista_falla("SIGSEGV")
    assert "Segmentation Fault" in pista_segv.concepto_clave
    assert any("NULL" in q for q in pista_segv.preguntas_guia)

    pista_abort = obtener_pista_falla("Assertion failed: n > 0 (SIGABRT)")
    assert "Aborto de Proceso" in pista_abort.concepto_clave

    pista_leak = obtener_pista_falla("Memory leak detected: 48 bytes lost")
    assert "Fuga de Memoria" in pista_leak.concepto_clave

    # CLI test
    res = runner.invoke(app, ["failure-hints", "SIGSEGV"])
    assert res.exit_code == 0
    assert "Pista Pedagógica" in res.stdout

