"""El perfil de cada lenguaje y las herramientas externas (deckard-c, deckard-python)."""

import sys

import pytest
from typer.testing import CliRunner

from deckard.cli import app
from deckard.core import lenguajes
from deckard.core.lenguajes import PERFILES, HerramientaFallo, HerramientaNoDisponible, comando_herramienta, llamar, perfil
from deckard.core.models import Ejercicio, NivelBloom

runner = CliRunner()


def test_cada_lenguaje_ofrece_lo_suyo():
    c, java, python = PERFILES["c"], PERFILES["java"], PERFILES["python"]
    assert c.ripkg and c.prototipos and c.suites_descargables and not (c.hijitus or c.contrato or c.multiarchivo)
    assert java.ripkg and java.contrato and java.multiarchivo and not (java.prototipos or java.hijitus)
    assert python.hijitus and not (python.ripkg or python.prototipos or python.suites_descargables or python.contrato)
    assert (c.herramienta, python.herramienta, java.herramienta) == ("deckard-c", "deckard-python", None)
    assert perfil(None) is c and perfil("cobol") is c


def test_comando_de_cada_lenguaje():
    ej = Ejercicio(id="x", titulo="X", tema="t", bloom=NivelBloom.APLICAR, minutos_estimados=5)
    assert perfil("c").comando(ej) == "ripley run x.ripkg" and perfil("c").comando(ej, con_ripkg=False) is None
    assert perfil("python").comando(ej, con_ripkg=False) == "python3 x.py"
    assert perfil("java").comando(ej.model_copy(update={"lenguaje": "java"}), con_ripkg=False) == "gradle test"


def test_la_herramienta_sale_de_la_variable_de_entorno(monkeypatch):
    monkeypatch.setenv("DECKARD_C", "uv run --project ../deckard-c deckard-c")
    assert comando_herramienta(perfil("c")) == ["uv", "run", "--project", "../deckard-c", "deckard-c"]
    assert comando_herramienta(perfil("java")) is None


def test_sin_la_herramienta_o_sin_json(monkeypatch):
    monkeypatch.setattr(lenguajes, "comando_herramienta", lambda p: None)
    with pytest.raises(HerramientaNoDisponible, match="deckard-c no está disponible.*DECKARD_C"):
        llamar(perfil("c"), ["lint"])
    monkeypatch.undo()
    monkeypatch.setenv("DECKARD_C", f"{sys.executable} -c print('nada')")
    with pytest.raises(HerramientaFallo, match="deckard-c falló"):
        llamar(perfil("c"), ["lint"])


def test_el_modulo_instalado_sirve(monkeypatch):
    """Con deckard-c instalado junto a deckard (el grupo dev), se lo llama como módulo."""
    pytest.importorskip("deckard_c")
    monkeypatch.delenv("DECKARD_C", raising=False)
    monkeypatch.setattr(lenguajes.shutil, "which", lambda _n: None)
    assert comando_herramienta(perfil("c")) == [sys.executable, "-m", "deckard_c"]


@pytest.mark.parametrize("viejo,nuevo", [
    (["exercise", "cubrir", "suma"], "deckard-c cubrir suma"),
    (["sanitizers", "suma", "--banco", "b"], "deckard-c sanitizers suma --banco b"),
    (["quality", "signatures", "suma"], "deckard-c firmas suma"),
    (["export", "notebook", "suma"], "deckard-c notebook suma"),
    (["init-tests", "suma"], "deckard-c init-tests suma"),
])
def test_los_comandos_de_c_dicen_a_donde_pasaron(viejo, nuevo):
    r = runner.invoke(app, viejo)
    assert r.exit_code == 2 and f"`{nuevo}`" in r.output


def test_la_variable_con_el_paquete_se_explica(monkeypatch):
    """Un workflow con `DECKARD_C: git+https://…` para `uvx --with` (el CI del banco de C, 2026-12-10)."""
    from deckard.core.lenguajes import variable_con_paquete

    monkeypatch.setenv("DECKARD_C", "git+https://github.com/INGCOM-UNRN-P1/deckard-c@abc")
    assert "DECKARD_C_PKG" in variable_con_paquete(perfil("c"))
    with pytest.raises(HerramientaFallo, match="tiene un paquete"):
        llamar(perfil("c"), ["lint"])
    monkeypatch.setenv("DECKARD_C", "uv run --project ../deckard-c deckard-c")
    assert variable_con_paquete(perfil("c")) is None
