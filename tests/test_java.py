"""Pruebas del soporte de ejercicios Java / OOP (Programación 2)."""

import json
import shutil
import tomllib
import zipfile
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from deckard.cli import app
from deckard.core.bank import cargar_ejercicio, guardar_ejercicio
from deckard.core.esquema import EjercicioInvalido
from deckard.core.java import (
    analizar_fuentes,
    armar_proyecto,
    buscar_junit_jar,
    compilar_starter,
    discrepancias_ejercicio,
    ejecutar_tests_java,
    esqueleto_tipo,
    leer_informes_junit,
    ruta_paquete,
    tipos_de_parametros,
    verificar_arquitectura,
    verificar_contrato,
)
from deckard.core.models import ContratoOOP, Ejercicio, NivelBloom, TipoSpec

runner = CliRunner()

CUENTA = '''package ar.unrn.banco;

import java.util.List;

/** Una cuenta bancaria. */
public class Cuenta implements Comparable<Cuenta> {
    private long saldo;

    public Cuenta(long inicial) {
        this.saldo = inicial;
    }

    /**
     * Extrae dinero.
     * @contract.pre monto > 0
     * @contract.post saldo == old(saldo) - monto
     */
    public void extraer(long monto) throws SaldoInsuficienteException {
        if (monto > saldo) {
            throw new SaldoInsuficienteException("saldo insuficiente");
        }
        saldo -= monto;
    }

    public long saldo() { return saldo; }

    public static <T extends Comparable<T>> T mayor(List<T> xs, T... resto) { return xs.get(0); }

    @Override
    public int compareTo(Cuenta otra) { return Long.compare(saldo, otra.saldo); }
}
'''
EXCEPCION = '''package ar.unrn.banco;

public class SaldoInsuficienteException extends UNRNException {
    public SaldoInsuficienteException(String m) { super(m); }
}
'''
BASE = '''package ar.unrn.banco;

public class UNRNException extends Exception {
    public UNRNException(String m) { super(m); }
}
'''
APP = '''package ar.unrn.banco.app;

public class App {
    public static void main(String[] args) { System.out.println("hola"); }
}
'''
ENUM_RECORD = '''package ar.unrn.banco;

public enum Moneda { PESO, DOLAR; public String simbolo() { return "$"; } }

record Movimiento(long monto, Moneda moneda) {
    Movimiento {
        if (monto < 0) throw new IllegalArgumentException("monto");
    }
}
'''
TEST = '''package ar.unrn.banco;

import org.junit.jupiter.api.Assertions;
import org.junit.jupiter.api.Test;

class CuentaTest {
    @Test
    void extrae() throws Exception {
        Cuenta c = new Cuenta(100);
        c.extraer(30);
        Assertions.assertEquals(70, c.saldo());
    }

    @Test
    void noAlcanza() {
        Assertions.assertThrows(SaldoInsuficienteException.class, () -> new Cuenta(10).extraer(30));
    }
}
'''

CONTRATO = {
    "tipos": [
        {"nombre": "Cuenta", "paquete": "ar.unrn.banco", "implementa": ["Comparable<Cuenta>"],
         "constructores": [{"parametros": "long inicial"}],
         "metodos": [
             {"nombre": "extraer", "parametros": "long monto", "throws": ["SaldoInsuficienteException"],
              "pre": "monto > 0", "post": "saldo baja"},
             {"nombre": "saldo", "retorno": "long"},
         ]},
        {"nombre": "Moneda", "paquete": "ar.unrn.banco", "tipo": "enum", "constantes": ["PESO", "DOLAR"]},
    ],
    "reglas": ["dominio-sin-consola", "excepciones-catedra", "contratos-javadoc"],
}


def _escribir(raiz: Path, archivos: dict) -> None:
    for rel, texto in archivos.items():
        f = raiz / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(texto, encoding="utf-8")


@pytest.fixture()
def ej_java(tmp_path) -> Path:
    """Ejercicio Java con starter (excepción base y esqueleto), solución completa y una suite JUnit."""
    banco = tmp_path / "banco"
    d = banco / "oop" / "cuentas"
    d.mkdir(parents=True)
    (d / "ejercicio.yaml").write_text(yaml.safe_dump({
        "id": "cuentas", "titulo": "Cuentas <T>", "tema": "oop", "bloom": 3, "minutos_estimados": 40,
        "version_jdk": 17, "contrato": CONTRATO,
    }, allow_unicode=True), encoding="utf-8")
    (d / "enunciado.md").write_text(
        "Modelá una cuenta.\n\n```plantuml\nclass Cuenta\n```\n\nConsulte `./documentacion/PATRONES.md`.\n", encoding="utf-8")
    _escribir(d / "starter", {"ar/unrn/banco/UNRNException.java": BASE,
                              "ar/unrn/banco/Cuenta.java": "package ar.unrn.banco;\npublic class Cuenta {}\n",
                              "config/checkstyle/checkstyle.xml": "<module/>\n"})
    _escribir(d / "solucion", {"src/main/java/ar/unrn/banco/Cuenta.java": CUENTA,
                               "src/main/java/ar/unrn/banco/SaldoInsuficienteException.java": EXCEPCION,
                               "src/main/java/ar/unrn/banco/Moneda.java": ENUM_RECORD.replace("record", "/* */ record"),
                               "src/main/java/ar/unrn/banco/app/App.java": APP})
    _escribir(d / "tests", {"ar/unrn/banco/CuentaTest.java": TEST, "datos/cuentas.csv": "1,100\n",
                            "hidden/ar/unrn/banco/OcultoTest.java": TEST.replace("CuentaTest", "OcultoTest")})
    _escribir(d / "documentacion", {"PATRONES.md": "# Patrones\n"})
    return d


# ---------------------------------------------------------------------------
# Modelo y carga
# ---------------------------------------------------------------------------

def test_carga_multiarchivo_e_infiere_lenguaje(ej_java):
    ej = cargar_ejercicio(ej_java)
    assert ej.lenguaje == "java" and ej.herramienta == "javac" and ej.lenguaje_nombre == "Java" and ej.lexer == "java"
    assert "src/main/java/ar/unrn/banco/Cuenta.java" in ej.archivos_solucion
    assert "ar/unrn/banco/UNRNException.java" in ej.archivos_starter
    assert ej.pruebas_java == ["ar/unrn/banco/CuentaTest.java", "hidden/ar/unrn/banco/OcultoTest.java"]
    assert ej.tiene_solucion and "class Cuenta" in ej.codigo_solucion
    assert ej.contrato.tipos[0].ruta == "ar/unrn/banco/Cuenta.java"


def test_lenguaje_por_omision_del_banco(tmp_path):
    (tmp_path / "temas.yaml").write_text("lenguaje: java\n", encoding="utf-8")
    d = tmp_path / "banco" / "t" / "solo-consigna"
    d.mkdir(parents=True)
    (d / "ejercicio.yaml").write_text("id: solo-consigna\ntitulo: X\ntema: t\nbloom: 2\nminutos_estimados: 10\n", encoding="utf-8")
    assert cargar_ejercicio(d).lenguaje == "java"
    (tmp_path / "temas.yaml").write_text("titulo: C\n", encoding="utf-8")
    assert cargar_ejercicio(d).lenguaje == "c"


def test_toolchain_tiene_que_corresponder_al_lenguaje(tmp_path):
    d = tmp_path / "x"
    d.mkdir()
    (d / "ejercicio.yaml").write_text("id: x\ntitulo: X\ntema: t\nbloom: 2\nminutos_estimados: 10\ntoolchain: gradle\n", encoding="utf-8")
    with pytest.raises(EjercicioInvalido, match="toolchain"):
        cargar_ejercicio(d)


def test_to_yaml_omite_lenguaje_c():
    ej = Ejercicio(id="a", titulo="A", tema="t", bloom=NivelBloom.APLICAR, minutos_estimados=10)
    assert "lenguaje" not in ej.to_yaml_dict()
    assert Ejercicio(id="a", titulo="A", tema="t", bloom=3, minutos_estimados=10, lenguaje="java").to_yaml_dict()["lenguaje"] == "java"


# ---------------------------------------------------------------------------
# Análisis de fuentes
# ---------------------------------------------------------------------------

def test_analiza_clases_genericos_javadoc_y_enum():
    tipos = analizar_fuentes({"Cuenta.java": CUENTA, "Moneda.java": ENUM_RECORD, "App.java": APP})
    cuenta = tipos["ar.unrn.banco.Cuenta"]
    assert cuenta.implementa == ["Comparable<Cuenta>"]
    assert [c.parametros for c in cuenta.constructores] == [["long"]]
    metodos = {m.nombre: m for m in cuenta.metodos}
    assert metodos["extraer"].throws == ["SaldoInsuficienteException"]
    assert "@contract.pre" in metodos["extraer"].javadoc
    assert metodos["mayor"].genericos == "<T extends Comparable<T>>"
    assert metodos["mayor"].parametros == ["List<T>", "T..."]
    assert "static" in metodos["mayor"].modificadores
    assert tipos["ar.unrn.banco.Moneda"].tipo == "enum" and tipos["ar.unrn.banco.Moneda"].constantes == ["PESO", "DOLAR"]
    assert tipos["ar.unrn.banco.Movimiento"].tipo == "record"
    assert tipos["ar.unrn.banco.app.App"].tiene_main and tipos["ar.unrn.banco.app.App"].usa_consola
    assert not cuenta.usa_consola


def test_comentarios_y_textos_no_confunden_al_analizador():
    fuente = 'package p;\n/* class Falsa { void x() {} } */\npublic class Real {\n  String s = "void y() {";\n  void z() {}\n}\n'
    tipos = analizar_fuentes({"Real.java": fuente})
    assert list(tipos) == ["p.Real"] and [m.nombre for m in tipos["p.Real"].metodos] == ["z"]


def test_tipos_de_parametros():
    assert tipos_de_parametros("final int a, java.util.Map<String, List<Integer>> m, @NonNull String... xs, int[] v") == \
        ["int", "Map<String, List<Integer>>", "String...", "int[]"]


def test_ruta_paquete():
    assert ruta_paquete("src/main/java/ar/unrn/X.java") == "ar/unrn/X.java"
    assert ruta_paquete("ar/unrn/X.java") == "ar/unrn/X.java"


# ---------------------------------------------------------------------------
# Contrato y arquitectura
# ---------------------------------------------------------------------------

def test_contrato_cumplido(ej_java):
    assert discrepancias_ejercicio(cargar_ejercicio(ej_java)) == []


def test_contrato_con_faltantes():
    contrato = ContratoOOP(**CONTRATO)
    contrato.tipos.append(TipoSpec(nombre="Banco", paquete="ar.unrn.banco"))
    contrato.tipos[0].metodos[1].retorno = "int"
    fuentes = {"Cuenta.java": CUENTA.replace("implements Comparable<Cuenta>", "").replace("PESO, DOLAR", "PESO")}
    tipos = {d.tipo for d in verificar_contrato(contrato, fuentes)}
    assert {"TIPO_FALTANTE", "HERENCIA", "RETORNO_DISPAR"} <= tipos


def test_reglas_de_arquitectura():
    contrato = ContratoOOP(**CONTRATO)
    mala = CUENTA.replace("saldo -= monto;", 'saldo -= monto; System.out.println("x"); throw new RuntimeException("y");')
    mala = mala.replace("@contract.post", "@post")
    problemas = [d.detalle for d in verificar_arquitectura(contrato, {
        "Cuenta.java": mala,
        "Rara.java": "package ar.unrn.banco;\npublic class RaraException extends RuntimeException {}\n",
        "App.java": APP,
    })]
    assert any("usa la consola" in p for p in problemas)
    assert any("RaraException no extiende" in p for p in problemas)
    assert any("lanza RuntimeException" in p for p in problemas)
    assert any("@contract.post" in p for p in problemas)
    assert not any("App usa" in p for p in problemas)  # las clases con main pueden usar la consola


def test_esqueleto_del_contrato_compila_como_texto():
    texto = esqueleto_tipo(TipoSpec(**CONTRATO["tipos"][0]))
    assert texto.startswith("package ar.unrn.banco;")
    assert "public class Cuenta implements Comparable<Cuenta> {" in texto
    assert "@contract.pre monto > 0" in texto
    assert "public void extraer(long monto) throws SaldoInsuficienteException {" in texto


# ---------------------------------------------------------------------------
# Proyecto, compilación y JUnit
# ---------------------------------------------------------------------------

def test_armar_proyecto(ej_java):
    ej = cargar_ejercicio(ej_java)
    con = armar_proyecto(ej_java, ej).archivos
    assert b"implements Comparable" in con["src/main/java/ar/unrn/banco/Cuenta.java"]  # la solución pisa al starter
    assert "src/main/java/ar/unrn/banco/UNRNException.java" in con
    assert "src/test/java/ar/unrn/banco/CuentaTest.java" in con
    assert "src/test/resources/datos/cuentas.csv" in con
    assert "config/checkstyle/checkstyle.xml" in con and "build.gradle" in con
    assert b"languageVersion = JavaLanguageVersion.of(17)" in con["build.gradle"]
    sin = armar_proyecto(ej_java, ej, con_solucion=False, incluir_ocultos=False).archivos
    assert sin["src/main/java/ar/unrn/banco/Cuenta.java"].startswith(b"package ar.unrn.banco;\npublic class Cuenta {}")
    assert not any("Oculto" in r for r in sin)
    maven = armar_proyecto(ej_java, ej.model_copy(update={"toolchain": "maven"})).archivos
    assert "pom.xml" in maven and "build.gradle" not in maven


def test_leer_informes_junit(tmp_path):
    (tmp_path / "TEST-x.xml").write_text(
        '<testsuite><testcase classname="a.B" name="ok"/><testcase classname="a.B" name="mal">'
        '<failure message="esperaba 1">trace</failure></testcase><testcase classname="a.B" name="s"><skipped/></testcase></testsuite>',
        encoding="utf-8")
    casos = leer_informes_junit(tmp_path)
    assert [(c.nombre, c.estado) for c in casos] == [("ok", "ok"), ("mal", "falla"), ("s", "omitido")]
    assert casos[1].mensaje == "esperaba 1"


requiere_javac = pytest.mark.skipif(shutil.which("javac") is None, reason="sin javac")


@requiere_javac
def test_compilar_starter(ej_java):
    ej = cargar_ejercicio(ej_java)
    assert compilar_starter(ej_java, ej) is None
    (ej_java / "starter" / "ar" / "unrn" / "banco" / "Roto.java").write_text("package ar.unrn.banco; class Roto { int x = ; }")
    error = compilar_starter(ej_java, cargar_ejercicio(ej_java))
    assert error and error.startswith("javac:") and "Roto.java" in error


@requiere_javac
@pytest.mark.skipif(buscar_junit_jar() is None, reason="sin junit-platform-console-standalone (DECKARD_JUNIT_JAR)")
def test_junit_con_javac(ej_java):
    shutil.rmtree(ej_java / "tests" / "hidden")
    res = ejecutar_tests_java(ej_java, cargar_ejercicio(ej_java))
    assert res.ok and res.total == 2 and res.exitosos == 2 and res.herramienta == "javac"
    roto = CUENTA.replace("saldo -= monto;", "saldo -= monto * 2;")
    (ej_java / "solucion" / "src" / "main" / "java" / "ar" / "unrn" / "banco" / "Cuenta.java").write_text(roto)
    res = ejecutar_tests_java(ej_java, cargar_ejercicio(ej_java))
    assert not res.ok and res.fallidos == 1 and "CuentaTest.extrae" in res.detalle


def test_sin_junit_jar_es_herramienta_faltante(ej_java, monkeypatch):
    import deckard.core.java as jv

    monkeypatch.setattr(jv, "buscar_junit_jar", lambda: None)
    monkeypatch.setattr(jv.shutil, "which", lambda p: "/usr/bin/" + p)
    with pytest.raises(jv.HerramientaFaltante, match="junit-platform-console-standalone"):
        jv.ejecutar_tests_java(ej_java, cargar_ejercicio(ej_java))


def test_verify_java_no_usa_ripley(ej_java, monkeypatch):
    import deckard.core.java as jv
    from deckard.core.verify import verificar_ejercicio

    llamado = {}

    def falso(d, ej, timeout=300, con_solucion=True):
        llamado["si"] = True
        return jv.ResultadoJUnit(True, 3, 3, 0, 0, "JUnit (javac): 3/3 pruebas pasan", "javac")

    monkeypatch.setattr(jv, "ejecutar_tests_java", falso)
    res = verificar_ejercicio(ej_java, ruta_ripley="/no/existe/ripley")
    assert res.ok and llamado and "3/3" in res.detalle
    shutil.rmtree(ej_java / "solucion")
    assert "sin solución" in verificar_ejercicio(ej_java).detalle


# ---------------------------------------------------------------------------
# Lint
# ---------------------------------------------------------------------------

def test_lint_reconoce_solucion_y_pruebas_java(ej_java):
    from deckard.core.lint_banco import revisar_banco

    banco = ej_java.parent.parent
    reglas = {h.regla for h in revisar_banco(banco).hallazgos}
    assert not reglas & {"falta-solucion", "sin-pruebas", "firmas", "contrato", "arquitectura"}
    (ej_java / "solucion" / "src" / "main" / "java" / "ar" / "unrn" / "banco" / "Cuenta.java").write_text(
        CUENTA.replace("public long saldo()", "public int saldo()"))
    hallazgos = revisar_banco(banco).hallazgos
    assert any(h.regla == "contrato" and "saldo devuelve int" in h.mensaje for h in hallazgos)


def test_firmas_de_c_no_se_aplican_a_java(ej_java, monkeypatch):
    """El código de un ejercicio Java no va a deckard-c: su perfil no tiene prototipos."""
    from deckard.core import lint_banco

    llamadas = []
    monkeypatch.setattr(lint_banco, "llamar", lambda *a, **k: llamadas.append(a) or {"ejercicios": []})
    meta = yaml.safe_load((ej_java / "ejercicio.yaml").read_text())
    meta["funciones"] = [{"nombre": "f"}]
    (ej_java / "ejercicio.yaml").write_text(yaml.safe_dump(meta, allow_unicode=True))
    res = lint_banco.revisar_banco(ej_java.parent.parent)
    assert llamadas == [] and not any(h.regla == "firmas" for h in res.hallazgos)


def test_reglas_de_estilo_por_lenguaje():
    from deckard.core.sitio import Temario

    t = Temario(reglas={"0x3004h": {"cuando": r"\bstruct\b"}, "JAVA-01": {"cuando": r"System\.out", "lenguaje": "java"}})
    assert t.reglas_de("struct x; System.out") == ["0x3004h"]
    assert t.reglas_de("struct x; System.out", "java") == ["JAVA-01"]


@requiere_javac
def test_lint_compilar_starter_java(ej_java):
    banco = ej_java.parent.parent
    (ej_java / "starter" / "ar" / "unrn" / "banco" / "Roto.java").write_text("class Roto { int x = ; }")
    r = runner.invoke(app, ["bank", "lint", "--banco", str(banco), "--compilar", "--json"])
    datos = json.loads(r.stdout)
    assert any(h["regla"] == "starter" and "javac" in h["mensaje"] for h in datos["hallazgos"])


# ---------------------------------------------------------------------------
# Doctor, paquetes y starters
# ---------------------------------------------------------------------------

def test_doctor_segun_lenguajes(ej_java):
    from deckard.core.doctor import diagnosticar, perfil_banco

    banco = ej_java.parent.parent
    assert perfil_banco(banco) == ({"java"}, {"javac"})
    requeridos = {c["nombre"] for c in diagnosticar(banco) if c["requerido"]}
    assert {"javac", "java"} <= requeridos and "gcc" not in requeridos
    assert "gcc" in {c["nombre"] for c in diagnosticar(None) if c["requerido"]}


def test_ripkg_java(ej_java, tmp_path):
    from deckard.core.pack import empaquetar_ejercicio

    res = empaquetar_ejercicio(ej_java, out_path=tmp_path / "c.ripkg", include_hidden=False)
    with zipfile.ZipFile(res.output_path) as zf:
        nombres = zf.namelist()
        manifiesto = tomllib.loads(zf.read("manifest.toml").decode())
        cuenta = zf.read("payload/src/main/java/ar/unrn/banco/Cuenta.java")
    assert "payload/src/test/java/ar/unrn/banco/CuentaTest.java" in nombres
    assert "payload/build.gradle" in nombres and "payload/ayuda/documentacion/PATRONES.md" in nombres
    assert not any("Oculto" in n or "solucion" in n for n in nombres)
    assert b"implements Comparable" not in cuenta  # el starter, nunca la solución
    assert manifiesto["toolchain"] == {"lenguaje": "java", "herramienta": "javac", "version_jdk": 17, "test_framework": "junit5"}
    assert manifiesto["compiler"]["executable"] == "javac" and manifiesto["compiler"]["flags"][:2] == ["--release", "17"]
    assert {"compiler.warnings", "dynamic.junit", "style.checkstyle", "architecture.tests"} <= set(manifiesto["checks"])
    assert not any(c.startswith("sanitizers.") for c in manifiesto["checks"])


def test_starter_repo_y_zip_java(ej_java, tmp_path):
    from deckard.core.pack import exportar_starter_repo
    from deckard.core.starter_zip import empaquetar_starter_zip

    repo = exportar_starter_repo(ej_java, tmp_path / "starter")
    archivos = {p.relative_to(repo).as_posix() for p in repo.rglob("*") if p.is_file()}
    assert {"build.gradle", "settings.gradle", "README.md", ".gitignore", "diagrama.plantuml",
            "src/main/java/ar/unrn/banco/Cuenta.java", "src/main/java/ar/unrn/banco/Moneda.java",
            "src/test/java/ar/unrn/banco/CuentaTest.java"} <= archivos
    assert not (repo / "Makefile").exists() and not (repo / "main.c").exists()
    assert "@startuml" in (repo / "diagrama.plantuml").read_text()
    assert "gradle test" in (repo / "README.md").read_text()
    # Moneda no está en el starter: sale del contrato.
    assert "PESO, DOLAR" in (repo / "src/main/java/ar/unrn/banco/Moneda.java").read_text()

    destino, _, _ = empaquetar_starter_zip(cargar_ejercicio(ej_java), out_zip=tmp_path / "s.zip", dir_ejercicio=ej_java)
    with zipfile.ZipFile(destino) as zf:
        nombres = zf.namelist()
        meta = json.loads(zf.read("cuentas/metadata.json"))
    assert "cuentas/build.gradle" in nombres and "cuentas/Makefile" not in nombres
    assert meta["lenguaje"] == "java"


def test_c_sigue_igual(tmp_path):
    """Un ejercicio C empaqueta como antes: gcc, sanitizers y su cabecera."""
    from deckard.core.pack import empaquetar_ejercicio

    d = guardar_ejercicio(Ejercicio(id="suma", titulo="S", tema="t", bloom=3, minutos_estimados=10,
                                    solucion_c="int main(void){return 0;}\n", funciones=[{"nombre": "suma", "retorno": "int"}]),
                          tmp_path / "banco")
    res = empaquetar_ejercicio(d, out_path=tmp_path / "s.ripkg")
    with zipfile.ZipFile(res.output_path) as zf:
        manifiesto = tomllib.loads(zf.read("manifest.toml").decode())
        assert "payload/suma.h" in zf.namelist()
    assert manifiesto["compiler"]["executable"] == "gcc" and "sanitizers.asan" in manifiesto["checks"]
    assert "toolchain" not in manifiesto


# ---------------------------------------------------------------------------
# Sitio HTML
# ---------------------------------------------------------------------------

def test_sitio_html_java(ej_java):
    from deckard.core.sitio_html import OpcionesHtml, construir_sitio_html

    repo = ej_java.parent.parent.parent
    (repo / "temas.yaml").write_text(yaml.safe_dump({"lenguaje": "java", "facetas": ["cursada", {"campo": "familia", "titulo": "Patrón"}],
                                                     "temas": {"oop": {"titulo": "OOP"}}}), encoding="utf-8")
    meta = yaml.safe_load((ej_java / "ejercicio.yaml").read_text())
    meta.update({"cursada": 2026, "familia": "estrategia", "visibilidad_solucion": "publica"})
    (ej_java / "ejercicio.yaml").write_text(yaml.safe_dump(meta, allow_unicode=True))
    (ej_java / "diagramas").mkdir()
    from deckard.core.diagramas_sitio import hash_diagrama
    (ej_java / "diagramas" / f"plantuml-{hash_diagrama('class Cuenta')}.svg").write_text("<svg/>")

    res = construir_sitio_html(OpcionesHtml(banco=repo / "banco", salida=repo / "html", temas=repo / "temas.yaml",
                                            theme="unrn-p2", paquetes=False))
    assert res.ok, [a.mensaje for a in res.errores]
    sal = repo / "html"
    pagina = (sal / "consignas/oop/cuentas.html").read_text()
    assert "Programación 2" in pagina and "gradle test" in pagina
    assert '<span class="kd">public</span>' in pagina          # Pygments con el lexer de Java
    assert "Contrato" in pagina and "ar/unrn/banco/Cuenta.java" in pagina
    assert "Código provisto" in pagina and 'id="solucion-tab-0"' in pagina  # varios archivos → pestañas
    assert "ar/unrn/banco/app/App.java" in pagina
    assert "Ver la solución en C" not in pagina
    index = (sal / "index.html").read_text()
    assert 'data-faceta="cursada"' in index and "Patrón" in index and "Java y programación orientada a objetos" in index
    cat = json.loads((sal / "paquetes/catalogo.json").read_text())
    e = cat["ejercicios"][0]
    assert e["cursada"] == 2026 and e["familia"] == "estrategia" and e["lenguaje"] == "java"
    ficha = json.loads((sal / "consignas/oop/cuentas.json").read_text())
    # Lo que es de C no va en la ficha de un ejercicio Java (deckard.core.lenguajes).
    assert ficha["lenguaje"] == "java" and not {"solucion_c", "cabecera_h", "funciones", "hijitus_md"} & set(ficha)
    assert "src/main/java/ar/unrn/banco/Cuenta.java" in ficha["archivos_solucion"]
    assert ficha["contrato"]["tipos"][0]["nombre"] == "Cuenta"
    md = (sal / "consignas/oop/cuentas.md").read_text()
    assert "```java" in md and "solución canónica en Java" in md and "## 📐 Contrato" in md


def test_faceta_desconocida_es_error(tmp_path):
    from deckard.core.sitio import SitioError
    from deckard.core.sitio_html import facetas_configuradas

    with pytest.raises(SitioError, match="faceta"):
        facetas_configuradas({"facetas": ["color"]})


def test_theme_unrn_p2():
    from deckard.core.themes import cargar_theme

    t = cargar_theme("unrn-p2")
    assert t.titulo_sitio == "Banco de ejercicios — Programación 2"
    assert "INGCOM-UNRN-PII" in t.footer_html and "unrn.css" in t.css_extra
    assert cargar_theme("unrn-p1").titulo_sitio == "Banco de ejercicios — Programación 1"
