# Roadmap: Exportador HTML Theme-able (sin MyST)

- **Estado:** Borrador en revisión
- **Ámbito:** `deckard` + migración CI en `enunciados`
- **Actualizado:** 2026-11-30
- **Objetivo:** Reemplazar `myst build --html` por `deckard export html` con themes, salida autocontenida para GitHub Pages y artefactos `.md`/`.json`/`.ripkg` para el ecosistema.

---

## Motivación (evidencia observada en `enunciados`)

1. **Cuello de botella de MyST (`mystmd`):**
   - Con ~1117 páginas generadas en `sitio/` (1055 ejercicios publicados con `publicar != false` de los 1617 `enunciado.md` en `banco/`, 52 índices temáticos, 8 guías, 74 ejercicios con diagramas `estructura`/`plantuml` y 987 bloques `mermaid`) más `dibu-myst` y `plantuml-myst`, `myst build --html` supera los 6 GB de RAM en Node (`NODE_OPTIONS=--max-old-space-size=10240` en `.github/workflows/sitio.yml`).
   - Escalar el banco bajo `mystmd` agrava el consumo de memoria y tiempo en CI.
2. **Limitación de layout y navegación:**
   - `book-theme` genera un TOC lateral plano poco práctico para >1000 consignas y carece de filtrado interactivo por `tema`, `unidad`, `bloom`, `dificultad` o `tags`.
3. **Desacoplamiento ya existente:**
   - La integración con `ripley` no depende de MyST: se apoya en `paquetes/<id>.ripkg` y `paquetes/catalogo.json`, que `src/deckard/core/sitio.py` y `src/deckard/cli/sitio.py` ya generan.
   - Existen plantillas Jinja2 base en `src/deckard/templates/` (`ejercicio.html`, `guia.html`, `estilos.css`) orientadas actualmente a impresión/PDF con WeasyPrint (fallback legacy; Typst usa `.typ.j2` en `src/deckard/core/export.py`).

---

## Alcance y Fuera de Alcance (Non-goals)

- **Incluye:** generación del sitio estático completo del banco (`deckard export html`), sistema de themes, renderizado de Markdown + directivas MyST usadas en `banco/`, publicación de artefactos `.md` / `.json` / `.ripkg`, compatibilidad con GitHub Pages y migración del workflow en `enunciados`.
- **Fuera de alcance:**
  - Autenticación, control de acceso server-side u ocultamiento criptográfico de soluciones (en el HTML estático público, `visibilidad_solucion` entre `publica`/`desplegable`/`protegida` es puramente cosmética; `oculta` y `--sin-soluciones` sí omiten la solución de HTML, `<id>.md` y `<id>.json`, mientras que `.ripkg` nunca incluye `solucion.c` por diseño de `pack.py`).
  - Reemplazo del motor Typst/WeasyPrint/Markdown en `deckard export <objetivo> --type=pdf|html` para exportación individual (mantiene `markdown>=3.5.0`, `src/deckard/templates/` y `buscar_plantilla()` en `src/deckard/core/export_plantillas.py`) ni modificación de `deckard export web` (`export-web` en `cli/qol_a.py`, reagrupado en `cli/agrupacion.py` sobre `core/web_export.py`, comando independiente para exportaciones rápidas a `dist/web`).
  - Cambios internos en `ripley` para registrar el URI scheme `ripley://` a nivel de sistema operativo o implementar `ripley run` (se dejan como puntos de integración opcionales).

---

## Arquitectura objetivo

### 1. Contrato de Themes (`themes/<nombre>/`)

Un theme es un directorio autocontenido (incluido en `deckard` o provisto por el repositorio del banco):

```text
themes/<nombre>/
├── theme.yaml              # esquema del theme (schema_version: 1)
├── templates/
│   ├── base.html           # layout común, navegación, footer, <meta name="base-url">, CSS/JS
│   ├── index.html          # portada + catálogo interactivo (consume catalogo.json)
│   ├── tema.html           # listado de ejercicios por eje temático
│   ├── guia.html           # guía práctica (tarjetas resumidas con enlaces por ejercicio)
│   ├── ejercicio.html      # consigna, cabecera .h, tests, pistas, solución, enlaces apunte y acciones ripley
│   ├── grafo_tematico.html # vista del grafo de itinerario (mermaid) + tablas de prerrequisitos/rutas
│   └── 404.html            # fallback para GitHub Pages (rutas con {{ base_url }})
└── static/                 # se copia a <salida>/assets/static/
    ├── tokens.css          # CSS Custom Properties (--color-primary, --font-sans, etc.)
    ├── pygments.css        # estilos de resaltado de código (.highlight ...) emitidos por Pygments (estilo "default")
    ├── theme.css           # layout responsive, admonitions, tabs, @media print
    ├── app.js              # filtros sobre catalogo.json, paginación DOM, tabs, escape HTML, copiar comandos
    └── vendor/
        ├── mermaid.min.js  # vendoreado (v11.x); cargado solo si tiene_mermaid == true
        └── katex/          # katex.min.js + katex.min.css + fonts (.woff2); cargado solo si tiene_math == true
```

- **Esquema mínimo de `theme.yaml` (`schema_version: 1`):**
  - `schema_version` (int, obligatorio, `1`), `nombre` (str, obligatorio), `version` (str, obligatorio), `tokens_default` (dict opcional de pares `--custom-prop: valor`, inyectado como `<style>:root { ... }</style>` en `base.html` antes de `tokens.css` para que `tokens.css` pueda sobreescribirlo), `assets` (lista opcional de archivos estáticos extra), `css_extra` (lista opcional de hojas CSS inyectadas al final de `<head>`), `footer_html` (str opcional para personalizar el pie sin duplicar `base.html`).
- **Resolución de `--theme <nombre>` y diferencia `default` vs `unrn-p1`:**
  - Orden de búsqueda: ruta directa (si contiene `/` o es directorio existente) → `./themes/<nombre>/` → `<banco>/../themes/<nombre>/` → `~/.config/deckard/themes/<nombre>/` → built-in en `src/deckard/themes/<nombre>/`.
  - Herencia implícita y fallback: todo theme hereda implícitamente de `default`; si omite una plantilla o archivo estático (por ej. `404.html`, `pygments.css` o `vendor/`), se resuelve archivo por archivo contra `default`.
  - Convivencia con `templates/`: `themes/` aplica exclusivamente a `deckard export html`; `<banco>/../templates/` sigue atendiendo a `deckard export <objetivo> --type=pdf|html`.
  - `default` provee layout neutro; `unrn-p1` define `tokens.css` (paleta/tipografía UNRN), `css_extra` y `footer_html` en `theme.yaml`.
- **Variables Jinja2 por plantilla:**
  - **Comunes (`base.html`, `404.html` y todas):** `base_url` (normalizada sin `/` final), `tiene_mermaid` (bool), `tiene_math` (bool), `sitio` (`titulo` leído opcionalmente por `sitio_html.py` desde `temas.yaml` o `"Banco de ejercicios — Programación 1"`, `version` desde `deckard.__version__`, `hash_build` determinista por SHA-1 corto de assets + contenidos ordenados por ruta), `theme` (`tokens`, `css_extra`, `footer_html`), `nav` (`enlaces`: fijos `Inicio`, `Grafo temático`, `Guías` como `{titulo, href}`, `activo`: `"index" | "tema" | "guia" | "ejercicio" | "grafo"`).
  - **`index.html`:** `temas` (lista ordenada de `{id, titulo, href, cantidad}`), `unidades` (lista de `{id, titulo, temas}`; incluye grupo `"complementarias"` para temas sin unidad), `estadisticas` (`ejercicios`, `guias`, `minutos`), `agrupar_unidades` (bool, controla si la vista inicial agrupa por unidad o por tema), `catalogo_url`.
  - **`tema.html`:** `tema` (`id`, `titulo`, `unidad`, `carga` en minutos totales, `requiere` lista de `{id, titulo, href}`, `apunte` lista de `{titulo, url}`), `ejercicios` (lista resumida con `id`, `titulo`, `bloom`, `dificultad`, `minutos_estimados`, `href`).
  - **`guia.html`:** `guia` (`id`, `nombre`, `minutos_totales`, `distribucion_bloom` normalizado siempre a las 5 claves `{"1": int, ..., "5": int}` desde `g.datos` —mapeando enteros o nombres Bloom— o calculado desde sus ejercicios si falta, `faltantes`), `ejercicios` (tarjetas resumidas con `id`, `titulo`, `bloom`, `dificultad`, `minutos_estimados`, `href`, `ripkg_href` o `None` si `--sin-paquetes`, `md_href` o `None` si `--sin-md`).
  - **`ejercicio.html`:** `ejercicio` (`id`, `titulo`, `tema`, `bloom`, `dificultad`, `minutos_estimados`, `visibilidad_solucion` con default `"desplegable"`, `cabecera_h` `str | None` desde `e.ejercicio.header_c` o `generar_cabecera_c()` cuando hay `funciones`, `None` si ambos están vacíos, `enunciado_html` renderizado desde `Ejercicio.enunciado_md` tras aplicar `desplegar_contratos()`, `tests_casos` públicos desde `cargar_tests_ejercicio()`, `pistas_html` lista de pistas renderizadas, `solucion_html` código C resaltado vía Pygments o `None`, `apunte_links` lista de `{titulo, url}` reutilizando `_enlaces_apunte()` de `sitio.py`, `reglas_estilo` lista de `{nombre, url}` evaluada solo si la solución es visible usando `temario.reglas_de()` + `sitio_apunte()`, `md_href` o `None` si `--sin-md`, `json_href`, `ripkg_href` o `None` si `--sin-paquetes`).
  - **`grafo_tematico.html`:** `mermaid_source`, `prerrequisitos` (`[{tema, requiere}]`), `habilitaciones` (`[{tema, habilita}]`), `rutas` (`[{titulo, descripcion, camino}]`, coincidiendo con `Temario.rutas` de `sitio.py`).
- **Impresión y personalización:**
  - `theme.css` incluye `@media print` que expande `<details>` (pistas/soluciones) y oculta navegación/botones. Los `<svg>` generados por `mermaid.js` se imprimen directamente.

### 2. CLI, Compatibilidad y Pipeline de exportación (`deckard export html`)

Nuevo subcomando `@export_app.command("html")` en `src/deckard/cli/sitio.py` (hermano de `export apunte` y `export templates`, sin colisión con el argumento posicional `<objetivo>` de `export` en Typer ni con `export web` de `cli/agrupacion.py`). Reemplaza a `deckard export myst`, que queda como alias deprecado oculto hasta completar la migración en M6 (y se actualiza `README.md` documentando `deckard export html`):

```bash
deckard export html \
  --banco banco \
  --guias guias \
  --temas temas.yaml \
  --apunte .apunte \
  --theme unrn-p1 \
  --base-url /enunciados \
  --salida _build/html
```

- **Flags y defaults:**
  - Heredados de `export myst`: `--banco` (`banco`), `--guias` (`guias`), `--salida`/`-o` (`sitio`), `--temas` (`<banco>/../temas.yaml`), `--sin-soluciones`, `--agrupar-unidades` (define vista agrupada por unidades en `index.html`), `--sin-paquetes`, `--permitir-invalidos`, `--apunte` (directorio del repositorio del apunte con su `myst.yml`, leído vía `sitio_apunte()` de `src/deckard/core/trazabilidad.py`).
  - Nuevos: `--theme` (`default`), `--base-url` (`""`), `--sin-md` (por defecto emite `<id>.md`), `--json` (suprime salida Rich en stdout y emite JSON en códigos `0` y `1` —Typer maneja exit `2` por `stderr`— con `schema_version: 1`, `ok: bool`, `error: str | None`, `salida: str`, `ejercicios: int`, `guias: int`, `paquetes: int`, `no_publicados: int`, `invalidos: [{"ruta": str, "error": str}]`, `fallidos_pack: [{"id": str, "error": str}]`, `paquetes_invalidos: [{"id": str, "error": str}]`, `advertencias: [{"tipo": "svg_faltante" | "apunte_slug" | "guia_vacia", "origen": str, "mensaje": str}]`). Se elimina `--myst-yml` en `export html` (mientras el alias `export myst` lo mantiene).
- **Separación de módulos:** `src/deckard/core/sitio.py` conserva intactos `cargar_banco_sitio`, `cargar_temario`, `empaquetar_publicables`, `generar_grafo_tematico()`, `escribir_catalogo()` (`FORMATO_CATALOGO = 1`) y `planificar_apunte()` (preservando `export myst` y `export apunte` durante M4–M6); `src/deckard/core/sitio_html.py` implementa la generación HTML/MD/JSON y `escribir_catalogo_html()` (`formato: 2`); `src/deckard/core/trazabilidad.py` agrega `url_enunciados_html(base, pagina)` (normaliza sufijo `.md` → `.html` para `consignas/<tema>/<id>.html`, `consignas/<tema>/tema-<tema>.html` y `guias/<slug>.html`; si `base == ""` retorna ruta relativa `consignas/...`, y si `base` no es vacío retorna `{base.rstrip('/')}/{pagina}`) sin alterar `url_enunciados()` hasta M6.
- **Estructura de rutas de salida:**
  - `index.html`, `404.html`, `.nojekyll`, `grafo_tematico.html`
  - `consignas/<tema>/<id>.html`, `consignas/<tema>/<id>.md`, `consignas/<tema>/<id>.json`
  - `consignas/<tema>/tema-<tema>.html`
  - `guias/<slug>.html`
  - `assets/diagramas/<tipo>-<sha1[:12]>.svg`, `assets/ejercicios/<id>/<archivo>`, `assets/static/<theme_static>`
  - `paquetes/<id>.ripkg`, `paquetes/catalogo.json`
- **Etapas del pipeline:**
  1. **Carga, filtrado y empaquetado:** cargar el banco con `cargar_banco_sitio()` (filtra `publicar: false`). Con `--sin-paquetes`, no se generan `.ripkg`, `paquetes` vale `0` en `--json`, se omite `verificar_paquetes()` y `ripkg` vale `null`, pero `paquetes/catalogo.json` **se emite siempre** porque `index.html` depende de él. Por diseño de `pack.py` (`empaquetar_ejercicio()`), los `.ripkg` nunca incluyen `solucion.c`.
     - **`catalogo.json` (`formato: 2`, escrito por `escribir_catalogo_html()` en `sitio_html.py`, serializado compacto sin indentación):**
       - Conserva `generado` y `totales` de `sitio.py`.
       - `ejercicios[]`: reutiliza `_entrada_ejercicio()` sobrescribiendo `pagina` a `consignas/<tema>/<id>.html`, `url` con `url_enunciados_html(temario.sitios.get("enunciados") or base_url, ...)` (si ambos vacíos → `None`), más `md` (`null` si `--sin-md` o `consignas/<tema>/<id>.md`) y `json` (`consignas/<tema>/<id>.json`), y omitiendo `funciones` y `origen` para mantener `catalogo.json` < 1.5 MB de forma estable.
       - `temas[]`: `id`, `titulo`, `pagina` (`consignas/<tema>/tema-<tema>.html`), `url` (misma regla de fallback `sitios.enunciados or base_url`, `None` si ambos vacíos), `requiere`, `apunte`, `ejercicios`.
       - `guias[]`: `id`, `nombre`, `minutos_totales`, `distribucion_bloom` (claves `"1".."5"` normalizadas/calculadas), `pagina` (`guias/<slug>.html`), `ejercicios`, `faltantes`.
  2. **Diagramas y grafo de itinerario:**
     - Primero `diagramas_sitio.py` procesa los bloques `estructura`/`statics` y `plantuml`/`puml` antes de `markdown_html.py`, exponiendo `publicar_diagramas_html(markdown: str, fuentes: Iterable[Path], dir_assets_diagramas: Path, prefijo_url: str) -> DiagramasPagina` (conservando intacta `publicar_diagramas()` para `export myst`). Los bloques ```` ```mermaid ```` se dejan intactos en esta etapa para que `markdown_html.py` los procese sin ser escapados por `html=False`.
     - `estructura` / `statics` (`estructura-<sha1[:12]>.svg`) y `plantuml` / `puml` (`plantuml-<sha1[:12]>.svg`, matcheando fences ```` ```plantuml ```` / ```` ```puml ```` / ```` ```{plantuml} ````): ambos usan `sha1(cuerpo.strip().encode("utf-8")).hexdigest()[:12]`. Los SVG **pre-generados localmente** (`alucard diagramas-md` para `estructura`; `renderizar_plantuml_local(fuente: str, destino: Path) -> Path` en `diagramas_sitio.py` invocando `plantuml -tsvg -pipe` por stdin/stdout + subcomando `@exercise_app.command("diagramas-plantuml")` en `src/deckard/cli/sitio.py` importando `exercise_app` desde `deckard.cli.agrupacion` —igual que `cubrir.py`— con `[id]`, `--banco`, `--forzar`; si se omite `[id]`, recorre todo `--banco` incluidos `publicar: false`; código `2` si falta `plantuml` en `PATH`, `1` si falla el subproceso) en `e.dir / "diagramas"` se copian a `assets/diagramas/`. Con `--permitir-invalidos`, un SVG faltante registra advertencia (`svg_faltante`) y mantiene el bloque `<pre><code>` original sin abortar. *Nota operativa: modificar un diagrama requiere regenerar su SVG localmente antes de commitear.*
     - Extraer `datos_grafo_tematico()` en `sitio.py` para alimentar `grafo_tematico.html` (`mermaid_source`, `prerrequisitos`, `habilitaciones`, `rutas`) sin romper `generar_grafo_tematico()` de `export myst`.
  3. **Renderizado Markdown + directivas MyST:**
     - **Dependencias en `pyproject.toml` (y `uv.lock`):** agregar `markdown-it-py>=3.0.0`, `mdit-py-plugins>=0.4.0` y `pygments>=2.17.0` como dependencias base (manteniendo `markdown>=3.5.0` para export individual).
     - **Conversor puro (`src/deckard/core/markdown_html.py`):** expone `renderizar_markdown_html(texto: str, resolver_enlace: Callable[[str], str] | None = None, resolver_imagen: Callable[[str], str] | None = None) -> ResultadoMarkdownHtml` (`html: str`, `tiene_mermaid: bool`, `tiene_math: bool`), sin I/O directo a disco. Usa `markdown-it-py` con `html=False` (evita corromper `<stdio.h>` o `<` fuera de backticks), tablas GFM (`table`), `dollarmath_plugin` (`$...$` / `$$...$$`, estableciendo `tiene_math` solo ante tokens math válidos), regla inline para rol MyST `` {doc}`ruta` `` y `` {doc}`Texto <ruta>` `` (normalizando sufijo `.md` opcional), fences ```` ```mermaid ```` emitidos como `<pre class="mermaid">` (contenido escapado HTML y `tiene_mermaid=True`), `pygments` (`HtmlFormatter`, emite `<div class="highlight"><pre>...</pre></div>` con hoja `static/pygments.css`) y plugin propio para las **14 directivas MyST** (soportando `:::{...}`, `::: {...}` y ```` ```{...} ````, opciones `:class:`, `:open:`, `:linenos:` y anidamiento `::::{dropdown}`):
       - `tab-set` / `tab-item` → `<div class="tab-set">` con `<button role="tab" aria-selected="true|false">` (primer tab activo) y `<div role="tabpanel">` (`hidden` en los inactivos), controlados por `app.js`.
       - `hint`, `tip`, `note`, `warning`, `danger`, `important`, `seealso` y `admonition` (`:class:`) → `<aside class="admonition ...">`.
       - `dropdown`, `solution` → `<details><summary>...</summary>...</details>` (`open` si `:open:`; título por defecto `"Solución"` / `"Detalles"`).
       - `exercise` → `<section class="exercise">`; `code-block` → `<div class="highlight"><pre>...</pre></div>` vía `pygments` (`linenos=True` si `:linenos:`).
     - **Enlaces, imágenes y validación `--apunte` (en `sitio_html.py` vía callbacks):** links relativos `.md` / `{doc}` entre ejercicios o guías se reescriben a `.html` con `base_url`; `resolver_imagen` deja intactas rutas externas (`http://`, `https://`) o ya resueltas en `assets/diagramas/` y copia imágenes locales de `e.dir` a `assets/ejercicios/<id>/`; si se pasa `--apunte`, las rutas declaradas en `temario.apunte` y `temario.reglas[*].apunte` se validan siempre (aunque falte `sitios.apunte` en `temas.yaml`) separando anclas (`ruta.partition("#")[0]`) contra `archivos_del_toc(myst)` de `<apunte>/myst.yml`, disparando error o advertencia (`apunte_slug`) según `--permitir-invalidos`.
  4. **Publicación de artefactos por ejercicio (`<id>.md` y `<id>.json`):**
     - `<id>.md`: Markdown **publicable** ensamblado reutilizando `renderizar_ejercicio_md()` (`src/deckard/core/export.py`) + `_bloque_teoria()` (`sitio.py`) y post-procesando `tema-<tema>.md` → `tema-<tema>.html`, imágenes locales a `../../assets/ejercicios/<id>/<archivo>`, diagramas (`../../assets/diagramas/<tipo>-<hash>.svg`), bloques `mermaid` como ```` ```mermaid ```` y directivas `dropdown`/`solution` (incluso anidadas) normalizadas a `<details>` HTML estándar (conservando `open` si `:open:` y título por defecto `"Solución"`/`"Detalles"`; manteniendo `admonition`, `tab-set`/`tab-item` y `seealso` como directivas MyST; omite solución si `visibilidad_solucion == "oculta"` o `--sin-soluciones`).
     - `<id>.json`: ficha individual (`formato: 1`) construida desde `_entrada_ejercicio()` (conservando `funciones` y `origen`) con `pagina` `.html` y `url` `url_enunciados_html()`, más `cabecera_h` (`str | None`), `enunciado_md` (crudo de `enunciado.md`), `solucion_c` (`null` si `visibilidad_solucion == "oculta"` o `--sin-soluciones`), `html` (`consignas/<tema>/<id>.html`, relativo a la raíz del sitio), `md` (`null` si `--sin-md`, sino `consignas/<tema>/<id>.md`).

### 3. Compatibilidad con GitHub Pages

- **Normalización de `--base-url`:** elimina `/` final (ej. `/enunciados/` → `/enunciados`; raíz local `""`) y se antepone en toda navegación, assets (`assets/static/...?v={{ sitio.hash_build }}`), `assets/diagramas/...` y fetch de `catalogo.json`.
- **Fallback y artefacto CI:** emisión de `.nojekyll` y `404.html` (todas sus rutas con `{{ base_url }}/...`) en la raíz de salida, autocontenido para `actions/upload-pages-artifact` + `actions/deploy-pages`, eliminando Node.js y `mystmd`. (Si se compila con `--base-url /enunciados`, la previsualización local requiere montar un servidor HTTP bajo `/enunciados/`).

### 4. Integración con herramientas locales (`ripley` y ecosistema)

- **Enlaces en UI:** `ejercicio.html` enlaza a `<id>.ripkg`, `<id>.md` y `<id>.json` con botones para copiar comandos; `guia.html` ofrece enlace a `.ripkg` y `.md` en cada tarjeta de ejercicio listada.
- **Integración futura con `ripley`:** puntos opcionales para URI scheme `ripley://...` y `ripley run <id>.ripkg` cuando `ripley` implemente dicho soporte.
- **Catálogo interactivo (`index.html`):** `app.js` lee `base_url` desde `<meta name="base-url">`, escapa textos (`textContent`) para títulos con `<stdio.h>`/`<`/`>`, filtra client-side sobre `catalogo.json` (`tema`, `unidad`, `bloom`, `dificultad`, `tags`, `prerrequisitos` mediante selector/input por tema o ID) y renderiza en lotes paginados de 50 tarjetas.

---

## Operación, CI y Riesgos

### 1. Presupuestos de CI

- Consumo de RAM < 1 GB (vs > 6 GB actuales en `mystmd`) y build completo < 60 s sin Node.js ni Chromium. La implementación inicial en M4 es monohilo; solo si el benchmark post-M4 supera 45 s se habilita paralelización por lotes de ejercicios en `ProcessPoolExecutor` con `max_workers` acotado y cálculo determinista de `hash_build`.

### 2. Manejo de errores, atomicidad y códigos de salida

- **Build atómico y acumulación:** los errores de ejercicios inválidos, `svg_faltante` y `apunte_slug` se **acumulan** durante el recorrido; si no se pasó `--permitir-invalidos` y hay al menos un error, el build aborta antes del swap atómico emitiendo el `--json` completo (`ok: false`) y código `1`. Si no hay errores bloqueantes, se construye en `temp_dir` hermano de `--salida`, mueve `--salida` existente a backup temporal, renombra `temp_dir` → `--salida` y borra backup (con rollback si falla el renombre y limpieza en `try/finally`). Ante fallas fatales previas (`theme.yaml` malformado, `temas.yaml` inválido), `--json` emite `ok: false`, `"error": str(exc)` y código `1`.
- **Códigos de salida (alineados con `README.md`):**
  - `0`: sitio generado sin errores (o con advertencias bajo `--permitir-invalidos`).
  - `1`: ejercicio inválido, `fallidos_pack` / `paquetes_invalidos`, SVG pre-generado faltante o slug de `--apunte` roto (sin `--permitir-invalidos`), o `theme.yaml` malformado (formato inválido).
  - `2`: error de CLI (manejado por Typer en `stderr`) o ruta inexistente validada explícitamente: `--banco` (default `Path("banco")` o explícito si no existe), `--guias` (solo si se pasó explícitamente vía `click.core.ParameterSource`; omitido/default sin carpeta `guias/` no falla), `--temas` (solo si se pasó explícitamente vía `ParameterSource`; omitido mantiene `Temario()` vacío), `--apunte` (directorio inexistente o sin `myst.yml`) o `--theme` (nombre o ruta inexistente).

### 3. Riesgos y rollback

- **SVG pre-generado desactualizado o faltante:** falla con código `1` (sin `--permitir-invalidos`) antes de publicar YAML/PlantUML crudo.
- **Regresiones en directivas MyST de `banco/`:** suite `pytest` contra fixtures reales de `banco/` en M2.
- **Rollback en M6:** mantener `export myst` como alias deprecado oculto durante M4–M6 y conservar el workflow previo en `enunciados` para revertir a `mystmd` si aparecen regresiones en Pages.

---

## Estrategia de Testing y Criterios de Aceptación

- **Tests unitarios (`pytest` en `tests/`) y chequeo estático (`mypy src`):**
  - `themes.py`: carga de `theme.yaml` (`schema_version: 1`), orden de búsqueda, fallback archivo por archivo a `default` y código `1` ante YAML malformado.
  - `markdown_html.py`: las 14 directivas MyST (`tab-set`, `tab-item`, `hint`, `tip`, `note`, `warning`, `danger`, `important`, `seealso`, `admonition`, `dropdown`, `solution`, `exercise`, `code-block`), rol inline `` {doc}`ruta` `` / `` {doc}`Texto <ruta>` ``, fences `mermaid`, sintaxis `:::{...}`/`::: {...}`/```` ```{...} ````, opciones (`:class:`, `:open:`, `:linenos:`), anidamiento `::::{dropdown}`, `html=False` con `<stdio.h>`, tablas GFM, `dollarmath_plugin`, `pygments` (`<div class="highlight"><pre>`) y retorno `ResultadoMarkdownHtml`.
  - `diagramas_sitio.py`: `publicar_diagramas_html()` con hash SHA-1 para `estructura`/`statics` y `plantuml`/`puml`, preservación de `mermaid`, copia a `assets/diagramas/`, código `1` si falta SVG y degradación con `--permitir-invalidos`.
- **Tests de integración CLI (`pytest`):**
  - `deckard export html` con `--base-url`, `--sin-md`, `--sin-paquetes`, `--sin-soluciones`, `--agrupar-unidades`, `--json` (`schema_version`, `ok`, `error`, `advertencias`, también en exit `1`), atomicidad de `--salida` ante error `1`, `url_enunciados_html()` en `trazabilidad.py`, y esquemas `catalogo.json` (`formato: 2`, < 1.5 MB) y `<id>.json` (`formato: 1`, con `funciones` y `origen`).
- **Criterios de aceptación en CI (`enunciados`):** build completo de los 1055+ ejercicios < 1 GB RAM y < 60 s, sin Node.js/`mystmd`, `mypy src` limpio y chequeo automático de enlaces internos HTML (`lychee --offline` sobre `_build/html/`) + validación de slugs `.apunte` contra `archivos_del_toc(myst)`.

---

## Plan de implementación (Hitos)

| Hito | Depende de | Alcance y módulos afectados | Entregable / Verificación (`pytest`, `mypy` y CI) |
| :--- | :--- | :--- | :--- |
| **M1 — Contrato de Theme** | — | `src/deckard/core/themes.py` (`theme.yaml` + fallback) y `src/deckard/themes/{default,unrn-p1}/` (incl. `pygments.css`, `mermaid.min.js` y `katex` `.woff2` condicionales). | Maqueta HTML navegable con `tokens.css` y `@media print`; `pytest` + `mypy` de carga, resolución y fallback. |
| **M2 — Conversor Markdown + Directivas** | — | Agregar `markdown-it-py`, `mdit-py-plugins`, `pygments` en `pyproject.toml` + `uv.lock`; implementar `src/deckard/core/markdown_html.py`. | `pytest` + `mypy` de las 14 directivas, `{doc}`, `mermaid`, opciones, anidamiento `::::{dropdown}`, `html=False`, tablas GFM, math y fixtures de `banco/`. |
| **M3 — Diagramas y Grafo** | M2 | Extender `src/deckard/core/diagramas_sitio.py` (`publicar_diagramas_html()`, `plantuml`/`puml` + `renderizar_plantuml_local()`), `@exercise_app.command("diagramas-plantuml")` en `cli/sitio.py`, y `datos_grafo_tematico()` en `sitio.py`. | Los 74 ejercicios con diagramas y 987 grafos Mermaid renderizan sin Node/MyST; `pytest` + `mypy` de hash, copia y `--permitir-invalidos`. |
| **M4 — CLI `export html` + GitHub Pages** | M1, M2, M3 | Agregar `export html` (`export myst` alias deprecado) en `src/deckard/cli/sitio.py`, `src/deckard/core/sitio_html.py`, `trazabilidad.py` (`url_enunciados_html`) y documentar `export html` en `README.md`. | Build de 1055+ ejercicios bajo `/enunciados/`; `pytest` + `mypy` de CLI, `--json`, códigos `0/1/2`, atomicidad y `--base-url`. |
| **M5 — Catálogo interactivo + ecosistema** | M4 | Filtros paginados y escape HTML en `app.js` sobre `catalogo.json` (`formato: 2`) + enlaces `.ripkg` / `.md` / `.json` en `ejercicio.html` y tarjetas de `guia.html`. | Filtrado por tema/Bloom/dificultad/tags, `@media print` y `pytest` de esquema `catalogo.json` (v2) y `<id>.json` (v1). |
| **M6 — Migración de CI (repo `enunciados`)** | M4, M5 | Cross-repo en `enunciados`: migrar `.github/workflows/sitio.yml` a `deckard export html`, validar enlaces internos (`lychee --offline`) + `.apunte` y luego retirar alias `export myst`. | Workflow verde sin `NODE_OPTIONS`/`mystmd`, < 1 GB RAM, < 60 s y 0 enlaces rotos bajo `BASE_URL`. |
