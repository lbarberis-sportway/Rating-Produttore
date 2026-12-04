"""Dashboard Rating Produttore — entry point Streamlit.

Filtri: linea, stagione, categoria omogenea (prime 3 lettere di cat. merc),
data (cutoff per stagione), produttore. Il confronto RATING% viene generato
per ogni famiglia di stagioni che ha almeno due stagioni selezionate.
"""
from __future__ import annotations

import streamlit as st

from modules.ratings import nc_sconosciuti, season_pairs, single_seasons
from modules.ui import filtri, tabella_rating, dettaglio

st.set_page_config(page_title="Rating Produttore", layout="wide",
                   page_icon="logo.png")

# CSS per la stampa (Ctrl+P): niente sidebar/header, layout compatto, landscape
st.markdown("""
<style>
@media print {
  [data-testid="stSidebar"], [data-testid="stHeader"], header,
  .stDownloadButton, footer, [data-testid="stStatusWidget"],
  [data-testid="stException"], .stDeployButton { display: none !important; }
  .block-container { padding: 0.5rem 1rem; max-width: 100%; }
  body { background: #fff; color: #000; }
}
@page { size: A4 landscape; margin: 12mm; }
</style>
""", unsafe_allow_html=True)

st.title("Dashboard Rating Produttore")
st.caption("Stagioni completate - valori imponibili - dati da export Mago4 (non real-time)")

data = filtri.get_data(filtri._CACHE_VERSION)
f = filtri.render_sidebar()

stagioni = f["stagioni"]
if not stagioni:
    st.warning("Nessuna stagione selezionata")
    st.stop()

pairs = season_pairs(stagioni)          # es. (AI25, AI24), (PE25, PE24)
singles = single_seasons(stagioni)      # stagioni senza una coppia confrontabile

# Riepilogo dei filtri: resta visibile anche in stampa (la sidebar viene nascosta)
st.markdown(
    f"**Filtri attivi** — Stagioni: {', '.join(stagioni)} | "
    f"Linea: {', '.join(f['linea']) or 'tutte'} | "
    f"Categoria omogenea: {', '.join(f['cat_omo']) or 'tutte'} | "
    f"Data: {f['data_label']} | "
    f"Produttore: {', '.join(f['produttore']) or 'tutti'}")

metrics, cond = filtri.applica_filtri(data, f)

nc_mancanti = nc_sconosciuti()
if nc_mancanti:
    st.warning("NC non attribuiti (compila data/mappa_nc_marchi.xlsx): "
               + ", ".join(nc_mancanti))
if f["ridotto"]:
    st.caption("Nota: con il cutoff ridotto le rimanenze restano quelle alla data "
               "del 31.03/30.09 (non esistono estrazioni al 28.02/31.08).")

selezionati: set[str] = set()
confronti: list[tuple[str, str, object]] = []

# 1) Tabelle RATING% (confronto per famiglia): il risultato principale e la
#    sorgente dell'interazione (click su un produttore)
for nuova, vecchia in pairs:                 # (AI25, AI24), (PE25, PE24)
    tbl = tabella_rating._table(metrics, vecchia, nuova)   # prima prec., poi successiva
    if tbl is not None and not tbl.empty:
        sel = tabella_rating.render(
            metrics, vecchia, nuova,
            titolo=f"RATING % per produttore ({vecchia} vs {nuova})",
            key=tabella_rating.widget_key(vecchia, nuova))
        if sel:
            selezionati.add(sel)
        dettaglio.render_export_comparativo(tbl, vecchia, nuova)
        confronti.append((vecchia, nuova, tbl))
    else:
        st.warning(f"Nessun dato RATING% per {vecchia} vs {nuova}")

# Stagioni isolate: vista a stagione singola, senza delta
for s in singles:
    tbl = tabella_rating._table(metrics, s, s)
    if tbl is not None and not tbl.empty:
        sel = tabella_rating.render(
            metrics, s, s,
            titolo=f"RATING % per produttore ({s})",
            key=tabella_rating.widget_key(s, s))
        if sel:
            selezionati.add(sel)
        dettaglio.render_export_comparativo(tbl, s, s)
        confronti.append((s, s, tbl))

evid = sorted(selezionati) or None
if selezionati:
    st.info(f"Produttori selezionati: {', '.join(sorted(selezionati))} "
            "- evidenziati nei grafici e nei dettagli")

# 2) Dettagli per stagione: prima l'istogramma, poi la tabella di dettaglio
if not metrics.empty:
    tabs = st.tabs([f"Dettaglio {s}" for s in stagioni])
    for tab, stag in zip(tabs, stagioni):
        with tab:
            sub = metrics[metrics["stagione"].eq(stag)]
            dettaglio.render_dettaglio(sub, cond, stag, evidenzia=evid)
            dettaglio.render_export(sub, cond, stag)
else:
    st.info("Nessun dato con i filtri correnti")

st.divider()
st.sidebar.caption("Fonti: MAVM01 (acquistato) - VEVN01 (venduto) - OFPD02 (condizioni)")
