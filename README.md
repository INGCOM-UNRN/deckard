# Deckard — Gestor de Bancos de Ejercicios, Guías y Graduación

> *"Se ha reportado que algunos replicantes escapan..."* — Rick Deckard administra
> las pruebas: qué ejercicio va a cada guía, con qué dificultad taxonómica y cuánto tiempo insume.

`deckard` es la herramienta docente del ecosistema P1 para la **autoría atómica, curaduría pedagógica, verificación técnica y exportación multiformato** de ejercicios prácticos de C.

Cada ejercicio vive en una carpeta aislada con metadata YAML (`tema`, nivel de **Bloom 1-5**, minutos estimados, pistas progresivas), su solución modelo en C (`solucion.c`), su enunciado en Markdown y su suite de tests.

---

## 🎯 Alcance

### Qué cubre
- Autoría, catalogación y gestión de bancos de ejercicios prácticos de programación en C.
- Clasificación pedagógica según la taxonomía de Bloom (Recordar, Comprender, Aplicar, Analizar, Evaluar, Crear).
- Calibración y modelado de presupuestos de tiempo de resolución para estudiantes universitarios.
- Serialización y sincronización bidireccional entre metadatos YAML (`ejercicio.yaml`) y documentos Markdown.
- Composición de guías de trabajos prácticos estructuradas y balanceadas.

### Qué no cubre (Límites y Delegación)
- Lo técnico de cada lenguaje: compilar y correr la solución de C, sus pruebas de funciones, firmas, suites
  y casos es de [deckard-c](https://github.com/INGCOM-UNRN-P1/deckard-c); los casos y el estilo de Python, de
  [deckard-python](https://github.com/INGCOM-UNRN/deckard-python). Ver [Lenguajes](#-lenguajes-y-sus-herramientas).
- Compilación o ejecución de soluciones de alumnos (delegado a `daedalus` y `nostromo`).
- Corrección masiva de cohortes y base de datos de calificaciones (delegado a `dredd`).
- Generación de exámenes impresos OMR (delegado a `alucard`).

---

## 📋 Requisitos

### Requisitos de Sistema y Entorno
- Multiplataforma. Python >= 3.11.

### Dependencias Externas y Binarios
- **gcc** (o **daedalus**): Requerido para verificación y compilación de soluciones modelo en C (`deckard verify`, `lint`).
- **ripley**: Requerido para verificación estática/dinámica de reglas de cátedra y tests I/O (`deckard verify`).
- **typst**: Motor prioritario y recomendado para generación de PDFs de alta fidelidad (`deckard export`). *WeasyPrint se mantiene como fallback legacy.*
- **vasquez**: Motor de inyección de fallos para arneses de resiliencia (`deckard verify test-harness`).
- **dredd**: Orquestador y generador de testcases por fuzzing (`deckard verify fuzz`).

### Integración en el Ecosistema
- CLI `deckard` con soporte `--version` y `--json` en flujos de inspección y automatización.
- Diagnóstico del entorno mediante `deckard doctor`. Conexión directa con `ripley`, `dredd` y `vasquez`.

---

## ⚡ Instalación

```bash
# Instalación global editable con uv
uv tool install . --editable --force

# O en entorno virtual local
uv sync
uv run deckard --help
```

---

## 🚀 Inicio Rápido

```bash
# 1. Inicializar la estructura del banco y guías (crea banco/ejemplo-invertir)
deckard init

# 2. Crear un nuevo ejercicio
deckard new invertir-pares --titulo "Invertir pares" --tema arreglos --bloom 3 --minutos 25

# 3. Inspeccionar el banco y enunciados (soporta --json)
deckard bank list
deckard show invertir-pares -s -p

# 4. Verificar la solución modelo con Ripley (soporta --json)
deckard verify invertir-pares

# 5. Crear una especificación y componer una guía balanceada
deckard spec new parcial1.yaml --duracion 90 --margen 0.8 --temas "arreglos,punteros" --bloom-min 2 --bloom-max 4
deckard spec compose parcial1.yaml

# 6. Exportar la guía a PDF (Typst) y Markdown
deckard export guias/parcial1.yaml --type=pdf,md -o dist/
```

---

## 🧭 Mapa de Comandos de Deckard

### 1. Banco y Enunciados
* `deckard init`: Inicializa la estructura `banco/`, `guias/` y un ejercicio de ejemplo (`ejemplo-invertir`).
* `deckard new <id>`: Crea un nuevo ejercicio con esqueleto completo (`ejercicio.yaml`, `solucion.c`, `enunciado.md`, `tests/`).
* `deckard bank list`: Catálogo tabular del banco con filtros por tema, nivel de Bloom, estado de verificación y salida `--json`.
* `deckard show <id>`: Inspección en consola de enunciados, soluciones, pistas progresivas, tests y metadata (`-s`, `-p`, `--tests`, `--todos`, `--raw`).
* `deckard browse`: Navegador interactivo de ejercicios en consola.
* `deckard sync`: Sincronización bidireccional entre `ejercicio.yaml` y documentos Markdown.
* `deckard cache`: Inspección y actualización de la caché del banco de ejercicios.

### 2. Especificaciones Pedagógicas (`deckard spec`)
* `deckard spec new <archivo>`: Crea especificaciones de diseño curricular (`GuiaSpec`).
* `deckard spec list`: Lista specs con duración nominal, carga útil calculada, temas y rango Bloom.
* `deckard spec show <archivo>`: Detalle del spec y candidatos elegibles en el banco.
* `deckard spec validate <archivo>`: Diagnóstico de satisfactibilidad temática y temporal contra el banco actual.
* `deckard spec edit <archivo>`: Modificación de parámetros de la especificación por CLI.
* `deckard spec compose <archivo>`: Composición directa de la guía a partir del spec.

### 3. Guías de Trabajos Prácticos (`deckard guide`)
* `deckard guide list`: Lista guías compuestas en `guias/` con desglose de ejercicios y verificación.
* `deckard guide show <guia>`: Muestra ejercicios, carga horaria, temas y enunciados.
* `deckard guide compose <spec>`: Algoritmo knapsack de balanceo pedagógico.
* `deckard guide add <guia> <ejercicio>`: Incorpora un ejercicio y recalcula métricas.
* `deckard guide practica <guia> <destino>`: Crea la práctica sobre plantilla-TP desde la guía (ver «Prácticas desde la guía»).
* `deckard guide remove <guia> <ejercicio>`: Remueve un ejercicio y actualiza la guía.
* `deckard guide verify <guia>`: Verifica todas las soluciones modelo de la guía con Ripley.
* `deckard guide export <guia>`: Exporta la guía completa a PDF, Markdown o HTML.

### 4. Exportación Multiformato (`deckard export`)
* `deckard export <objetivo>`: Exporta ejercicios o guías a **PDF** (vía Typst oficial o WeasyPrint legacy), **Typst**, **Markdown** o **HTML** (`--type=pdf,md,html,typ` y `--json`).
* `deckard export templates init`: Copia plantillas por defecto (Typst, HTML, Markdown y CSS) a `./templates/` o global (`--global`).
* `deckard export templates list`: Lista plantillas descubiertas (locales, globales y built-in).
* `deckard export html`: Genera el **sitio HTML estático del banco** sin MyST ni Node (reemplaza a `export myst` + `myst build --html`, que queda como alias deprecado oculto). Ver [Sitio HTML del banco](#-sitio-html-del-banco-deckard-export-html).
* `deckard export apunte <apunte>`: Escribe en las páginas del apunte el bloque «Ejercicios para practicar» de sus temas.

### 5. Verificación, Fuzzing y Arnés (`deckard verify`)
* `deckard verify [id]`: Verificación de reglas pedagógicas y compilación con `ripley check`. Admite comodines, `--all`, reporte de fallos (`--log-fallos`) y salida estructurada `--json`.
  > Los ejercicios que fallan se marcan automáticamente como no-verificados (`verificado: false`).
* `deckard verify --rubric [id]`: Coherencia de la rúbrica sin compilar: los pesos tienen que sumar 100 % y cada criterio `test:<nombre>` tiene que ser una prueba del ejercicio. Sale con 2 si alguna no cumple.
* `deckard verify fuzz [id]`: Fuzzing y endurecimiento de testcases con `dredd fuzz-gen` y libFuzzer.
* `deckard verify test-harness <id> <spec>`: Arnés de pruebas con inyección de fallos de memoria vía `vasquez inject`.

### Casos de ejercicios de funciones (`deckard-c cubrir`)
* `deckard-c cubrir <id>… [--banco B] [--sin-cobertura] [--regenerar-specs]` (antes `deckard exercise cubrir`): para un ejercicio cuyos `funciones:` tienen parámetros y retorno escalares, escribe `tests/funciones/`: un `driver.c` que lee `<función> <args>` por línea y escribe el resultado, una especificación de tyrell por función (`tyrell/<función>.yaml`, con rangos propuestos para que el docente los revise) y los casos `<función>_NN.in/.out`, con la solución de la cátedra como referencia y los casos que suman ramas (`tyrell cubrir`). Los casos en que la solución desborda o tiene comportamiento indefinido se descartan. Las especificaciones existentes se respetan: se corrigen y se vuelve a correr. ripley no lee esa carpeta; dredd sí, enlazando el archivo del alumno con el driver.

Las funciones con punteros, arreglos o structs se omiten y las demás se prueban. Si la solución trae el relleno del banco (`if (val <= 0) return 0; return val * 2;`), esa función no genera casos: sus `.out` rechazarían soluciones correctas; `deckard lint` lo avisa con `solucion-relleno`. La salida informa las ramas ejecutadas, sin contar el `main` ni los `test_*` de la solución, que el driver no llama.

### Rúbricas y notas (`deckard exercise rubric`)
* `deckard exercise rubric <id> [--md R.md] [--dredd R.json]`: Rúbrica del ejercicio (la de `rubrica:` en `ejercicio.yaml` o la de la cátedra) en Markdown o para dredd.
* `deckard exercise rubric <id> --eval-results <dir> [--salida calificaciones]`: Califica lo que evaluó `dredd eval` (de cada estudiante, su última revisión: `rNi/auditoria.json` y `hallazgos.json`). Escribe `calificaciones.csv` para importar en el libro de calificaciones de Moodle (`Usuario`, `Calificación` 0–10, logro por criterio y comentario) y `devoluciones/<alumno>.md`.
  > Cada criterio vale entre 0 y 1: `tests_unitarios` (pruebas aprobadas), `test:<nombre>` (esa prueba), y los de hallazgos (`estilo_gaff`, `sanitizers_memoria`, `antipatrones_spunkmeyer`, `modularidad_y_diseño` o una categoría de yutani como `memoria`) descuentan 0,25 por error, 0,10 por advertencia y 0,05 por estilo; las fugas descuentan 0,25 en `sanitizers_memoria`. Si no compila, la nota es 0. Un criterio sin evidencia automática deja la nota *provisoria*.

### 6. Diagnóstico, Auditoría y Calidad
* `deckard doctor`: Diagnóstico integral del estado de herramientas externas (gcc, typst, daedalus, ripley, git).
* `deckard stats`: Histogramas ASCII de distribución Bloom, carga horaria y resumen estadístico (`--json`).
* `deckard lint`: Lint del banco antes de publicar: ejercicios, temario, guías y trazabilidad con el apunte (`--compilar` también compila el starter code).
* `deckard deps` / `deckard graph`: Análisis y visualización de grafo de dependencias temáticas entre ejercicios.
* `deckard audit`: Detección de placeholders, omisiones y estado de completitud pedagógica del banco.
* `deckard languagetool`: Auditoría ortográfica y gramatical de consignas con LanguageTool.

### 7. Empaquetado y Distribución
* `deckard pack <objetivo>`: Empaqueta ejercicios/guías en archivos firmados `.ripkg` y genera starter repos para GitHub Classroom.
* `deckard unpack <paquete.ripkg>`: Desempaqueta y restaura ejercicios desde paquetes `.ripkg`.
* `deckard multiplex <spec>`: Generador de variantes combinatorias de TPs con asignación determinista por padrón/legajo.

### 8. Curaduría y Mejora con IA (`deckard improve` / `ai`)
* `deckard improve clarity <id|banco|gift>`: Claridad y desambiguación con verbos operativos de Bloom.
* `deckard improve edge-cases <id|banco|gift>`: Especificación exhaustiva de casos borde, pre y postcondiciones.
* `deckard improve examples <id|banco|gift>`: Enriquecimiento con ejemplos de I/O y trazas de ejecución.
* `deckard improve hints <id|banco|gift>`: Generación de pistas pedagógicas progresivas de 3 niveles.
* `deckard improve bloom <id|banco|gift>`: Alineación estricta con la taxonomía de Bloom del ejercicio.
* `deckard improve testcases <id|banco|gift>`: Casos de prueba exhaustivos (borde, típicos, error).
* `deckard improve starter <id|banco|gift>`: Código esqueleto inicial (`starter_code`) y cabeceras Doxygen.
* `deckard improve all <id|banco|gift>`: Mejora holística e integral de la consigna en una única pasada.
* `deckard improve models [prefijo] [--proveedor P]`: Lista los modelos que ofrece el proveedor de IA (`--raw` para lista plana; el prefijo filtra, ej. `opencode-go`).
  > Todos los subcomandos de mejora aceptan `--proveedor` (`google`, `local`, `opencode` o `claude`) y `-m` / `--model` (ej: `-m "opencode-go/deepseek-v4-pro"` o, con un servidor local, `--proveedor local -m qwen2.5-coder:7b`), `--prompt` (`-p`), `--prompt-file` (`-P`), `--apply` (`-a`), `--diff` y `--show-prompt`.
  > El proveedor se configura igual que en el resto del ecosistema (yutani.ia): `--proveedor`, la variable `P1_IA_PROVEEDOR` o `~/.config/p1/ia.toml` (con `[herramientas.deckard]` para lo propio de deckard). Sin nada configurado se usa OpenCode, con `opencode-sandboxed` si está instalado. Cada aspecto envía sólo lo que usa (`clarity` y `bloom` no llevan la solución ni las pistas; `starter` no ve la solución; el ID y la duración no viajan; la solución va sin comentarios ni líneas en blanco; las etiquetas MyST y los `---` del final se reponen al aplicar), `edge-cases` y `examples` devuelven sólo su sección, y en GIFT no viajan los comentarios ni las categorías. `deckard doctor` muestra qué proveedor quedó y si está disponible. Para Gemini o Claude hace falta el extra `ai` (`uv tool install "deckard[ecosistema,languagetool,ai] @ git+https://github.com/INGCOM-UNRN/deckard"`) y `GEMINI_API_KEY` o `ANTHROPIC_API_KEY`; con un servidor local u OpenCode, nada más.

---

## 🌐 Sitio HTML del banco (`deckard export html`)

```bash
deckard export html \
  --banco banco --guias guias --temas temas.yaml \
  --apunte .apunte \
  --theme unrn-p1 \
  --base-url /enunciados \
  --salida _build/html
```

Genera un sitio autocontenido para GitHub Pages (`actions/upload-pages-artifact` sobre la salida):

| Ruta | Contenido |
|:--|:--|
| `index.html` | Portada, métricas y catálogo interactivo (filtros por texto, unidad, tema, Bloom, dificultad, etiqueta y prerrequisito sobre `catalogo.json`, de a 50 tarjetas). |
| `consignas/<tema>/<id>.html` · `.md` · `.json` | La página del ejercicio, su Markdown publicable (desplegables como `<details>`) y su ficha JSON (`formato: 1`, con `cabecera_h`, `enunciado_md` y `solucion_c`). |
| `consignas/<tema>/tema-<tema>.html`, `guias/<slug>.html`, `grafo_tematico.html` | Temas, guías y grafo de itinerario (mermaid). |
| `paquetes/<id>.ripkg`, `paquetes/catalogo.json` | Paquetes para `ripley` (sin `solucion.c` ni pruebas ocultas) y el catálogo (`formato: 2`, compacto). |
| `assets/diagramas/`, `assets/ejercicios/<id>/`, `assets/static/` | SVG de diagramas, imágenes de los enunciados y estáticos del theme. |
| `404.html`, `.nojekyll` | Para GitHub Pages. |

Opciones: `--theme` (por omisión `default`), `--base-url` (vacío: enlaces relativos; con `/enunciados` la vista local necesita servir la carpeta bajo esa ruta), `--sin-soluciones`, `--sin-md`, `--sin-paquetes` (el catálogo se genera igual), `--agrupar-unidades`, `--permitir-invalidos` y `--json` (`schema_version`, `ok`, `error`, `salida`, contadores, `invalidos`, `fallidos_pack`, `paquetes_invalidos`, `advertencias` con `tipo` `svg_faltante` / `apunte_slug` / `guia_vacia`).

El build es atómico: se arma al lado de `--salida` y sólo la reemplaza si no hubo errores (ejercicios inválidos, paquetes que fallan, un diagrama sin su SVG o una página del apunte de `temas.yaml` que no está en el TOC de `--apunte`); con `--permitir-invalidos` esos errores quedan como advertencias. Sale con `0` si publicó, `1` si hubo errores o el `theme.yaml` está mal y `2` si una ruta (`--banco`, `--guias`/`--temas` explícitos, `--apunte`, `--theme`) no existe.

**Directivas MyST soportadas** (en Python, con `markdown-it-py` y Pygments): `tab-set`/`tab-item`, `hint`, `tip`, `note`, `warning`, `danger`, `important`, `seealso`, `admonition`, `dropdown`, `solution`, `exercise`, `code-block` (vallas `:::{x}`, `::: {x}` y ```` ```{x} ````, opciones `:class:`, `:open:`, `:linenos:`, `:label:`, `:caption:`, anidadas), roles `` {doc}`ruta` `` y `` {ref}`etiqueta` ``, tablas GFM, `$…$`/`$$…$$` (KaTeX) y ```` ```mermaid ```` (mermaid.js). KaTeX y mermaid están vendoreados en el theme y sólo se cargan en las páginas que los usan.

**Configuración del banco en `temas.yaml`.** Además de `temas`, `unidades`, `rutas`, `sitios` y `reglas`, la raíz puede declarar `titulo` (si no, el `titulo_sitio` del theme), `descripcion` (la bajada de la portada; si no, una según el lenguaje), `lenguaje` (`c` o `java`: el de los ejercicios que no lo infieren) y `facetas`: filtros extra del catálogo sobre campos de los ejercicios (`cursada`, `subtema`, `familia`, `tipo`, `tipo_entrega`, `lenguaje`, `modulo`), como nombre suelto o `{campo, titulo}`. El código de cada ejercicio se resalta con el lexer de su lenguaje y una solución o un starter de varios archivos se muestra en pestañas, con la ruta de paquete.

**Diagramas pre-generados.** El sitio no dibuja nada al construirse: cada diagrama tiene que estar versionado en `<ejercicio>/diagramas/` (si falta, el build falla):

| Bloque | SVG | Se genera con |
|:--|:--|:--|
| ```` ```estructura ```` / ```` ```statics ```` | `estructura-<hash>.svg` | `alucard diagramas-md` (hook `alucard-diagramas`) o `dibu sync-md` |
| ```` ```{dibu} ```` | `dibu-<hash>.svg` | `deckard exercise diagramas-dibu [id] [--banco] [--forzar]` |
| ```` ```plantuml ```` / ```` ```puml ```` / ```` ```{plantuml} ```` | `plantuml-<hash>.svg` | `deckard exercise diagramas-plantuml [id] [--banco] [--forzar]` |

`<hash>` son los 12 primeros dígitos del SHA-1 del cuerpo del bloque sin sus opciones (`:caption:`, `:width:`), que pasan a la figura. Al cambiar un diagrama hay que regenerar su SVG y commitearlo.

**Themes.** Un theme es `themes/<nombre>/` con `theme.yaml` (`schema_version: 1`, `nombre`, `version`, y opcionales `tokens_default`, `assets`, `css_extra`, `footer_html`, `titulo_sitio`, `descripcion_sitio`), `templates/` (`base.html`, `index.html`, `tema.html`, `guia.html`, `ejercicio.html`, `grafo_tematico.html`, `404.html`) y `static/` (`tokens.css`, `theme.css`, `pygments.css`, `app.js`, `vendor/`). Hereda de `default` archivo por archivo, así que alcanza con redefinir lo que cambia (`unrn-p1` y `unrn-p2`, el de Programación 2, sólo traen `tokens.css`, `unrn.css`, el logo, el pie y el título). `--theme` se busca como ruta, en `./themes/`, en `<banco>/../themes/`, en `~/.config/deckard/themes/` y entre los incluidos. `themes/` sólo lo usa `export html`; `templates/` sigue siendo de `deckard export <objetivo>`.

## 🐍 Ejercicios Python (ingreso, con hijitus)

Un ejercicio Python se reconoce por `solucion.py` o `starter.py` (o `lenguaje: python`; un banco entero, con
`lenguaje: python` en la raíz de `temas.yaml`). El análisis propio de Python (casos, estilo, `verify`) es de
[deckard-python](https://github.com/INGCOM-UNRN/deckard-python); el núcleo sólo carga, publica y enlaza.

```text
banco/<tema>/<id>/
├── ejercicio.yaml        # lenguaje: python · hijitus: true (false para pseudocódigo o ejercicios de papel)
├── enunciado.md
├── solucion.py           # la solución de la cátedra (nunca va al .hijitus.md)
├── starter.py            # el código inicial que abre hijitus, con huecos `___`
├── explicacion.md        # opcional: la explicación de la solución (va con ella en el sitio)
└── tests/NN_<n>.in/.out  # casos (sin los mensajes de input()); tests/ocultos/ solo para la corrección
```

`deckard verify` corre los casos con `deckard-python casos --ocultos --json` (del PATH, el módulo
instalado o `DECKARD_PYTHON`), con el modo de `comparar:` (`exacto`, `lineas` por omisión, `numeros`). Un
ejercicio con `hijitus: false` y sin `solucion.py` (pseudocódigo, papel) no tiene nada que correr.

En el sitio (`export html`), con `repositorio:` en la raíz de `temas.yaml` y `sitios.hijitus` / `sitios.enunciados`:

- Cada ejercicio con `hijitus: true` tiene `consignas/<tema>/<id>.hijitus.md`: consigna, pistas como
  `<details>` e imágenes con dirección absoluta, con un front matter `clave: valor` (`banco`, `sitio`, `id`,
  `titulo`, `pagina`, `repositorio`).
- La página del ejercicio ofrece **▶ Abrir en hijitus** (`<hijitus>#consigna-url-texto=<.hijitus.md>&codigo=<starter.py>`,
  el código comprimido como en hijitus) y **Ver en el repositorio** (`<repositorio>/tree/<rama>/<ruta>`).
- La página de cada guía con ejercicios para hijitus ofrece **▶ Trabajar en hijitus**
  (`<hijitus>#banco=<raíz del sitio>&guia=<id>`): hijitus baja el catálogo y abre la guía.
- El catálogo suma `banco`, `titulo` y `unidades` arriba, y `hijitus` y `hijitus_md` en cada ejercicio; la ficha
  `<id>.json`, `hijitus_md` y `repositorio`. El front matter del `.hijitus.md` lleva también `sitio` (la raíz).
- La ficha de un ejercicio Python trae `comparar` y `casos` (los públicos: los de `tests/ocultos/` no salen).
- No se generan `.ripkg`.

## ☕ Ejercicios Java y OOP (Programación 2)

Un ejercicio Java es multiarchivo y se reconoce solo (fuentes `.java` en `solucion/`, `starter/` o `tests/`);
también puede declararse con `lenguaje: java`, y un banco entero con `lenguaje: java` en la raíz de `temas.yaml`.

```text
banco/<tema>/<id>/
├── ejercicio.yaml        # lenguaje: java · toolchain: javac | gradle | maven · version_jdk: 21 · contrato
├── enunciado.md
├── solucion/             # la solución de la cátedra: paquetes directos (ar/unrn/…) o src/main/java/…
├── starter/              # lo que recibe el alumno: esqueletos, interfaces y excepciones, build.gradle, config/
├── tests/                # suites JUnit 5 (*Test.java) y datos (.txt, .csv…); también src/test/java/
└── documentacion/        # ayuda adicional (ver «Relaciones y ayuda»)
```

El **contrato** es el equivalente OOP de `funciones`: tipos, constructores, métodos (genéricos, `throws`,
`pre`/`post`) y reglas de arquitectura.

```yaml
contrato:
  tipos:
    - nombre: Cuenta
      paquete: ar.unrn.banco
      implementa: ["Comparable<Cuenta>"]
      constructores: [{parametros: "long inicial"}]
      metodos:
        - {nombre: extraer, parametros: "long monto", throws: [SaldoInsuficienteException],
           pre: "monto > 0", post: "saldo == old(saldo) - monto"}
    - {nombre: Moneda, paquete: ar.unrn.banco, tipo: enum, constantes: [PESO, DOLAR]}
  reglas: [dominio-sin-consola, excepciones-catedra, contratos-javadoc]
  paquetes_consola: [ar.unrn.app]
```

- `deckard bank lint` reconoce la solución en `solucion/` y las suites `*Test.java`, compara la API de la
  solución (y el starter) con el contrato (regla `contrato`) y revisa las reglas de arquitectura (`arquitectura`)
  sin compilar. Las firmas de C no se aplican a Java. `--compilar` compila el `starter/` completo con `javac`
  (o `gradle compileJava` / `mvn compile` si el ejercicio los declara).
- `deckard verify` compila starter + solución + tests y corre JUnit 5 (sin `ripley`, que es sólo de C): con
  `gradle test` o `mvn test` si el ejercicio declara ese toolchain, y si no con `javac` y
  `junit-platform-console-standalone` (`$DECKARD_JUNIT_JAR` o `~/.cache/deckard/`). Lee el informe XML de
  cada caso.
- `deckard doctor --banco banco` exige lo que usa el banco: `gcc` para C; `javac` y `java` para Java (y `gradle`
  o `mvn` si algún ejercicio los declara). Un banco sólo Java no exige `gcc`.
- El `.ripkg` lleva el proyecto del alumno (`src/main/java` del starter, `src/test/java`, `build.gradle`,
  `config/`), nunca la solución, y un `[toolchain]` con lenguaje, herramienta y JDK; los checks son los de Java
  (`dynamic.junit`, `style.checkstyle`/`style.pmd` si hay `config/`, `architecture.tests`). El starter repo
  (`export pack --starter`) y el starter ZIP generan un proyecto Gradle (o Maven) con `diagrama.plantuml`
  si el enunciado tiene un PlantUML.
- En `temas.yaml`, una regla de estilo con `lenguaje: java` se aplica a los ejercicios Java (las que no lo
  dicen son de C).


### Prácticas Gradle (`deckard practica`)

Una práctica Java es un repositorio Gradle con un subproyecto por ejercicio del banco (uno por práctica, lo habitual):

```bash
deckard practica nueva tp08 --guia guias/tp08.yaml --catedra ../catedra   # o --catedra ar.unrn:catedra:1.0
deckard practica agregar tp08 tp8-2026-secuencias-y-patrones                # trae también el TP7 que amplía
deckard practica sincronizar tp08                                           # sin pisar lo editado (<archivo>.banco)
deckard practica estado tp08 · deckard practica quitar tp08 <id> · deckard practica verificar tp08
```

Cada ejercicio lleva su starter, sus tests públicos, el README (consigna, relaciones, ayuda en `docs/`), los
esqueletos de los tipos del contrato que falten y un `ArquitecturaTest` (ArchUnit) generado desde
`contrato.reglas`. Las `relaciones` `amplia`/`reutiliza` son dependencias entre subproyectos (o, con
`--copiar-base`, copias); `--plantilla` copia una plantilla de repositorio y `--con-soluciones` arma la variante
docente. `.deckard/practica.toml` registra qué salió de dónde, con hashes. El plugin de Gradle [`deckard-java`](https://github.com/INGCOM-UNRN-PII/deckard-java)
expone todo como tareas (`deckardAgregar`, `deckardSincronizar`…), y para máquinas sin Python deckard se
distribuye como binario (`packaging/construir_binario.py`, workflow `binario.yml`). Ver
[docs/deckard-java.md](docs/deckard-java.md).

## 🔗 Relaciones y ayuda

Un enunciado puede apoyarse en otros y apuntar a páginas concretas de ayuda:

```yaml
relaciones:
  - tipo: amplia                     # amplia | reutiliza | anexo_de | requiere | variante_de | alternativa_a
    ejercicio: tp7-2026-arreglos-genericos
    artefactos: ["ArregloDinamico<T>"]
    descripcion: el motor de la práctica es el arreglo dinámico del TP7
ayuda:
  - {titulo: Clasificación de patrones por nivel, ruta: documentacion/PATRONES.md}
  - {titulo: Excepciones, apunte: "parte_2/06_excepciones.md#jerarquia"}
  - {titulo: Refactoring Guru, url: "https://refactoring.guru/es"}
```

- `amplia` (el TP8 extiende el TP7), `reutiliza` (usa sus artefactos), `anexo_de` (el anexo de dominio de un
  TPI y su consigna unificada), `requiere`, `variante_de` y `alternativa_a`. Cada vínculo se ve en los dos
  sentidos: el TP7 muestra «Lo amplía: TP8» y la consigna del TPI lista sus anexos.
- `deckard bank relaciones [id] [--json]` muestra los vínculos y la cadena sobre la que se construye un trabajo
  (TP7 → TP8 para el TP9). `deckard bank lint` avisa de relaciones a ejercicios inexistentes o no publicados,
  repetidas y en ciclo.
- Cada `ayuda` tiene exactamente uno de `ruta` (archivo dentro de la carpeta del ejercicio), `apunte` (página
  del apunte, que con `--apunte` se valida contra su TOC) o `url`. El lint avisa también de archivos que la
  consigna enlaza o menciona como ruta relativa (`` `./documentacion/PATRONES.md` ``) y no están.
- En el sitio HTML, cada ayuda `.md` se publica como página propia (con la navegación de vuelta a la
  consigna) y la mención en la consigna pasa a ser un enlace; la página del ejercicio tiene las secciones
  «Relación con otros enunciados» y «Ayuda adicional», y el `.md`, el `.json` y el catálogo llevan las
  relaciones. El `.ripkg` incluye la ayuda en `ayuda/`.

## 🏫 Prácticas desde la guía

Las prácticas nuevas se crean **desde su guía compuesta**, la forma más simple de que banco,
guía, práctica y corrección no se desincronicen. Además de los ejercicios, la guía declara sus
librerías y los targets de la corrección:

```yaml
nombre: Guía 3 — Cadenas
ejercicios:
- {id: invertir-cadena, librerias: [cadenas]}    # como ./tp.sh add-ex invertir-cadena cadenas
- {id: palindromo, librerias: [cadenas, arreglos]}
librerias:
- {nombre: p1_test, origen: catedra, repositorio: "https://github.com/INGCOM-UNRN-P1/treadstone", commit: "41b344d…"}
- {nombre: cadenas, origen: crear, descripcion: "Utilidades de cadenas", forma: plana}
- {nombre: pila, origen: crear, ejercicio: tda-pila}          # API y pruebas desde ese ejercicio del banco
- {nombre: arreglos, origen: reutilizar, guia: guia-2}        # la escribió el alumno en la guía 2
targets_docente:
- {nombre: ocultas, descripcion: "Casos no publicados", tipo: pruebas_ocultas, peso: 30}
- {nombre: memoria, descripcion: "Sin pérdidas de memoria", tipo: memcheck, peso: 20, visible: true}
- {nombre: estilo, descripcion: "Estilo de la cátedra", receta: ["@mkdir -p .dredd", "ripley check . --json --exit-zero > .dredd/ripley.json"], produce: json, archivo: .dredd/ripley.json}
```

`deckard guide practica guia-3 ../tp3` arma la práctica sobre plantilla-TP con su `tp.sh`: los
ejercicios con el id del banco, enunciado, cabeceras, código inicial, `prueba.c` (p1_test) y los
casos públicos (nunca la solución ni los ocultos), y `PRACTICA.md` con cómo traer las librerías
reutilizadas. Del lado del docente deja `../tp3-dredd/` con `dredd.mk` (targets `dredd-…`, que
la plantilla incluye con `-include dredd.mk`), las pruebas ocultas en `.dredd/` y `targets.json`
para dredd. Si la práctica ya existe, muestra qué cambiaría (`--aplicar` lo escribe; lo que ya no
está en la guía no se borra). `deckard spec validate` revisa las librerías (`--remoto`: avisa si
una de la cátedra quedó en un commit viejo), y `compose` las traslada de la spec a la guía.

## 📖 Documentación Detallada

Para una guía paso a paso con todos los flujos pedagógicos, modelos de datos, personalización de plantillas y ejemplos de integración con Ripley, Dredd y Vasquez, consultá el [**Manual Integral de Uso (`MANUAL.md`)**](MANUAL.md).

---

## 🏗️ Integración en el Ecosistema

| Herramienta | Rol en el ecosistema |
| :--- | :--- |
| **deckard** | Banco de ejercicios, balanceo pedagógico (Bloom) y exportación multiformato. |
| **ripley** | Verificación estática/dinámica de soluciones modelo y sandbox docente. |
| **dredd** | Corrección masiva de entregas de alumnos, feedback y fuzzing de testcases. |
| **vasquez** | Inyección de fallos de memoria en tiempo de ejecución para arneses de prueba (`test-harness`). |
| **alucard** | Síntesis de exámenes, question banks (GIFT/Moodle) y tracing C con GCC. |
| **idkfa** | Generador de cuestionarios Moodle XML aleatorizados y anti-trampas. |
| **myst-tools** | Validador y gestor de enlaces/anclas para documentación MyST Markdown. |

*(Nota de diseño: deckard-c invoca a `tyrell` en `deckard-c cubrir` para generar casos de funciones en el banco; la síntesis y fuzzing durante la corrección masiva corresponde a `dredd`).*

### Comandos agrupados

Los comandos están agrupados: `bank` (banco), `verify` (verificación, fuzzing y sanitizers),
`export` (todos los formatos: `export moodle`, `export web`, `export anki`…), `quality`
(terminología, tono, ambigüedad, ortografía, duplicados) y `exercise` (crear y completar
ejercicios: `exercise new`, `exercise variant`, `exercise rubric`…). Los nombres
anteriores del primer nivel (`deckard lint-consigna`, `deckard export-moodle`…) siguen andando,
ocultos en la ayuda y con un aviso del nombre nuevo; se van a retirar.

Los comandos técnicos de C pasaron a deckard-c. Con el nombre viejo, deckard dice cuál usar y sale con 2:

| Antes (deckard) | Ahora (deckard-c) |
| :--- | :--- |
| `exercise init-tests` | `init-tests` |
| `exercise init-io-files` | `init-io` |
| `exercise acsl-tests` | `acsl` |
| `exercise scaffold` | `scaffold` |
| `exercise diagram-memory` | `memoria` |
| `exercise cubrir` | `cubrir` |
| `verify sanitizers` | `sanitizers` |
| `quality signatures` | `firmas` |
| `export notebook` | `notebook` |

## 🧩 Lenguajes y sus herramientas

Cada lenguaje tiene un perfil (`deckard.core.lenguajes`) que dice qué ofrece el sitio y qué herramienta hace lo
técnico. Así un banco de Python no muestra pasos de ripley ni Gradle, y una ficha de Java no trae `solucion_c`
ni prototipos.

| | C | Java | Python |
| :--- | :--- | :--- | :--- |
| `.ripkg` y `ripley run` | ✓ | ✓ (`gradle test`) | — |
| Prototipos (`.h`) y suites `.c` descargables | ✓ | — | — |
| Contrato y proyecto en varios archivos | — | ✓ | starter/solución en archivos |
| Abrir en hijitus | — | — | ✓ |
| Herramienta (verify, lint, suites) | deckard-c | núcleo (`deckard.core.java`) | deckard-python |

deckard llama a la herramienta como subproceso, siempre con `--json`. La busca en la variable de entorno
(`DECKARD_C`, `DECKARD_PYTHON`, admite argumentos: `DECKARD_C="uv run --project ../deckard-c deckard-c"`),
en el PATH o como módulo instalado junto a deckard (los extras `c` y `python`:
`uv tool install "deckard[c] @ git+https://github.com/INGCOM-UNRN/deckard"`). Sin ella:

- `deckard verify` informa el ejercicio como no verificado y dice cómo instalarla;
- `deckard bank lint` agrega un error `herramienta-faltante` (las firmas y la solución de relleno no se revisan);
- `deckard export html` falla con `deckard_c_faltante`; con `--permitir-invalidos` publica sin las suites `.c`.

Cada llamada recibe todos los ejercicios juntos (`deckard-c lint`, `deckard-c suites`): un proceso por banco,
no por ejercicio. `deckard doctor` muestra si están disponibles.

### Esquema de `ejercicio.yaml`

Un `ejercicio.yaml` inválido se informa en español, con el archivo y el campo («falta el campo
obligatorio «titulo»», ««id» = 'Mal Id' no tiene el formato esperado»). El JSON Schema está en
`esquemas/ejercicio.schema.json` (y `deckard bank schema` lo imprime): con
`# yaml-language-server: $schema=…/ejercicio.schema.json` al principio del archivo, el editor lo
valida mientras se escribe.

Además de los campos de siempre (`id`, `titulo`, `tema`, `bloom`, `minutos_estimados`, `pistas`,
`funciones`, `tests_funciones`…), un ejercicio puede declarar los metadatos que muestran las
plantillas del repositorio de enunciados (todos opcionales):

```yaml
unidad: 6
modulo: Estructuras enlazadas
subtema: arboles_binarios
dificultad: intermedia            # inicial | intermedia | avanzada | desafio
esfuerzo_lineas_codigo: 80
tipo: practica_guiada             # concepto | practica_guiada | laboratorio | desafio | parcial_previo
obligatorio: true
prerrequisitos: [punteros, lista-enlazada]   # temas o ids de ejercicios
correquisitos: [recursividad]
siguiente_recomendado: [arena-allocator]     # ids de ejercicios
referencias_teoria:
  apunte: https://ingcom-unrn-p1.github.io/apunte/arboles
  seccion: Recorridos
  bibliografia: ["K&R, cap. 6"]
visibilidad_solucion: desplegable # publica | desplegable | protegida | oculta
rubrica:                          # también vale la forma anterior {criterio: peso}
- {criterio: tests_unitarios, peso: 70}
- {criterio: estilo_gaff, peso: 30}
```

La cabecera `<id>.h` del ejercicio se lee del banco y aparece en el enunciado exportado. Con
`visibilidad_solucion: oculta` la solución no sale en ninguna exportación, aunque se pida con
`-s`. `prerrequisitos`, `dependencias` y `siguiente_recomendado` son aristas del grafo de
`deckard bank deps`, y `deckard verify audit` avisa de las referencias a ejercicios (o temas) que no
están en el banco. Las plantillas de exportación son las del repositorio de enunciados; deckard
busca primero `templates/` junto al banco (`<banco>/../templates/`), así que un banco con sus
propias plantillas las usa sin `--template`.

<!-- p1:referencia:inicio — generado por p1-tools/scripts/readme_generado.py: no editar a mano -->

## Referencia rápida

### Requisitos

- Python ≥ 3.11 y [uv](https://docs.astral.sh/uv/getting-started/installation/).
- Programas del sistema: `gcc`, `typst`.

| Sistema | `gcc` | `typst` |
|:--|:--|:--|
| Debian / Ubuntu | `sudo apt install gcc` | binario de https://github.com/typst/typst/releases |
| Fedora | `sudo dnf install gcc` | binario de https://github.com/typst/typst/releases |
| Windows | incluido en el entorno de la cátedra (MSYS2 UCRT64) | `winget install --id Typst.Typst` |
| macOS | `xcode-select --install` (clang como `gcc`) | `brew install typst` |

### Comandos

| Comando | Descripción |
|:--|:--|
| `deckard init` | Inicializa la estructura del banco (banco/, guias/). |
| `deckard compose` | Compone una guía balanceada por carga cognitiva y taxonomía de Bloom. |
| `deckard doctor` | Verifica dependencias externas del sistema (compiladores del banco, Typst, Daedalus, Git). |
| `deckard bank` | Inspección del banco de ejercicios. |
| `deckard verify` | Verificación pedagógica (ripley check), fuzzing (dredd) y arnés de pruebas (vasquez inject). |
| `deckard tag` | Gestión y consulta de etiquetas (tags) en el banco. |
| `deckard export` | Exportación multiformato (PDF, Markdown, HTML) y gestión de plantillas. |
| `deckard guide` | Gestión, inspección y exportación de guías. |
| `deckard spec` | Gestión, validación y composición de especificaciones de guías (GuiaSpec). |
| `deckard improve` | Mejora y curaduría pedagógica de consignas y bancos de ejercicios con IA (Gemini, servidor local, OpenCode o Claude). |
| `deckard quality` | Calidad de consignas y bancos: terminología, tono, ambigüedad, ortografía, duplicados. |
| `deckard exercise` | Crear y completar ejercicios: esqueletos, variantes, pruebas, rúbricas y diagramas. |
| `deckard practica` | Prácticas Java como proyectos Gradle: crear, sumar ejercicios del banco, sincronizar y verificar. |

Ayuda de cada comando: `deckard <comando> -h`.

### Salida JSON

Con `--json`, estos comandos emiten el resultado como JSON por la salida estándar, para usarlo desde scripts, ripley o dredd: `deckard doctor`. El de `doctor --json` lleva `schema_version` y `ok`.

### Códigos de salida

| Código | Significado |
|:--|:--|
| `0` | Terminó bien (en `doctor`: está todo lo requerido). |
| `1` | El comando encontró problemas (hallazgos, pruebas que fallan, un umbral que no se alcanza) o un dato no se pudo usar (un archivo ilegible, un formato inválido). |
| `2` | Error de uso: comando, opción o argumento inválido. |

<!-- p1:referencia:fin -->

## Contacto

Martín René Vilugrón - mrvilugron@unrn.edu.ar - Ingeniería en Computación UNRN Andina
