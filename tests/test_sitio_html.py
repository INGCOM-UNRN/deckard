"""Pruebas del sitio HTML sin MyST (`deckard export html`): themes, diagramas, artefactos y CLI."""

import json
import zipfile
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from deckard.cli import app
from deckard.core.bank import guardar_ejercicio
from deckard.core.diagramas_sitio import (
    bloques_diagrama,
    hash_diagrama,
    nombre_svg,
    publicar_diagramas_html,
)
from deckard.core.models import Ejercicio, NivelBloom
from deckard.core.sitio_html import (
    OpcionesHtml,
    construir_sitio_html,
    normalizar_base_url,
    normalizar_desplegables_md,
)
from deckard.core.themes import (
    DIR_BUILTIN_THEMES,
    ThemeInvalido,
    ThemeNoEncontrado,
    cargar_theme,
    resolver_theme,
)
from deckard.core.trazabilidad import url_enunciados_html

runner = CliRunner()

SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"></svg>'
ESTRUCTURA = "type: lista\nnodos: [1, 2]"


def _ejercicio(banco: Path, eid: str, tema: str, bloom: NivelBloom, **extra) -> Path:
    datos = dict(
        id=eid, titulo=eid.replace("-", " ").title(), tema=tema, bloom=bloom, minutos_estimados=20,
        enunciado_md=f"Consigna de {eid}.", solucion_c="int main(void) { return 0; }\n", pistas=["Primera pista."],
    )
    datos.update(extra)
    return guardar_ejercicio(Ejercicio(**datos), banco / tema)


@pytest.fixture()
def repo(tmp_path) -> Path:
    banco = tmp_path / "banco"
    enunciado = (
        "Calculá la suma. #include <stdio.h> fuera de código.\n\n"
        f"```estructura\n{ESTRUCTURA}\n```\n\n"
        "![foto](foto.png)\n\n"
        "```mermaid\ngraph TD; A-->B\n```\n\n"
        "Ver [contar](../../lazos/contar/enunciado.md).\n\n"
        "::::{dropdown} Más\n:open:\n:::{hint}\nadentro\n:::\n::::\n"
    )
    dir_sumar = _ejercicio(banco, "sumar", "aritmetica", NivelBloom.APLICAR, tags=["dep:sintaxis"],
                           enunciado_md=enunciado, funciones=[{"nombre": "sumar", "retorno": "int", "parametros": "int a, int b"}],
                           titulo="Sumar <stdio.h>")
    (dir_sumar / "diagramas").mkdir()
    (dir_sumar / "diagramas" / nombre_svg(ESTRUCTURA)).write_text(SVG, encoding="utf-8")
    (dir_sumar / "foto.png").write_bytes(b"\x89PNG\r\n")
    dir_contar = _ejercicio(banco, "contar", "lazos", NivelBloom.COMPRENDER, visibilidad_solucion="oculta")
    (dir_contar / "tests").mkdir(exist_ok=True)
    (dir_contar / "tests" / "caso_01.in").write_text("3\n", encoding="utf-8")
    (dir_contar / "tests" / "caso_01.out").write_text("1 2 3\n", encoding="utf-8")
    _ejercicio(banco, "prototipo", "arboles", NivelBloom.ANALIZAR, publicar=False)

    guias = tmp_path / "guias"
    guias.mkdir()
    (guias / "g1.yaml").write_text(yaml.safe_dump({
        "nombre": "Guía 1", "ejercicios": ["sumar", "contar", "prototipo"],
        "distribucion_bloom": {"APLICAR": 1, "COMPRENDER": 1}}, allow_unicode=True), encoding="utf-8")
    (guias / "vacia.yaml").write_text(yaml.safe_dump({"nombre": "Vacía", "ejercicios": ["no-existe"]}), encoding="utf-8")
    (tmp_path / "temas.yaml").write_text(yaml.safe_dump({
        "titulo": "Banco de prueba",
        "temas": {
            "sintaxis": {"titulo": "Sintaxis"},
            "aritmetica": {"titulo": "Aritmética", "requiere": ["sintaxis"], "apunte": ["bloque/2_operadores.md"]},
            "lazos": {"titulo": "Lazos", "requiere": ["aritmetica"]},
        },
        "unidades": [{"id": "unidad_1", "titulo": "Unidad 1", "temas": ["sintaxis", "aritmetica"]}],
        "sitios": {"apunte": "https://apunte.example", "enunciados": "https://ejemplo.github.io/enunciados"},
    }, allow_unicode=True), encoding="utf-8")
    return tmp_path


def _opciones(repo: Path, **kw) -> OpcionesHtml:
    datos = dict(banco=repo / "banco", salida=repo / "_build" / "html", dir_guias=repo / "guias", temas=repo / "temas.yaml")
    datos.update(kw)
    return OpcionesHtml(**datos)


def _cli(repo: Path, *args: str):
    return runner.invoke(app, ["export", "html", "--banco", str(repo / "banco"), "--guias", str(repo / "guias"),
                               "--temas", str(repo / "temas.yaml"), "--salida", str(repo / "_build" / "html"), *args])


# ---------------------------------------------------------------------------
# Themes
# ---------------------------------------------------------------------------

def test_theme_default_y_unrn_built_in():
    default = cargar_theme("default")
    assert default.nombre == "default" and len(default.cadena) == 1
    unrn = cargar_theme("unrn-p1")
    assert unrn.cadena[-1] == DIR_BUILTIN_THEMES / "default"
    assert "unrn.css" in unrn.css_extra and unrn.footer_html
    # Fallback archivo por archivo: unrn-p1 no tiene ejercicio.html ni app.js propios.
    assert unrn.plantilla("ejercicio.html") == DIR_BUILTIN_THEMES / "default" / "templates" / "ejercicio.html"
    estaticos = unrn.archivos_estaticos()
    assert estaticos["tokens.css"].parent.parent.name == "unrn-p1"
    assert estaticos["app.js"].parent.parent.name == "default"
    assert "vendor/mermaid.min.js" in estaticos and "pygments.css" in estaticos


def test_orden_de_busqueda_y_ruta_directa(tmp_path, monkeypatch):
    local = tmp_path / "themes" / "propio"
    local.mkdir(parents=True)
    (local / "theme.yaml").write_text("schema_version: 1\nnombre: propio\nversion: '0.1'\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert resolver_theme("propio") == Path("themes") / "propio"
    assert resolver_theme(str(local)) == local
    junto_al_banco = tmp_path / "repo" / "themes" / "hermano"
    junto_al_banco.mkdir(parents=True)
    assert resolver_theme("hermano", tmp_path / "repo" / "banco") == junto_al_banco
    with pytest.raises(ThemeNoEncontrado):
        resolver_theme("no-existe")


@pytest.mark.parametrize("contenido", ["schema_version: 2\nnombre: x\nversion: '1'\n", "[1, 2", "schema_version: 1\nversion: '1'\n",
                                       "schema_version: 1\nnombre: x\nversion: '1'\ntokens_default: {color: rojo}\n"])
def test_theme_yaml_invalido(tmp_path, contenido):
    (tmp_path / "theme.yaml").write_text(contenido, encoding="utf-8")
    with pytest.raises(ThemeInvalido):
        cargar_theme(str(tmp_path))


# ---------------------------------------------------------------------------
# Diagramas
# ---------------------------------------------------------------------------

def test_publicar_diagramas_html(tmp_path):
    fuente = tmp_path / "ej"
    (fuente / "diagramas").mkdir(parents=True)
    plantuml = "A -> B"
    (fuente / "diagramas" / f"plantuml-{hash_diagrama(plantuml)}.svg").write_text(SVG, encoding="utf-8")
    md = (f"```estructura\n{ESTRUCTURA}\n```\n\n```{{plantuml}}\n:caption: Un diagrama\n{plantuml}\n```\n\n"
          "```mermaid\ngraph TD; A\n```\n\n```puml\nC -> D\n```\n")
    assets = tmp_path / "assets"
    res = publicar_diagramas_html(md, [fuente], assets, "../../assets/diagramas")
    assert [f.nombre for f in res.faltantes] == [nombre_svg(ESTRUCTURA), f"plantuml-{hash_diagrama('C -> D')}.svg"]
    assert f":::{{figure}} ../../assets/diagramas/plantuml-{hash_diagrama(plantuml)}.svg" in res.markdown
    assert "Un diagrama" in res.markdown
    assert "```mermaid\ngraph TD; A\n```" in res.markdown  # mermaid intacto
    assert (assets / f"plantuml-{hash_diagrama(plantuml)}.svg").is_file()


def test_bloques_diagrama_hash_sin_opciones():
    bloques = bloques_diagrama("```{dibu}\n:caption: x\ntype: tree\n```\n")
    assert bloques[0].tipo == "dibu" and bloques[0].nombre == f"dibu-{hash_diagrama('type: tree')}.svg"


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def test_url_enunciados_html_y_base_url():
    assert url_enunciados_html("", "consignas/t/e.md") == "consignas/t/e.html"
    assert url_enunciados_html("https://x.io/enunciados/", "guias/g.md") == "https://x.io/enunciados/guias/g.html"
    assert normalizar_base_url("/enunciados/") == "/enunciados"
    assert normalizar_base_url("/") == ""


def test_normalizar_desplegables_md():
    md = "::::{dropdown} Afuera\n:open:\n:::{solution}\ncódigo\n:::\n::::\n\n:::{tip}\nqueda\n:::"
    salida = normalizar_desplegables_md(md)
    assert "<details open>\n<summary>Afuera</summary>" in salida
    assert "<details>\n<summary>Solución</summary>" in salida
    assert "{dropdown}" not in salida and "{solution}" not in salida
    assert ":::{tip}" in salida


# ---------------------------------------------------------------------------
# Construcción del sitio
# ---------------------------------------------------------------------------

def test_construye_el_sitio_completo(repo):
    res = construir_sitio_html(_opciones(repo, base_url="/enunciados/"))
    sal = repo / "_build" / "html"
    assert res.ok and res.ejercicios == 2 and res.no_publicados == 1 and res.paquetes == 2
    for rel in ("index.html", "404.html", ".nojekyll", "grafo_tematico.html", "consignas/aritmetica/sumar.html",
                "consignas/aritmetica/sumar.md", "consignas/aritmetica/sumar.json", "consignas/aritmetica/tema-aritmetica.html",
                "guias/g1.html", "paquetes/sumar.ripkg", "paquetes/catalogo.json", "assets/static/app.js",
                "assets/static/pygments.css", f"assets/diagramas/{nombre_svg(ESTRUCTURA)}", "assets/ejercicios/sumar/foto.png"):
        assert (sal / rel).exists(), rel
    assert not list(repo.joinpath("_build").glob(".html.*"))  # sin temporales

    pagina = (sal / "consignas/aritmetica/sumar.html").read_text(encoding="utf-8")
    assert "Sumar &lt;stdio.h&gt;" in pagina and "&lt;stdio.h&gt; fuera de código" in pagina
    assert 'href="/enunciados/assets/static/theme.css?v=' in pagina
    assert f'src="/enunciados/assets/diagramas/{nombre_svg(ESTRUCTURA)}"' in pagina
    assert 'src="/enunciados/assets/ejercicios/sumar/foto.png"' in pagina
    assert 'href="/enunciados/consignas/lazos/contar.html"' in pagina
    assert "vendor/mermaid.min.js" in pagina and "katex" not in pagina
    assert 'href="/enunciados/paquetes/sumar.ripkg"' in pagina and "ripley run sumar.ripkg" in pagina
    assert "Ver la solución en C" in pagina and "Prototipos" in pagina
    assert "https://apunte.example/operadores" in pagina
    # Lo de C sí; lo de Java y de Python, no (deckard.core.lenguajes).
    assert "Abrir en hijitus" not in pagina and "Contrato" not in pagina and "gradle" not in pagina
    ficha = json.loads((sal / "consignas/aritmetica/sumar.json").read_text(encoding="utf-8"))
    assert "int sumar(int a, int b);" in ficha["cabecera_h"] and ficha["ripkg"]
    assert not {"hijitus_md", "contrato", "version_jdk", "archivos_solucion", "archivos_starter"} & set(ficha)
    assert "Cómo practicar con ripley" in (sal / "index.html").read_text(encoding="utf-8")

    contar = (sal / "consignas/lazos/contar.html").read_text(encoding="utf-8")
    assert "Solución de cátedra" not in contar  # visibilidad oculta
    assert "<pre>1 2 3\n</pre>" in contar
    assert "/enunciados/assets/static/404" not in (sal / "404.html").read_text(encoding="utf-8")
    assert 'href="/enunciados/"' in (sal / "404.html").read_text(encoding="utf-8")


def test_md_y_json_por_ejercicio(repo):
    construir_sitio_html(_opciones(repo))
    sal = repo / "_build" / "html"
    md = (sal / "consignas/aritmetica/sumar.md").read_text(encoding="utf-8")
    assert f"../../assets/diagramas/{nombre_svg(ESTRUCTURA)}" in md
    assert "](../../assets/ejercicios/sumar/foto.png)" in md
    assert "(tema-aritmetica.html)" in md
    assert "<details open>\n<summary>Más</summary>" in md
    assert "{dropdown}" not in md and "```mermaid" in md
    assert "](../../paquetes/sumar.ripkg)" in md

    ficha = json.loads((sal / "consignas/aritmetica/sumar.json").read_text(encoding="utf-8"))
    assert ficha["formato"] == 1
    assert ficha["pagina"] == ficha["html"] == "consignas/aritmetica/sumar.html"
    assert ficha["url"] == "https://ejemplo.github.io/enunciados/consignas/aritmetica/sumar.html"
    assert ficha["md"] == "consignas/aritmetica/sumar.md"
    assert ficha["funciones"] and ficha["origen"] == "aritmetica/sumar"
    assert "int sumar(int a, int b);" in ficha["cabecera_h"]
    assert ficha["solucion_c"].startswith("int main")
    assert ficha["enunciado_md"].startswith("Calculá la suma.")
    oculta = json.loads((sal / "consignas/lazos/contar.json").read_text(encoding="utf-8"))
    assert oculta["solucion_c"] is None and oculta["cabecera_h"] is None
    assert "Solución" not in (sal / "consignas/lazos/contar.md").read_text(encoding="utf-8")


def test_catalogo_v2(repo):
    construir_sitio_html(_opciones(repo))
    archivo = repo / "_build" / "html" / "paquetes" / "catalogo.json"
    texto = archivo.read_text(encoding="utf-8")
    assert "\n" not in texto  # compacto
    cat = json.loads(texto)
    assert cat["formato"] == 2 and cat["totales"]["ejercicios"] == 2
    e = {x["id"]: x for x in cat["ejercicios"]}["sumar"]
    assert e["pagina"] == "consignas/aritmetica/sumar.html"
    assert e["md"] == "consignas/aritmetica/sumar.md" and e["json"] == "consignas/aritmetica/sumar.json"
    assert e["url"] == "https://ejemplo.github.io/enunciados/consignas/aritmetica/sumar.html"
    assert "funciones" not in e and "origen" not in e
    assert e["ripkg"]["archivo"] == "sumar.ripkg"
    tema = {t["id"]: t for t in cat["temas"]}["aritmetica"]
    assert tema["pagina"] == "consignas/aritmetica/tema-aritmetica.html" and tema["unidad"] == "unidad_1"
    guia = cat["guias"][0]
    assert guia["distribucion_bloom"] == {"1": 0, "2": 1, "3": 1, "4": 0, "5": 0}
    assert guia["pagina"] == "guias/g1.html" and guia["faltantes"] == ["prototipo"]
    # Presupuesto de tamaño: < 1.5 MB para ~1600 ejercicios → < ~950 bytes por ejercicio.
    por_ejercicio = [len(json.dumps(x, ensure_ascii=False, separators=(",", ":")).encode()) for x in cat["ejercicios"]]
    assert max(por_ejercicio) < 950


def test_sin_md_sin_paquetes_sin_soluciones(repo):
    res = construir_sitio_html(_opciones(repo, md=False, paquetes=False, incluir_soluciones=False))
    sal = repo / "_build" / "html"
    assert res.ok and res.paquetes == 0
    assert not (sal / "consignas/aritmetica/sumar.md").exists()
    assert not list((sal / "paquetes").glob("*.ripkg"))
    cat = json.loads((sal / "paquetes/catalogo.json").read_text(encoding="utf-8"))
    assert all(e["ripkg"] is None and e["md"] is None for e in cat["ejercicios"])
    pagina = (sal / "consignas/aritmetica/sumar.html").read_text(encoding="utf-8")
    assert ".ripkg" not in pagina and "Solución de cátedra" not in pagina
    assert json.loads((sal / "consignas/aritmetica/sumar.json").read_text())["solucion_c"] is None


def test_enlaces_relativos_sin_base_url(repo):
    construir_sitio_html(_opciones(repo))
    pagina = (repo / "_build/html/consignas/aritmetica/sumar.html").read_text(encoding="utf-8")
    assert 'href="../../assets/static/theme.css?v=' in pagina
    assert 'href="../lazos/contar.html"' in pagina
    assert '<meta name="raiz" content="../../">' in pagina


def test_agrupar_unidades(repo):
    construir_sitio_html(_opciones(repo, agrupar_unidades=True))
    index = (repo / "_build/html/index.html").read_text(encoding="utf-8")
    assert 'id="unidad-unidad_1"' in index and 'id="unidad-complementarias"' in index


def test_theme_unrn(repo):
    construir_sitio_html(_opciones(repo, theme="unrn-p1"))
    index = (repo / "_build/html/index.html").read_text(encoding="utf-8")
    assert "assets/static/unrn.css" in index and "Universidad Nacional de Río Negro" in index
    assert "--unrn-rojo: #eb2141" in index
    assert "<title>Banco de prueba</title>" in index


def test_svg_faltante_aborta_y_conserva_la_salida(repo):
    sal = repo / "_build" / "html"
    construir_sitio_html(_opciones(repo))
    marca = sal / "index.html"
    antes = marca.read_text(encoding="utf-8")
    next((repo / "banco").rglob("estructura-*.svg")).unlink()

    res = construir_sitio_html(_opciones(repo))
    assert not res.ok and [a.tipo for a in res.errores] == ["svg_faltante"]
    assert marca.read_text(encoding="utf-8") == antes  # atómico: la salida anterior quedó
    assert not [p for p in sal.parent.iterdir() if p.name.startswith(".")]

    res = construir_sitio_html(_opciones(repo, permitir_invalidos=True))
    assert res.ok and [a.tipo for a in res.advertencias if a.tipo == "svg_faltante"]
    assert "```estructura" not in (sal / "consignas/aritmetica/sumar.html").read_text(encoding="utf-8")


def test_apunte_slug(repo):
    apunte = repo / ".apunte"
    apunte.mkdir()
    (apunte / "myst.yml").write_text("version: 1\nproject:\n  toc:\n    - file: otra.md\n", encoding="utf-8")
    res = construir_sitio_html(_opciones(repo, dir_apunte=apunte))
    assert not res.ok and res.errores[0].tipo == "apunte_slug"
    (apunte / "myst.yml").write_text("version: 1\nproject:\n  toc:\n    - file: bloque/2_operadores.md\n", encoding="utf-8")
    assert construir_sitio_html(_opciones(repo, dir_apunte=apunte)).ok


def test_ejercicio_invalido_bloquea_salvo_permitir(repo):
    malo = repo / "banco" / "malo"
    malo.mkdir()
    (malo / "ejercicio.yaml").write_text("id: Malo!\n", encoding="utf-8")
    assert not construir_sitio_html(_opciones(repo)).ok
    res = construir_sitio_html(_opciones(repo, permitir_invalidos=True))
    assert res.ok and len(res.invalidos) == 1


def test_ripkg_sin_solucion(repo):
    construir_sitio_html(_opciones(repo))
    with zipfile.ZipFile(repo / "_build/html/paquetes/sumar.ripkg") as zf:
        assert not any(n.endswith("solucion.c") for n in zf.namelist())


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def test_cli_json_ok(repo):
    r = _cli(repo, "--json", "--base-url", "/enunciados")
    assert r.exit_code == 0, r.output
    datos = json.loads(r.stdout)
    assert datos["schema_version"] == 1 and datos["ok"] and datos["error"] is None
    assert datos["ejercicios"] == 2 and datos["guias"] == 1 and datos["paquetes"] == 2 and datos["no_publicados"] == 1
    assert [a["tipo"] for a in datos["advertencias"]] == ["guia_vacia"]


def test_cli_json_error_1(repo):
    next((repo / "banco").rglob("estructura-*.svg")).unlink()
    r = _cli(repo, "--json")
    assert r.exit_code == 1
    datos = json.loads(r.stdout)
    assert datos["ok"] is False and datos["advertencias"][0]["tipo"] == "svg_faltante"


def test_cli_theme_malformado_es_1(repo, tmp_path):
    malo = tmp_path / "malo"
    malo.mkdir()
    (malo / "theme.yaml").write_text("schema_version: 9\n", encoding="utf-8")
    r = _cli(repo, "--json", "--theme", str(malo))
    assert r.exit_code == 1
    assert json.loads(r.stdout)["error"]


@pytest.mark.parametrize("args", [["--theme", "no-existe"], ["--apunte", "no-existe"], ["--temas", "no-existe.yaml"]])
def test_cli_rutas_inexistentes_son_2(repo, args):
    assert _cli(repo, *args).exit_code == 2


def test_cli_banco_y_guias_inexistentes(tmp_path):
    assert runner.invoke(app, ["export", "html", "--banco", str(tmp_path / "no")]).exit_code == 2
    (tmp_path / "banco").mkdir()
    r = runner.invoke(app, ["export", "html", "--banco", str(tmp_path / "banco"), "--guias", str(tmp_path / "no"),
                            "--salida", str(tmp_path / "out")])
    assert r.exit_code == 2
    # Sin --guias explícito, que falte la carpeta por omisión no es un error.
    r = runner.invoke(app, ["export", "html", "--banco", str(tmp_path / "banco"), "--salida", str(tmp_path / "out")])
    assert r.exit_code == 0, r.output


def test_export_myst_sigue_como_alias_oculto(repo):
    ayuda = runner.invoke(app, ["export", "--help"]).output
    assert "html" in ayuda and " myst " not in ayuda
    r = runner.invoke(app, ["export", "myst", "--banco", str(repo / "banco"), "--salida", str(repo / "sitio"),
                            "--sin-paquetes", "--permitir-invalidos"])
    assert r.exit_code == 0, r.output
    assert (repo / "sitio" / "index.md").is_file()


def test_diagramas_plantuml_sin_programa(repo, monkeypatch):
    monkeypatch.setenv("PATH", "")
    r = runner.invoke(app, ["exercise", "diagramas-plantuml", "--banco", str(repo / "banco")])
    assert r.exit_code == 2


def test_diagramas_plantuml_genera_svg(repo, monkeypatch):
    import deckard.core.diagramas_sitio as ds

    _ejercicio(repo / "banco", "uml", "lazos", NivelBloom.APLICAR, enunciado_md="```plantuml\nA -> B\n```\n")
    monkeypatch.setattr(ds.shutil, "which", lambda _p: "/usr/bin/plantuml")

    class Proc:
        returncode = 0
        stdout = SVG.encode()
        stderr = b""

    monkeypatch.setattr("subprocess.run", lambda *a, **k: Proc())
    r = runner.invoke(app, ["exercise", "diagramas-plantuml", "uml", "--banco", str(repo / "banco")])
    assert r.exit_code == 0, r.output
    assert (repo / "banco" / "lazos" / "uml" / "diagramas" / f"plantuml-{hash_diagrama('A -> B')}.svg").is_file()


def test_sitio_exporta_tests_c_treadstone_y_assert(repo):
    _ejercicio(
        repo / "banco",
        "doble",
        "aritmetica",
        NivelBloom.APLICAR,
        funciones=[{"nombre": "doble", "retorno": "int", "parametros": "int x"}],
        tests_funciones=[{"nombre": "test_doble_2", "funcion": "doble", "codigo": "assert(doble(2) == 4);"}],
    )
    r = _cli(repo, "--sin-paquetes", "--permitir-invalidos")
    assert r.exit_code == 0, r.output

    # Ejercicio con tests_funciones: genera ambos .c y los enlaza en el HTML.
    html_doble = (repo / "_build" / "html" / "consignas" / "aritmetica" / "doble.html").read_text(encoding="utf-8")
    assert "test_doble_treadstone.c" in html_doble
    assert "test_doble_assert.c" in html_doble
    tread_doble = (repo / "_build" / "html" / "consignas" / "aritmetica" / "test_doble_treadstone.c").read_text(encoding="utf-8")
    assert_doble = (repo / "_build" / "html" / "consignas" / "aritmetica" / "test_doble_assert.c").read_text(encoding="utf-8")
    assert '#include "p1_test.h"' in tread_doble
    assert "ASSERT_TRUE(doble(2) == 4);" in tread_doble
    assert "#include <assert.h>" in assert_doble
    assert "assert(doble(2) == 4);" in assert_doble

    # Ejercicio con casos .in/.out: genera ambos .c usando ejecutar_caso + ASSERT_STR_EQ / assert(strcmp).
    html_contar = (repo / "_build" / "html" / "consignas" / "lazos" / "contar.html").read_text(encoding="utf-8")
    assert "test_contar_treadstone.c" in html_contar
    assert "test_contar_assert.c" in html_contar
    tread_contar = (repo / "_build" / "html" / "consignas" / "lazos" / "test_contar_treadstone.c").read_text(encoding="utf-8")
    assert_contar = (repo / "_build" / "html" / "consignas" / "lazos" / "test_contar_assert.c").read_text(encoding="utf-8")
    assert '#include "p1_test.h"' in tread_contar
    assert 'ASSERT_STR_EQ("1 2 3\\n", salida);' in tread_contar
    assert "#include <assert.h>" in assert_contar
    assert 'assert(strcmp(salida, "1 2 3\\n") == 0);' in assert_contar

    # Ejercicio sin casos ni tests_funciones (sumar): no genera archivos .c de tests.
    assert not (repo / "_build" / "html" / "consignas" / "aritmetica" / "test_sumar_treadstone.c").exists()
    assert not (repo / "_build" / "html" / "consignas" / "aritmetica" / "test_sumar_assert.c").exists()


def test_normalizar_url_repo() -> None:
    from deckard.core.sitio_html import _normalizar_url_repo

    assert _normalizar_url_repo("https://github.com/INGCOM-UNRN-P1/enunciados.git") == "https://github.com/INGCOM-UNRN-P1/enunciados"
    assert _normalizar_url_repo("https://x-access-token:secret@github.com/org/repo.git") == "https://github.com/org/repo"
    assert _normalizar_url_repo("git@github.com:INGCOM-UNRN-P1/enunciados.git") == "https://github.com/INGCOM-UNRN-P1/enunciados"
    assert _normalizar_url_repo("ssh://git@github.com/INGCOM-UNRN/deckard.git") == "https://github.com/INGCOM-UNRN/deckard"
    assert _normalizar_url_repo("") is None


def test_pie_muestra_fecha_y_enlace_ultimo_commit(repo: Path) -> None:
    import os
    import subprocess

    # Sin git: no aparece el bloque pie-meta.
    res = construir_sitio_html(OpcionesHtml(banco=repo / "banco", salida=repo / "out_sin_git",
                                            temas=repo / "temas.yaml", paquetes=False, permitir_invalidos=True))
    assert res.publicado
    html_sin_git = (repo / "out_sin_git" / "index.html").read_text(encoding="utf-8")
    assert 'class="pie-meta"' not in html_sin_git

    # Con git y origin configurado: aparece fecha y enlace al commit.
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
        "GIT_COMMITTER_DATE": "2026-12-04T11:05:00-03:00",
        "GIT_AUTHOR_DATE": "2026-12-04T11:05:00-03:00",
    }
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True, env=env)
    subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", "git@github.com:INGCOM-UNRN-P1/enunciados.git"],
                   check=True, env=env)
    subprocess.run(["git", "-C", str(repo), "add", "temas.yaml", "banco"], check=True, env=env)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True, env=env)
    sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    corto = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"], text=True).strip()

    res2 = construir_sitio_html(OpcionesHtml(banco=repo / "banco", salida=repo / "out_con_git",
                                             temas=repo / "temas.yaml", theme="unrn-p1",
                                             paquetes=False, permitir_invalidos=True))
    assert res2.publicado
    html_con_git = (repo / "out_con_git" / "index.html").read_text(encoding="utf-8")
    assert 'class="pie-meta"' in html_con_git
    assert '<time datetime="2026-12-04T11:05:00-03:00">2026-12-04 11:05</time>' in html_con_git
    assert f'<a href="https://github.com/INGCOM-UNRN-P1/enunciados/commit/{sha}"><code>{corto}</code></a>' in html_con_git


def test_sin_deckard_c_no_hay_suites_y_se_avisa(repo, monkeypatch):
    """Las suites .c las genera deckard-c: sin él, el build falla (o, con --permitir-invalidos, publica sin
    ellas y lo avisa)."""
    from deckard.core import lenguajes

    _ejercicio(repo / "banco", "doble", "aritmetica", NivelBloom.APLICAR,
               funciones=[{"nombre": "doble", "retorno": "int", "parametros": "int x"}],
               tests_funciones=[{"nombre": "t", "funcion": "doble", "codigo": "assert(doble(2) == 4);"}])
    monkeypatch.setattr(lenguajes, "comando_herramienta", lambda p: None)
    res = construir_sitio_html(_opciones(repo))
    assert not res.publicado and [a.tipo for a in res.errores] == ["deckard_c_faltante"]
    res = construir_sitio_html(_opciones(repo, permitir_invalidos=True))
    assert res.publicado and "deckard_c_faltante" in [a.tipo for a in res.advertencias]
    html = (repo / "_build" / "html" / "consignas" / "aritmetica" / "doble.html").read_text(encoding="utf-8")
    assert "Treadstone" not in html and "assert(doble(2) == 4);" in html  # los casos se ven igual
