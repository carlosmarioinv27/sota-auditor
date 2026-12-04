# SOTA Auditor — Protocolo Diablo

> **In English.** SOTA Auditor is a Streamlit app that checks whether a claim, an equation or a research gap has support in the indexed literature. It queries free public APIs (Semantic Scholar, arXiv, Crossref, OpenAlex, PubMed) and reports what it finds. Any field it cannot confirm from a successful API response is marked `NULL DECLARATION` instead of being guessed: the app never invents a DOI, author, year or abstract. It reads metadata only, not the mathematical content of the papers. The documentation below is in Spanish.

Verificador de estado del arte usando APIs académicas públicas y gratuitas
(Semantic Scholar, arXiv, Crossref, OpenAlex, PubMed).

## ⚠️ Límites honestos de esta herramienta

- No sustituye Scite.ai ni Elicit (son de pago, sin API pública para este uso).
- No lee el contenido matemático interno de los PDFs, solo metadata (título, año, autores, DOI, abstract cuando está disponible).
- Todo campo marcado `NULL DECLARATION` significa dato no verificado — nunca un valor inventado.

## Despliegue en Streamlit Cloud (100% desde navegador, sirve para iPad)

### Paso 1 — Sube estos 2 archivos a un repo de GitHub
1. Entra a github.com desde Safari, inicia sesión.
2. Crea un repo nuevo, público, llamado por ejemplo `sota-auditor`.
3. Dentro del repo, botón "Add file" → "Create new file".
4. Nombra el archivo `app.py`, pega el contenido de `app.py` de este paquete, commit.
5. Repite: "Add file" → "Create new file", nombra `requirements.txt`, pega el contenido de `requirements.txt`, commit.

### Paso 2 — Despliega en Streamlit Community Cloud
1. Ve a **share.streamlit.io** desde el navegador del iPad.
2. Inicia sesión con tu cuenta de GitHub (botón "Continue with GitHub").
3. Clic en "New app".
4. Selecciona el repo `sota-auditor`, branch `main`, main file path `app.py`.
5. Clic en "Deploy". Tarda 1-3 minutos la primera vez.
6. Te da una URL tipo `https://tu-usuario-sota-auditor.streamlit.app` — esa es tu app, funciona en el navegador del iPad como cualquier página web, se puede agregar a pantalla de inicio como si fuera una app nativa.

### Paso 3 (opcional pero recomendado) — Configurar el email de contacto en Streamlit Cloud

Crossref (y otras APIs) piden un email de contacto como cortesía (identifica quién hace las consultas). Para configurarlo en tu app sin tocar código:

1. Ve a tu app en **share.streamlit.io** → abre la app → botón de engranaje arriba a la derecha → "Settings".
2. Abre la pestaña "Secrets".
3. Pega esto en la caja de texto (reemplazando `tu_email@tu_institucion.org` con el tuyo):
   ```
   contact_email = "tu_email@tu_institucion.org"
   ```
4. Guardar.

Si no lo configuras, la app usa un email genérico sin problema, pero configurarlo permite que Crossref/arXiv te contacten si hay problemas con tus consultas.

## Uso — Flujo completo

### Desde tu iPad
1. Una vez desplegado en Streamlit Cloud, ábrelo en Safari/Chrome desde cualquier lugar. Puedes agregar la URL a la pantalla de inicio como un atajo — se vería como una app nativa.
2. Llena la ficha de verificación:
   - **Claim a verificar**: La afirmación teórica o matemática que quieres auditar (ej: "el acoplamiento Cahn-Hilliard preserva movilidad degenerada").
   - **Campo**: Área de investigación (ej: "teoría de campo activo").
   - **Convención estocástica**: Si aplica (Itô/Stratonovich/ambas).
   - **Rango de años**: Qué período de literatura te interesa.
   - **Autores clave**: Papers fundacionales conocidos.
   - **Palabras clave extra**: Términos adicionales para refinar búsqueda.
   - **Incluir PubMed**: Recomendado si es tema médico/biológico.
3. Clic en "Ejecutar verificación de estado del arte" — la app consulta simultáneamente:
   - Semantic Scholar (tesis, artículos indexados)
   - arXiv (preprints de física/matemáticas)
   - OpenAlex (grafo académico completo)
   - PubMed (literatura médica/biológica)
   - Crossref (verificación de DOIs reales)
4. Revisa la tabla consolidada en pantalla. Descarga el CSV si quieres auditar offline.
5. *(Opcional)* Verifica un DOI específico contra Crossref si necesitas confirmación adicional.

### Qué hacer con los resultados
La app cubre el 40% del protocolo Diablo. Para el rigor máximo, sigue los siguientes pasos (que la app te recuerda al final):

1. **Descargar PDFs** de los papers con DOI verificado.
2. **Elicit** — sube los PDFs y pregunta específicamente: *"¿Qué convención estocástica (Itô o Stratonovich) declara usar este paper?"* Obtendrás tabla con página y párrafo exacto del PDF.
3. **Scite.ai** — verifica si el claim fue **Contrastado** (refutado) por otro autor. Esto es crítico.
4. **Connected Papers / Litmaps** — mapea el grafo de derivación teórica usando el paper más citado como semilla.
5. **Síntesis con LLM** — solo después de 1–4, alimenta a Claude/Gemini exclusivamente con texto puro de PDFs ya verificados. Nunca le pidas al LLM que "busque" — eso es lo que esta app hace por ti.
