# Changelog

Todos los cambios notables de este proyecto se documentan en este archivo.
Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/);
versiones según [SemVer](https://semver.org/lang/es/).

## [Sin publicar]

### Agregado

- La ficha JSON de un ejercicio Python lleva `pruebas`: las de `tests/pruebas.yaml` (deckard-python §3.5,
  de entrada y salida o de funciones, con mensajes) tal como las publica `deckard-python pruebas --publicar`,
  sin las ocultas y con las opacas en huellas. Un `pruebas.yaml` inválido hace fallar el sitio.

### Cambiado

- Lo técnico de C pasó a [deckard-c](https://github.com/INGCOM-UNRN-P1/deckard-c), que deckard llama como
  subproceso (`DECKARD_C`, PATH o el extra `c`): `verify`, las firmas y la solución de relleno de `bank lint`,
  el starter de `bank lint --compilar`, las suites `.c` de `export html` y las de la práctica.
- Perfiles por lenguaje (`deckard.core.lenguajes`): el sitio ofrece a cada lenguaje sólo lo suyo. El índice
  de un banco Python ya no muestra los pasos de ripley y Gradle, y las fichas JSON ya no llevan campos de
  otros lenguajes (`solucion_c`, `cabecera_h`, `contrato`, `hijitus_md`…).
- `deckard doctor` revisa deckard-c y deckard-python según los lenguajes del banco.
- Extras `c` y `python`: instalan deckard-c o deckard-python junto a deckard.
- El extra `ecosistema` (daedalus, nostromo) ahora instala `deckard-c[ecosistema]`.

### Quitado

- `exercise init-tests`, `init-io-files`, `acsl-tests`, `scaffold`, `diagram-memory` y `cubrir`, `verify
  sanitizers`, `quality signatures` y `export notebook`: están en deckard-c. El nombre viejo dice cuál usar.

## [2027-A.0] - 2026-12-02

### Agregado

- **sitio**: exportar suites de tests C descargables (treadstone y assert.h) (`acb82f1`)
- diagramas de clases plantuml para enunciados java (exercise diagrama-clases) (`1fbcf69`)
- prácticas java como proyectos gradle (deckard practica) (`591791c`)
- sitio html por lenguaje, con relaciones, ayuda, facetas y theme unrn-p2 (`b044162`)
- soporte de ejercicios java/oop y relaciones entre enunciados (`6425985`)
- comando export html con themes, catálogo v2 y build atómico (`ba87023`)
- diagramas pre-generados, datos del grafo y url html para el sitio (`90ac3ee`)
- themes default y unrn-p1 para el sitio html (`1e74505`)
- conversor markdown y directivas myst a html sin myst (`02130a4`)
- **rubric**: indicar cómo llevar las calificaciones a la tarea de Moodle (Ola 46) (`b07c9c5`)
- **cubrir**: driver para arreglos con su largo y enteros de ancho fijo (Ola 45) (`8d7dd39`)
- **cubrir**: no generar casos desde soluciones de relleno y medir las ramas reales (Ola 45) (`e92725b`)
- **sitio**: publicar los diagramas de los enunciados como imagen (`4d8e578`)
- **lint**: firmas, casos de prueba y soluciones verificadas con ripley (`3d142f3`)
- **sitio**: normas de estilo en cada ejercicio e instrucciones en el apunte (`54131d0`)
- **lint**: revisar el banco completo antes de publicar (`0af5e4b`)
- **sitio**: verificar los .ripkg publicados (`37d2072`)
- **sitio**: trazabilidad entre el apunte y el banco de enunciados (`b4fc85a`)
- **plantillas**: página de ejercicio escalonada con desplegables (`4c6056d`)
- **export**: el TOC de myst va entre marcas de myst.yml (`fe58c5e`)
- **ejercicio**: tipo laboratorio (`b122a9f`)
- **export**: sitio MyST del banco con paquetes y catálogo JSON (`d19a36d`)
- **cubrir**: casos de ejercicios de funciones con tyrell (Ola 32) (`acedb4c`)
- **ejercicio**: campos y plantillas del repositorio de enunciados (`5036b84`)
- **guide**: prácticas desde la guía, con librerías y targets del docente para dredd (Ola 30) (`3af550b`)
- **rubric**: nota con la rúbrica sobre lo que evaluó dredd y verify --rubric (`ac32b16`)
- **improve**: cada aspecto envía sólo lo que usa y recibe sólo lo que cambia (`051f049`)
- **improve**: proveedor de IA configurable con yutani.ia: Gemini, servidor local, OpenCode o Claude (N-ECO-26) (`72bb113`)
- **cli**: comandos agrupados en sub-apps con alias deprecados y esquema de ejercicio.yaml con errores en español (N-DECKARD-02) (`930cc4a`)

### Cambiado

- **cli**: sanitizers, diagramas y fuzz delegan en tetsuo, bishop y drake (`378512b`)
- **cli**: usar el TyperConErrores y los textos en español de yutani (N-ECO-14) (`d944859`)

### Corregido

- **diagramas**: no confundir otros bloques plantuml con el diagrama de clases (`0d055af`)
- **diagramas**: dibujar los bloques {dibu} con sync-md para apilar listas de bloques (`f3bc178`)
- **java**: agregar strict=False en zip y sincronizar README (`96eba42`)
- reconocer firmas con funciones callback (`003a56b`)
- **cubrir**: decir por qué no se automatiza antes de pedir tyrell (`fbea125`)
- preservar metadatos al verificar ejercicios (`ee66a24`)
- reconocer firmas con retorno puntero (`f815105`)
- resolver cabeceras locales en pruebas de funciones (`5b34af4`)
- **mensajes**: unificar términos con el apunte en los textos docentes (Ola 43) (`5a4dc4f`)
- **firmas**: una llamada recursiva con return no es una definición (`9fe4771`)
- **sitio**: no enlazar prerrequisitos sin página de tema (`5287b3f`)
- **sitio**: los enlaces al apunte llevan el título de la página (`2d17a08`)
- **init_tests**: la suite para p1_test usa las macros que p1_test tiene (N-DECKARD-07) (`09d8958`)
- **deps**: actualizar brotli, certifi y pillow para resolver alertas de pip-audit (`20437e9`)
- **guias**: export web, quality terms, exercise variant y notebook con guías; mypy en el CI (`a3d7ac6`)
- **sanitizers**: usar la auditoría propia cuando tetsuo no puede instrumentar la solución (`79b383b`)

### Documentación

- aclarar uso de tyrell en deckard exercise cubrir (`929dff8`)
- ubicar el plugin deckard-java en INGCOM-UNRN-PII (`6b4ebe1`)
- java/oop, relaciones, prácticas gradle y especificación de deckard-java (`3c48ab4`)
- roadmap del exportador html sin myst (`befb967`)
- **readme**: actualizar información de contacto (`12430e1`)
- normas de estilo en los ejercicios y reglas nuevas del lint (`4e24211`)
- trazabilidad con el apunte, verificación de paquetes y lint del banco (`8041c75`)
- **readme**: códigos de salida y salida JSON en la referencia generada (N-ECO-09) (`26f380e`)
- **readme**: referencia generada de requisitos por sistema y comandos (N-ECO-09) (`626ee42`)

### Mantenimiento

- **java**: corregir asercion de genericos con espacios (`6b8545c`)
- binario autocontenido de deckard con pyinstaller (`03091d3`)
- **deps**: agregar markdown-it-py, mdit-py-plugins y pygments (`c2e31e8`)
- **deps**: actualizar pines de daedalus, nostromo y mystmd-tools (`e4c4775`)
- **deps**: actualizar pin de yutani a 6e42d7a (`953c229`)
- **deps**: actualizar pin de yutani, org INGCOM-UNRN y opentelemetry-api a 1.45.2 (`ee140ce`)
- **deps**: subir pyasn1 a 0.6.5 por cuatro CVE (`36cda3f`)
- **workflows**: actualizar setup-uv a v7 para soporte nativo de Node 24 (`b7df819`)
- **ruff**: reglas B (bugbear, sin B008) corregidas y exigidas en el CI (`21cb3d7`)
- **deps**: sube yutani a cf49348 (problemas de YAML en español) y alinea fijaciones (`2f36e12`)
- **deps**: subir yutani a 31f79c9 y las herramientas de las que depende (`5566e32`)
- **deps**: subir nostromo a 6469841 (N-NOSTROMO-01, N-ECO-10) (`c8a556d`)
- **pyproject**: apuntar las URLs al repositorio real (N-ECO-11) (`8080315`)
- **deps**: subir yutani a 4b99a42 (N-ECO-14) (`22e912b`)
- **deps**: declarar daedalus y nostromo (extra ecosistema) y myst-tools (extra languagetool) como extras en lugar de importarlos de carpetas hermanas (N-ECO-01) (`ce1ff5d`)
- **cli**: tomar la versión de deckard.__version__ en test_cli_version (`3d4ada4`)

## [Sin publicar]

### Agregado

- **export myst**: los bloques ```` ```estructura ```` de los enunciados se publican como imagen, con el SVG que versiona junto al ejercicio el hook `alucard-diagramas` de alucarD (`diagramas/estructura-<hash>.svg`), copiado junto a la página del ejercicio y de la guía; los ```` ```mermaid ```` pasan a la directiva `{mermaid}`. Un bloque sin su SVG es un error, también en `lint` (regla `diagrama-sin-svg`).
- **trazabilidad con el apunte** (Ola 34): `temas.yaml` declara por tema las páginas del apunte (`apunte`) y las URL de los dos sitios (`sitios`). `export myst` genera una página por tema y enlaza temas y ejercicios a la teoría (con `--apunte`, slugs exactos del TOC del apunte); el catálogo suma `temas`, `url` y `apunte`. `export apunte` escribe en el apunte el bloque «Ejercicios para practicar» de cada tema, entre marcas, y con `--verificar` falla si está desactualizado.
- **export myst**: verifica cada `.ripkg` publicado (hash del catálogo, manifiesto de la práctica, hashes del payload, sin pruebas ocultas) y termina con error si alguno falla.
- **lint**: revisa el banco completo (temario y `dep:<tema>`, ids, YAML que no carga con su motivo, firmas de las funciones, casos de prueba, guías, trazabilidad con el apunte), informa por regla, `--json`, `--estricto` y `--apunte`; `--verificar-soluciones` pasa cada solución por `ripley check`; la compilación del `starter_code` pasa a `--compilar`.
- **export myst**: `reglas` en `temas.yaml` señala en cada ejercicio las normas de estilo del apunte que aplican a su código; el bloque de `export apunte` dice cómo resolver con `ripley run`.
- **export myst**: el sitio MyST del repositorio de enunciados (antes `gestionar_consignas.py` de ese repositorio): páginas de ejercicios y guías, portada, grafo temático desde `temas.yaml`, el `toc` de `myst.yml` (entre los comentarios `# deckard export myst: inicio` y `…: fin`, sin tocar el resto), un `.ripkg` por ejercicio sin pruebas ocultas y `paquetes/catalogo.json` con ejercicios y guías. Pensado para el CI.
- **ejercicio**: `tipo: laboratorio`, además de concepto, práctica guiada, desafío y parcial previo.
- **ejercicio**: `publicar: false` deja el ejercicio en el banco pero fuera del sitio, los paquetes y el catálogo. Esquema JSON regenerado.
- **exercise cubrir**: casos de ejercicios de funciones con un driver generado desde los prototipos, especificaciones de tyrell por función para revisar y la solución de la cátedra (con UBSan en modo trap) como referencia; en `tests/funciones/` (Ola 32).
- **ejercicio**: campos de las plantillas del repositorio de enunciados: `unidad`, `modulo`, `subtema`, `dificultad`, `esfuerzo_lineas_codigo`, `tipo`, `obligatorio`, `prerrequisitos`, `correquisitos`, `siguiente_recomendado`, `referencias_teoria` y `visibilidad_solucion` (con `oculta`, la solución no se exporta nunca); la cabecera `<id>.h` se carga para las plantillas. El itinerario entra en el grafo de dependencias y `verify audit` avisa de referencias rotas. Esquema JSON regenerado.
- **export**: plantillas Markdown/HTML/CSS por defecto tomadas del repositorio de enunciados (metadatos, itinerario en Mermaid, rúbrica, cabecera, MyST); se buscan también en `templates/` junto al banco.

### Cambiado

- **plantillas MyST**: la página de ejercicio es una guía escalonada: tras la consigna van las «Pistas» (antes «Pistas progresivas», al final) y después, en desplegables, la especificación de las funciones, los prototipos de la cabecera y el contrato del enunciado (filtro `desplegar_contratos`); lo mismo en la guía.
- **ejercicio**: `rubrica` es una lista de `{criterio, peso}` (la forma de las plantillas); el mapa `{criterio: peso}` se sigue aceptando al leer. `pesos_rubrica` da el mapa para la calibración y la calificación.

- **guide practica**: crea la práctica desde la guía compuesta sobre plantilla-TP (con su `tp.sh`), con las librerías declaradas en la guía (de la cátedra, a crear o reutilizadas de una guía anterior) y, del lado del docente, `dredd.mk`, las pruebas ocultas y `targets.json` para dredd; si la práctica ya existe, muestra las diferencias (Ola 30).
- **guías**: `librerias` y `targets_docente` en la spec y en la guía compuesta (`compose` los traslada); `spec validate` revisa las librerías reutilizadas y, con `--remoto`, los commits de la cátedra.

### Corregido

- **firmas**: una llamada recursiva como `return buscar(r->izq, c);` se tomaba por una definición con tipo de retorno `return` y el lint informaba un retorno inconsistente.
- **plantillas MyST**: la tabla de especificación de funciones (y las de rúbrica y casos) salía cortada por líneas en blanco entre filas; la solución anidaba ``` dentro de ``` y el desplegable se cerraba antes de tiempo.
- **init_tests**: la suite generada para p1_test no compilaba: usaba `INIT_TESTS` y `ASSERT_EQ`, que p1_test no tiene, `ASSERT_TRUE` con dos argumentos y `assert()` de los bloques de código del banco (N-DECKARD-07).

## [0.2.0] - 2026-09-28

Primera versión con registro de cambios; lo anterior está en el historial de git.

### Agregado

- **cli**: cumplir el contrato de línea de comandos de LINEAMIENTOS §3.2 (N-ECO-04) (`e5ee322`)

### Corregido

- **cli**: mostrar los errores de datos como mensajes en lugar de tracebacks (N-DECKARD-03, N-ECO-05) (`956c7bd`)
- **tipos**: importar los nombres de typing usados en anotaciones (N-ECO-08) (`5709cde`)

### Documentación

- agregar el texto de la licencia GPL-3.0-or-later que declara pyproject (N-ECO-06) (`69e33ec`)
- **cli**: la ayuda de `deckard verify` cita vasquez inject, no ripley harness (N-DECKARD-04) (`d59c39b`)

### Mantenimiento

- **calidad**: verificar errores de Python y dependencias vulnerables (N-ECO-08, N-ECO-13) (`49d3c3e`)
- **deps**: actualizar weasyprint a 70.0 por aviso de seguridad (N-ECO-13) (`5e27742`)
- **deps**: mover las dependencias de desarrollo a dependency-groups (N-ECO-07) (`9e2e7c4`)
