# Instrucciones para el Agente (deckard)

1. **Commits semánticos en español**: `<tipo>: <descripción breve en minúsculas>`
   (feat, fix, docs, style, refactor, test, chore).
2. **Dominio**: curaduría pedagógica de ejercicios (Bloom 1-5, carga horaria,
   pistas progresivas). El análisis técnico SIEMPRE se delega en `ripley`;
   la orquestación masiva en `dredd`. Deckard no compila por su cuenta salvo
   a través de esas herramientas.
   Lo técnico de cada lenguaje es de su herramienta: C en `deckard-c`
   (INGCOM-UNRN-P1/deckard-c) y Python en `deckard-python`, llamadas como
   subproceso con `--json` (`deckard.core.lenguajes.llamar`). Java sigue en
   el núcleo (`deckard.core.java`). Nada de C ni de Python se reimplementa en deckard.
   Lo que el sitio muestra a cada lenguaje lo decide su `PerfilLenguaje`, nunca
   una comparación de `lenguaje` en los templates.
3. Los metadatos de cada ejercicio viven en YAML versionado junto al código.
4. Tests pytest por unidad; `verify` nunca debe ejecutar código de alumno sin sandbox.
