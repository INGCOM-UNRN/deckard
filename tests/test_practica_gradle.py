"""Pruebas de `deckard practica`: prácticas Java como proyectos Gradle (docs/deckard-java.md)."""

import json
import os
import shutil
import tomllib
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from deckard.cli import app
from deckard.core.practica_gradle import (
    ARCHIVO_REGISTRO,
    PracticaError,
    agregar_ejercicios,
    estado_practica,
    nueva_practica,
    quitar_ejercicio,
    sincronizar,
    verificar_practica,
)

runner = CliRunner()

ARREGLO = '''package ar.unrn.arreglos;

/** Arreglo dinámico genérico (TP7). */
public class ArregloDinamico<T> {
    private Object[] datos = new Object[4];
    private int cantidad;

    public void agregar(T x) {
        if (cantidad == datos.length) {
            datos = java.util.Arrays.copyOf(datos, cantidad * 2);
        }
        datos[cantidad++] = x;
    }

    @SuppressWarnings("unchecked")
    public T obtener(int i) {
        return (T) datos[i];
    }

    public int tamanio() {
        return cantidad;
    }
}
'''
ARREGLO_STARTER = '''package ar.unrn.arreglos;

public class ArregloDinamico<T> {
    public void agregar(T x) { throw new UnsupportedOperationException("TODO"); }
    public T obtener(int i) { throw new UnsupportedOperationException("TODO"); }
    public int tamanio() { throw new UnsupportedOperationException("TODO"); }
}
'''
ARREGLO_TEST = '''package ar.unrn.arreglos;

import org.junit.jupiter.api.Assertions;
import org.junit.jupiter.api.Test;

class ArregloDinamicoTest {
    @Test
    void crece() {
        ArregloDinamico<Integer> a = new ArregloDinamico<>();
        for (int i = 0; i < 10; i++) a.agregar(i);
        Assertions.assertEquals(10, a.tamanio());
        Assertions.assertEquals(7, a.obtener(7));
    }
}
'''
PILA = '''package ar.unrn.secuencias;

import ar.unrn.arreglos.ArregloDinamico;

/** Pila sobre el ArregloDinamico del TP7. */
public class Pila<T> {
    private final ArregloDinamico<T> datos = new ArregloDinamico<>();

    public void apilar(T x) {
        datos.agregar(x);
    }

    public T tope() throws PilaVaciaException {
        if (datos.tamanio() == 0) {
            throw new PilaVaciaException("vacía");
        }
        return datos.obtener(datos.tamanio() - 1);
    }
}
'''
EXCEPCION = '''package ar.unrn.secuencias;

public class PilaVaciaException extends UNRNException {
    public PilaVaciaException(String m) { super(m); }
}
'''
CATEDRA = '''package ar.unrn.secuencias;

/** Excepción base de la cátedra. */
public class UNRNException extends Exception {
    public UNRNException(String m) { super(m); }
}
'''
PILA_TEST = '''package ar.unrn.secuencias;

import org.junit.jupiter.api.Assertions;
import org.junit.jupiter.api.Test;

class PilaTest {
    @Test
    void apilaYMiraElTope() throws Exception {
        Pila<String> p = new Pila<>();
        p.apilar("a");
        p.apilar("b");
        Assertions.assertEquals("b", p.tope());
    }

    @Test
    void vacia() {
        Assertions.assertThrows(PilaVaciaException.class, () -> new Pila<String>().tope());
    }
}
'''


def _escribir(raiz: Path, archivos: dict) -> None:
    for rel, texto in archivos.items():
        f = raiz / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(texto, encoding="utf-8")


def _ejercicio(banco: Path, eid: str, meta: dict, archivos: dict, enunciado: str = "Consigna.") -> Path:
    d = banco / "t" / eid
    d.mkdir(parents=True)
    datos = {"id": eid, "titulo": eid.upper(), "tema": "t", "bloom": 3, "minutos_estimados": 60, **meta}
    (d / "ejercicio.yaml").write_text(yaml.safe_dump(datos, allow_unicode=True), encoding="utf-8")
    (d / "enunciado.md").write_text(enunciado, encoding="utf-8")
    _escribir(d, archivos)
    return d


@pytest.fixture()
def banco(tmp_path) -> Path:
    """TP7 (ArregloDinamico), TP8 que lo amplía (Pila, con contrato y reglas), un TPI general y su anexo."""
    b = tmp_path / "enunciados" / "banco"
    _ejercicio(b, "tp7", {}, {"starter/ar/unrn/arreglos/ArregloDinamico.java": ARREGLO_STARTER,
                              "solucion/ar/unrn/arreglos/ArregloDinamico.java": ARREGLO,
                              "tests/ar/unrn/arreglos/ArregloDinamicoTest.java": ARREGLO_TEST})
    _ejercicio(b, "tp8", {
        "relaciones": [{"tipo": "amplia", "ejercicio": "tp7", "artefactos": ["ArregloDinamico<T>"]}],
        "ayuda": [{"titulo": "Niveles", "ruta": "documentacion/PATRONES.md"}],
        "contrato": {"tipos": [{"nombre": "Pila", "paquete": "ar.unrn.secuencias", "genericos": "<T>",
                                "metodos": [{"nombre": "apilar", "parametros": "T x"},
                                            {"nombre": "tope", "retorno": "T", "throws": ["PilaVaciaException"]}]}],
                     "reglas": ["dominio-sin-consola", "excepciones-catedra"]},
    }, {"starter/ar/unrn/secuencias/PilaVaciaException.java": EXCEPCION,
        "solucion/ar/unrn/secuencias/Pila.java": PILA,
        "tests/ar/unrn/secuencias/PilaTest.java": PILA_TEST,
        "tests/hidden/ar/unrn/secuencias/OcultoTest.java": PILA_TEST.replace("PilaTest", "OcultoTest"),
        "starter/config/checkstyle/checkstyle.xml": "<module name=\"Checker\"/>\n",
        "documentacion/PATRONES.md": "# Patrones\n"},
        enunciado="Usá el `ArregloDinamico<T>`. Consulte `./documentacion/PATRONES.md`.\n\n```plantuml\nclass Pila\n```\n")
    _ejercicio(b, "tpi", {}, {}, enunciado="Consigna general del TPI: reglas comunes.")
    _ejercicio(b, "tpi-bib", {"relaciones": [{"tipo": "anexo_de", "ejercicio": "tpi"}, {"tipo": "reutiliza", "ejercicio": "tp8"}]},
               {"starter/ar/unrn/bib/Biblioteca.java": "package ar.unrn.bib;\npublic class Biblioteca {}\n"})
    _ejercicio(b, "c-suma", {"lenguaje": "c"}, {"solucion.c": "int main(void){return 0;}\n"})
    (tmp_path / "catedra" / "ar" / "unrn" / "secuencias").mkdir(parents=True)
    (tmp_path / "catedra" / "ar" / "unrn" / "secuencias" / "UNRNException.java").write_text(CATEDRA)
    return b


def _registro(destino: Path) -> dict:
    return tomllib.loads((destino / ARCHIVO_REGISTRO).read_text())


# ---------------------------------------------------------------------------
# J1: formato y agregar
# ---------------------------------------------------------------------------

def test_nueva_y_agregar_con_cadena_de_base(banco, tmp_path):
    destino = tmp_path / "tp08"
    nueva_practica(destino, banco, catedra=[str(tmp_path / "catedra")])
    res = agregar_ejercicios(destino, ["tp8"])
    assert res.ok and res.agregados == ["tp7", "tp8"] and res.ejercicios == ["tp7", "tp8"]
    reg = _registro(destino)
    assert reg["ejercicios"]["tp7"]["motivo"] == "base" and reg["ejercicios"]["tp7"]["traido_por"] == ["tp8"]
    assert reg["ejercicios"]["tp8"]["motivo"] == "pedido"

    settings = (destino / "settings.gradle.kts").read_text()
    assert 'include(":tp8")' in settings and 'project(":tp7").projectDir = file("ejercicios/tp7")' in settings
    assert 'include(":catedra")' in settings
    raiz = (destino / "build.gradle.kts").read_text()
    assert '"implementation"(project(":tp7"))' in raiz and '"implementation"(project(":catedra"))' in raiz

    tp8 = destino / "ejercicios" / "tp8"
    assert (tp8 / "src/main/java/ar/unrn/secuencias/PilaVaciaException.java").is_file()
    # Pila no está en el starter: sale el esqueleto del contrato; nunca la solución.
    pila = (tp8 / "src/main/java/ar/unrn/secuencias/Pila.java").read_text()
    assert "UnsupportedOperationException" in pila and "ArregloDinamico" not in pila
    assert "UnsupportedOperationException" in (destino / "ejercicios/tp7/src/main/java/ar/unrn/arreglos/ArregloDinamico.java").read_text()
    assert (tp8 / "src/test/java/ar/unrn/secuencias/PilaTest.java").is_file()
    assert not any("Oculto" in p.name for p in destino.rglob("*.java"))
    arq = (tp8 / "src/test/java/ar/unrn/secuencias/ArquitecturaTest.java").read_text()
    assert "@AnalyzeClasses(packages = \"ar.unrn.secuencias\"" in arq and "excepcionesDeCatedra" in arq
    assert "testImplementation(libs.archunit)" in (tp8 / "build.gradle.kts").read_text()
    assert "testImplementation(libs.archunit)" not in (destino / "ejercicios/tp7/build.gradle.kts").read_text()
    assert (destino / "config/checkstyle/checkstyle.xml").is_file()  # config/ es común
    assert (tp8 / "docs/documentacion/PATRONES.md").is_file() and (tp8 / "diagrama.plantuml").is_file()
    readme = (tp8 / "README.md").read_text()
    assert "Consulte `docs/documentacion/PATRONES.md`" in readme
    assert "**Amplía** [TP7](../tp7/README.md) (`ArregloDinamico<T>`)" in readme
    assert "ripley run" not in readme and ".ripkg" not in readme
    assert (destino / "catedra/src/main/java/ar/unrn/secuencias/UNRNException.java").is_file()
    assert "`java-library`" in (destino / "catedra/build.gradle.kts").read_text()
    indice = (destino / "README.md").read_text()
    assert "[TP8](ejercicios/tp8/README.md)" in indice and "base de tp8" in indice
    for raiz_archivo in ("gradle/libs.versions.toml", ".gitignore", ".github/workflows/pruebas.yml"):
        assert (destino / raiz_archivo).is_file()


def test_anexo_trae_la_consigna_general_sin_subproyecto(banco, tmp_path):
    destino = tmp_path / "tpi"
    nueva_practica(destino, banco)
    res = agregar_ejercicios(destino, ["tpi-bib"])
    assert res.ejercicios == ["tp7", "tp8", "tpi-bib"]  # tpi no tiene código: no es subproyecto
    readme = (destino / "ejercicios/tpi-bib/README.md").read_text()
    assert "## 📜 Consigna general: TPI" in readme and "reglas comunes" in readme
    raiz = (destino / "build.gradle.kts").read_text()
    assert raiz.count('project(":tpi-bib")') == 1 and '"implementation"(project(":tp7"))' in raiz.split('project(":tpi-bib")')[1]


def test_sin_base_y_copiar_base(banco, tmp_path):
    a = tmp_path / "a"
    nueva_practica(a, banco)
    assert agregar_ejercicios(a, ["tp8"], sin_base=True).ejercicios == ["tp8"]
    assert "tp7" not in (a / "build.gradle.kts").read_text()
    b = tmp_path / "b"
    nueva_practica(b, banco, copiar_base=True)
    agregar_ejercicios(b, ["tp8"])
    assert (b / "ejercicios/tp8/src/main/java/ar/unrn/arreglos/ArregloDinamico.java").is_file()
    assert 'project(":tp7"))' not in (b / "build.gradle.kts").read_text()


def test_con_soluciones_y_coordenadas_de_catedra(banco, tmp_path):
    d = tmp_path / "docente"
    nueva_practica(d, banco, con_soluciones=True, catedra=["ar.unrn:catedra:1.2.0"])
    agregar_ejercicios(d, ["tp8"])
    assert "ArregloDinamico" in (d / "ejercicios/tp8/src/main/java/ar/unrn/secuencias/Pila.java").read_text()
    assert '"implementation"("ar.unrn:catedra:1.2.0")' in (d / "build.gradle.kts").read_text()


def test_errores(banco, tmp_path):
    d = tmp_path / "p"
    nueva_practica(d, banco)
    with pytest.raises(PracticaError, match="ya es una práctica"):
        nueva_practica(d, banco)
    with pytest.raises(PracticaError, match="es un ejercicio de C"):
        agregar_ejercicios(d, ["c-suma"])
    with pytest.raises(PracticaError, match="No hay ningún ejercicio"):
        agregar_ejercicios(d, ["no-existe"])
    with pytest.raises(PracticaError, match="no es una práctica"):
        agregar_ejercicios(tmp_path / "otra", ["tp8"], banco)
    with pytest.raises(PracticaError, match="coordenadas Maven"):
        nueva_practica(tmp_path / "q", banco, catedra=["no/existe"])


def test_plantilla_de_repositorio(banco, tmp_path):
    plantilla = tmp_path / "plantilla"
    _escribir(plantilla, {".github/workflows/pruebas.yml": "name: propio\n", "LICENSE": "GPL\n",
                          "comun/Util.java": "class Util {}\n", "README.md": "# TP de la cátedra\n\nIntro propia.\n"})
    d = tmp_path / "p"
    nueva_practica(d, banco, plantilla=plantilla)
    agregar_ejercicios(d, ["tp7"])
    assert (d / ".github/workflows/pruebas.yml").read_text() == "name: propio\n"  # la plantilla gana
    assert (d / "LICENSE").is_file() and (d / "comun/Util.java").is_file()
    readme = (d / "README.md").read_text()
    assert readme.startswith("# TP de la cátedra") and "Intro propia." in readme and "ejercicios/tp7/README.md" in readme
    assert _registro(d)["archivos"]["LICENSE"]["origen"] == "plantilla"


# ---------------------------------------------------------------------------
# J2: sincronizar, estado, quitar
# ---------------------------------------------------------------------------

def test_sincronizar_los_cuatro_casos(banco, tmp_path):
    d = tmp_path / "p"
    nueva_practica(d, banco)
    agregar_ejercicios(d, ["tp8"])
    test_banco = banco / "t/tp8/tests/ar/unrn/secuencias/PilaTest.java"
    test_prac = d / "ejercicios/tp8/src/test/java/ar/unrn/secuencias/PilaTest.java"
    readme_prac = d / "ejercicios/tp8/README.md"
    excepcion = d / "ejercicios/tp8/src/main/java/ar/unrn/secuencias/PilaVaciaException.java"

    # 1. Sin cambios: nada que hacer.
    res = sincronizar(d)
    assert res.ok and not (res.creados or res.actualizados or res.borrados)

    # 2. Cambio en el banco, nadie lo tocó en la práctica: se actualiza.
    test_banco.write_text(PILA_TEST.replace('"b"', '"b" /* corregido */'))
    res = sincronizar(d)
    assert res.ok and "ejercicios/tp8/src/test/java/ar/unrn/secuencias/PilaTest.java" in res.actualizados
    assert "corregido" in test_prac.read_text()

    # 3. Cambio local, el banco sigue igual: se respeta.
    excepcion.write_text(EXCEPCION + "// comentario del docente\n")
    assert sincronizar(d).ok and "comentario del docente" in excepcion.read_text()

    # 4. Cambió de los dos lados: queda el local, el del banco en .banco, y sale con conflicto.
    readme_prac.write_text(readme_prac.read_text() + "\nNota local.\n")
    (banco / "t/tp8/enunciado.md").write_text("Consigna nueva.\n")
    res = sincronizar(d)
    assert not res.ok and res.conflictos == ["ejercicios/tp8/README.md"]
    assert "Nota local." in readme_prac.read_text()
    assert "Consigna nueva." in (d / "ejercicios/tp8/README.md.banco").read_text()
    estado = estado_practica(d)
    assert "ejercicios/tp8/README.md" in estado["conflictos_pendientes"]
    assert "ejercicios/tp8/src/main/java/ar/unrn/secuencias/PilaVaciaException.java" in estado["modificados_en_practica"]
    # --forzar pisa.
    res = sincronizar(d, forzar=True)
    assert res.ok and "Nota local." not in readme_prac.read_text()
    assert not (d / "ejercicios/tp8/README.md.banco").exists()


def test_archivo_que_deja_de_salir_del_banco(banco, tmp_path):
    d = tmp_path / "p"
    nueva_practica(d, banco)
    agregar_ejercicios(d, ["tp8"])
    (banco / "t/tp8/starter/ar/unrn/secuencias/PilaVaciaException.java").unlink()
    res = sincronizar(d)
    assert "ejercicios/tp8/src/main/java/ar/unrn/secuencias/PilaVaciaException.java" in res.borrados


def test_bloques_generados_respetan_lo_de_afuera(banco, tmp_path):
    d = tmp_path / "p"
    nueva_practica(d, banco)
    settings = d / "settings.gradle.kts"
    settings.write_text(settings.read_text().replace('rootProject.name = "p"', 'rootProject.name = "p"\n// propio'))
    agregar_ejercicios(d, ["tp7"])
    texto = settings.read_text()
    assert "// propio" in texto and 'include(":tp7")' in texto and texto.count("deckard practica: inicio") == 1


def test_quitar(banco, tmp_path):
    d = tmp_path / "p"
    nueva_practica(d, banco)
    agregar_ejercicios(d, ["tp8"])
    with pytest.raises(PracticaError, match="tp8 depende"):
        quitar_ejercicio(d, "tp7")
    res = quitar_ejercicio(d, "tp8")
    assert res.ejercicios == ["tp7"] and not (d / "ejercicios/tp8").exists()
    assert 'include(":tp8")' not in (d / "settings.gradle.kts").read_text()
    assert _registro(d)["ejercicios"]["tp7"]["traido_por"] == []


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def test_cli(banco, tmp_path):
    d = tmp_path / "tp08"
    guia = tmp_path / "enunciados" / "guias" / "tp08.yaml"
    guia.parent.mkdir(parents=True)
    guia.write_text(yaml.safe_dump({"nombre": "TP8", "ejercicios": [{"id": "tp8"}]}))
    r = runner.invoke(app, ["practica", "nueva", str(d), "--banco", str(banco), "--guia", str(guia), "--json"])
    assert r.exit_code == 0, r.output
    datos = json.loads(r.stdout)
    assert datos["schema_version"] == 1 and datos["ok"] and datos["ejercicios"] == ["tp7", "tp8"]
    r = runner.invoke(app, ["practica", "estado", str(d), "--json"])
    assert json.loads(r.stdout)["ejercicios"]["tp7"]["motivo"] == "base"
    r = runner.invoke(app, ["practica", "quitar", str(d), "tp7", "--json"])
    assert r.exit_code == 1 and "depende" in json.loads(r.stdout)["error"]
    assert runner.invoke(app, ["practica", "nueva", str(tmp_path / "x"), "--banco", str(tmp_path / "no")]).exit_code == 2
    assert runner.invoke(app, ["practica", "agregar", str(d)]).exit_code == 2
    (d / "ejercicios/tp8/README.md").write_text("local\n")
    (banco / "t/tp8/enunciado.md").write_text("otra\n")
    r = runner.invoke(app, ["practica", "sincronizar", str(d), "--json"])
    assert r.exit_code == 1 and json.loads(r.stdout)["conflictos"] == ["ejercicios/tp8/README.md"]


# ---------------------------------------------------------------------------
# De punta a punta con Gradle (lento y con red: DECKARD_TEST_GRADLE=1)
# ---------------------------------------------------------------------------

con_gradle = pytest.mark.skipif(not (os.environ.get("DECKARD_TEST_GRADLE") and shutil.which("gradle")),
                                reason="DECKARD_TEST_GRADLE=1 y gradle en el PATH")


@con_gradle
def test_gradle_de_punta_a_punta(banco, tmp_path):
    """La variante docente compila y pasa (incluida la arquitectura); una violación hace fallar `test`."""
    d = tmp_path / "docente"
    nueva_practica(d, banco, con_soluciones=True, catedra=[str(tmp_path / "catedra")])
    # La excepción base viene de la librería de cátedra: el starter de tp8 no la trae.
    agregar_ejercicios(d, ["tp8"])
    res = verificar_practica(d)
    assert res.ok, res.detalle
    assert res.por_ejercicio["tp7"]["exitosos"] == 1
    assert res.por_ejercicio["tp8"]["total"] == 4 and res.por_ejercicio["tp8"]["fallidos"] == 0  # 2 de Pila + 2 de arquitectura

    pila = d / "ejercicios/tp8/src/main/java/ar/unrn/secuencias/Pila.java"
    pila.write_text(pila.read_text().replace("datos.agregar(x);", 'datos.agregar(x); System.out.println("apilé");'))
    res = verificar_practica(d, ["tp8"])
    assert not res.ok and res.por_ejercicio["tp8"]["fallidos"] == 1

    # excepciones-catedra no pasa en vacío: una excepción que no deriva de la de cátedra hace fallar.
    pila.write_text(pila.read_text().replace(' System.out.println("apilé");', ""))
    exc = d / "ejercicios/tp8/src/main/java/ar/unrn/secuencias/PilaVaciaException.java"
    exc.write_text(exc.read_text().replace("extends UNRNException", "extends Exception"))
    res = verificar_practica(d, ["tp8"])
    assert not res.ok and res.por_ejercicio["tp8"]["fallidos"] == 1
