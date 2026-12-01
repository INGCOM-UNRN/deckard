/* deckard export html — theme default.
 *
 * - Pestañas (tab-set / tab-item) accesibles con teclado.
 * - Botones para copiar comandos ([data-copiar]).
 * - Al imprimir se abren todos los <details> (pistas, soluciones) y se cierran después.
 * - Catálogo interactivo de la portada: lee paquetes/catalogo.json, filtra del lado del cliente por
 *   texto, unidad, tema, Bloom, dificultad, etiqueta y prerrequisito, y muestra de a 50 tarjetas.
 *   Todo texto del catálogo se inserta con textContent (títulos con <stdio.h>, <, >…).
 */
(function () {
  "use strict";

  function meta(nombre) {
    var m = document.querySelector('meta[name="' + nombre + '"]');
    return m ? m.getAttribute("content") || "" : "";
  }

  var RAIZ = meta("raiz");
  var TAMANO_LOTE = 50;
  var TITULOS_TEMA = {};
  var BLOOM = { 1: "Recordar", 2: "Comprender", 3: "Aplicar", 4: "Analizar", 5: "Evaluar / Crear" };

  /* ---- Pestañas ---------------------------------------------------------- */
  function activarPestana(boton) {
    var lista = boton.closest('[role="tablist"]');
    var conjunto = boton.closest(".tab-set");
    if (!lista || !conjunto) return;
    lista.querySelectorAll('[role="tab"]').forEach(function (b) {
      var activo = b === boton;
      b.setAttribute("aria-selected", activo ? "true" : "false");
      b.setAttribute("tabindex", activo ? "0" : "-1");
      var panel = document.getElementById(b.getAttribute("aria-controls"));
      if (panel) panel.hidden = !activo;
    });
  }

  document.addEventListener("click", function (ev) {
    var boton = ev.target.closest && ev.target.closest('.tab-set [role="tab"]');
    if (boton) { activarPestana(boton); return; }
    var copiar = ev.target.closest && ev.target.closest("[data-copiar]");
    if (copiar) copiarTexto(copiar);
  });

  document.addEventListener("keydown", function (ev) {
    var boton = ev.target.closest && ev.target.closest('.tab-set [role="tab"]');
    if (!boton || (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft")) return;
    var botones = Array.prototype.slice.call(boton.parentNode.querySelectorAll('[role="tab"]'));
    var i = botones.indexOf(boton) + (ev.key === "ArrowRight" ? 1 : -1);
    var siguiente = botones[(i + botones.length) % botones.length];
    activarPestana(siguiente);
    siguiente.focus();
    ev.preventDefault();
  });

  /* ---- Copiar comandos ---------------------------------------------------- */
  function copiarTexto(boton) {
    var texto = boton.getAttribute("data-copiar");
    var original = boton.textContent;
    function listo() {
      boton.textContent = "¡Copiado!";
      setTimeout(function () { boton.textContent = original; }, 1500);
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(texto).then(listo, function () { copiarConArea(texto); listo(); });
    } else {
      copiarConArea(texto);
      listo();
    }
  }

  function copiarConArea(texto) {
    var area = document.createElement("textarea");
    area.value = texto;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    try { document.execCommand("copy"); } catch (e) { /* sin portapapeles */ }
    document.body.removeChild(area);
  }

  /* ---- Impresión ---------------------------------------------------------- */
  var cerradosAlImprimir = [];
  window.addEventListener("beforeprint", function () {
    cerradosAlImprimir = Array.prototype.filter.call(document.querySelectorAll("details:not([open])"), function (d) {
      d.open = true;
      return true;
    });
  });
  window.addEventListener("afterprint", function () {
    cerradosAlImprimir.forEach(function (d) { d.open = false; });
    cerradosAlImprimir = [];
  });

  /* ---- Catálogo ------------------------------------------------------------ */
  function el(etiqueta, clase, texto) {
    var nodo = document.createElement(etiqueta);
    if (clase) nodo.className = clase;
    if (texto !== undefined && texto !== null) nodo.textContent = String(texto);
    return nodo;
  }

  function normalizar(texto) {
    return String(texto || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  }

  function opcion(select, valor, texto) {
    var o = document.createElement("option");
    o.value = valor;
    o.textContent = texto;
    select.appendChild(o);
  }

  function tarjeta(e, conPaquetes) {
    var art = el("article", "tarjeta");
    var h = el("h3", "tarjeta-titulo");
    var a = el("a", null, e.titulo);
    a.href = RAIZ + e.pagina;
    h.appendChild(a);
    art.appendChild(h);

    var metaP = el("p", "tarjeta-meta");
    metaP.appendChild(el("span", "tarjeta-tema", e.tema_titulo || TITULOS_TEMA[e.tema] || e.tema));
    metaP.appendChild(document.createTextNode(" · "));
    metaP.appendChild(el("code", null, e.id));
    art.appendChild(metaP);

    var badges = el("p", "badges");
    var bloom = el("span", "badge badge-bloom bloom-" + e.bloom, "B" + e.bloom + " · " + (e.bloom_nombre || BLOOM[e.bloom] || ""));
    badges.appendChild(bloom);
    if (e.dificultad) { badges.appendChild(document.createTextNode(" ")); badges.appendChild(el("span", "badge badge-dificultad", e.dificultad)); }
    badges.appendChild(document.createTextNode(" "));
    badges.appendChild(el("span", "badge badge-minutos", "⏱ " + e.minutos_estimados + " min"));
    if (e.verificado) { badges.appendChild(document.createTextNode(" ")); badges.appendChild(el("span", "badge badge-verificado", "✓ verificado")); }
    art.appendChild(badges);

    var acciones = el("p", "tarjeta-acciones");
    if (conPaquetes && e.ripkg && e.ripkg.archivo) {
      var r = el("a", "boton boton-chico", "📦 .ripkg");
      r.href = RAIZ + "paquetes/" + e.ripkg.archivo;
      r.setAttribute("download", "");
      acciones.appendChild(r);
    }
    if (e.md) {
      var m = el("a", "boton boton-chico boton-secundario", "📄 .md");
      m.href = RAIZ + e.md;
      acciones.appendChild(m);
    }
    if (acciones.childNodes.length) art.appendChild(acciones);
    return art;
  }

  function iniciarCatalogo(seccion) {
    var form = seccion.querySelector("form");
    var estado = seccion.querySelector("[data-estado]");
    var resultados = seccion.querySelector("[data-resultados]");
    var mas = seccion.querySelector("[data-mas]");
    var url = meta("catalogo-url") || RAIZ + "paquetes/catalogo.json";
    var datos = null;
    var filtrados = [];
    var mostrados = 0;

    function campo(nombre) { return form.elements[nombre]; }

    function poblar() {
      var unidades = {};
      var temasDeUnidad = {};
      (datos.temas || []).forEach(function (t) {
        var u = t.unidad || "complementarias";
        unidades[u] = true;
        (temasDeUnidad[u] = temasDeUnidad[u] || []).push(t);
      });
      Object.keys(unidades).sort().forEach(function (u) {
        opcion(campo("unidad"), u, u === "complementarias" ? "Complementarias" : u.replace(/^unidad_/, "Unidad ").replace(/_/g, " "));
      });
      (datos.temas || []).slice().sort(function (a, b) { return a.titulo.localeCompare(b.titulo, "es"); })
        .forEach(function (t) { opcion(campo("tema"), t.id, t.titulo); });

      var dificultades = {}, tags = {}, prereqs = {};
      datos.ejercicios.forEach(function (e) {
        if (e.dificultad) dificultades[e.dificultad] = true;
        (e.tags || []).forEach(function (t) { tags[t] = true; });
        (e.prerrequisitos || []).forEach(function (p) { prereqs[p] = true; });
      });
      Object.keys(dificultades).sort().forEach(function (d) { opcion(campo("dificultad"), d, d.charAt(0).toUpperCase() + d.slice(1)); });
      var listaTags = document.getElementById("lista-tags");
      Object.keys(tags).sort().forEach(function (t) { var o = document.createElement("option"); o.value = t; listaTags.appendChild(o); });
      var listaPre = document.getElementById("lista-prerrequisitos");
      Object.keys(prereqs).sort().forEach(function (p) { var o = document.createElement("option"); o.value = p; listaPre.appendChild(o); });

      // Facetas configuradas en temas.yaml (cursada, familia…): valores tomados del catálogo.
      form.querySelectorAll("[data-faceta]").forEach(function (select) {
        var campo = select.getAttribute("data-faceta");
        var valores = {};
        datos.ejercicios.forEach(function (e) {
          var v = e[campo];
          if (v !== null && v !== undefined && v !== "") valores[String(v)] = true;
        });
        Object.keys(valores).sort(function (a, b) { return a.localeCompare(b, "es", { numeric: true }); })
          .forEach(function (v) { opcion(select, v, v.replace(/_/g, " ")); });
      });

      var params = new URLSearchParams(location.search);
      ["q", "unidad", "tema", "bloom", "dificultad", "tag", "prerrequisito"].forEach(function (n) {
        if (params.get(n) && campo(n)) campo(n).value = params.get(n);
      });
    }

    function temaUnidad() {
      var mapa = {};
      (datos.temas || []).forEach(function (t) { mapa[t.id] = t.unidad || "complementarias"; });
      return mapa;
    }

    function filtrar() {
      var q = normalizar(campo("q").value.trim());
      var unidad = campo("unidad").value;
      var tema = campo("tema").value;
      var bloom = campo("bloom").value;
      var dificultad = campo("dificultad").value;
      var tag = normalizar(campo("tag").value.trim());
      var pre = normalizar(campo("prerrequisito").value.trim());
      var unidades = temaUnidad();
      var facetas = Array.prototype.map.call(form.querySelectorAll("[data-faceta]"), function (s) {
        return { campo: s.getAttribute("data-faceta"), valor: s.value };
      }).filter(function (f) { return f.valor; });

      filtrados = datos.ejercicios.filter(function (e) {
        if (tema && e.tema !== tema) return false;
        if (unidad && (unidades[e.tema] || String(e.unidad || "complementarias")) !== unidad) return false;
        if (bloom && String(e.bloom) !== bloom) return false;
        if (dificultad && e.dificultad !== dificultad) return false;
        if (facetas.some(function (f) { return String(e[f.campo] === null || e[f.campo] === undefined ? "" : e[f.campo]) !== f.valor; })) return false;
        if (tag && !(e.tags || []).some(function (t) { return normalizar(t).indexOf(tag) !== -1; })) return false;
        if (pre) {
          var reqs = (e.prerrequisitos || []).concat((e.tags || []).filter(function (t) { return /^(dep|req|prereq):/.test(t); })
            .map(function (t) { return t.split(":")[1]; }));
          if (!reqs.some(function (r) { return normalizar(r).indexOf(pre) !== -1; })) return false;
        }
        if (q) {
          var heno = normalizar([e.titulo, e.id, TITULOS_TEMA[e.tema] || e.tema, (e.tags || []).join(" ")].join(" "));
          if (q.split(/\s+/).some(function (p) { return heno.indexOf(p) === -1; })) return false;
        }
        return true;
      });
      resultados.textContent = "";
      mostrados = 0;
      mostrarLote();
    }

    function mostrarLote() {
      var fragmento = document.createDocumentFragment();
      var hasta = Math.min(mostrados + TAMANO_LOTE, filtrados.length);
      for (var i = mostrados; i < hasta; i++) fragmento.appendChild(tarjeta(filtrados[i], true));
      resultados.appendChild(fragmento);
      mostrados = hasta;
      estado.textContent = filtrados.length === datos.ejercicios.length
        ? datos.ejercicios.length + " ejercicios (mostrando " + mostrados + ")"
        : filtrados.length + " de " + datos.ejercicios.length + " ejercicios coinciden (mostrando " + mostrados + ")";
      mas.hidden = mostrados >= filtrados.length;
    }

    var demora = null;
    form.addEventListener("input", function () { clearTimeout(demora); demora = setTimeout(filtrar, 120); });
    form.addEventListener("change", filtrar);
    form.addEventListener("reset", function () { setTimeout(filtrar, 0); });
    mas.addEventListener("click", mostrarLote);

    fetch(url, { credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (json) {
        datos = json;
        datos.ejercicios = datos.ejercicios || [];
        (datos.temas || []).forEach(function (t) { TITULOS_TEMA[t.id] = t.titulo; });
        poblar();
        filtrar();
      })
      .catch(function () {
        estado.textContent = "No se pudo cargar el catálogo (si abriste el sitio como archivo local, serví la carpeta con un servidor HTTP). El índice por temas sigue disponible abajo.";
        form.hidden = true;
      });
  }

  document.addEventListener("DOMContentLoaded", function () {
    var seccion = document.querySelector("[data-catalogo]");
    if (seccion) iniciarCatalogo(seccion);
  });
})();
