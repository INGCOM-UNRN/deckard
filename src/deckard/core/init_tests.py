"""Generación e inicialización de suites de prueba basadas en aserciones C (p1_test / assert)."""

from __future__ import annotations

import re

from pathlib import Path
from typing import Dict, List, Optional

from deckard.core.models import Ejercicio


def _c_texto(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace('"', '\\"')


def _c_escape_string(texto: str) -> str:
    """Escapa una cadena arbitraria para incrustarla como literal C."""
    out: list[str] = []
    for ch in texto:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 32:
            out.append(f"\\x{ord(ch):02x}")
        else:
            out.append(ch)
    return "".join(out)


def _ident_c(texto: str) -> str:
    """Normaliza un nombre arbitrario a un fragmento válido de identificador C."""
    limpio = re.sub(r"[^a-zA-Z0-9_]", "_", texto).strip("_")
    return limpio or "caso"


def _a_p1_test(linea: str) -> str:
    """Un bloque de código del banco escrito con assert() pasa a las aserciones de p1_test."""
    return re.sub(r"\bassert\s*\(", "ASSERT_TRUE(", linea)


def _runner_p1(ej: Ejercicio, nombres: list[str]) -> list[str]:
    # TEST_SUITE_BEGIN_ARGS es el arranque de p1_test (INIT_TESTS no existe: la suite no compilaba).
    return (["int main(int argc, char **argv) {", f'    TEST_SUITE_BEGIN_ARGS("{_c_texto(ej.titulo)}", argc, argv);']
            + [f"    RUN_TEST({n});" for n in nombres] + ["    return TEST_REPORT();", "}"])


def _generar_suite_io_c(
    ej: Ejercicio,
    tests_casos: List[Dict[str, str]],
    usa_p1: bool,
) -> str:
    """Genera una suite C11 para casos .in/.out ejecutando el binario compilado del ejercicio."""
    bin_esc = _c_escape_string(ej.id)
    tmp_esc = _c_escape_string(f"/tmp/p1_test_in_{_ident_c(ej.id)}.txt")
    lineas: list[str] = [
        "/* Test suite generada automáticamente por Deckard (casos de E/S) */",
        f"/* Compilar programa: gcc -Wall -Wextra -std=c11 {ej.id}.c -lm -o {ej.id} */",
    ]
    if usa_p1:
        lineas.append(f"/* Compilar tests:    gcc -Wall -Wextra -std=c11 test_{ej.id}_treadstone.c -lp1_test -o test_{ej.id} && ./test_{ej.id} */")
    else:
        lineas.append(f"/* Compilar tests:    gcc -Wall -Wextra -std=c11 test_{ej.id}_assert.c -o test_{ej.id} && ./test_{ej.id} */")
    lineas += [
        "#ifndef _POSIX_C_SOURCE",
        "#define _POSIX_C_SOURCE 200809L",
        "#endif",
        "#include <stdio.h>",
        "#include <stdlib.h>",
        "#include <stdbool.h>",
        "#include <string.h>",
        '#include "p1_test.h"' if usa_p1 else "#include <assert.h>",
        "",
        f'#define EJERCICIO_BIN "./{bin_esc}"',
        f'#define EJERCICIO_TMP_IN "{tmp_esc}"',
        "",
        "static int ejecutar_caso(const char *entrada, char *salida, size_t max_salida) {",
        '    FILE *fin = fopen(EJERCICIO_TMP_IN, "wb");',
        "    if (!fin) {",
        "        return -1;",
        "    }",
        "    if (entrada && *entrada) {",
        "        fwrite(entrada, 1, strlen(entrada), fin);",
        "    }",
        "    fclose(fin);",
        "",
        "    char cmd[512];",
        '    snprintf(cmd, sizeof(cmd), "%s < %s", EJERCICIO_BIN, EJERCICIO_TMP_IN);',
        '    FILE *pipe = popen(cmd, "r");',
        "    if (!pipe) {",
        "        remove(EJERCICIO_TMP_IN);",
        "        return -1;",
        "    }",
        "    size_t total = 0;",
        "    size_t n = 0;",
        "    while (total + 1 < max_salida &&",
        "           (n = fread(salida + total, 1, max_salida - 1 - total, pipe)) > 0) {",
        "        total += n;",
        "    }",
        "    salida[total] = '\\0';",
        "    int status = pclose(pipe);",
        "    remove(EJERCICIO_TMP_IN);",
        "    return status;",
        "}",
        "",
    ]

    nombres_tests: list[str] = []
    for i, caso in enumerate(tests_casos, 1):
        nombre_caso = _ident_c(caso.get("nombre") or f"{i}")
        nombre_t = f"test_caso_{i}_{nombre_caso}"
        nombres_tests.append(nombre_t)
        entrada = _c_escape_string(caso.get("entrada", caso.get("in", "")))
        salida = _c_escape_string(caso.get("salida", caso.get("out", "")))
        if usa_p1:
            lineas += [
                f"TEST({nombre_t}) {{",
                "    char salida[8192];",
                f'    int status = ejecutar_caso("{entrada}", salida, sizeof(salida));',
                "    ASSERT_INT_EQ(0, status);",
                f'    ASSERT_STR_EQ("{salida}", salida);',
                "}",
                "",
            ]
        else:
            lineas += [
                f"void {nombre_t}(void) {{",
                "    char salida[8192];",
                f'    int status = ejecutar_caso("{entrada}", salida, sizeof(salida));',
                "    assert(status == 0);",
                f'    assert(strcmp(salida, "{salida}") == 0);',
                f'    printf("  [OK] {nombre_t}\\n");',
                "}",
                "",
            ]

    if usa_p1:
        lineas += _runner_p1(ej, nombres_tests)
    else:
        lineas.append("int main(void) {")
        lineas.append(f'    printf("=== Suite de Pruebas: {_c_texto(ej.titulo)} ===\\n");')
        for nt in nombres_tests:
            lineas.append(f"    {nt}();")
        lineas.append('    printf(">>> Todas las aserciones se cumplieron exitosamente. <<<\\n");')
        lineas.append("    return 0;")
        lineas.append("}")

    return "\n".join(lineas) + "\n"


def generar_suite_tests_c(
    ej: Ejercicio,
    framework: str = "p1_test",
    tests_casos: Optional[List[Dict[str, str]]] = None,
) -> str:
    """Genera código fuente C para una suite de pruebas unitarias del ejercicio."""
    fw = framework.lower().strip()
    usa_p1 = "p1" in fw or "lib" in fw

    funciones = ej.funciones
    tests_fn = ej.tests_funciones

    if not tests_fn and tests_casos:
        return _generar_suite_io_c(ej, tests_casos, usa_p1)

    lineas: list[str] = []
    lineas.append("/* Test suite generada automáticamente por Deckard */")
    if usa_p1:
        lineas.append(f"/* Compilar: gcc -Wall -Wextra -std=c11 test_{ej.id}_treadstone.c {ej.id}.c -lp1_test -lm -o test_{ej.id} && ./test_{ej.id} */")
    else:
        lineas.append(f"/* Compilar: gcc -Wall -Wextra -std=c11 test_{ej.id}_assert.c {ej.id}.c -lm -o test_{ej.id} && ./test_{ej.id} */")
    lineas.append("#include <stdio.h>")
    lineas.append("#include <stdlib.h>")
    lineas.append("#include <stdbool.h>")
    lineas.append("#include <string.h>")
    lineas.append("#include <math.h>")
    lineas.append("#include <limits.h>")

    if usa_p1:
        lineas.append('#include "p1_test.h"')
    else:
        lineas.append("#include <assert.h>")

    lineas.append(f'#include "{ej.id}.h"')
    lineas.append("")

    if not funciones and not tests_fn:
        # Template básico
        if usa_p1:
            lineas.append('TEST(test_inicial) {')
            lineas.append('    ASSERT_TRUE_MSG(true, "Verificación básica de inicialización");')
            lineas.append('}')
            lineas.append("")
            lineas += _runner_p1(ej, ["test_inicial"])
        else:
            lineas.append('void test_inicial(void) {')
            lineas.append('    assert(true);')
            lineas.append('    printf("  [OK] test_inicial pasado con éxito.\\n");')
            lineas.append('}')
            lineas.append("")
            lineas.append('int main(void) {')
            lineas.append(f'    printf("=== Suite: {ej.titulo} ===\\n");')
            lineas.append('    test_inicial();')
            lineas.append('    printf("Todos los tests pasaron exitosamente.\\n");')
            lineas.append('    return 0;')
            lineas.append('}')
        return "\n".join(lineas) + "\n"

    # Generar casos para cada función o tests_funciones definidos
    nombres_tests: list[str] = []

    if tests_fn:
        for i, tf in enumerate(tests_fn):
            nombre_t = f"test_{tf.funcion}_{i+1}"
            nombres_tests.append(nombre_t)
            if usa_p1:
                lineas.append(f"TEST({nombre_t}) {{")
                if tf.descripcion:
                    lineas.append(f"    /* {tf.descripcion} */")
                if tf.codigo:
                    for cl in tf.codigo.strip().splitlines():
                        lineas.append(f"    {_a_p1_test(cl)}")
                elif tf.args is not None and tf.retorno_esperado is not None:
                    llamada = f"{tf.funcion}({tf.args})"
                    lineas.append(f'    ASSERT_TRUE_MSG(({llamada}) == ({tf.retorno_esperado}), '
                                  f'"{_c_texto(llamada)} tendría que dar {_c_texto(tf.retorno_esperado)}");')
                elif tf.args is not None:
                    lineas.append(f"    {tf.funcion}({tf.args});")
                if tf.postcondiciones:
                    lineas.append(f"    ASSERT_TRUE({tf.postcondiciones});")
                lineas.append("}")
            else:
                lineas.append(f"void {nombre_t}(void) {{")
                if tf.descripcion:
                    lineas.append(f"    /* {tf.descripcion} */")
                if tf.codigo:
                    for cl in tf.codigo.strip().splitlines():
                        lineas.append(f"    {cl}")
                elif tf.args is not None and tf.retorno_esperado is not None:
                    lineas.append(f"    assert({tf.funcion}({tf.args}) == {tf.retorno_esperado});")
                elif tf.args is not None:
                    lineas.append(f"    {tf.funcion}({tf.args});")
                if tf.postcondiciones:
                    lineas.append(f"    assert({tf.postcondiciones});")
                lineas.append(f'    printf("  [OK] {nombre_t}\\n");')
                lineas.append("}")
            lineas.append("")
    else:
        for fn in funciones:
            nombre_t = f"test_{fn.nombre}_basico"
            nombres_tests.append(nombre_t)
            if usa_p1:
                lineas.append(f"TEST({nombre_t}) {{")
                lineas.append(f"    /* Probar invocación básica de {fn.nombre} */")
                params = fn.parametros.strip()
                if not params or params == "void":
                    if fn.retorno == "void":
                        lineas.append(f"    {fn.nombre}();")
                        lineas.append('    ASSERT_TRUE_MSG(true, "Ejecución sin fallos");')
                    else:
                        lineas.append(f"    ASSERT_TRUE(({fn.nombre}()) == 0);")
                else:
                    lineas.append(f"    // TODO: Configurar parámetros ({params}) y verificar resultado")
                    lineas.append('    ASSERT_TRUE_MSG(true, "Stub de test");')
                lineas.append("}")
            else:
                lineas.append(f"void {nombre_t}(void) {{")
                lineas.append(f"    /* Probar invocación básica de {fn.nombre} */")
                params = fn.parametros.strip()
                if not params or params == "void":
                    if fn.retorno == "void":
                        lineas.append(f"    {fn.nombre}();")
                    else:
                        lineas.append(f"    assert({fn.nombre}() == 0);")
                else:
                    lineas.append(f"    // TODO: Configurar parámetros ({params})")
                lineas.append(f'    printf("  [OK] {nombre_t}\\n");')
                lineas.append("}")
            lineas.append("")

    # Runner main
    if usa_p1:
        lineas += _runner_p1(ej, nombres_tests)
    else:
        lineas.append("int main(void) {")
        lineas.append(f'    printf("=== Suite de Pruebas: {ej.titulo} ===\\n");')
        for nt in nombres_tests:
            lineas.append(f"    {nt}();")
        lineas.append('    printf(">>> Todas las aserciones se cumplieron exitosamente. <<<\\n");')
        lineas.append("    return 0;")
        lineas.append("}")

    return "\n".join(lineas) + "\n"


def generar_makefile_test(ej: Ejercicio, framework: str = "p1_test") -> str:
    """Genera un Makefile auxiliar para compilar y correr la suite de tests."""
    usa_p1 = "p1" in framework.lower()
    cflags = "-Wall -Wextra -std=c11 -g"
    if usa_p1:
        cflags += " -I. -Iinclude -I../../include -I../include"
        libs = "-L. -Lbuild -L../../build -L../build -lp1_test"
    else:
        libs = ""

    return f"""# Makefile para tests de {ej.id}
CC ?= gcc
CFLAGS = {cflags}
LDFLAGS = {libs}

all: test

test: test_{ej.id}
\t./test_{ej.id}

test_{ej.id}: tests/test_{ej.id}.c {ej.id}.c
\t$(CC) $(CFLAGS) -o $@ $^ $(LDFLAGS)

clean:
\trm -f test_{ej.id} *.o
"""


def inicializar_tests_ejercicio(
    dir_ejercicio: Path,
    framework: str = "p1_test",
    sobrescribir: bool = False,
) -> Path:
    """Inicializa la carpeta tests/ y crea el archivo test_<id>.c en dir_ejercicio."""
    from deckard.core.bank import cargar_ejercicio
    ej = cargar_ejercicio(dir_ejercicio)

    tests_dir = dir_ejercicio / "tests"
    tests_dir.mkdir(parents=True, exist_ok=True)

    test_file = tests_dir / f"test_{ej.id}.c"
    if test_file.exists() and not sobrescribir:
        return test_file

    contenido = generar_suite_tests_c(ej, framework=framework)
    test_file.write_text(contenido, encoding="utf-8")

    # Header si no existe
    h_file = dir_ejercicio / f"{ej.id}.h"
    if not h_file.exists() and ej.funciones:
        h_file.write_text(ej.generar_cabecera_c(), encoding="utf-8")

    # Makefile auxiliar de tests si no existe
    mk_test = dir_ejercicio / "Makefile.test"
    if not mk_test.exists():
        mk_test.write_text(generar_makefile_test(ej, framework), encoding="utf-8")

    return test_file
