"""`export html`: sitio HTML del banco con themes, sin MyST (páginas, .md, .json, .ripkg y catálogo).

`export myst` (deprecado, oculto): el sitio MyST de antes, hasta terminar la migración del CI.
`export apunte`: los bloques «Ejercicios para practicar» en las páginas del apunte.
`exercise diagramas-plantuml` / `exercise diagramas-dibu`: los SVG pre-generados que usa `export html`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Callable, List, Optional

import typer

from deckard.core.sitio import ARCHIVO_TEMAS, SitioError, construir_sitio, planificar_apunte
from deckard.core.trazabilidad import EJERCICIOS_POR_BLOQUE, actualizar_paginas, quitar_bloque

from deckard.cli._shared import console, export_app
from deckard.cli.agrupacion import exercise_app


@export_app.command("myst", hidden=True)
def exportar_myst(
    banco: Path = typer.Option(Path("banco"), "--banco", help="Directorio raíz del banco."),
    guias: Path = typer.Option(Path("guias"), "--guias", help="Directorio de guías (las specs sin `ejercicios` se saltean)."),
    salida: Path = typer.Option(Path("sitio"), "--salida", "-o", help="Directorio generado; se borra y regenera en cada corrida."),
    temas: Optional[Path] = typer.Option(None, "--temas", help=f"Títulos, unidades y prerrequisitos de los temas (por omisión <banco>/../{ARCHIVO_TEMAS})."),
    myst_yml: Optional[Path] = typer.Option(Path("myst.yml"), "--myst-yml", help="myst.yml cuyo `project.toc` se reescribe; se omite si no existe."),
    sin_soluciones: bool = typer.Option(False, "--sin-soluciones", help="No incluir la solución modelo en las páginas."),
    agrupar_unidades: bool = typer.Option(False, "--agrupar-unidades", help="Agrupar el TOC por unidades en lugar de temas."),
    sin_paquetes: bool = typer.Option(False, "--sin-paquetes", help="No generar los .ripkg ni el catálogo JSON."),
    permitir_invalidos: bool = typer.Option(False, "--permitir-invalidos", help="Terminar bien aunque haya ejercicios inválidos (se omiten del sitio)."),
    apunte: Optional[Path] = typer.Option(None, "--apunte", help="Repositorio del apunte: da los slugs exactos de sus páginas para los enlaces (sitios.apunte de temas.yaml)."),
) -> None:
    """[Deprecado: usar `deckard export html`] Sitio MyST del banco: páginas, guías, TOC, .ripkg y catálogo JSON."""
    print("Aviso: `deckard export myst` está deprecado; usá `deckard export html` (sitio HTML sin MyST). "
          "Se va a retirar cuando termine la migración del CI.", file=sys.stderr)
    ruta_temas = temas if temas is not None else banco.parent / ARCHIVO_TEMAS
    ruta_myst = myst_yml if myst_yml is not None and myst_yml.is_file() else None
    try:
        res = construir_sitio(
            banco=banco,
            salida=salida,
            dir_guias=guias,
            temas=ruta_temas,
            myst_yml=ruta_myst,
            incluir_soluciones=not sin_soluciones,
            agrupar_por_unidad=agrupar_unidades,
            paquetes=not sin_paquetes,
            dir_apunte=apunte,
        )
    except SitioError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    console.print(f"[green]✓ Sitio en {res.salida}:[/green] {res.ejercicios} ejercicios, {len(res.guias)} guías"
                  f" ({res.no_publicados} ejercicios con `publicar: false` quedaron afuera).")
    for g in res.guias:
        if g.faltantes:
            console.print(f"[yellow]  ! guía {g.slug}: ejercicios que no están publicados en el banco: {', '.join(g.faltantes)}[/yellow]")
    for g in res.guias_vacias:
        console.print(f"[yellow]  ! guía {g.slug} sin página: ninguno de sus ejercicios está publicado ({', '.join(g.faltantes)}).[/yellow]")
    if res.catalogo:
        console.print(f"  Paquetes .ripkg: {res.paquetes} · catálogo: {res.catalogo}")
    if res.myst_yml:
        console.print(f"  TOC actualizado en {res.myst_yml}")
    elif myst_yml is not None:
        console.print(f"[dim]  {myst_yml} no existe: no se tocó ningún TOC.[/dim]")

    for eid, error in res.fallidos_pack:
        console.print(f"[red]  ✗ paquete {eid}: {error}[/red]")
    for eid, error in res.paquetes_invalidos:
        console.print(f"[red]  ✗ paquete {eid} no pasó la verificación: {error}[/red]")
    for dir_ej, error in res.invalidos:
        console.print(f"[red]  ✗ {dir_ej}: {error}[/red]")
    if res.catalogo and not res.paquetes_invalidos:
        console.print(f"  [green]✓ {res.paquetes} paquetes verificados (hash, manifiesto y sin pruebas ocultas).[/green]")
    if res.fallidos_pack or res.paquetes_invalidos or (res.invalidos and not permitir_invalidos):
        console.print(f"[red]{len(res.invalidos)} ejercicios inválidos, {len(res.fallidos_pack)} paquetes fallidos y "
                      f"{len(res.paquetes_invalidos)} paquetes que no pasaron la verificación.[/red]")
        raise typer.Exit(code=1)


@export_app.command("apunte")
def exportar_apunte(
    apunte: Path = typer.Argument(..., exists=True, file_okay=False, help="Repositorio del apunte (con su myst.yml)."),
    banco: Path = typer.Option(Path("banco"), "--banco", help="Directorio raíz del banco."),
    temas: Optional[Path] = typer.Option(None, "--temas", help=f"temas.yaml con `apunte` por tema y `sitios` (por omisión <banco>/../{ARCHIVO_TEMAS})."),
    ejercicios: int = typer.Option(EJERCICIOS_POR_BLOQUE, "--ejercicios", min=0, help="Ejercicios destacados por tema en cada bloque."),
    verificar: bool = typer.Option(False, "--verificar", help="No escribir: salir con 1 si algún bloque está desactualizado (para CI)."),
    html: Optional[bool] = typer.Option(None, "--html/--myst", help="Enlazar al sitio de `export html` o al MyST (por omisión, HTML en un banco de Python y MyST en los demás)."),
) -> None:
    """Escribe en las páginas del apunte el bloque «Ejercicios para practicar» de sus temas.

    Las páginas salen del `apunte` de cada tema en temas.yaml; el bloque va entre las marcas
    `% deckard export apunte: inicio` y `…: fin` (se agrega al final la primera vez) y enlaza al
    sitio publicado de enunciados (`sitios.enunciados`). Los bloques de páginas que ya no figuran
    en temas.yaml se quitan.
    """
    ruta_temas = temas if temas is not None else banco.parent / ARCHIVO_TEMAS
    try:
        plan = planificar_apunte(banco, ruta_temas, apunte, ejercicios, html)
    except SitioError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    cambiadas, faltantes = actualizar_paginas(apunte, plan.bloques, escribir=not verificar)
    for ruta in plan.sobrantes:
        archivo = apunte / ruta
        cambiadas.append(ruta)
        if not verificar:
            archivo.write_text(quitar_bloque(archivo.read_text(encoding="utf-8")), encoding="utf-8")
    for ruta in faltantes:
        console.print(f"[red]  ✗ {ruta}: figura en temas.yaml pero no existe en {apunte}[/red]")
    for tema in plan.temas_sin_apunte:
        console.print(f"[yellow]  ! tema {tema}: tiene ejercicios publicados pero ninguna página del apunte en temas.yaml[/yellow]")
    if verificar:
        for ruta in cambiadas:
            console.print(f"[red]  ✗ {ruta}: el bloque de ejercicios está desactualizado[/red]")
        if cambiadas or faltantes:
            console.print("[red]Correr `deckard export apunte` y commitear el apunte.[/red]")
            raise typer.Exit(code=1)
        console.print(f"[green]✓ {len(plan.bloques)} páginas del apunte al día.[/green]")
        return
    console.print(f"[green]✓ {len(plan.bloques)} páginas del apunte con ejercicios ({len(cambiadas)} cambiaron).[/green]")
    if faltantes:
        raise typer.Exit(code=1)


# ---------------------------------------------------------------------------
# export html
# ---------------------------------------------------------------------------

def _explicito(ctx: typer.Context, nombre: str) -> bool:
    """Si la opción se pasó en la línea de comandos (o por variable de entorno), no por omisión."""
    fuente = ctx.get_parameter_source(nombre)
    return fuente is not None and getattr(fuente, "name", "") not in ("DEFAULT", "DEFAULT_MAP")


@export_app.command("html")
def exportar_html(
    ctx: typer.Context,
    banco: Path = typer.Option(Path("banco"), "--banco", help="Directorio raíz del banco."),
    guias: Path = typer.Option(Path("guias"), "--guias", help="Directorio de guías (las specs sin `ejercicios` se saltean)."),
    salida: Path = typer.Option(Path("sitio"), "--salida", "-o", help="Directorio generado; se reemplaza entero sólo si el build termina bien."),
    temas: Optional[Path] = typer.Option(None, "--temas", help=f"Títulos, unidades y prerrequisitos de los temas (por omisión <banco>/../{ARCHIVO_TEMAS})."),
    apunte: Optional[Path] = typer.Option(None, "--apunte", help="Repositorio del apunte (con myst.yml): slugs exactos de sus páginas y validación de las rutas de temas.yaml."),
    theme: str = typer.Option("default", "--theme", help="Theme: nombre (./themes, <banco>/../themes, ~/.config/deckard/themes, built-in) o ruta."),
    base_url: str = typer.Option("", "--base-url", help="Prefijo de las URL publicadas (p. ej. /enunciados para GitHub Pages); vacío: enlaces relativos."),
    sin_soluciones: bool = typer.Option(False, "--sin-soluciones", help="No publicar la solución modelo (ni en el HTML, ni en el .md, ni en el .json)."),
    agrupar_unidades: bool = typer.Option(False, "--agrupar-unidades", help="La portada agrupa los temas por unidad."),
    sin_paquetes: bool = typer.Option(False, "--sin-paquetes", help="No generar los .ripkg (el catálogo JSON se genera igual)."),
    sin_md: bool = typer.Option(False, "--sin-md", help="No publicar el <id>.md de cada ejercicio."),
    permitir_invalidos: bool = typer.Option(False, "--permitir-invalidos", help="Publicar igual con ejercicios inválidos, SVG faltantes o slugs del apunte rotos (quedan como advertencias)."),
    salida_json: bool = typer.Option(False, "--json", help="Resumen en JSON por stdout (sin salida Rich)."),
) -> None:
    """Genera el sitio HTML del banco con un theme: una página por ejercicio, tema y guía, portada con catálogo
    interactivo, grafo temático, .md / .json / .ripkg por ejercicio y paquetes/catalogo.json, listo para GitHub Pages."""
    from deckard.core.sitio_html import OpcionesHtml, ResumenHtml, construir_sitio_html
    from deckard.core.themes import ThemeInvalido, ThemeNoEncontrado, resolver_theme

    # Rutas inexistentes: error de uso (código 2), como los de Typer.
    if not banco.is_dir():
        raise typer.BadParameter(f"no existe el directorio {banco}.", param_hint="--banco")
    if _explicito(ctx, "guias") and not guias.is_dir():
        raise typer.BadParameter(f"no existe el directorio {guias}.", param_hint="--guias")
    if temas is not None and not temas.is_file():
        raise typer.BadParameter(f"no existe el archivo {temas}.", param_hint="--temas")
    if apunte is not None and not (apunte / "myst.yml").is_file():
        raise typer.BadParameter(f"{apunte} no es un directorio con myst.yml.", param_hint="--apunte")
    try:
        resolver_theme(theme, banco)
    except ThemeNoEncontrado as exc:
        raise typer.BadParameter(str(exc), param_hint="--theme") from None

    ruta_temas = temas if temas is not None else banco.parent / ARCHIVO_TEMAS
    opciones = OpcionesHtml(
        banco=banco,
        salida=salida,
        dir_guias=guias if guias.is_dir() else None,
        temas=ruta_temas if ruta_temas.is_file() else None,
        dir_apunte=apunte,
        theme=theme,
        base_url=base_url,
        incluir_soluciones=not sin_soluciones,
        agrupar_unidades=agrupar_unidades,
        paquetes=not sin_paquetes,
        md=not sin_md,
        permitir_invalidos=permitir_invalidos,
    )
    try:
        res = construir_sitio_html(opciones)
    except (SitioError, ThemeInvalido) as exc:
        if salida_json:
            fallo = ResumenHtml(salida=salida, error=str(exc))
            typer.echo(json.dumps(fallo.como_json(), ensure_ascii=False, indent=2))
        else:
            console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    if salida_json:
        typer.echo(json.dumps(res.como_json(), ensure_ascii=False, indent=2))
        raise typer.Exit(code=0 if res.ok else 1)

    if res.publicado:
        console.print(f"[green]✓ Sitio HTML en {res.salida}:[/green] {res.ejercicios} ejercicios, {len(res.guias)} guías"
                      f" ({res.no_publicados} con `publicar: false` quedaron afuera) · theme {theme}"
                      + (f" · base {opciones.base_url}" if base_url else ""))
        if not sin_paquetes:
            console.print(f"  Paquetes .ripkg: {res.paquetes} · catálogo: {res.salida / 'paquetes' / 'catalogo.json'}")
    for g in res.guias:
        if g.faltantes:
            console.print(f"[yellow]  ! guía {g.slug}: ejercicios que no están publicados en el banco: {', '.join(g.faltantes)}[/yellow]")
    for aviso in res.advertencias:
        console.print(f"[yellow]  ! {aviso.mensaje}[/yellow]", markup=False, style="yellow")
    for aviso in res.errores:
        console.print(f"  ✗ {aviso.mensaje}", markup=False, style="red")
    for eid, error in res.fallidos_pack:
        console.print(f"  ✗ paquete {eid}: {error}", markup=False, style="red")
    for eid, error in res.paquetes_invalidos:
        console.print(f"  ✗ paquete {eid} no pasó la verificación: {error}", markup=False, style="red")
    for dir_ej, error in res.invalidos:
        console.print(f"  ✗ {dir_ej}: {error}", markup=False, style="red")
    if not res.publicado:
        console.print(f"[red]No se publicó el sitio ({salida} quedó como estaba): {len(res.invalidos)} ejercicios inválidos, "
                      f"{len(res.errores)} diagramas o páginas del apunte con problemas, {len(res.fallidos_pack)} paquetes "
                      f"fallidos y {len(res.paquetes_invalidos)} que no pasaron la verificación.[/red]")
        raise typer.Exit(code=1)


# ---------------------------------------------------------------------------
# exercise diagramas-plantuml / diagramas-dibu
# ---------------------------------------------------------------------------

def _dirs_ejercicios(banco: Path, eid: Optional[str]) -> List[Path]:
    from deckard.core.bank import ARCHIVO_EJERCICIO, cargar_ejercicio

    dirs: List[Path] = []
    vistos: set[Path] = set()
    for meta in sorted(banco.rglob(ARCHIVO_EJERCICIO)):
        real = meta.parent.resolve()
        if real in vistos:
            continue
        vistos.add(real)
        if eid is not None:
            try:
                if cargar_ejercicio(meta.parent).id != eid and meta.parent.name != eid:
                    continue
            except Exception:
                if meta.parent.name != eid:
                    continue
        dirs.append(meta.parent)
    return dirs


def _textos_ejercicio(dir_ej: Path) -> List[str]:
    from deckard.core.bank import cargar_ejercicio

    try:
        ej = cargar_ejercicio(dir_ej)
        return [ej.enunciado_md, *ej.pistas]
    except Exception:
        archivo = dir_ej / "enunciado.md"
        return [archivo.read_text(encoding="utf-8")] if archivo.is_file() else []


def _generar_diagramas(tipo: str, eid: Optional[str], banco: Path, forzar: bool,
                       renderizar: Callable[[str, Path], Path], programa: str) -> None:
    from deckard.core.diagramas_sitio import DIR_SVGS, RenderDiagramaError, bloques_diagrama

    if not banco.is_dir():
        raise typer.BadParameter(f"no existe el directorio {banco}.", param_hint="--banco")
    import shutil as _shutil
    if _shutil.which(programa) is None:
        console.print(f"[red]No está `{programa}` en el PATH: hace falta para dibujar los diagramas {tipo}.[/red]")
        raise typer.Exit(code=2)
    dirs = _dirs_ejercicios(banco, eid)
    if eid is not None and not dirs:
        console.print(f"[red]No hay ningún ejercicio «{eid}» en {banco}.[/red]")
        raise typer.Exit(code=1)

    nuevos = existentes = 0
    fallidos: List[str] = []
    for dir_ej in dirs:
        for texto in _textos_ejercicio(dir_ej):
            for bloque in bloques_diagrama(texto):
                if bloque.tipo != tipo:
                    continue
                destino = dir_ej / DIR_SVGS / bloque.nombre
                if destino.is_file() and not forzar:
                    existentes += 1
                    continue
                try:
                    renderizar(bloque.fuente, destino)
                    nuevos += 1
                    console.print(f"  ✓ {destino}", markup=False)
                except RenderDiagramaError as exc:
                    if exc.falta_programa:
                        console.print(f"[red]{exc}[/red]")
                        raise typer.Exit(code=2) from exc
                    fallidos.append(f"{destino}: {exc}")
    for fallo in fallidos:
        console.print(f"  ✗ {fallo}", markup=False, style="red")
    console.print(f"[green]✓ {nuevos} SVG {tipo} generados[/green] ({existentes} ya estaban) en {len(dirs)} ejercicios."
                  " Versionalos junto a cada ejercicio (diagramas/).")
    if fallidos:
        raise typer.Exit(code=1)


@exercise_app.command("diagramas-plantuml")
def diagramas_plantuml(
    eid: Optional[str] = typer.Argument(None, metavar="[ID]", help="Ejercicio (id o carpeta); sin él, todo el banco (incluidos los `publicar: false`)."),
    banco: Path = typer.Option(Path("banco"), "--banco", help="Directorio raíz del banco."),
    forzar: bool = typer.Option(False, "--forzar", help="Volver a dibujar aunque el SVG ya exista."),
) -> None:
    """Dibuja con `plantuml -tsvg -pipe` los bloques ```plantuml / ```puml / ```{plantuml} en <ejercicio>/diagramas/plantuml-<hash>.svg.

    `deckard export html` no dibuja nada: usa esos SVG versionados. Sale con 2 si falta `plantuml` y con 1 si falla alguno.
    """
    from deckard.core.diagramas_sitio import renderizar_plantuml_local

    _generar_diagramas("plantuml", eid, banco, forzar, renderizar_plantuml_local, "plantuml")


@exercise_app.command("diagramas-dibu")
def diagramas_dibu(
    eid: Optional[str] = typer.Argument(None, metavar="[ID]", help="Ejercicio (id o carpeta); sin él, todo el banco (incluidos los `publicar: false`)."),
    banco: Path = typer.Option(Path("banco"), "--banco", help="Directorio raíz del banco."),
    forzar: bool = typer.Option(False, "--forzar", help="Volver a dibujar aunque el SVG ya exista."),
) -> None:
    """Dibuja con `dibu render` las directivas ```{dibu} en <ejercicio>/diagramas/dibu-<hash>.svg.

    Los bloques ```estructura los sigue dibujando `alucard diagramas-md` (o `dibu sync-md`). Sale con 2 si falta
    `dibu` y con 1 si falla alguno.
    """
    from deckard.core.diagramas_sitio import renderizar_dibu_local

    _generar_diagramas("dibu", eid, banco, forzar, renderizar_dibu_local, "dibu")


@exercise_app.command("diagrama-clases")
def diagrama_clases_cmd(
    eid: Optional[str] = typer.Argument(None, metavar="[ID]", help="Ejercicio (id o carpeta); sin él, todos los Java del banco."),
    banco: Path = typer.Option(Path("banco"), "--banco", help="Directorio raíz del banco."),
    escribir: bool = typer.Option(False, "--escribir", help="Agregar (o actualizar) el diagrama en cada enunciado.md."),
    svg: bool = typer.Option(False, "--svg", help="Con --escribir, dibujar también su SVG (plantuml) y borrar el del diagrama anterior."),
    salida_json: bool = typer.Option(False, "--json", help="Resultado en JSON."),
) -> None:
    """Diagrama de clases PlantUML de los ejercicios Java: desde el código (starter y lo que pide la consigna,
    sólo la API pública) o desde el «Modelo del dominio» de los anexos de TPI.

    Sin --escribir sólo informa. El bloque lleva `:name: diagrama-clases`, así que volver a correrlo lo actualiza.
    """
    from deckard.core.bank import cargar_ejercicio
    from deckard.core.diagramas_clases import diagrama_clases, insertar_diagrama, tiene_diagrama
    from deckard.core.diagramas_sitio import (
        DIR_SVGS,
        RenderDiagramaError,
        bloques_diagrama,
        renderizar_plantuml_local,
    )

    if not banco.is_dir():
        raise typer.BadParameter(f"no existe el directorio {banco}.", param_hint="--banco")
    dirs = _dirs_ejercicios(banco, eid)
    if eid is not None and not dirs:
        console.print(f"[red]No hay ningún ejercicio «{eid}» en {banco}.[/red]")
        raise typer.Exit(code=1)
    informe: List[dict] = []
    fallidos: List[str] = []
    for dir_ej in dirs:
        try:
            ej = cargar_ejercicio(dir_ej)
        except Exception:
            continue
        if not ej.es_java:
            continue
        rel = dir_ej.relative_to(banco).as_posix()
        d = diagrama_clases(ej)
        archivo = dir_ej / "enunciado.md"
        previo = archivo.read_text(encoding="utf-8") if archivo.is_file() else ""
        estado = "sin-diagrama" if d is None else ("igual" if d and previo and insertar_diagrama(previo, d) == previo else
                                                   ("actualizar" if tiene_diagrama(previo) else "agregar"))
        entrada = {"ejercicio": ej.id, "ruta": rel, "estado": estado, "origen": d.origen if d else None, "tipos": d.tipos if d else 0}
        if d is not None and escribir and estado in ("agregar", "actualizar"):
            nuevo = insertar_diagrama(previo, d)
            viejos = {b.nombre for b in bloques_diagrama(previo) if b.tipo == "plantuml"} - {
                b.nombre for b in bloques_diagrama(nuevo) if b.tipo == "plantuml"}
            archivo.write_text(nuevo, encoding="utf-8")
            if svg:
                for nombre in viejos:
                    (dir_ej / DIR_SVGS / nombre).unlink(missing_ok=True)
                actual = next(b for b in bloques_diagrama(nuevo) if b.tipo == "plantuml" and b.opciones.get("name") == "diagrama-clases")
                try:
                    renderizar_plantuml_local(actual.fuente, dir_ej / DIR_SVGS / actual.nombre)
                    entrada["svg"] = f"{DIR_SVGS}/{actual.nombre}"
                except RenderDiagramaError as exc:
                    if exc.falta_programa:
                        console.print(f"[red]{exc}[/red]")
                        raise typer.Exit(code=2) from exc
                    fallidos.append(f"{rel}: {exc}")
        informe.append(entrada)

    if salida_json:
        typer.echo(json.dumps({"schema_version": 1, "ok": not fallidos, "ejercicios": informe, "fallidos": fallidos},
                              ensure_ascii=False, indent=2))
    else:
        from collections import Counter

        conteo = Counter(e["estado"] for e in informe)
        origen = Counter(e["origen"] for e in informe if e["origen"])
        accion = "escritos" if escribir else "a escribir (con --escribir)"
        console.print(f"[green]✓ {len(informe)} ejercicios Java:[/green] {conteo['agregar']} diagramas nuevos y "
                      f"{conteo['actualizar']} actualizados {accion}, {conteo['igual']} al día, {conteo['sin-diagrama']} sin diagrama "
                      f"(una clase utilitaria o sin código) · desde el código: {origen['codigo']}, desde el dominio: {origen['dominio']}",
                      highlight=False)
        for f in fallidos:
            console.print(f"  ✗ {f}", markup=False, style="red")
    if fallidos:
        raise typer.Exit(code=1)
