"""
SOTA Auditor — Verificador de Estado del Arte (Protocolo Diablo)
==================================================================
Consulta APIs académicas públicas y gratuitas (Semantic Scholar, arXiv,
Crossref, OpenAlex) para verificar si un claim, ecuación o hueco teórico
tiene respaldo real en la literatura indexada.

REGLA DE ORO DEL SCRIPT: si un resultado no viene de una respuesta HTTP
200 con datos parseables, se marca como NULL DECLARATION. Nunca se
inventa un DOI, autor, año o abstract.

Este script NO reemplaza a Scite.ai ni a Elicit. Automatiza únicamente
lo que es honestamente automatizable con APIs públicas gratuitas:
descubrimiento, mapeo y verificación de existencia (pasos 1 y 4 del
protocolo). Los pasos 2 (extracción metodológica vía Elicit) y 3
(auditoría de refutaciones vía Scite.ai) quedan marcados como pasos
manuales explícitos al final del reporte.
"""

import streamlit as st
import requests
import pandas as pd
from datetime import datetime, timezone
import time

# ----------------------------------------------------------------------
# CONFIGURACIÓN DE PÁGINA
# ----------------------------------------------------------------------
st.set_page_config(
    page_title="SOTA Auditor — Protocolo Diablo",
    page_icon="🔎",
    layout="wide",
)

# Leer email desde Streamlit Secrets (configurable en despliegue sin tocar código)
# Fallback a email genérico si no está configurado
try:
    CONTACT_EMAIL = st.secrets.get("contact_email", "sota-auditor-research@research.invalid")
except (FileNotFoundError, KeyError):
    CONTACT_EMAIL = "sota-auditor-research@research.invalid"

TIMEOUT = 12  # segundos por request; si una API no responde en este tiempo, se declara NULL


# ----------------------------------------------------------------------
# FUNCIONES DE CONSULTA A CADA API (todas gratuitas, sin key obligatoria)
# ----------------------------------------------------------------------

def buscar_semantic_scholar(query, limite=10):
    """
    Semantic Scholar Graph API — gratuita, sin key para uso moderado.
    Devuelve lista de dicts o [] si falla. Nunca inventa datos.
    """
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    params = {
        "query": query,
        "limit": limite,
        "fields": "title,year,authors,abstract,externalIds,citationCount,influentialCitationCount,venue,url",
    }
    try:
        r = requests.get(url, params=params, timeout=TIMEOUT)
        if r.status_code != 200:
            return {"ok": False, "status": r.status_code, "data": []}
        data = r.json().get("data", [])
        return {"ok": True, "status": 200, "data": data}
    except requests.exceptions.RequestException as e:
        return {"ok": False, "status": f"EXC: {e}", "data": []}


def buscar_arxiv(query, limite=10):
    """
    arXiv API — pública, XML/Atom. Repositorio sagrado para física/matemáticas.
    """
    import xml.etree.ElementTree as ET

    url = "https://export.arxiv.org/api/query"
    params = {
        "search_query": f"all:{query}",
        "start": 0,
        "max_results": limite,
    }
    try:
        r = requests.get(url, params=params, timeout=TIMEOUT)
        if r.status_code != 200:
            return {"ok": False, "status": r.status_code, "data": []}
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        root = ET.fromstring(r.content)
        entries = []
        for entry in root.findall("atom:entry", ns):
            title = entry.findtext("atom:title", default="", namespaces=ns).strip()
            summary = entry.findtext("atom:summary", default="", namespaces=ns).strip()
            published = entry.findtext("atom:published", default="", namespaces=ns).strip()
            id_url = entry.findtext("atom:id", default="", namespaces=ns).strip()
            authors = [
                a.findtext("atom:name", default="", namespaces=ns)
                for a in entry.findall("atom:author", ns)
            ]
            entries.append({
                "title": title,
                "summary": summary,
                "published": published,
                "id_url": id_url,
                "authors": authors,
            })
        return {"ok": True, "status": 200, "data": entries}
    except (requests.exceptions.RequestException, ET.ParseError) as e:
        return {"ok": False, "status": f"EXC: {e}", "data": []}


def verificar_crossref_doi(doi):
    """
    Crossref API — verifica si un DOI existe realmente.
    Regla del protocolo: si no está en Crossref ni arXiv, no existe.
    """
    if not doi:
        return {"ok": False, "status": "SIN_DOI", "data": None}
    url = f"https://api.crossref.org/works/{doi}"
    headers = {"User-Agent": f"SOTA-Auditor/1.0 (mailto:{CONTACT_EMAIL})"}
    try:
        r = requests.get(url, headers=headers, timeout=TIMEOUT)
        if r.status_code != 200:
            return {"ok": False, "status": r.status_code, "data": None}
        return {"ok": True, "status": 200, "data": r.json().get("message", {})}
    except requests.exceptions.RequestException as e:
        return {"ok": False, "status": f"EXC: {e}", "data": None}


def buscar_openalex(query, limite=10):
    """
    OpenAlex API — gratuita, pública, sin key. Buen sustituto de MS Academic,
    incluye grafo de citación y conceptos asociados.
    """
    url = "https://api.openalex.org/works"
    params = {
        "search": query,
        "per_page": limite,
        "mailto": CONTACT_EMAIL,
    }
    try:
        r = requests.get(url, params=params, timeout=TIMEOUT)
        if r.status_code != 200:
            return {"ok": False, "status": r.status_code, "data": []}
        return {"ok": True, "status": 200, "data": r.json().get("results", [])}
    except requests.exceptions.RequestException as e:
        return {"ok": False, "status": f"EXC: {e}", "data": []}


def buscar_pubmed(query, limite=10):
    """
    PubMed E-utilities (NCBI) — gratuita, pública. Esencial para temas médicos.
    Dos pasos: esearch (IDs) -> esummary (metadata).
    """
    esearch_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    esummary_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
    try:
        r1 = requests.get(esearch_url, params={
            "db": "pubmed", "term": query, "retmax": limite, "retmode": "json"
        }, timeout=TIMEOUT)
        if r1.status_code != 200:
            return {"ok": False, "status": r1.status_code, "data": []}
        ids = r1.json().get("esearchresult", {}).get("idlist", [])
        if not ids:
            return {"ok": True, "status": 200, "data": []}
        r2 = requests.get(esummary_url, params={
            "db": "pubmed", "id": ",".join(ids), "retmode": "json"
        }, timeout=TIMEOUT)
        if r2.status_code != 200:
            return {"ok": False, "status": r2.status_code, "data": []}
        result = r2.json().get("result", {})
        articles = [result[uid] for uid in ids if uid in result]
        return {"ok": True, "status": 200, "data": articles}
    except requests.exceptions.RequestException as e:
        return {"ok": False, "status": f"EXC: {e}", "data": []}


# ----------------------------------------------------------------------
# INTERFAZ — PASO 1: FICHA DE VERIFICACIÓN
# ----------------------------------------------------------------------

st.title("🔎 SOTA Auditor — Protocolo Diablo")
st.caption(
    "Verificador de estado del arte con APIs académicas públicas y gratuitas. "
    "Cero hallazgos inventados: todo dato no verificable se marca como NULL DECLARATION."
)

with st.expander("⚠️ Qué hace y qué NO hace esta herramienta (leer antes de usar)", expanded=False):
    st.markdown("""
**Sí hace, automáticamente, con datos reales:**
- Busca en Semantic Scholar, arXiv, OpenAlex y PubMed simultáneamente.
- Verifica DOIs contra Crossref (fuente de verdad para existencia real de un paper).
- Marca explícitamente cuando algo no se pudo verificar (sin inventar nada).
- Genera tabla descargable en CSV con todo lo encontrado y su fuente exacta.

**NO hace (y no puede hacer honestamente):**
- No reemplaza Scite.ai (Smart Citations: Apoyado/Mencionado/Contrastado) — es de pago y no
  tiene API pública. Debes pasar los papers filtrados aquí por Scite.ai manualmente.
- No reemplaza Elicit (extracción tabular literal desde el PDF, con página y párrafo exacto)
  — también de pago, sin API pública para este uso.
- No lee el contenido matemático interno de los PDFs (ecuaciones, convenciones estocásticas).
  Solo trabaja con metadata: título, abstract, autores, año, DOI, citas.
- No genera código ni sintetiza teoría — esa síntesis la haces tú (o un LLM) *después*,
  alimentado exclusivamente con los PDFs que ya verificaste que existen.
    """)

st.subheader("Paso 1 — Ficha de lo que quieres verificar")

col1, col2 = st.columns(2)
with col1:
    claim_principal = st.text_area(
        "Claim o hueco teórico a verificar",
        placeholder='Ej: "El acoplamiento Cahn-Hilliard con reacciones químicas preserva la movilidad degenerada en el límite sharp-interface"',
        height=100,
    )
    campo = st.text_input("Campo / subcampo", placeholder="Ej: teoría de campo activo, sistemas biológicos estocásticos")

with col2:
    convencion_estocastica = st.selectbox(
        "Convención estocástica relevante (si aplica)",
        ["No aplica", "Itô", "Stratonovich", "Ambas / comparación", "Desconocido — quiero que lo verifique"],
    )
    rango_anios = st.slider("Rango de años a considerar", 1990, 2026, (2015, 2026))

autores_clave = st.text_input("Autores o papers fundacionales conocidos (opcional)", placeholder="Ej: Nardini et al. 2017")
palabras_clave_extra = st.text_input(
    "Palabras clave adicionales para la búsqueda (separadas por coma)",
    placeholder="Ej: active model B, entropy production, phase separation",
)
incluir_pubmed = st.checkbox("Incluir búsqueda en PubMed (recomendado para temas médicos/biológicos)", value=True)

limite_resultados = st.slider("Máximo de resultados por fuente", 3, 25, 10)

ejecutar = st.button("🚀 Ejecutar verificación de estado del arte", type="primary", use_container_width=True)


# ----------------------------------------------------------------------
# EJECUCIÓN
# ----------------------------------------------------------------------

if ejecutar:
    if not claim_principal.strip():
        st.error("Debes describir el claim o hueco teórico a verificar antes de ejecutar.")
        st.stop()

    query_base = claim_principal
    if palabras_clave_extra.strip():
        query_base += " " + palabras_clave_extra.replace(",", " ")
    if autores_clave.strip():
        query_base += " " + autores_clave

    st.subheader("Paso 2 — Resultados de la verificación cruzada")
    log_ejecucion = []
    log_ejecucion.append(f"Ejecutado: {datetime.now(timezone.utc).isoformat()} (UTC)")
    log_ejecucion.append(f"Query construida: {query_base}")

    resultados_totales = []

    # --- Semantic Scholar ---
    with st.spinner("Consultando Semantic Scholar..."):
        res_ss = buscar_semantic_scholar(query_base, limite_resultados)
    if res_ss["ok"]:
        st.success(f"Semantic Scholar: {len(res_ss['data'])} resultados (HTTP 200)")
        for p in res_ss["data"]:
            year = p.get("year")
            en_rango = (year is not None and rango_anios[0] <= year <= rango_anios[1])
            resultados_totales.append({
                "Fuente": "Semantic Scholar",
                "Título": p.get("title", "NULL DECLARATION"),
                "Año": year if year else "NULL DECLARATION",
                "En rango": "Sí" if en_rango else ("No" if year else "Desconocido"),
                "Autores": ", ".join(a.get("name", "") for a in (p.get("authors") or [])) or "NULL DECLARATION",
                "Citas": p.get("citationCount", "NULL DECLARATION"),
                "DOI": (p.get("externalIds") or {}).get("DOI") or "NULL DECLARATION",
                "URL": p.get("url", ""),
                "Abstract (primeras 200 chars)": (p.get("abstract") or "NULL DECLARATION — sin abstract disponible")[:200],
            })
    else:
        st.error(f"Semantic Scholar falló — status: {res_ss['status']}. NULL DECLARATION para esta fuente.")
    log_ejecucion.append(f"Semantic Scholar: ok={res_ss['ok']} status={res_ss['status']} n={len(res_ss['data'])}")

    # --- arXiv ---
    with st.spinner("Consultando arXiv..."):
        res_arxiv = buscar_arxiv(query_base, limite_resultados)
    if res_arxiv["ok"]:
        st.success(f"arXiv: {len(res_arxiv['data'])} resultados (HTTP 200)")
        for p in res_arxiv["data"]:
            year = None
            if p.get("published"):
                try:
                    year = int(p["published"][:4])
                except ValueError:
                    year = None
            en_rango = (year is not None and rango_anios[0] <= year <= rango_anios[1])
            resultados_totales.append({
                "Fuente": "arXiv",
                "Título": p.get("title", "NULL DECLARATION"),
                "Año": year if year else "NULL DECLARATION",
                "En rango": "Sí" if en_rango else ("No" if year else "Desconocido"),
                "Autores": ", ".join(p.get("authors") or []) or "NULL DECLARATION",
                "Citas": "N/A (arXiv no reporta citas)",
                "DOI": "NULL DECLARATION",
                "URL": p.get("id_url", ""),
                "Abstract (primeras 200 chars)": (p.get("summary") or "NULL DECLARATION")[:200],
            })
    else:
        st.error(f"arXiv falló — status: {res_arxiv['status']}. NULL DECLARATION para esta fuente.")
    log_ejecucion.append(f"arXiv: ok={res_arxiv['ok']} status={res_arxiv['status']} n={len(res_arxiv['data'])}")

    # --- OpenAlex ---
    with st.spinner("Consultando OpenAlex..."):
        res_oa = buscar_openalex(query_base, limite_resultados)
    if res_oa["ok"]:
        st.success(f"OpenAlex: {len(res_oa['data'])} resultados (HTTP 200)")
        for p in res_oa["data"]:
            year = p.get("publication_year")
            en_rango = (year is not None and rango_anios[0] <= year <= rango_anios[1])
            doi = p.get("doi", "")
            if doi:
                doi = doi.replace("https://doi.org/", "")
            authors_list = [
                (a.get("author") or {}).get("display_name", "")
                for a in (p.get("authorships") or [])
            ]
            resultados_totales.append({
                "Fuente": "OpenAlex",
                "Título": p.get("title") or "NULL DECLARATION",
                "Año": year if year else "NULL DECLARATION",
                "En rango": "Sí" if en_rango else ("No" if year else "Desconocido"),
                "Autores": ", ".join(authors_list) or "NULL DECLARATION",
                "Citas": p.get("cited_by_count", "NULL DECLARATION"),
                "DOI": doi or "NULL DECLARATION",
                "URL": p.get("id", ""),
                "Abstract (primeras 200 chars)": "NULL DECLARATION — OpenAlex no siempre expone abstract completo",
            })
    else:
        st.error(f"OpenAlex falló — status: {res_oa['status']}. NULL DECLARATION para esta fuente.")
    log_ejecucion.append(f"OpenAlex: ok={res_oa['ok']} status={res_oa['status']} n={len(res_oa['data'])}")

    # --- PubMed (opcional) ---
    if incluir_pubmed:
        with st.spinner("Consultando PubMed..."):
            res_pm = buscar_pubmed(query_base, limite_resultados)
        if res_pm["ok"]:
            st.success(f"PubMed: {len(res_pm['data'])} resultados (HTTP 200)")
            for p in res_pm["data"]:
                year = None
                pubdate = p.get("pubdate", "")
                if pubdate:
                    try:
                        year = int(pubdate[:4])
                    except ValueError:
                        year = None
                en_rango = (year is not None and rango_anios[0] <= year <= rango_anios[1])
                autores = ", ".join(a.get("name", "") for a in (p.get("authors") or [])) if p.get("authors") else "NULL DECLARATION"
                
                # Limpiar DOI de PubMed: puede venir como "doi: 10.1038/..." o solo "10.1038/..."
                doi_pm = p.get("elocationid", "")
                if doi_pm:
                    doi_pm = doi_pm.strip()
                    if doi_pm.lower().startswith("doi:"):
                        doi_pm = doi_pm[4:].strip()
                    doi_pm = doi_pm if doi_pm.startswith("10.") else "NULL DECLARATION"
                else:
                    doi_pm = "NULL DECLARATION"
                
                resultados_totales.append({
                    "Fuente": "PubMed",
                    "Título": p.get("title", "NULL DECLARATION"),
                    "Año": year if year else "NULL DECLARATION",
                    "En rango": "Sí" if en_rango else ("No" if year else "Desconocido"),
                    "Autores": autores,
                    "Citas": "N/A (PubMed no reporta citas directamente)",
                    "DOI": doi_pm,
                    "URL": f"https://pubmed.ncbi.nlm.nih.gov/{p.get('uid', '')}/" if p.get("uid") else "",
                    "Abstract (primeras 200 chars)": "NULL DECLARATION — esummary no incluye abstract completo (usar efetch si se requiere)",
                })
        else:
            st.error(f"PubMed falló — status: {res_pm['status']}. NULL DECLARATION para esta fuente.")
        log_ejecucion.append(f"PubMed: ok={res_pm['ok']} status={res_pm['status']} n={len(res_pm['data'])}")

    # ------------------------------------------------------------------
    # TABLA CONSOLIDADA
    # ------------------------------------------------------------------
    st.subheader("Paso 3 — Tabla consolidada de auditoría")

    if resultados_totales:
        df = pd.DataFrame(resultados_totales)
        st.dataframe(df, use_container_width=True, height=500)

        csv = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "⬇️ Descargar tabla completa (CSV)",
            data=csv,
            file_name=f"sota_audit_{datetime.utcnow().strftime('%Y%m%d_%H%M')}.csv",
            mime="text/csv",
        )

        # Contar solo DOIs reales (comienzan con "10.")
        doi_mask = df["DOI"].astype(str).str.strip().str.startswith("10.")
        n_verificables = int(doi_mask.sum())
        n_sin_doi = len(df) - n_verificables
        st.info(
            f"**Resumen:** {len(df)} resultados totales cruzados entre fuentes. "
            f"{n_verificables} con DOI Crossref verificable (comienzan con '10.'). "
            f"{n_sin_doi} sin DOI (preprints, metadata incompleta, o solo en repositorios)."
        )
    else:
        st.warning(
            "NULL DECLARATION general: ninguna fuente devolvió resultados. "
            "Esto puede significar que (a) el claim es tan específico que no hay literatura "
            "indexada, (b) hubo un fallo de red, o (c) las palabras clave necesitan ajuste. "
            "Revisa el log de ejecución abajo."
        )

    # ------------------------------------------------------------------
    # VERIFICACIÓN CRUZADA MANUAL DE UN DOI ESPECÍFICO
    # ------------------------------------------------------------------
    st.subheader("Paso 4 (opcional) — Verificar un DOI específico contra Crossref")
    doi_manual = st.text_input("Pega aquí un DOI encontrado arriba para confirmarlo contra Crossref", key="doi_check")
    if st.button("Verificar DOI en Crossref"):
        if doi_manual.strip():
            res_cr = verificar_crossref_doi(doi_manual.strip())
            if res_cr["ok"]:
                d = res_cr["data"]
                st.success("✅ DOI CONFIRMADO en Crossref — este paper existe realmente.")
                st.json({
                    "título": d.get("title", ["NULL DECLARATION"]),
                    "autores": [f"{a.get('given','')} {a.get('family','')}" for a in d.get("author", [])] if d.get("author") else "NULL DECLARATION",
                    "año": d.get("published-print", d.get("published-online", {})).get("date-parts", "NULL DECLARATION"),
                    "journal": d.get("container-title", ["NULL DECLARATION"]),
                    "citado_por_count": d.get("is-referenced-by-count", "NULL DECLARATION"),
                })
            else:
                st.error(
                    f"❌ NULL DECLARATION — DOI no confirmado en Crossref (status: {res_cr['status']}). "
                    f"Según el protocolo Diablo: si no está en Crossref ni arXiv, se considera inexistente "
                    f"a efectos de esta investigación."
                )
        else:
            st.warning("Ingresa un DOI antes de verificar.")

    # ------------------------------------------------------------------
    # SIGUIENTES PASOS MANUALES (protocolo completo)
    # ------------------------------------------------------------------
    st.subheader("Paso 5 — Siguientes pasos manuales obligatorios (protocolo Diablo)")
    st.markdown(f"""
Esta herramienta cubrió los pasos **1 (Descubrimiento/Mapeo)** y **4 (Verdad Absoluta / DOI)**
del protocolo. Para cerrar el ciclo de rigor máximo, debes hacer manualmente:

1. **Descarga los PDFs reales** de los papers marcados con DOI o URL confirmados arriba.
2. **Elicit** ({len(df) if resultados_totales else 0} candidatos filtrados arriba) — sube los PDFs y
   pregunta específicamente: *"¿Qué convención estocástica (Itô o Stratonovich) declara usar este
   paper?"* — obtendrás tabla con página y párrafo exacto.
3. **Scite.ai** — pasa los mismos PDFs para ver si el claim `"{claim_principal[:80]}..."` fue
   **Contrastado** (refutado) por otro autor. Esto es crítico y esta herramienta NO puede hacerlo.
4. **Connected Papers / Litmaps** — usa el paper fundacional más citado de la tabla de arriba como
   semilla para ver el grafo de derivación y detectar preprints recientes aún no indexados en Semantic Scholar.
5. Solo después de 1–4, alimenta a un LLM (Claude, Gemini, etc.) exclusivamente con el **texto puro
   de los PDFs ya verificados** para que audite las matemáticas o ensamble código. Nunca le pidas
   al LLM que "busque" el paper por ti.
    """)

    with st.expander("📋 Log técnico de ejecución (para depuración)"):
        st.code("\n".join(log_ejecucion))

st.divider()
st.caption(
    "SOTA Auditor v1.0 — APIs usadas: Semantic Scholar, arXiv, Crossref, OpenAlex, PubMed. "
    "Todas gratuitas y públicas. No sustituye Scite.ai ni Elicit. "
    "Cualquier campo marcado NULL DECLARATION indica ausencia real de dato verificado, nunca un valor inventado."
)
