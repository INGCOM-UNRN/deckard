"""Pruebas del conversor Markdown + directivas MyST → HTML de `deckard export html`."""

import pytest

from deckard.core.markdown_html import (
    DIRECTIVAS,
    ResultadoMarkdownHtml,
    renderizar_markdown_html,
    separar_opciones,
)


def html(texto: str, **kw) -> str:
    return renderizar_markdown_html(texto, **kw).html


def test_devuelve_resultado_con_banderas():
    res = renderizar_markdown_html("Hola **mundo**.")
    assert isinstance(res, ResultadoMarkdownHtml)
    assert res.html == "<p>Hola <strong>mundo</strong>.</p>\n"
    assert not res.tiene_mermaid and not res.tiene_math


def test_html_crudo_se_escapa():
    salida = html("Incluir #include <stdio.h> y <script>alert(1)</script>.")
    assert "&lt;stdio.h&gt;" in salida
    assert "<script>" not in salida


def test_tablas_gfm():
    salida = html("| a | b |\n|---|---|\n| 1 | 2 |\n")
    assert "<table>" in salida and "<td>1</td>" in salida


def test_math_solo_con_tokens_validos():
    res = renderizar_markdown_html("Cuesta $5 y $10 en total.")
    assert not res.tiene_math
    res = renderizar_markdown_html("Es $O(n^2)$.\n\n$$\nx = 1\n$$\n")
    assert res.tiene_math
    assert '<span class="math">\\(O(n^2)\\)</span>' in res.html
    assert '<div class="math">\\[x = 1\\]</div>' in res.html


def test_mermaid_fence_y_directiva():
    res = renderizar_markdown_html("```mermaid\ngraph TD; A-->B\n```\n")
    assert res.tiene_mermaid
    assert '<pre class="mermaid">graph TD; A--&gt;B\n</pre>' in res.html
    assert renderizar_markdown_html(":::{mermaid}\ngraph LR; X\n:::\n").tiene_mermaid


def test_codigo_con_pygments():
    salida = html("```c\nint main(void) { return 0; }\n```\n")
    assert salida.startswith('<div class="highlight"><pre>')
    assert '<span class="kt">int</span>' in salida


@pytest.mark.parametrize("valla", [":::{note}", "::: {note}", "```{note}"])
def test_sintaxis_de_vallas(valla):
    cierre = "```" if valla.startswith("`") else ":::"
    salida = html(f"{valla}\nCuidado.\n{cierre}\n")
    assert '<aside class="admonition note">' in salida
    assert "Cuidado." in salida


@pytest.mark.parametrize("nombre", ["hint", "tip", "note", "warning", "danger", "important", "seealso"])
def test_admonitions(nombre):
    salida = html(f":::{{{nombre}}}\nTexto\n:::\n")
    assert f'<aside class="admonition {nombre}">' in salida


def test_admonition_con_titulo_y_clase():
    salida = html("::: {admonition} 📦 Paquete\n:class: tip\nCuerpo\n:::\n")
    assert '<aside class="admonition admonition tip">' in salida
    assert '<p class="admonition-title">📦 Paquete</p>' in salida


def test_dropdown_open_y_titulo_por_omision():
    salida = html(":::{dropdown}\n:open:\nadentro\n:::\n")
    assert '<details class="dropdown" open><summary>Detalles</summary>' in salida
    salida = html(":::{dropdown} Ver más\nadentro\n:::\n")
    assert "<summary>Ver más</summary>" in salida and " open" not in salida


def test_solution_y_exercise():
    salida = html(":::{exercise} roles\n:label: roles\nConsigna\n:::\n\n:::{solution} roles\n:class: dropdown\nRespuesta\n:::\n")
    assert '<section class="exercise" id="roles">' in salida
    assert '<details class="solution"><summary>Solución</summary>' in salida


def test_anidamiento_dropdown_con_hint():
    salida = html("::::{dropdown} Afuera\n:::{hint}\nadentro\n:::\n::::\n")
    assert salida.index("<details") < salida.index('<aside class="admonition hint">') < salida.index("</details>")


def test_tab_set_y_tab_items():
    salida = html("````{tab-set}\n```{tab-item} Pista 1\nuno\n```\n```{tab-item} Pista 2\ndos\n```\n````\n")
    assert '<div class="tab-set">' in salida
    assert 'role="tab"' in salida and 'aria-selected="true"' in salida and 'aria-selected="false"' in salida
    assert salida.count('role="tabpanel"') == 2
    assert salida.count(" hidden>") == 1


def test_code_block_con_linenos_y_caption():
    salida = html("```{code-block} c\n:linenos:\n:caption: Ejemplo\nint x;\n```\n")
    assert '<span class="linenos">1</span>' in salida
    assert "<figcaption>Ejemplo</figcaption>" in salida
    assert '<div class="highlight"><pre>' in salida


def test_las_14_directivas_estan_soportadas():
    assert len(DIRECTIVAS) == 14
    for nombre in DIRECTIVAS:
        assert "directive-" not in html(f":::{{{nombre}}}\nx\n:::\n"), nombre


def test_rol_doc():
    salida = html("Ver {doc}`otra` y {doc}`La guía <../guias/g1.md>`.", resolver_enlace=lambda h: h.replace(".md", ".html"))
    assert '<a href="otra.html">Otra</a>' in salida
    assert '<a href="../guias/g1.html">La guía</a>' in salida


def test_resolvedores_de_enlaces_e_imagenes():
    salida = html("[x](a.md) ![d](img.png)", resolver_enlace=lambda h: "E:" + h, resolver_imagen=lambda s: "I:" + s)
    assert 'href="E:a.md"' in salida and 'src="I:img.png"' in salida


def test_titulos_con_ancla():
    assert '<h2 id="1-claridad-y-expresividad">' in html("## 1. Claridad y expresividad\n")


def test_separar_opciones():
    opciones, cuerpo = separar_opciones(":class: tip\n:open:\n\ncuerpo\n")
    assert opciones == {"class": "tip", "open": ""}
    assert cuerpo == "cuerpo\n"
