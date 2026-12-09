"""Mejoras QoL (grupo A): to-md, from-md, export-web, export-anki, rubric, select-prereqs.

init-tests, sanitizers, acsl-tests e init-io-files pasaron a deckard-c (ver `agrupacion.MOVIDOS_A_DECKARD_C`).
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from rich.table import Table
import typer

from deckard.core.models import Ejercicio
from deckard.core.bank import (
    buscar_ejercicios,
    cargar_ejercicio,
    listar_ejercicios,
)
from deckard.core.guides import resolver_ruta_guia

from deckard.cli._shared import (
    app,
    console,
    _ejercicios_de_guia,
    _resolver_dir_ejercicio,
)

# ---------------------------------------------------------------------------
# Mejoras QoL: to-md, from-md, export-web, anki, rubric, select-prereqs
# ---------------------------------------------------------------------------



@app.command("to-md")
def cmd_to_md(
    ejercicio_id: str = typer.Argument(..., help="ID del ejercicio o ruta."),
    salida: Optional[Path] = typer.Option(None, "--salida", "-o", help="Ruta de salida del archivo .md interactivo."),
    banco: Path = typer.Option(Path("banco"), "--banco", "-b", help="Directorio raíz del banco."),
) -> None:
    """Convierte un ejercicio estructurado en un único Markdown interactivo con YAML frontmatter."""
    from deckard.core.markdown_sync import exportar_ejercicio_md_interactivo
    dir_ej = _resolver_dir_ejercicio(ejercicio_id, banco)
    out = exportar_ejercicio_md_interactivo(dir_ej, salida)
    console.print(f"[bold green]✓ Ejercicio exportado a Markdown interactivo:[/bold green] [cyan]{out}[/cyan]")


@app.command("from-md")
def cmd_from_md(
    archivo_md: Path = typer.Argument(..., help="Ruta al archivo Markdown interactivo con frontmatter."),
    destino: Path = typer.Option(Path("banco"), "--destino", "-d", help="Directorio destino del banco."),
    force: bool = typer.Option(False, "--force", help="Sobrescribir directorio si ya existe."),
) -> None:
    """Importa un Markdown interactivo y reconstruye la estructura canónica de Deckard."""
    from deckard.core.markdown_sync import importar_ejercicio_desde_md
    if not archivo_md.is_file():
        console.print(f"[bold red]Archivo Markdown inexistente:[/bold red] {archivo_md}")
        raise typer.Exit(code=1)
    res = importar_ejercicio_desde_md(archivo_md, destino, sobrescribir=force)
    console.print(f"[bold green]✓ Ejercicio importado exitosamente en:[/bold green] [cyan]{res}[/cyan]")


@app.command("export-web")
def cmd_export_web(
    target: str = typer.Argument(..., help="ID de ejercicio, 'all' o ruta a archivo de guía YAML."),
    salida: Path = typer.Option(Path("dist/web"), "--salida", "-o", help="Directorio destino del sitio web."),
    banco: Path = typer.Option(Path("banco"), "--banco", "-b", help="Directorio raíz del banco."),
    myst: bool = typer.Option(False, "--myst", help="Generar formato MyST Markdown en lugar de HTML."),
) -> None:
    """Genera páginas Web estáticas o MyST Markdown con soluciones desplegables."""
    from deckard.core.web_export import exportar_web_estatica

    ejercicios: List[Ejercicio] = []
    titulo = "Guía de Ejercicios Prácticos"

    p_guia = resolver_ruta_guia(Path(target)) if Path(target).exists() or target.endswith(".yaml") else None
    if p_guia and p_guia.is_file():
        datos_guia, ejercicios = _ejercicios_de_guia(p_guia, banco)
        titulo = datos_guia.get("nombre") or p_guia.stem
    elif target.lower() == "all":
        ejercicios = listar_ejercicios(banco)
    else:
        dir_ej = _resolver_dir_ejercicio(target, banco)
        ejercicios = [cargar_ejercicio(dir_ej)]
        titulo = ejercicios[0].titulo

    if not ejercicios:
        console.print("[bold red]No se encontraron ejercicios para exportar a web.[/bold red]")
        raise typer.Exit(code=1)

    res = exportar_web_estatica(ejercicios, salida, titulo_guia=titulo, formato_myst=myst)
    fmt = "MyST Markdown" if myst else "HTML Estático"
    console.print(f"[bold green]✓ Sitio ({fmt}) generado en:[/bold green] [cyan]{res}[/cyan]")


@app.command("export-anki")
@app.command("anki")
def cmd_export_anki(
    target: str = typer.Argument(..., help="ID de ejercicio, 'all' o ruta a guía YAML."),
    salida: Path = typer.Option(Path("dist/flashcards.tsv"), "--salida", "-o", help="Ruta de exportación TSV."),
    banco: Path = typer.Option(Path("banco"), "--banco", "-b", help="Directorio raíz del banco."),
) -> None:
    """Exporta ejercicios y firmas a tarjetas mnemotécnicas Anki / Flashcards en formato TSV."""
    from deckard.core.anki import exportar_mazo_anki_tsv

    ejercicios = []
    p_guia = resolver_ruta_guia(Path(target)) if Path(target).exists() or target.endswith(".yaml") else None
    if p_guia and p_guia.is_file():
        ejercicios = _ejercicios_de_guia(p_guia, banco)[1]
    elif target.lower() == "all":
        ejercicios = listar_ejercicios(banco)
    else:
        dir_ej = _resolver_dir_ejercicio(target, banco)
        ejercicios = [cargar_ejercicio(dir_ej)]

    if not ejercicios:
        console.print("[bold red]No se encontraron ejercicios para generar flashcards Anki.[/bold red]")
        raise typer.Exit(code=1)

    n_cards = exportar_mazo_anki_tsv(ejercicios, salida)
    console.print(f"[bold green]✓ Se exportaron {n_cards} flashcards Anki en:[/bold green] [cyan]{salida}[/cyan]")


@app.command("rubric")
def cmd_rubric(
    target: str = typer.Argument(..., help="ID de ejercicio o ruta a guía YAML."),
    salida_md: Optional[Path] = typer.Option(None, "--md", help="Ruta para exportar rúbrica en Markdown."),
    salida_dredd: Optional[Path] = typer.Option(None, "--dredd", help="Ruta para exportar configuración JSON para Dredd."),
    pesos: Optional[str] = typer.Option(None, "--pesos", help="Ponderaciones clave=valor separadas por coma."),
    banco: Path = typer.Option(Path("banco"), "--banco", "-b", help="Directorio raíz del banco."),
    eval_results: Optional[Path] = typer.Option(None, "--eval-results", exists=True, help="Resultados de dredd (directorio del curso, de un estudiante o un rNi/ con hallazgos.json y auditoria.json): calcula la nota 0–10 de cada estudiante."),
    salida_notas: Path = typer.Option(Path("calificaciones"), "--salida", "-o", help="Con --eval-results: directorio para calificaciones.csv (Moodle) y devoluciones/<alumno>.md."),
) -> None:
    """Calibra pesos de evaluación y genera especificaciones de rúbricas para Dredd y Markdown.

    Con `--eval-results`, además, califica: aplica la rúbrica a lo que evaluó dredd (la última
    revisión de cada estudiante) y escribe `calificaciones.csv` para importar en Moodle y una
    devolución en Markdown por estudiante.
    """
    from deckard.core.rubric import calibrar_pesos_rubrica, generar_rubrica_markdown, exportar_rubrica_dredd_json

    pesos_dict = None
    if pesos:
        pesos_dict = {}
        for token in pesos.split(","):
            if "=" in token:
                k, v = token.split("=", 1)
                try:
                    pesos_dict[k.strip()] = float(v.strip())
                except ValueError:
                    pass

    ejercicios = []
    p_guia = resolver_ruta_guia(Path(target)) if Path(target).exists() or target.endswith(".yaml") else None
    if p_guia and p_guia.is_file():
        ejercicios = _ejercicios_de_guia(p_guia, banco)[1]
    else:
        dir_ej = _resolver_dir_ejercicio(target, banco)
        ejercicios = [cargar_ejercicio(dir_ej)]

    if not ejercicios:
        console.print("[bold red]No se encontraron ejercicios.[/bold red]")
        raise typer.Exit(code=1)

    # La rúbrica propia del ejercicio, salvo que se indiquen pesos; con una guía, la de la cátedra.
    propia = ejercicios[0].pesos_rubrica if len(ejercicios) == 1 else None
    pesos_cal = calibrar_pesos_rubrica(pesos_dict or propia)
    tabla = Table(title=f"Rúbrica Calibrada ({ejercicios[0].id if len(ejercicios) == 1 else 'Guía'})")
    tabla.add_column("Criterio", style="bold")
    tabla.add_column("Ponderación", justify="right", style="cyan")
    for crit, p in pesos_cal.items():
        tabla.add_row(crit.replace("_", " ").capitalize(), f"{p}%")
    console.print(tabla)

    if salida_md:
        md_text = "\n\n---\n\n".join(generar_rubrica_markdown(ej, pesos=pesos_cal) for ej in ejercicios)
        salida_md.parent.mkdir(parents=True, exist_ok=True)
        salida_md.write_text(md_text, encoding="utf-8")
        console.print(f"[bold green]✓ Rúbrica Markdown guardada en:[/bold green] [cyan]{salida_md}[/cyan]")

    if salida_dredd:
        exportar_rubrica_dredd_json(ejercicios, salida_dredd, pesos=pesos_cal)
        console.print(f"[bold green]✓ Configuración Dredd exportada en:[/bold green] [cyan]{salida_dredd}[/cyan]")

    if eval_results is not None:
        _calificar(eval_results, pesos_cal, salida_notas, ejercicios[0].titulo if len(ejercicios) == 1 else target)


def _calificar(eval_results: Path, pesos: dict, salida: Path, titulo: str) -> None:
    from deckard.core.calificacion import calificar, escribir_calificaciones, leer_resultados

    revisiones = leer_resultados(eval_results)
    if not revisiones:
        console.print(f"[bold red]No hay resultados de dredd en {eval_results}[/bold red] "
                      "(rNi/hallazgos.json y auditoria.json): corré antes «dredd eval».")
        raise typer.Exit(code=1)
    calificaciones = [calificar(r, pesos) for r in revisiones]
    csv_path, devoluciones = escribir_calificaciones(calificaciones, salida, titulo)
    tabla = Table(title=f"Calificaciones ({len(calificaciones)} estudiantes)")
    for columna in ("Estudiante", "Revisión", "Nota", "Observación"):
        tabla.add_column(columna)
    for c in calificaciones:
        nota = f"{c.nota:.2f}" + (" *" if c.provisoria else "")
        tabla.add_row(c.alumno, c.revision, nota, c.motivo or "")
    console.print(tabla)
    if any(c.provisoria for c in calificaciones):
        console.print("[yellow]* Nota provisoria: hay criterios sin evidencia automática o evaluaciones sin terminar.[/yellow]")
    console.print(f"[bold green]✓ Calificaciones:[/bold green] [cyan]{csv_path}[/cyan] · "
                  f"devoluciones en [cyan]{devoluciones}[/cyan]")
    console.print("Para importarlas en la tarea de Moodle: [bold]dredd moodle paquete --planilla <hoja de la tarea>[/bold]")


@app.command("select-prereqs")
def cmd_select_prereqs(
    temas: str = typer.Argument(..., help="Temas dominados separados por coma (ej: 'variables,control_flujo,arreglos')."),
    banco: Path = typer.Option(Path("banco"), "--banco", "-b", help="Directorio raíz del banco."),
    bloom_max: Optional[int] = typer.Option(None, "--bloom-max", help="Nivel máximo de Bloom."),
    topologico: bool = typer.Option(False, "--topologico", help="Listar en orden topológico estricto."),
) -> None:
    """Selecciona y filtra ejercicios del banco cuyos prerrequisitos temáticos estén satisfechos."""
    from deckard.core.deps import build_dependency_graph, ordenar_topologicamente, seleccionar_por_prerrequisitos
    todos = buscar_ejercicios(banco, recursivo=True)
    if not todos:
        console.print("[yellow]No se encontraron ejercicios en el banco.[/yellow]")
        return

    temas_list = [t.strip() for t in temas.split(",") if t.strip()]
    candidatos = seleccionar_por_prerrequisitos(todos, temas_conocidos=temas_list, max_bloom=bloom_max)

    if topologico and candidatos:
        cand_map = {ej.id: ej for ej in candidatos}
        cand_tuples = [(Path(), ej) for ej in candidatos]
        graph = build_dependency_graph(cand_tuples)
        orden = ordenar_topologicamente(graph)
        candidatos = [cand_map[oid] for oid in orden if oid in cand_map]

    tabla = Table(title=f"Ejercicios Habilitados por Prerrequisitos (Temas: {', '.join(temas_list)})")
    tabla.add_column("ID", style="bold")
    tabla.add_column("Título")
    tabla.add_column("Tema", style="cyan")
    tabla.add_column("Bloom", justify="center")
    tabla.add_column("Minutos", justify="right")

    for ej in candidatos:
        tabla.add_row(ej.id, ej.titulo, ej.tema, str(int(ej.bloom)), f"{ej.minutos_estimados} min")

    console.print(tabla)
    console.print(f"[bold green]Total elegibles:[/bold green] {len(candidatos)} ejercicios.")




