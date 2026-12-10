"""Ejercicios Python y la integración con hijitus: `.hijitus.md`, «Abrir en hijitus» y el catálogo."""

import json
import subprocess
from pathlib import Path
from urllib.parse import unquote

import pytest
import yaml

from deckard.core.bank import cargar_ejercicio
from deckard.core.diagramas_sitio import nombre_svg_tipo
from deckard.core.hijitus import (
    codificar_texto,
    consigna_hijitus_md,
    decodificar_texto,
    enlace_hijitus,
    figuras_a_imagenes,
)
from deckard.core.sitio_html import OpcionesHtml, construir_sitio_html

STARTER = 'n = int(input("Número: "))\nif ___:\n    print("par")\n'
DIBU = "type: flowchart\nsteps: [\"a = 1\"]"
SOLUCION = 'n = int(input("Número: "))\nprint("par" if n % 2 == 0 else "impar")\n'


def _python(dir_ej: Path, **extra) -> None:
    dir_ej.mkdir(parents=True)
    datos = dict(id=dir_ej.name, titulo="Par o impar", tema="condicionales", bloom=3, minutos_estimados=10,
                 pistas=["Usá el resto: `n % 2`.", "Compará con 0."])
    datos.update(extra)
    (dir_ej / "ejercicio.yaml").write_text(yaml.safe_dump(datos, allow_unicode=True), encoding="utf-8")
    (dir_ej / "enunciado.md").write_text("Leé un número e indicá si es **par**.\n\n![esquema](esquema.svg)\n\n"
                                         f"```{{dibu}}\n:caption: El flujo\n{DIBU}\n```\n", encoding="utf-8")
    (dir_ej / "diagramas").mkdir()
    (dir_ej / "diagramas" / nombre_svg_tipo("dibu", DIBU)).write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
    (dir_ej / "solucion.py").write_text(SOLUCION, encoding="utf-8")
    (dir_ej / "starter.py").write_text(STARTER, encoding="utf-8")
    (dir_ej / "esquema.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")


@pytest.fixture()
def repo(tmp_path) -> Path:
    banco = tmp_path / "banco"
    _python(banco / "condicionales" / "par-o-impar")
    _python(banco / "condicionales" / "papel", titulo="En papel", hijitus=False)
    (tmp_path / "temas.yaml").write_text(yaml.safe_dump({
        "titulo": "Banco Python",
        "lenguaje": "python",
        "repositorio": "https://github.com/INGCOM-UNRN/enunciados-python",
        "temas": {"condicionales": {"titulo": "Condicionales"}},
        "unidades": [{"id": "u1", "titulo": "Unidad 1", "temas": ["condicionales"]}],
        "sitios": {"enunciados": "https://ingcom-unrn.github.io/enunciados-python",
                   "hijitus": "https://ingcom-unrn.github.io/hijitus/"},
    }, allow_unicode=True), encoding="utf-8")
    (tmp_path / "guias").mkdir()
    (tmp_path / "guias" / "g1.yaml").write_text(yaml.safe_dump({"nombre": "Guía 1", "ejercicios": ["par-o-impar"]}), encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def test_codificacion_compatible_con_share_ts():
    texto = 'print("ñandú")\n' * 50
    dato = codificar_texto(texto)
    assert "=" not in dato and "+" not in dato and "/" not in dato
    assert decodificar_texto(dato) == texto
    # Lo mismo que hace hijitus al leer: DecompressionStream('deflate-raw') sobre base64url.
    js = ("const b=Buffer.from(process.argv[1],'base64url');"
          "new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('deflate-raw')))"
          ".text().then(t=>process.stdout.write(t))")
    try:
        out = subprocess.run(["node", "-e", js, dato], capture_output=True, text=True, check=True).stdout
    except FileNotFoundError:
        pytest.skip("node no está instalado")
    assert out == texto


def test_enlace_y_front_matter():
    enlace = enlace_hijitus("https://h.example/#viejo", "https://b.example/c/x.hijitus.md", "x = 1\n")
    assert enlace.startswith("https://h.example/#consigna-url-texto=https%3A%2F%2Fb.example%2Fc%2Fx.hijitus.md&codigo=")
    assert decodificar_texto(enlace.split("codigo=", 1)[1]) == "x = 1\n"
    md = consigna_hijitus_md("T", "Consigna.", ["P1"], {"id": "x", "titulo": "Dos\nlíneas", "entrega": None})
    assert md.startswith("---\nid: x\ntitulo: Dos líneas\n---\n\n# T\n\nConsigna.\n")
    assert "<details>\n<summary>Pista 1</summary>\n\nP1\n\n</details>" in md


def test_figuras_a_imagenes():
    md = ":::{figure} https://x/a.svg\n:alt: Un [diagrama]\n:width: 80%\n\nEl epígrafe\nen dos líneas\n:::\n\nSigue."
    assert figuras_a_imagenes(md) == "![Un diagrama](https://x/a.svg)\n\n*El epígrafe en dos líneas*\n\nSigue."
    assert figuras_a_imagenes(":::{figure} a.svg\n:alt: Solo alt\n\n:::") == "![Solo alt](a.svg)"


def test_carga_python(repo):
    ej = cargar_ejercicio(repo / "banco" / "condicionales" / "par-o-impar")
    assert ej.lenguaje == "python" and ej.es_python and ej.hijitus
    assert ej.archivos_starter == {"starter.py": STARTER}
    assert ej.archivos_solucion == {"solucion.py": SOLUCION}


def test_sitio_python(repo):
    res = construir_sitio_html(OpcionesHtml(banco=repo / "banco", salida=repo / "_build" / "html",
                                            temas=repo / "temas.yaml", dir_guias=repo / "guias", incluir_soluciones=False))
    assert res.publicado, res.como_json()
    sal = repo / "_build" / "html"
    base = "https://ingcom-unrn.github.io/enunciados-python"
    md = (sal / "consignas/condicionales/par-o-impar.hijitus.md").read_text(encoding="utf-8")
    assert md.startswith(f"---\nbanco: enunciados-python\nsitio: {base}/\nid: par-o-impar\ntitulo: Par o impar\n"
                         f"pagina: {base}/consignas/condicionales/par-o-impar.html\n"
                         "repositorio: https://github.com/INGCOM-UNRN/enunciados-python/tree/main/banco/condicionales/par-o-impar\n---\n")
    assert f"]({base}/assets/ejercicios/par-o-impar/esquema.svg)" in md
    assert f"![El flujo]({base}/assets/diagramas/{nombre_svg_tipo('dibu', DIBU)})\n\n*El flujo*" in md
    assert ":::" not in md
    assert "<summary>Pista 2</summary>" in md and "% 2 == 0" not in md  # pistas sí, solución no
    assert not (sal / "consignas/condicionales/papel.hijitus.md").exists()
    assert not (sal / "paquetes/par-o-impar.ripkg").exists()

    html = (sal / "consignas/condicionales/par-o-impar.html").read_text(encoding="utf-8")
    assert "▶ Abrir en hijitus" in html and "Ver en el repositorio" in html and "python3 par-o-impar.py" in html
    enlace = html.split('href="https://ingcom-unrn.github.io/hijitus/#', 1)[1].split('"', 1)[0].replace("&amp;", "&")
    partes = dict(p.split("=", 1) for p in enlace.split("&"))
    assert unquote(partes["consigna-url-texto"]) == f"{base}/consignas/condicionales/par-o-impar.hijitus.md"
    assert decodificar_texto(partes["codigo"]) == STARTER
    assert "Abrir en hijitus" not in (sal / "consignas/condicionales/papel.html").read_text(encoding="utf-8")

    catalogo = json.loads((sal / "paquetes/catalogo.json").read_text(encoding="utf-8"))
    assert catalogo["banco"] == "enunciados-python" and catalogo["titulo"] == "Banco Python"
    assert catalogo["unidades"] == [{"id": "u1", "titulo": "Unidad 1", "temas": ["condicionales"]}]
    guia = (sal / "guias/g1.html").read_text(encoding="utf-8")
    assert ('href="https://ingcom-unrn.github.io/hijitus/#banco=https%3A%2F%2Fingcom-unrn.github.io%2Fenunciados-python%2F'
            '&amp;guia=g1"') in guia and "▶ Trabajar en hijitus" in guia
    cat = {e["id"]: e for e in catalogo["ejercicios"]}
    assert cat["par-o-impar"]["hijitus"] is True
    assert cat["par-o-impar"]["hijitus_md"] == "consignas/condicionales/par-o-impar.hijitus.md"
    assert cat["papel"]["hijitus"] is False and "hijitus_md" not in cat["papel"]
    ficha = json.loads((sal / "consignas/condicionales/par-o-impar.json").read_text(encoding="utf-8"))
    assert ficha["lenguaje"] == "python" and ficha["archivos_solucion"] is None
    assert ficha["archivos_starter"] == {"starter.py": STARTER}
    # Nada de C ni de Java en un banco de Python (deckard.core.lenguajes).
    assert not {"ripkg", "solucion_c", "cabecera_h", "funciones", "contrato", "version_jdk"} & set(ficha)
    index = (sal / "index.html").read_text(encoding="utf-8")
    assert "Cómo practicar con hijitus" in index and ".ripkg" not in index and "gradle" not in index
    assert "Treadstone" not in html and ".ripkg" not in html


def _casos(dir_ej: Path, casos: dict) -> None:
    (dir_ej / "tests" / "ocultos").mkdir(parents=True, exist_ok=True)
    (dir_ej / "tests" / "verificacion").mkdir(parents=True, exist_ok=True)
    for nombre, (ent, sal) in casos.items():
        destino = dir_ej / "tests" / nombre
        destino.with_suffix(".in").write_text(ent, encoding="utf-8")
        destino.with_suffix(".out").write_text(sal, encoding="utf-8")


def test_ficha_casos_y_explicacion(repo):
    d = repo / "banco" / "condicionales" / "par-o-impar"
    _casos(d, {"01_par": ("4\n", "par\n"), "ocultos/01_oculto": ("6\n", "par\n"), "verificacion/borde": ("-3\n", "impar\n")})
    (d / "explicacion.md").write_text("El resto de dividir por 2 es **0** en los pares.\n", encoding="utf-8")
    with (d / "ejercicio.yaml").open("a", encoding="utf-8") as f:
        f.write("comparar: numeros\n")
    ej = cargar_ejercicio(d)
    assert ej.comparar == "numeros" and "resto" in ej.explicacion_md
    sal = repo / "_build" / "html"
    res = construir_sitio_html(OpcionesHtml(banco=repo / "banco", salida=sal, temas=repo / "temas.yaml", dir_guias=repo / "guias"))
    assert res.publicado, res.como_json()
    ficha = json.loads((sal / "consignas/condicionales/par-o-impar.json").read_text(encoding="utf-8"))
    assert ficha["comparar"] == "numeros"
    assert ficha["casos"] == [{"nombre": "01_par", "entrada": "4\n", "salida": "par\n"}]  # sin los ocultos
    # La verificación, sin la salida: la entrada en base64 y la huella.
    from deckard.core.huella_casos import huella
    assert ficha["verificacion"] == [{"nombre": "borde", "entrada_b64": "LTMK", "huella": huella("impar\n", "numeros")}]
    assert "impar\\n" not in json.dumps(ficha)
    html = (sal / "consignas/condicionales/par-o-impar.html").read_text(encoding="utf-8")
    assert '<div class="explicacion">' in html and "<strong>0</strong>" in html
    md = (sal / "consignas/condicionales/par-o-impar.hijitus.md").read_text(encoding="utf-8")
    assert "resto de dividir" not in md  # la explicación nunca va a hijitus


def test_ficha_pruebas_yaml(repo, monkeypatch, tmp_path):
    """tests/pruebas.yaml (deckard-python §3.5) va a la ficha tal como lo publica deckard-python."""
    d = repo / "banco" / "condicionales" / "par-o-impar"
    (d / "tests").mkdir(parents=True, exist_ok=True)
    (d / "tests" / "pruebas.yaml").write_text("formato: 1\npruebas: []\n", encoding="utf-8")
    falso = tmp_path / "dp.py"
    falso.write_text(
        "import json, sys\n"
        "assert sys.argv[1] == 'pruebas' and sys.argv[2].endswith('tests/pruebas.yaml')\n"
        "assert sys.argv[3:] == ['--publicar', '--comparar', 'lineas', '--json'], sys.argv\n"
        "malo = 'malo' in open(sys.argv[2]).read()\n"
        "print(json.dumps({'ok': False, 'error': 'prueba 1: falta «salida»'} if malo else\n"
        "  {'ok': True, 'error': None, 'formato': 1, 'pruebas': [{'nombre': 'f', 'funcion': 'f', 'resultado_py': '2.0'}]}))\n")
    monkeypatch.setenv("DECKARD_PYTHON", f"python3 {falso}")
    sal = repo / "_build" / "html"
    opciones = OpcionesHtml(banco=repo / "banco", salida=sal, temas=repo / "temas.yaml", dir_guias=repo / "guias")
    res = construir_sitio_html(opciones)
    assert res.publicado, res.como_json()
    ficha = json.loads((sal / "consignas/condicionales/par-o-impar.json").read_text(encoding="utf-8"))
    assert ficha["pruebas"] == [{"nombre": "f", "funcion": "f", "resultado_py": "2.0"}]
    # Un pruebas.yaml inválido no se publica a medias: el sitio falla con el error de deckard-python.
    (d / "tests" / "pruebas.yaml").write_text("formato: 1  # malo\n", encoding="utf-8")
    with pytest.raises(Exception, match="par-o-impar: tests/pruebas.yaml: prueba 1: falta «salida»"):
        construir_sitio_html(opciones)


def test_verify_python(repo, monkeypatch, tmp_path):
    from deckard.core import verify

    d = repo / "banco" / "condicionales" / "par-o-impar"
    papel = repo / "banco" / "condicionales" / "papel"
    (papel / "solucion.py").unlink()
    assert verify.verificar_ejercicio(papel).ok  # se resuelve en el sitio
    assert "sin casos" in verify.verificar_ejercicio(d).detalle
    _casos(d, {"01_par": ("4\n", "par\n"), "02_impar": ("3\n", "impar\n")})
    # Un deckard-python de mentira: lo que importa es cómo se lo llama y cómo se lee su JSON.
    falso = tmp_path / "dp.py"
    falso.write_text(
        "import json, sys\n"
        "assert sys.argv[1:3] == ['casos', sys.argv[2]] and '--json' in sys.argv and '--ocultos' in sys.argv\n"
        "malo = 'malo' in open(sys.argv[2] + '/solucion.py').read()\n"
        "print(json.dumps({'schema_version': 1, 'ok': not malo, 'error': None, 'total': 2, 'bien': 1 if malo else 2,\n"
        "  'casos': [{'nombre': '01_par', 'veredicto': 'ok'}, {'nombre': '02_impar', 'veredicto': 'distinto' if malo else 'ok', 'error': None}]}))\n")
    monkeypatch.setenv("DECKARD_PYTHON", f"python3 {falso}")
    r = verify.verificar_ejercicio(d)
    assert r.ok and r.detalle == "2/2 casos (deckard-python)"
    (d / "solucion.py").write_text("print('malo')\n", encoding="utf-8")
    r = verify.verificar_ejercicio(d)
    assert not r.ok and r.detalle == "02_impar: distinto"


def test_lint_python_en_el_sitio(repo):
    from deckard.core.lint_banco import revisar_banco

    papel = repo / "banco" / "condicionales" / "papel"
    (papel / "solucion.py").unlink()
    (papel / "starter.py").unlink()
    (papel / "ejercicio.yaml").write_text((papel / "ejercicio.yaml").read_text(encoding="utf-8") + "lenguaje: python\n", encoding="utf-8")
    reglas = {(h.donde, h.regla) for h in revisar_banco(repo / "banco", repo / "temas.yaml").hallazgos}
    assert not any(e.endswith("papel") for e, _ in reglas), reglas
    assert any(e.endswith("par-o-impar") and r == "sin-pruebas" for e, r in reglas), reglas


def test_export_apunte_python(repo):
    from deckard.core.sitio import planificar_apunte

    apunte = repo / "apunte"
    apunte.mkdir()
    temas = yaml.safe_load((repo / "temas.yaml").read_text(encoding="utf-8"))
    temas["temas"]["condicionales"]["apunte"] = ["2_control.md"]
    (repo / "temas.yaml").write_text(yaml.safe_dump(temas, allow_unicode=True), encoding="utf-8")
    plan = planificar_apunte(repo / "banco", repo / "temas.yaml", apunte)
    bloque = plan.bloques["2_control.md"]
    base = "https://ingcom-unrn.github.io/enunciados-python"
    assert f"({base}/consignas/condicionales/par-o-impar.html)" in bloque
    assert f"({base}/consignas/condicionales/tema-condicionales.html)" in bloque
    assert "[hijitus](https://ingcom-unrn.github.io/hijitus/)" in bloque and ".ripkg" not in bloque
    assert f"({base}/par-o-impar)" in planificar_apunte(repo / "banco", repo / "temas.yaml", apunte, html=False).bloques["2_control.md"]


_CONF = json.loads((Path(__file__).parent / "fixtures" / "conformidad-casos-python.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("h", _CONF["huellas"])
def test_huella_conformidad(h):
    from deckard.core.huella_casos import huella, normalizar
    assert normalizar(h["salida"], h["comparar"]) == h["normalizada"]
    assert huella(h["salida"], h["comparar"]) == h["huella"]


@pytest.mark.parametrize("c", _CONF["casos"], ids=[c["nombre"] for c in _CONF["casos"]])
def test_huella_casos(c):
    from deckard.core.huella_casos import huella
    assert huella(c["esperada"], c["comparar"]) == c["huella"]
