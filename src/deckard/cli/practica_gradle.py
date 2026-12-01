"""`deckard practica`: prácticas Java como proyectos Gradle (un subproyecto por ejercicio del banco).

Ver docs/deckard-java.md. Las prácticas de C sobre plantilla-TP son `deckard guide practica`.
Todos los comandos tienen `--json` (`schema_version: 1`, `ok`, `error`, …) y salen con 0, 1 (conflictos,
ejercicios inválidos, pruebas que fallan) o 2 (uso).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

import typer

from deckard.cli._shared import app, console

practica_app = typer.Typer(
    name="practica",
    help="Prácticas Java como proyectos Gradle: crear, sumar ejercicios del banco, sincronizar y verificar.",
    no_args_is_help=True,
)
app.add_typer(practica_app, name="practica")


def _salir(res, salida_json: bool, titulo: str) -> None:
    if salida_json:
        typer.echo(json.dumps(res.como_json(), ensure_ascii=False, indent=2))
    else:
        if res.agregados:
            console.print(f"[green]✓ {titulo}:[/green] {', '.join(res.agregados)}", highlight=False)
        elif res.quitados:
            console.print(f"[green]✓ {titulo}:[/green] {', '.join(res.quitados)}", highlight=False)
        else:
            console.print(f"[green]✓ {titulo}[/green]", highlight=False)
        console.print(f"  {len(res.creados)} creados · {len(res.actualizados)} actualizados · {len(res.borrados)} borrados"
                      f" · {len(res.ejercicios)} ejercicio(s) en la práctica", highlight=False)
        for aviso in res.avisos:
            console.print(f"  ! {aviso}", markup=False, style="yellow")
        for rel in res.conflictos:
            console.print(f"  ✗ conflicto: {rel} (modificado en la práctica; lo del banco quedó en {rel}.banco)",
                          markup=False, style="red")
    if not res.ok:
        raise typer.Exit(code=1)


def _error(exc: Exception, destino: Path, salida_json: bool) -> None:
    from deckard.core.practica_gradle import ResultadoPractica

    if salida_json:
        typer.echo(json.dumps(ResultadoPractica(destino=destino, error=str(exc)).como_json(), ensure_ascii=False, indent=2))
    else:
        console.print(f"[red]{exc}[/red]")
    raise typer.Exit(code=1)


def _validar_banco(banco: Path) -> None:
    if not banco.is_dir():
        raise typer.BadParameter(f"no existe el directorio {banco}.", param_hint="--banco")


@practica_app.command("nueva")
def cmd_nueva(
    destino: Path = typer.Argument(..., help="Directorio de la práctica (un repositorio por práctica)."),
    banco: Path = typer.Option(Path("banco"), "--banco", help="Banco de ejercicios."),
    nombre: Optional[str] = typer.Option(None, "--nombre", help="rootProject.name (por omisión, el del directorio)."),
    jdk: int = typer.Option(21, "--jdk", min=8, help="Versión de Java (`options.release`)."),
    catedra: List[str] = typer.Option([], "--catedra", help="Librería de cátedra: directorio (subproyecto :catedra) o grupo:artefacto:versión. Repetible."),
    plantilla: Optional[Path] = typer.Option(None, "--plantilla", help="Plantilla de repositorio: sus archivos se copian a la raíz (lo común que no amerita librería)."),
    guia: Optional[Path] = typer.Option(None, "--guia", help="Sumar ya los ejercicios de esta guía."),
    ejercicio: List[str] = typer.Option([], "--ejercicio", "-e", help="Sumar ya estos ejercicios. Repetible."),
    con_soluciones: bool = typer.Option(False, "--con-soluciones", help="Variante docente: con la solución de la cátedra."),
    copiar_base: bool = typer.Option(False, "--copiar-base", help="Copiar las fuentes de los trabajos de base en vez de depender de su subproyecto."),
    salida_json: bool = typer.Option(False, "--json", help="Resultado en JSON."),
) -> None:
    """Crea una práctica Gradle (vacía, o con los ejercicios de --guia / --ejercicio y su cadena de base)."""
    from deckard.core.practica_gradle import PracticaError, agregar_ejercicios, ids_de_guia, nueva_practica

    _validar_banco(banco)
    if plantilla is not None and not plantilla.is_dir():
        raise typer.BadParameter(f"no existe el directorio {plantilla}.", param_hint="--plantilla")
    try:
        res = nueva_practica(destino, banco, nombre=nombre, jdk=jdk, catedra=catedra, plantilla=plantilla,
                             con_soluciones=con_soluciones, copiar_base=copiar_base)
        ids = (ids_de_guia(guia) if guia else []) + list(ejercicio)
        if ids:
            sumado = agregar_ejercicios(destino, ids, banco)
            sumado.creados = res.creados + sumado.creados
            res = sumado
    except PracticaError as exc:
        _error(exc, destino, salida_json)
        return
    _salir(res, salida_json, f"Práctica creada en {destino}")


@practica_app.command("agregar")
def cmd_agregar(
    destino: Path = typer.Argument(..., help="Directorio de la práctica."),
    ejercicios: List[str] = typer.Argument(None, metavar="[ID]...", help="Ejercicios del banco."),
    banco: Optional[Path] = typer.Option(None, "--banco", help="Banco (por omisión, el registrado en la práctica)."),
    guia: Optional[Path] = typer.Option(None, "--guia", help="Sumar todos los ejercicios de esta guía."),
    sin_base: bool = typer.Option(False, "--sin-base", help="No traer los trabajos de base de sus relaciones (amplia, reutiliza, requiere)."),
    salida_json: bool = typer.Option(False, "--json", help="Resultado en JSON."),
) -> None:
    """Suma ejercicios (y la cadena de trabajos de base de sus `relaciones`) como subproyectos."""
    from deckard.core.practica_gradle import PracticaError, agregar_ejercicios, ids_de_guia

    if banco is not None:
        _validar_banco(banco)
    try:
        ids = (ids_de_guia(guia) if guia else []) + list(ejercicios or [])
        if not ids:
            raise typer.BadParameter("indicá ejercicios o --guia.", param_hint="[ID]...")
        res = agregar_ejercicios(destino, ids, banco, sin_base=sin_base)
    except PracticaError as exc:
        _error(exc, destino, salida_json)
        return
    _salir(res, salida_json, "Ejercicios agregados")


@practica_app.command("quitar")
def cmd_quitar(
    destino: Path = typer.Argument(..., help="Directorio de la práctica."),
    ejercicio: str = typer.Argument(..., metavar="ID"),
    banco: Optional[Path] = typer.Option(None, "--banco", help="Banco (por omisión, el registrado)."),
    salida_json: bool = typer.Option(False, "--json", help="Resultado en JSON."),
) -> None:
    """Saca un subproyecto (no si otro ejercicio de la práctica lo amplía o lo reutiliza)."""
    from deckard.core.practica_gradle import PracticaError, quitar_ejercicio

    try:
        res = quitar_ejercicio(destino, ejercicio, banco)
    except PracticaError as exc:
        _error(exc, destino, salida_json)
        return
    _salir(res, salida_json, "Ejercicio quitado")


@practica_app.command("sincronizar")
def cmd_sincronizar(
    destino: Path = typer.Argument(..., help="Directorio de la práctica."),
    banco: Optional[Path] = typer.Option(None, "--banco", help="Banco (por omisión, el registrado)."),
    forzar: bool = typer.Option(False, "--forzar", help="Pisar también lo modificado en la práctica."),
    salida_json: bool = typer.Option(False, "--json", help="Resultado en JSON."),
) -> None:
    """Regenera desde el banco sin pisar lo modificado: si cambió de los dos lados, deja <archivo>.banco y sale con 1."""
    from deckard.core.practica_gradle import PracticaError, sincronizar

    try:
        res = sincronizar(destino, banco, forzar=forzar)
    except PracticaError as exc:
        _error(exc, destino, salida_json)
        return
    _salir(res, salida_json, "Práctica sincronizada")


@practica_app.command("estado")
def cmd_estado(
    destino: Path = typer.Argument(..., help="Directorio de la práctica."),
    banco: Optional[Path] = typer.Option(None, "--banco", help="Banco (por omisión, el registrado)."),
    salida_json: bool = typer.Option(False, "--json", help="Resultado en JSON."),
) -> None:
    """Qué ejercicios hay, de qué commit del banco, qué se modificó en la práctica y qué cambió en el banco."""
    from deckard.core.practica_gradle import PracticaError, estado_practica

    try:
        datos = estado_practica(destino, banco)
    except PracticaError as exc:
        _error(exc, destino, salida_json)
        return
    if salida_json:
        typer.echo(json.dumps(datos, ensure_ascii=False, indent=2))
        return
    p = datos["practica"]
    console.print(f"[bold]{p['nombre']}[/bold] · banco {p['banco']} @ {p.get('commit_banco') or '?'}"
                  f" (actual: {datos['commit_banco_actual'] or '?'})", highlight=False)
    for eid, info in datos["ejercicios"].items():
        marca = "" if info["en_banco"] else " [red](ya no está en el banco)[/red]"
        base = f" — base de {', '.join(info.get('traido_por') or [])}" if info.get("motivo") == "base" else ""
        console.print(f"  • {eid}{base}{marca}", highlight=False)
    for clave, titulo in (("modificados_en_practica", "modificados en la práctica"), ("cambiados_en_banco", "cambiados en el banco"),
                          ("nuevos_en_banco", "nuevos en el banco"), ("conflictos_pendientes", "con conflicto (.banco)")):
        if datos[clave]:
            console.print(f"  {len(datos[clave])} {titulo}: " + ", ".join(datos[clave][:8]) + (" …" if len(datos[clave]) > 8 else ""),
                          markup=False)


@practica_app.command("verificar")
def cmd_verificar(
    destino: Path = typer.Argument(..., help="Directorio de la práctica."),
    ejercicios: List[str] = typer.Argument(None, metavar="[ID]...", help="Subproyectos (por omisión, todos)."),
    salida_json: bool = typer.Option(False, "--json", help="Resultado en JSON."),
) -> None:
    """`gradle test` de la práctica (o de los subproyectos pedidos), con el resultado de cada ejercicio."""
    from deckard.core.java import HerramientaFaltante
    from deckard.core.practica_gradle import PracticaError, verificar_practica

    try:
        res = verificar_practica(destino, ejercicios or [])
    except (PracticaError, HerramientaFaltante) as exc:
        _error(exc, destino, salida_json)
        return
    if salida_json:
        typer.echo(json.dumps(res.como_json(), ensure_ascii=False, indent=2))
    else:
        for eid, v in res.por_ejercicio.items():
            estilo = "green" if v["fallidos"] == 0 and v["total"] else "red"
            console.print(f"  {eid}: {v['exitosos']}/{v['total'] - v['omitidos']} pruebas", style=estilo, highlight=False)
        console.print(("[green]✓ " if res.ok else "[red]✗ ") + res.detalle + ("[/green]" if res.ok else "[/red]"), highlight=False)
    if not res.ok:
        raise typer.Exit(code=1)
