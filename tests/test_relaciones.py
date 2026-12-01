"""Pruebas de las relaciones entre enunciados (amplia, anexo_de…) y de la ayuda adicional."""

import json
import zipfile
from pathlib import Path

import pytest
import yaml

from deckard.core.bank import cargar_ejercicio, guardar_ejercicio
from deckard.core.esquema import EjercicioInvalido
from deckard.core.models import Ejercicio, NivelBloom
from deckard.core.relaciones import (
    ayudas_locales,
    cadena_base,
    grafo_relaciones,
    problemas_ayuda,
    problemas_relaciones,
    rutas_mencionadas,
)


def _ej(eid: str, **extra) -> Ejercicio:
    return Ejercicio(id=eid, titulo=eid.upper(), tema="t", bloom=NivelBloom.APLICAR, minutos_estimados=30, **extra)


def _rel(tipo: str, otro: str, **extra) -> dict:
    return {"tipo": tipo, "ejercicio": otro, **extra}


@pytest.fixture()
def tps() -> dict:
    """TP7 → TP8 (amplía) → TP9 (amplía); TPI unificado con dos anexos que reutilizan el TP8."""
    ejercicios = [
        _ej("tp7"),
        _ej("tp8", relaciones=[_rel("amplia", "tp7", artefactos=["ArregloDinamico<T>"])]),
        _ej("tp9", relaciones=[_rel("amplia", "tp8")]),
        _ej("tpi"),
        _ej("tpi-biblioteca", relaciones=[_rel("anexo_de", "tpi"), _rel("reutiliza", "tp8")]),
        _ej("tpi-clinica", relaciones=[_rel("anexo_de", "tpi")]),
    ]
    return {e.id: e for e in ejercicios}


def test_grafo_con_inversas(tps):
    grafo = grafo_relaciones(tps.values())
    tp7 = [(v.etiqueta, v.otro, v.inversa) for v in grafo["tp7"]]
    assert tp7 == [("Lo amplía", "tp8", True)]
    tp8 = [(v.etiqueta, v.otro) for v in grafo["tp8"]]
    assert tp8 == [("Amplía", "tp7"), ("Lo amplía", "tp9"), ("Lo reutiliza", "tpi-biblioteca")]
    assert grafo["tp8"][0].artefactos == ["ArregloDinamico<T>"]
    assert sorted(v.otro for v in grafo["tpi"]) == ["tpi-biblioteca", "tpi-clinica"]
    assert {v.etiqueta for v in grafo["tpi"]} == {"Anexos"}


def test_cadena_base(tps):
    assert cadena_base("tp9", tps) == ["tp7", "tp8"]
    assert cadena_base("tpi-biblioteca", tps) == ["tpi", "tp7", "tp8"]
    assert cadena_base("tp7", tps) == []


def test_problemas_de_relaciones(tps):
    tps["tp7"] = _ej("tp7", relaciones=[_rel("amplia", "tp9")])                  # ciclo tp7 → tp9 → tp8 → tp7
    tps["borrador"] = _ej("borrador", publicar=False)
    tps["x"] = _ej("x", relaciones=[_rel("requiere", "no-existe"), _rel("requiere", "x"),
                                    _rel("reutiliza", "borrador"), _rel("reutiliza", "borrador")])
    problemas = {(p.ejercicio, p.regla) for p in problemas_relaciones(tps)}
    assert ("x", "relacion-desconocida") in problemas
    assert ("x", "relacion-no-publicada") in problemas
    assert ("x", "relacion-repetida") in problemas
    assert any(r == "relacion-ciclo" for _, r in problemas)
    mensajes = [p.mensaje for p in problemas_relaciones(tps) if p.regla == "relacion-ciclo"]
    assert len(mensajes) == 1 and "tp7" in mensajes[0] and "tp9" in mensajes[0]


def test_reutiliza_no_forma_ciclo():
    ejercicios = {"a": _ej("a", relaciones=[_rel("reutiliza", "b")]), "b": _ej("b", relaciones=[_rel("reutiliza", "a")])}
    assert not [p for p in problemas_relaciones(ejercicios) if p.regla == "relacion-ciclo"]


def test_validacion_del_modelo():
    with pytest.raises(ValueError, match="exactamente uno"):
        _ej("a", ayuda=[{"titulo": "X"}])
    with pytest.raises(ValueError, match="exactamente uno"):
        _ej("a", ayuda=[{"titulo": "X", "ruta": "a.md", "url": "https://x"}])
    with pytest.raises(ValueError, match="dentro de la carpeta"):
        _ej("a", ayuda=[{"titulo": "X", "ruta": "../otro/a.md"}])
    with pytest.raises(ValueError):
        _ej("a", relaciones=[{"tipo": "hereda", "ejercicio": "b"}])


def test_rutas_mencionadas():
    texto = ("Consulte `./documentacion/PATRONES.md` para los niveles. Ver [Patrones](./documentacion/patrones.md) y "
             "[el TP7](../tp7/enunciado.md). Formato `[texto](url)`. Web [x](https://a.b/c.md). docs/sin-punto.md\n"
             "```\n[no](cuenta.md)\n```\n")
    assert rutas_mencionadas(texto) == ["./documentacion/patrones.md", "../tp7/enunciado.md", "./documentacion/PATRONES.md"]


def test_problemas_y_ayudas_locales(tmp_path):
    d = tmp_path / "tp8"
    (d / "documentacion").mkdir(parents=True)
    (d / "documentacion" / "patrones.md").write_text("# P\n")
    ej = _ej("tp8", enunciado_md="Consulte `./documentacion/PATRONES.md` y [P](./documentacion/patrones.md).",
             ayuda=[{"titulo": "Glosario", "ruta": "documentacion/glosario.md"},
                    {"titulo": "Apunte", "apunte": "parte_2/06_excepciones.md#jerarquia"}])
    problemas = problemas_ayuda(ej, d)
    assert [(p.nivel, p.regla) for p in problemas] == [("error", "ayuda-faltante"), ("aviso", "ayuda-faltante")]
    assert "glosario.md" in problemas[0].mensaje and "PATRONES.md" in problemas[1].mensaje
    assert [r for r, _ in ayudas_locales(ej, d)] == ["documentacion/patrones.md"]


def test_cargar_y_guardar_conservan_relaciones_y_ayuda(tmp_path):
    ej = _ej("tp8", relaciones=[_rel("amplia", "tp7", descripcion="motor")],
             ayuda=[{"titulo": "Patrones", "ruta": "documentacion/PATRONES.md"}])
    d = guardar_ejercicio(ej, tmp_path)
    datos = yaml.safe_load((d / "ejercicio.yaml").read_text())
    assert datos["relaciones"] == [{"tipo": "amplia", "ejercicio": "tp7", "descripcion": "motor", "artefactos": []}]
    assert cargar_ejercicio(d).ayuda[0].ruta == "documentacion/PATRONES.md"
    (d / "ejercicio.yaml").write_text((d / "ejercicio.yaml").read_text().replace("amplia", "hereda"))
    with pytest.raises(EjercicioInvalido):
        cargar_ejercicio(d)


# ---------------------------------------------------------------------------
# Banco: lint, paquetes y sitio
# ---------------------------------------------------------------------------

@pytest.fixture()
def repo(tmp_path) -> Path:
    banco = tmp_path / "banco"
    guardar_ejercicio(_ej("tp7", enunciado_md="Arreglo dinámico genérico."), banco / "t")
    d8 = guardar_ejercicio(_ej("tp8", enunciado_md="Consulte `./documentacion/PATRONES.md` para los niveles.",
                               relaciones=[_rel("amplia", "tp7", artefactos=["ArregloDinamico<T>"])],
                               ayuda=[{"titulo": "Niveles de patrones", "ruta": "documentacion/PATRONES.md"},
                                      {"titulo": "Excepciones", "apunte": "parte_2/06_excepciones.md"},
                                      {"titulo": "Refactoring Guru", "url": "https://refactoring.guru/es"}]),
                           banco / "t")
    (d8 / "documentacion").mkdir()
    (d8 / "documentacion" / "PATRONES.md").write_text("# Patrones\n\n## Nivel A\n\n![uml](nivel_a.png)\n")
    (d8 / "documentacion" / "nivel_a.png").write_bytes(b"\x89PNG")
    guardar_ejercicio(_ej("tpi", enunciado_md="Consigna general."), banco / "t")
    guardar_ejercicio(_ej("tpi-biblioteca", enunciado_md="Anexo.", relaciones=[_rel("anexo_de", "tpi")]), banco / "t")
    (tmp_path / "temas.yaml").write_text(yaml.safe_dump({
        "temas": {"t": {"titulo": "Tema"}}, "sitios": {"apunte": "https://apunte.ejemplo"}}), encoding="utf-8")
    return tmp_path


def test_lint_relaciones_y_ayuda(repo):
    from deckard.core.lint_banco import revisar_banco

    banco = repo / "banco"
    assert not {h.regla for h in revisar_banco(banco, temas=repo / "temas.yaml").hallazgos} & {
        "relacion-desconocida", "relacion-ciclo", "ayuda-faltante"}
    meta = banco / "t" / "tpi-biblioteca" / "ejercicio.yaml"
    datos = yaml.safe_load(meta.read_text())
    datos["relaciones"].append({"tipo": "requiere", "ejercicio": "tp99"})
    meta.write_text(yaml.safe_dump(datos))
    (banco / "t" / "tp8" / "documentacion" / "PATRONES.md").unlink()
    hallazgos = revisar_banco(banco, temas=repo / "temas.yaml").hallazgos
    assert any(h.regla == "relacion-desconocida" and "tp99" in h.mensaje for h in hallazgos)
    assert any(h.regla == "ayuda-faltante" and h.nivel == "error" for h in hallazgos)
    # Con el apunte: la página de la ayuda tiene que estar en su TOC.
    apunte = repo / ".apunte"
    (apunte / "parte_2").mkdir(parents=True)
    (apunte / "parte_2" / "06_excepciones.md").write_text("# Excepciones\n")
    (apunte / "myst.yml").write_text("version: 1\nproject:\n  toc:\n    - file: otra.md\n")
    hallazgos = revisar_banco(banco, temas=repo / "temas.yaml", dir_apunte=apunte).hallazgos
    assert any(h.regla == "ayuda-apunte" and "TOC" in h.mensaje for h in hallazgos)


def test_ripkg_incluye_la_ayuda(repo, tmp_path):
    from deckard.core.pack import empaquetar_ejercicio

    res = empaquetar_ejercicio(repo / "banco" / "t" / "tp8", out_path=tmp_path / "tp8.ripkg")
    with zipfile.ZipFile(res.output_path) as zf:
        assert "payload/ayuda/documentacion/PATRONES.md" in zf.namelist()


def test_sitio_con_relaciones_y_ayuda(repo):
    from deckard.core.sitio_html import OpcionesHtml, construir_sitio_html

    res = construir_sitio_html(OpcionesHtml(banco=repo / "banco", salida=repo / "html", temas=repo / "temas.yaml",
                                            paquetes=False))
    assert res.ok, [a.mensaje for a in res.errores]
    sal = repo / "html"
    tp8 = (sal / "consignas/t/tp8.html").read_text()
    assert "Relación con otros enunciados" in tp8 and "Se construye sobre" in tp8
    assert '<strong>Amplía</strong>' in tp8 and 'href="tp7.html">TP7</a> (<code>ArregloDinamico&lt;T&gt;</code>)' in tp8
    # La mención en código de la consigna enlaza a la página de ayuda, que existe.
    assert 'Consulte <a href="tp8/ayuda/documentacion/PATRONES.html"><code>./documentacion/PATRONES.md</code></a>' in tp8
    assert "Ayuda adicional" in tp8 and 'href="https://apunte.ejemplo/excepciones"' in tp8
    assert 'href="https://refactoring.guru/es"' in tp8
    ayuda = (sal / "consignas/t/tp8/ayuda/documentacion/PATRONES.html").read_text()
    assert "Nivel A" in ayuda and "Niveles de patrones" in ayuda and 'href="../../../tp8.html"' in ayuda
    assert (sal / "assets/ejercicios/tp8/documentacion/nivel_a.png").is_file()
    assert 'src="../../../../../assets/ejercicios/tp8/documentacion/nivel_a.png"' in ayuda

    tp7 = (sal / "consignas/t/tp7.html").read_text()
    assert "<strong>Lo amplía</strong>" in tp7 and 'href="tp8.html"' in tp7
    tpi = (sal / "consignas/t/tpi.html").read_text()
    assert "<strong>Anexos</strong>" in tpi and "tpi-biblioteca.html" in tpi

    cat = json.loads((sal / "paquetes/catalogo.json").read_text())
    por_id = {e["id"]: e for e in cat["ejercicios"]}
    assert por_id["tp8"]["relaciones"] == [{"tipo": "amplia", "ejercicio": "tp7"}]
    assert "relaciones" not in por_id["tp7"]
    ficha = json.loads((sal / "consignas/t/tp7.json").read_text())
    assert ficha["relaciones"][0] | {} == {"tipo": "amplia", "ejercicio": "tp8", "sentido": "inversa", "etiqueta": "Lo amplía",
                                           "descripcion": None, "artefactos": ["ArregloDinamico<T>"]}
    md = (sal / "consignas/t/tp8.md").read_text()
    assert "## 🔗 Relación con otros enunciados" in md and "**Amplía** [TP7](tp7.md)" in md
    assert "## 🧭 Ayuda adicional" in md and "[Niveles de patrones](tp8/ayuda/documentacion/PATRONES.html)" in md


def test_cli_bank_relaciones(repo):
    from typer.testing import CliRunner

    from deckard.cli import app

    r = CliRunner().invoke(app, ["bank", "relaciones", "tp8", "--banco", str(repo / "banco"), "--json"])
    assert r.exit_code == 0, r.output
    datos = json.loads(r.stdout)
    assert datos["ejercicios"]["tp8"]["base"] == ["tp7"]
    assert datos["ejercicios"]["tp8"]["relaciones"][0]["etiqueta"] == "Amplía"
    r = CliRunner().invoke(app, ["bank", "relaciones", "no-existe", "--banco", str(repo / "banco")])
    assert r.exit_code == 1
