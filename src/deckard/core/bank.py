from __future__ import annotations

import fnmatch
from functools import lru_cache
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml
from pydantic import ValidationError

from deckard.core.models import Ejercicio, GuiaSpec, NivelBloom, Seleccion

ARCHIVO_EJERCICIO = "ejercicio.yaml"

# Árboles de archivos de un ejercicio multiarchivo (Java): la solución de la cátedra, el código que
# recibe el alumno y las suites de prueba. Se leen sólo los archivos de texto chicos.
DIR_SOLUCION = "solucion"
DIR_STARTER = "starter"
DIR_TESTS = "tests"
# Ejercicios Python: un archivo de solución y uno de código inicial, en la carpeta del ejercicio.
ARCHIVO_SOLUCION_PY = "solucion.py"
ARCHIVO_STARTER_PY = "starter.py"
ARCHIVO_EXPLICACION = "explicacion.md"
MAX_BYTES_ARCHIVO = 512 * 1024
_IGNORADOS = {".git", ".gradle", "build", "target", "out", ".idea", "__pycache__"}


def leer_arbol(raiz: Path, extensiones: Optional[Tuple[str, ...]] = None) -> Dict[str, str]:
    """`{ruta relativa POSIX: texto}` de los archivos de texto bajo `raiz` (opcionalmente filtrados por extensión)."""
    if not raiz.is_dir():
        return {}
    archivos: Dict[str, str] = {}
    for f in sorted(raiz.rglob("*")):
        rel = f.relative_to(raiz)
        if not f.is_file() or any(p in _IGNORADOS for p in rel.parts[:-1]):
            continue
        if extensiones is not None and not f.name.endswith(extensiones):
            continue
        if f.stat().st_size > MAX_BYTES_ARCHIVO:
            continue
        try:
            archivos[rel.as_posix()] = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
    return archivos


@lru_cache(maxsize=64)
def _lenguaje_de_temas(temas: Path, _mtime: float) -> Optional[str]:
    try:
        datos = yaml.safe_load(temas.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return None
    valor = datos.get("lenguaje") if isinstance(datos, dict) else None
    return str(valor) if valor in ("c", "java") else None


def lenguaje_del_banco(dir_ej: Path) -> Optional[str]:
    """El `lenguaje:` del temas.yaml del repositorio (buscado hacia arriba desde el ejercicio), si lo declara."""
    for ancestro in list(dir_ej.resolve().parents)[:5]:
        temas = ancestro / "temas.yaml"
        if temas.is_file():
            return _lenguaje_de_temas(temas, temas.stat().st_mtime)
    return None


def inferir_lenguaje(dir_ej: Path) -> str:
    """El lenguaje de un ejercicio que no lo declara: `python` si trae `solucion.py` o `starter.py`; `java`
    si trae fuentes `.java` (solucion/, starter/, tests/ o src/); si no, el `lenguaje:` del temas.yaml del
    banco; si no, `c`."""
    if (dir_ej / ARCHIVO_SOLUCION_PY).is_file() or (dir_ej / ARCHIVO_STARTER_PY).is_file():
        return "python"
    for sub in (DIR_SOLUCION, DIR_STARTER, DIR_TESTS, "src"):
        d = dir_ej / sub
        if d.is_dir() and next(d.rglob("*.java"), None) is not None:
            return "java"
    return lenguaje_del_banco(dir_ej) or "c"


@dataclass
class MovimientoEjercicio:
    id: str
    origen: Path
    destino: Path
    cambio: bool
    bloom: str
    tipo: str
    tema: str


# ---------------------------------------------------------------------------
# Banco
# ---------------------------------------------------------------------------

def cargar_ejercicio(dir_ejercicio: Path) -> Ejercicio:
    """Lee `<dir>/ejercicio.yaml` o archivo directo, completando enunciado_md desde `enunciado.md` y solucion_c desde `solucion.c` si existen."""
    p = Path(dir_ejercicio)
    if p.is_file():
        meta = p
        dir_ej = p.parent
    else:
        meta = p / ARCHIVO_EJERCICIO
        dir_ej = p

    if not meta.is_file():
        raise FileNotFoundError(f"No se encontró {ARCHIVO_EJERCICIO} en {dir_ejercicio}")
    with open(meta, "r", encoding="utf-8") as f:
        try:
            datos = yaml.safe_load(f) or {}
        except yaml.YAMLError as exc:
            from deckard.core.esquema import EjercicioInvalido
            raise EjercicioInvalido(meta, [f"no es YAML válido: {exc}"]) from None
    if not isinstance(datos, dict):
        from deckard.core.esquema import EjercicioInvalido
        raise EjercicioInvalido(meta, ["el archivo tiene que ser un mapa de campos (id:, titulo:, …)."])

    enunciado_archivo = dir_ej / "enunciado.md"
    if enunciado_archivo.is_file():
        datos["enunciado_md"] = enunciado_archivo.read_text(encoding="utf-8")
    else:
        datos.setdefault("enunciado_md", "")

    solucion_archivo = dir_ej / "solucion.c"
    if solucion_archivo.is_file():
        datos["solucion_c"] = solucion_archivo.read_text(encoding="utf-8")
    else:
        datos.setdefault("solucion_c", "")

    # La cabecera de prototipos (<id>.h, o la única .h del ejercicio) la muestran las plantillas.
    cabecera = dir_ej / f"{datos.get('id') or dir_ej.name}.h"
    if not cabecera.is_file():
        otras = sorted(dir_ej.glob("*.h"))
        cabecera = otras[0] if len(otras) == 1 else cabecera
    if cabecera.is_file() and p.is_dir():
        datos["header_c"] = cabecera.read_text(encoding="utf-8")
        datos["header_name"] = cabecera.name

    # Ejercicios multiarchivo (Java): solucion/, starter/ y las suites de tests/ (o src/test/java).
    if not datos.get("lenguaje"):
        datos["lenguaje"] = inferir_lenguaje(dir_ej)
    datos["archivos_solucion"] = leer_arbol(dir_ej / DIR_SOLUCION)
    datos["archivos_starter"] = leer_arbol(dir_ej / DIR_STARTER)
    tests = leer_arbol(dir_ej / DIR_TESTS, (".java",))
    tests.update({f"src/test/java/{r}": c for r, c in leer_arbol(dir_ej / "src" / "test" / "java", (".java",)).items()})
    datos["archivos_tests"] = tests
    if (dir_ej / ARCHIVO_EXPLICACION).is_file():
        datos["explicacion_md"] = (dir_ej / ARCHIVO_EXPLICACION).read_text(encoding="utf-8")
    # Python: solucion.py y starter.py, como árboles de un archivo (así se muestran con su nombre).
    if datos["lenguaje"] == "python":
        for nombre, clave in ((ARCHIVO_SOLUCION_PY, "archivos_solucion"), (ARCHIVO_STARTER_PY, "archivos_starter")):
            if (dir_ej / nombre).is_file():
                datos[clave] = {nombre: (dir_ej / nombre).read_text(encoding="utf-8"), **datos[clave]}
    try:
        return Ejercicio(**datos)
    except ValidationError as exc:
        from deckard.core.esquema import error_en_espanol
        raise error_en_espanol(exc, meta) from None


def guardar_ejercicio(ejercicio: Ejercicio, dir_base: Path) -> Path:
    destino = dir_base / ejercicio.id
    destino.mkdir(parents=True, exist_ok=True)

    # 1. Guardar enunciado en archivo Markdown independiente
    enunciado_path = destino / "enunciado.md"
    if ejercicio.enunciado_md is not None:
        enunciado_path.write_text(ejercicio.enunciado_md, encoding="utf-8")

    # 2. Guardar solución modelo
    solucion = destino / "solucion.c"
    if ejercicio.solucion_c and not solucion.exists():
        solucion.write_text(ejercicio.solucion_c, encoding="utf-8")

    # 3. Guardar cabecera .h si declara funciones
    if ejercicio.funciones:
        header = destino / f"{ejercicio.id}.h"
        if not header.exists():
            header.write_text(ejercicio.generar_cabecera_c(), encoding="utf-8")

    # 4. Guardar metadata en ejercicio.yaml (sin duplicar enunciado_md ni solucion_c)
    datos = ejercicio.to_yaml_dict()
    datos.pop("solucion_c", None)
    datos.pop("enunciado_md", None)
    with open(destino / ARCHIVO_EJERCICIO, "w", encoding="utf-8") as f:
        yaml.safe_dump(datos, f, allow_unicode=True, sort_keys=False)
    return destino


def actualizar_verificacion(dir_ejercicio: Path, verificado: bool) -> None:
    """Actualiza el campo 'verificado' en ejercicio.yaml."""
    meta = dir_ejercicio / ARCHIVO_EJERCICIO
    with open(meta, encoding="utf-8") as f:
        datos = yaml.safe_load(f) or {}
    datos["verificado"] = verificado
    with open(meta, "w", encoding="utf-8") as f:
        yaml.safe_dump(datos, f, allow_unicode=True, sort_keys=False)


def buscar_ejercicios(
    banco: Path,
    patron: Optional[str] = None,
    tema: Optional[str] = None,
    bloom: Optional[int] = None,
    verificado: Optional[bool] = None,
    tags: Optional[List[str]] = None,
    tag: Optional[str] = None,
    recursivo: bool = True,
) -> List[Tuple[Path, Ejercicio]]:
    """Busca y filtra ejercicios en el banco según patrón comodín, tema, bloom, tags y verificación.

    Retorna una lista de tuplas (directorio_ejercicio, Ejercicio) ordenadas por id.
    """
    banco = Path(banco)
    candidatos_dirs: set[Path] = set()

    if not banco.exists():
        return []

    # Si el propio 'banco' es un ejercicio
    if (banco / ARCHIVO_EJERCICIO).is_file():
        candidatos_dirs.add(banco)
    else:
        if banco.is_dir():
            for p in banco.iterdir():
                if p.is_dir() and (p / ARCHIVO_EJERCICIO).is_file():
                    candidatos_dirs.add(p)
            if recursivo:
                for yaml_path in banco.rglob(ARCHIVO_EJERCICIO):
                    candidatos_dirs.add(yaml_path.parent)

    filtro_tags: List[str] = []
    if tags:
        filtro_tags.extend(tags)
    if tag and tag.strip():
        filtro_tags.extend([t.strip() for t in tag.split(",") if t.strip()])

    resultados: List[Tuple[Path, Ejercicio]] = []
    for dir_ej in sorted(candidatos_dirs, key=lambda p: str(p)):
        try:
            ej = cargar_ejercicio(dir_ej)
        except Exception:
            continue

        # Filtro por patrón comodín
        if patron and patron.strip():
            pat = patron.strip()
            try:
                rel_path = dir_ej.relative_to(banco).as_posix()
            except ValueError:
                rel_path = dir_ej.name

            id_match = fnmatch.fnmatch(ej.id, pat)
            name_match = fnmatch.fnmatch(dir_ej.name, pat)
            rel_match = fnmatch.fnmatch(rel_path, pat)
            exact_match = (ej.id == pat) or (dir_ej.name == pat)

            if not (id_match or name_match or rel_match or exact_match):
                continue

        # Filtro por tema
        if tema and ej.tema.lower() != tema.lower():
            continue

        # Filtro por nivel de Bloom
        if bloom is not None and int(ej.bloom) != bloom:
            continue

        # Filtro por verificación
        if verificado is not None and ej.verificado != verificado:
            continue

        # Filtro por tags
        if filtro_tags:
            ej_tags_lower = [x.lower() for x in ej.tags]
            if not any(t.lower() in ej_tags_lower for t in filtro_tags):
                continue

        resultados.append((dir_ej, ej))

    resultados.sort(key=lambda t: t[1].id)
    return resultados


def listar_ejercicios(banco: Path) -> List[Ejercicio]:
    """Recorre banco/*/ejercicio.yaml y devuelve los ejercicios ordenados por id."""
    return [ej for _, ej in buscar_ejercicios(banco, recursivo=True)]


# ---------------------------------------------------------------------------
# Composición de guías (balanceo cognitivo)
# ---------------------------------------------------------------------------

def _candidatos(banco_ejercicios: List[Ejercicio], spec: GuiaSpec) -> List[Ejercicio]:
    filtrados = []
    for e in banco_ejercicios:
        if spec.temas and e.tema not in spec.temas:
            continue
        if not (spec.bloom_min <= e.bloom <= spec.bloom_max):
            continue
        filtrados.append(e)
    # prioriza mayor nivel de Bloom y luego menor duración (diversidad barata primero)
    filtrados.sort(key=lambda e: (-int(e.bloom), e.minutos_estimados, e.id))
    return filtrados


def componer_guia(banco: Path | List[Ejercicio], spec: GuiaSpec) -> Seleccion:
    """Greedy knapsack pedagógico: respeta presupuesto de minutos y diversidad de Bloom.

    Recorre los candidatos priorizando niveles altos de Bloom; agrega un
    ejercicio si no excede el presupuesto (`duracion_min * margen`) ni repite
    tema cuando ya hay uno del mismo tema con menor nivel.
    """
    ejercicios = banco if isinstance(banco, list) else listar_ejercicios(banco)
    presupuesto = int(spec.duracion_min * spec.margen_carga)

    elegidos: List[Ejercicio] = []
    minutos = 0
    temas_usados: set = set()

    for e in _candidatos(ejercicios, spec):
        if minutos + e.minutos_estimados > presupuesto:
            continue
        # diversidad: máximo 2 por tema hasta completar la mitad del presupuesto
        mismo_tema = sum(1 for x in elegidos if x.tema == e.tema)
        if mismo_tema >= 2 and minutos < presupuesto // 2:
            continue
        elegidos.append(e)
        minutos += e.minutos_estimados
        temas_usados.add(e.tema)
        if spec.cantidad_maxima and len(elegidos) >= spec.cantidad_maxima:
            break

    elegidos.sort(key=lambda e: (int(e.bloom), e.minutos_estimados))  # dificultad creciente
    return Seleccion(guia=spec.nombre, ejercicios=elegidos, minutos_totales=minutos)


# ---------------------------------------------------------------------------
# Reorganización de directorios del banco (Bloom / Tipo / Tema)
# ---------------------------------------------------------------------------

def reorganizar_banco(
    banco: Path,
    criterio: str = "bloom/tipo",
    dir_destino: Optional[Path] = None,
    dry_run: bool = False,
    copy: bool = False,
) -> List[MovimientoEjercicio]:
    """Reorganiza los ejercicios del banco en subdirectorios según Bloom, tipo y/o tema."""
    banco = Path(banco)
    destino_base = Path(dir_destino) if dir_destino else banco
    candidatos = buscar_ejercicios(banco, recursivo=True)

    movimientos: List[MovimientoEjercicio] = []

    for dir_origen, ej in candidatos:
        rel_target = ej.ruta_categoria(criterio)
        target_path = destino_base / rel_target

        cambio = dir_origen.resolve() != target_path.resolve()
        movimientos.append(
            MovimientoEjercicio(
                id=ej.id,
                origen=dir_origen,
                destino=target_path,
                cambio=cambio,
                bloom=f"B{int(ej.bloom)} {ej.bloom.name.lower()}",
                tipo=ej.tipo_ejercicio,
                tema=ej.tema,
            )
        )

    if not dry_run:
        if copy:
            for mov in movimientos:
                if mov.cambio:
                    mov.destino.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copytree(mov.origen, mov.destino, dirs_exist_ok=True)
        else:
            # Para evitar colisiones en movimientos en el mismo árbol, usamos directorio temporal intermedio
            banco_parent = banco.parent if banco.parent.is_dir() else Path(".")
            with tempfile.TemporaryDirectory(dir=banco_parent, prefix="deckard_reorg_") as tmp_dir:
                tmp_path = Path(tmp_dir)
                temp_movs = []
                for mov in movimientos:
                    if mov.cambio:
                        temp_dest = tmp_path / mov.id
                        shutil.move(str(mov.origen), str(temp_dest))
                        temp_movs.append((temp_dest, mov.destino))

                for temp_src, final_dest in temp_movs:
                    final_dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(temp_src), str(final_dest))

            _limpiar_directorios_vacios(banco)

    return movimientos


def _limpiar_directorios_vacios(raiz: Path) -> None:
    """Elimina recursivamente subdirectorios vacíos en la raíz."""
    if not raiz.is_dir():
        return
    for hijo in sorted(raiz.iterdir(), key=lambda p: len(str(p)), reverse=True):
        if hijo.is_dir():
            _limpiar_directorios_vacios(hijo)
            try:
                hijo.rmdir()
            except OSError:
                pass

