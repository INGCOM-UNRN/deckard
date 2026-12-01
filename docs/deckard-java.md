# deckard-java: prácticas Java como proyectos Gradle

- **Estado:** Implementado (J1–J5): `deckard practica` en `deckard` (`core/practica_gradle.py`, `cli/practica_gradle.py`),
  el plugin en el proyecto `deckard-java` y el binario PyInstaller (`packaging/`, workflow `binario.yml`)
- **Ámbito:** `deckard` (comandos `practica`) + proyecto nuevo `deckard-java` (plugin de Gradle)
- **Actualizado:** 2026-12-01
- **Objetivo:** que la cátedra de Programación 2 pueda **crear una práctica como proyecto Gradle** y **sumarle
  ejercicios del banco** (con su código inicial, sus suites JUnit, la ayuda y los trabajos de los que depende), y
  mantenerla sincronizada con el banco sin copiar a mano.

---

## 1. Motivación

Hoy `deckard` ya entiende un ejercicio Java (`solucion/`, `starter/`, `tests/`, `contrato`, `toolchain`) y sabe
armar **un** proyecto estándar por ejercicio (`deckard.core.java.armar_proyecto`): eso alimenta el `.ripkg`, el
starter repo y la verificación con JUnit. Lo que falta es el nivel de **la práctica**:

1. Un TP de Programación 2 no es un ejercicio suelto: el TP8 se construye sobre el `ArregloDinamico<T>` del TP7
   (`relaciones: amplia`), y un TPI junta la consigna unificada y el anexo de un dominio (`anexo_de`). El alumno
   trabaja en **un** repositorio que crece de práctica en práctica.
2. La cátedra arma hoy esos repositorios a mano (copiar starters, `build.gradle`, `config/checkstyle`, la
   documentación de `./documentacion/PATRONES.md`…) y cada corrección del banco hay que propagarla a mano.
3. Los docentes y ayudantes trabajan en IntelliJ/Gradle: el punto de entrada natural es una tarea de Gradle, no
   un comando de Python.

## 2. Alcance

- **Incluye:** el formato de un proyecto de práctica, los comandos de `deckard` que lo crean, le suman ejercicios
  y lo sincronizan; el plugin de Gradle `deckard-java` que expone esas operaciones como tareas; cómo se traducen
  `relaciones`, `ayuda`, `contrato` y `toolchain` a un proyecto Gradle; verificación y empaquetado desde Gradle.
- **Fuera de alcance:** corrección de entregas de alumnos (es de `dredd`), análisis pedagógico del código (es de
  `ripley`), Maven como formato de la práctica (los ejercicios con `toolchain: maven` se convierten a Gradle al
  sumarse), publicación en Maven Central del plugin en la primera versión (se usa `includeBuild` o un repositorio
  propio).

## 3. Decisiones

| # | Decisión | Por qué |
| :- | :- | :- |
| D1 | **`deckard` es la única fuente de verdad** del formato; el plugin no reimplementa nada: llama a `deckard … --json`. | Ya existe `armar_proyecto`, el análisis de contratos y el empaquetado; duplicarlos en Kotlin los desincroniza. |
| D2 | **Proyecto separado** [`INGCOM-UNRN-PII/deckard-java`](https://github.com/INGCOM-UNRN-PII/deckard-java) para el plugin (Kotlin, Gradle ≥ 8.10, JDK 21). | Ciclo de vida, lenguaje y publicación distintos a los de `deckard` (Python). |
| D3 | La práctica es un **build multiproyecto**: un subproyecto por ejercicio. | Cada ejercicio compila y prueba aislado, y las dependencias entre ejercicios (`amplia`) son dependencias de proyecto explícitas. |
| D4 | Lo generado se registra en **`.deckard/practica.toml`** con hashes. | La sincronización tiene que distinguir lo que vino del banco de lo que editó la cátedra (o el alumno) y no pisarlo. |
| D5 | Las soluciones **nunca** entran en el proyecto del alumno; la variante docente (`--con-soluciones`) es otro proyecto. | Misma regla que el `.ripkg`: el material público no lleva `solucion/`. |

## 4. Formato del proyecto de práctica

Lo habitual es **un repositorio por práctica** (§11.1): `deckard practica nueva tp08 --guia guias/tp08.yaml`.
Los trabajos de base que traen las `relaciones` (el TP7 de un TP8) entran como subproyectos de ese mismo
repositorio.

```text
tp8-2026/                          # una práctica (o un repositorio de cursada que crece TP a TP)
├── settings.gradle.kts            # include(":tp7-2026-arreglos-genericos", ":tp8-2026-secuencias-y-patrones")
├── build.gradle.kts               # convenciones comunes (java, JUnit 5, Checkstyle, PMD), vía el plugin
├── gradle/libs.versions.toml      # versiones (junit, checkstyle, pmd, archunit)
├── config/checkstyle/…            # del starter del ejercicio o de la cátedra
├── config/pmd/…
├── catedra/                       # librería de la cátedra (UNRNException, …) si --catedra es un directorio — subproyecto
│                                  # (o, con --catedra grupo:artefacto:versión, una dependencia Maven)
├── ejercicios/
│   ├── tp7-2026-arreglos-genericos/
│   │   ├── build.gradle.kts       # generado: dependencias según `relaciones`
│   │   ├── README.md              # enunciado + pistas + relaciones + ayuda (el .md publicable de export html)
│   │   ├── src/main/java/…        # starter (nunca solucion/)
│   │   ├── src/test/java/…        # suites públicas (sin hidden/ ni ocultos/)
│   │   ├── src/test/resources/…   # datos de tests/
│   │   └── docs/…                 # ayuda local (documentacion/PATRONES.md…)
│   └── tp8-2026-secuencias-y-patrones/
│       └── …
└── .deckard/
    └── practica.toml              # qué se generó desde qué (ver §6)
```

Lo común de la cátedra que no amerita una librería va en una **plantilla de repositorio** (`--plantilla <dir>`,
§11.3): sus archivos se copian a la raíz y se sincronizan con la misma regla que el resto (y ganan sobre lo que
deckard generaría en la misma ruta, como el workflow o el `.gitignore`); si trae `settings.gradle.kts`,
`build.gradle.kts` o `README.md`, deckard sólo agrega su bloque entre marcas al final.

`settings.gradle.kts`, `build.gradle.kts` y `README.md` de la raíz tienen un **bloque generado** entre las marcas
`deckard practica: inicio` / `deckard practica: fin`: lo de afuera es de la cátedra y no se toca. Las dependencias
entre ejercicios y con la cátedra viven en el bloque de la raíz (`project(":tp8") { plugins.withId("java") {…} }`),
así que valen también para un subproyecto con su propio build.

Un ejercicio que ya trae su propio `build.gradle` en `starter/` se respeta: se toma como `build.gradle(.kts)` del
subproyecto y el plugin sólo le agrega las convenciones que falten (sin pisar bloques existentes).

## 5. Cómo se traduce el banco

| En el banco | En el proyecto Gradle |
| :- | :- |
| `starter/` (paquetes directos o `src/main/java`) | `ejercicios/<id>/src/main/java` (igual que `armar_proyecto`) |
| `tests/*Test.java`, datos de `tests/` | `src/test/java`, `src/test/resources` (sin `hidden/`, `ocultos/`) |
| `contrato.tipos` que el starter no trae | Esqueletos generados (`esqueleto_tipo`): el subproyecto compila desde el primer momento |
| `contrato.reglas` | Tests de arquitectura generados (ArchUnit) en `src/test/java/…/ArquitecturaTest.java` (ver §8) |
| `toolchain` / `version_jdk` | `java { toolchain { languageVersion = … } }`; `maven` se convierte a Gradle |
| `relaciones: amplia` / `reutiliza` | Se suma también el ejercicio de base (si falta) y `implementation(project(":<base>"))` por cada trabajo de la cadena; con `--copiar-base`, sus fuentes se copian en el subproyecto (§11.2) |
| `relaciones: requiere` | Se suma el requerido; sin dependencia de compilación, sólo de orden (`mustRunAfter` de `test`) |
| `relaciones: anexo_de` | El README del anexo incluye (o enlaza) la consigna general; la general no se convierte en subproyecto si no tiene código |
| `relaciones: variante_de` / `alternativa_a` | No se siguen; `practica agregar` avisa que hay variantes |
| `ayuda` con `ruta` | `ejercicios/<id>/docs/<ruta>`; los enlaces del README se reescriben |
| `ayuda` con `apunte` / `url` | Enlace en el README (con la URL publicada del apunte, `sitios.apunte`) |
| Diagramas pre-generados | `docs/diagramas/*.svg`; el primer PlantUML, además, como `diagrama.plantuml` |

## 6. `.deckard/practica.toml`

```toml
[practica]
nombre = "tp8-2026"
banco = "https://github.com/INGCOM-UNRN-PII/enunciados"
commit_banco = "9d53b5f"            # de dónde salió la última sincronización
deckard = "0.3.0"
version_formato = 1

[ejercicios."tp8-2026-secuencias-y-patrones"]
subproyecto = ":tp8-2026-secuencias-y-patrones"
motivo = "pedido"                   # pedido | base (traído por una relación de otro)
traido_por = []

[ejercicios."tp7-2026-arreglos-genericos"]
subproyecto = ":tp7-2026-arreglos-genericos"
motivo = "base"
traido_por = ["tp8-2026-secuencias-y-patrones"]

[archivos]                          # ruta → sha256 de lo que generó deckard
"ejercicios/tp8-2026-secuencias-y-patrones/src/main/java/ar/unrn/Secuencia.java" = "4f0c…"
```

Regla de sincronización: un archivo se actualiza sólo si su hash actual es el registrado (nadie lo tocó); si
cambió de los dos lados, se deja el del proyecto y se escribe `<archivo>.banco` al lado, con un aviso.

## 7. Comandos de `deckard` (nuevo grupo `practica`)

Todos con `--json` (`schema_version: 1`, `ok`, `error`, listas de archivos `creados`/`actualizados`/`conflictos`)
y códigos de salida `0` / `1` (conflictos o ejercicios inválidos) / `2` (uso).

| Comando | Qué hace |
| :- | :- |
| `deckard practica nueva <destino> [--nombre] [--jdk 21] [--catedra <dir o g:a:v>]… [--plantilla <dir>] [--guia <guía>] [-e <id>]… [--con-soluciones] [--copiar-base]` | Crea la práctica (§4), vacía o ya con los ejercicios de la guía. |
| `deckard practica agregar <destino> <id>… [--sin-base] [--con-soluciones]` | Suma ejercicios (y, salvo `--sin-base`, la cadena de `relaciones` de base: `cadena_base`). Con una guía (`--guia guias/tp08.yaml`) suma todos sus ejercicios. |
| `deckard practica quitar <destino> <id>` | Saca un subproyecto (se niega si otro depende de él por `amplia`/`reutiliza`). |
| `deckard practica sincronizar <destino> [--forzar]` | Vuelve a generar desde el banco aplicando la regla de §6. |
| `deckard practica estado <destino>` | Qué ejercicios están, de qué commit, qué difiere del banco. |
| `deckard practica verificar <destino> [<id>…]` | `gradle test` de los subproyectos (alias de la tarea del plugin, para CI sin plugin). |

Implementación en `deckard`: `src/deckard/core/practica_gradle.py` sobre `armar_proyecto`, `generar_test_arquitectura`
y `relaciones.ayudas_locales`; CLI en `src/deckard/cli/practica_gradle.py` (`deckard.core.practica` es otra cosa: las
prácticas de C sobre plantilla-TP de `deckard guide practica`).

## 8. Plugin `deckard-java` (Gradle)

```kotlin
plugins {
    id("ar.unrn.deckard") version "0.1.0"
}

deckard {
    banco = file("../enunciados")          // o una URL git + commit
    ejecutable = "deckard"                 // opcional: si no, $DECKARD_BIN, el PATH o el binario de deckardInstalar
    jdk = 21
    convenciones {
        checkstyle = true                   // usa config/checkstyle si existe
        pmd = true
        arquitectura = true                 // genera ArquitecturaTest desde contrato.reglas
    }
}
```

| Tarea | Llama a | Notas |
| :- | :- | :- |
| `deckardAgregar --ejercicio <id>` | `deckard practica agregar … --json` | Recarga `settings.gradle.kts` al terminar. |
| `deckardSincronizar` | `deckard practica sincronizar … --json` | Falla con la lista de conflictos. |
| `deckardEstado` | `deckard practica estado … --json` | |
| `deckardVerificarContrato` | `deckard bank lint <id> --json` (reglas `contrato`, `arquitectura`) | Sobre la solución docente, en la variante `--con-soluciones`. |
| `deckardEmpaquetar` | `deckard export pack <id>` | Un `.ripkg` por subproyecto, en `build/deckard/`. |
| `deckardInstalar` | descarga | Baja el binario PyInstaller de la release de `deckard` para la plataforma a `~/.cache/deckard/bin/` (§11.4). |
| `test` (convención) | Gradle | JUnit 5 + informes XML que `deckard` ya sabe leer (`leer_informes_junit`). |

Convenciones que aplica el plugin a cada subproyecto: plugin `java`, toolchain, `junit-bom`, `useJUnitPlatform()`,
`encoding UTF-8`, Checkstyle/PMD si hay `config/`, y la tarea `arquitecturaTest` (ArchUnit) generada a partir de
`contrato.reglas`:

| Regla del contrato | Test ArchUnit generado |
| :- | :- |
| `dominio-sin-consola` | `noClasses().that().resideOutsideOfPackages(<paquetes_consola>).and().doNotHaveSimpleName(<con main>).should().accessField(System.class, "out"/"err")` |
| `excepciones-catedra` | `classes().that().areAssignableTo(Exception.class).and().resideInAPackage("ar.unrn..").should().beAssignableTo(<excepciones_base>)` |
| `contratos-javadoc` | Lo sigue revisando `deckard` (es sobre el Javadoc, no sobre los bytecodes). |

Así la misma regla se revisa en dos lugares con la misma fuente: `deckard bank lint` sobre la solución de la
cátedra (sin compilar) y ArchUnit sobre el código del alumno (en su build).

**Binario de deckard (§11.4).** `uv run --with pyinstaller python packaging/construir_binario.py` arma `dist/deckard`
(un solo archivo, sin Python, con los themes y plantillas); el workflow `binario.yml` lo construye para Linux, macOS y
Windows y lo adjunta a cada release `vX.Y.Z` como `deckard-<plataforma>`, que es lo que baja `deckardInstalar`.

## 9. Flujo típico

```bash
# La cátedra arma el repositorio de la cursada 2026 y le suma el TP7
deckard practica nueva p2-2026 --jdk 21 --catedra catedra/
deckard practica agregar p2-2026 tp7-2026-arreglos-genericos

# Más adelante, el TP8 (que amplía el TP7: ya está, sólo se agrega la dependencia)
cd p2-2026 && ./gradlew deckardAgregar --ejercicio tp8-2026-secuencias-y-patrones

# El banco corrige un test del TP7: se propaga sin pisar lo editado
./gradlew deckardSincronizar
```

## 10. Hitos

| Hito | Entregable | Verificación |
| :- | :- | :- |
| J1 — Formato | `core/practica.py`: `nueva`, `agregar` (con cadena de base), `.deckard/practica.toml`. | `pytest`: proyecto generado compila con `gradle build` (marcado lento) y no contiene `solucion/`. |
| J2 — Sincronización | `sincronizar`, `estado`, `quitar`; regla de conflictos (§6). | `pytest` de los cuatro casos (sin cambios, cambio en banco, cambio local, ambos). |
| J3 — Plugin mínimo | `deckard-java` con `deckardAgregar`, `deckardSincronizar`, `deckardEstado` y convenciones. | Gradle TestKit sobre un banco de prueba. |
| J4 — Arquitectura | Generación de `ArquitecturaTest` desde `contrato.reglas`; `deckardVerificarContrato`. | TestKit: una violación hace fallar `test`. |
| J5 — Empaquetado y CI | `deckardEmpaquetar`; workflow de ejemplo para el repositorio de la cursada. | CI verde sobre el TP7 + TP8 reales. |

Estado: J1–J4 implementados y probados (`tests/test_practica_gradle.py`, con `DECKARD_TEST_GRADLE=1` el de punta a
punta con Gradle real y ArchUnit; TestKit en `deckard-java`). J5: `deckardEmpaquetar`, el workflow `pruebas.yml` que
deckard genera en cada práctica y el binario; falta correr el CI sobre el TP7 + TP8 reales (su starter del TP8 tiene
hoy un `import` roto que `deckard bank lint --compilar` informa).

## 11. Preguntas abiertas (resueltas)

1. **Repositorio por práctica o por cursada.** El formato soporta los dos; la experiencia de los TP7 → TP8 → TPI
   sugiere uno por cursada que crece, pero GitHub Classroom crea uno por asignación.
2. **`amplia` como dependencia o como copia.** Con dependencia de proyecto, el TP8 usa el `ArregloDinamico<T>` del
   TP7 tal como lo dejó el alumno (lo pedagógicamente buscado); con copia, cada TP es autónomo pero se duplica
   código. Se propone dependencia por omisión y `--copiar-base` como opción.
3. **Librería de cátedra.** ¿`UNRNException` y compañía viven en el banco (un ejercicio `rol_familia: libreria`)
   o en un artefacto Maven propio? Afecta a `--catedra`.
4. **Ejecución de `deckard` desde Gradle.** `uvx` resuelve la instalación, pero exige Python en las máquinas del
   laboratorio; alternativa: distribuir `deckard` como binario (PyInstaller) junto al plugin.

1. uno por practica es lo habitual
2. ok
3. librerias de cátedra, pero tambien pueden ser parte de la plantilla de repositorio (si es algo comun pero que no termina ameritando una librería)
4. como binario pynstaller es una excelente idea
**Cómo quedó implementado:**

1. Un repositorio por práctica: `deckard practica nueva <tp> --guia <guía>`; los trabajos de base que piden las
   `relaciones` entran como subproyectos del mismo repositorio (`--sin-base` para no traerlos).
2. Dependencia de proyecto por omisión (cada trabajo de la cadena de base) y `--copiar-base` para copiar sus fuentes.
3. `--catedra` acepta un directorio (pasa a ser el subproyecto `:catedra`, del que dependen todos los ejercicios) o
   coordenadas `grupo:artefacto:versión` (dependencia Maven), y se puede repetir; `--plantilla <dir>` copia una
   plantilla de repositorio con lo común que no amerita librería, registrada para sincronizarse como el resto.
4. Binario PyInstaller (`packaging/construir_binario.py`, workflow `binario.yml`); el plugin lo busca como
   `$DECKARD_BIN`, en el PATH o en `~/.cache/deckard/bin/` (`gradle deckardInstalar`).
