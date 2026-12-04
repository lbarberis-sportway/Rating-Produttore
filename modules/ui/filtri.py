"""Filtri nella sidebar: linea, stagione, categoria omogenea, data, produttore.

La categoria omogenea sono le prime 3 lettere di Cat Merc (es. ABBTSM -> ABB).
Il cutoff per data si applica alla singola stagione (AI 31.03/28.02 dell'anno
dopo, PE 30.09/31.08 dell'anno del codice), non a una data globale.
Le opzioni sono a cascata: ogni filtro mostra solo i valori compatibili con
le selezioni degli altri filtri, attingendo alla tabella `facets`.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from modules.ratings import load_all, season_end

_CACHE_VERSION = "10"  # bump: ripartizione NC 'ALL' per valore acquistato

DATA_LABEL_FULL = "Fino al 31.03 (AI) / 30.09 (PE)"
DATA_LABEL_RIDOTTO = "Fino al 28.02 (AI) / 31.08 (PE)"


@st.cache_data(show_spinner="Carico gli export Mago4...")
def get_data(vers: str) -> dict:
    """Carica e calcola tutto il pipeline; `vers` permette di invalidare la cache."""
    return load_all()


def _season_key(s: str):
    """Ordina per famiglia e anno: AI24, AI25, PE24, PE25."""
    s = str(s)
    return (s[:2].upper(), int(s[-2:]) if s[-2:].isdigit() else 0)


def _default_stagioni(stag_all: list[str]) -> list[str]:
    """Ultime due stagioni della famiglia con la chiusura piu' recente.

    Con AI24/AI25/PE24/PE25 la famiglia piu' recente e' AI (31.03.2026),
    quindi il default e' AI24 + AI25 e la tabella di confronto e' subito visibile.
    """
    if not stag_all:
        return []
    famiglia = max(stag_all, key=lambda s: season_end(s) or pd.Timestamp.min)[:2].upper()
    ss = sorted((s for s in stag_all if str(s)[:2].upper() == famiglia), key=_season_key)
    return ss[-2:]


_DIM = ("stagione", "linea", "cat_omo", "produttore")
_KEY = {
    "stagione": "filtro_stagioni",
    "linea": "filtro_linea",
    "cat_omo": "filtro_cat_omo",
    "produttore": "filtro_produttore",
}


def _opzioni(facets: pd.DataFrame, selezioni: dict, skip: str) -> tuple[list[str], bool]:
    """Opzioni di `skip` compatibili con tutte le altre selezioni.

    Ritorna (opzioni, vuoto): se non c'e' nessuna riga compatibile, si mostrano
    tutte le opzioni della dimensione, piu' eventuali selezioni correnti.
    """
    if facets.empty:
        return [], True
    mask = pd.Series(True, index=facets.index)
    for dim in _DIM:
        valori = selezioni.get(dim) or []
        if dim == skip or not valori:
            continue
        mask &= facets[dim].isin(valori)
    opzioni = sorted(filter(None, facets.loc[mask, skip].unique()))
    vuoto = not opzioni
    if vuoto:
        opzioni = sorted(filter(None, facets[skip].unique()))
    for v in selezioni.get(skip) or []:
        if v and v not in opzioni:
            opzioni.append(v)
    return opzioni, vuoto


def render_sidebar() -> dict:
    """Ritorna i cinque filtri attivi nella sidebar, con opzioni a cascata."""
    data = get_data(_CACHE_VERSION)
    facets = data["facets"]
    stag_full = (sorted(filter(None, facets["stagione"].unique()), key=_season_key)
                 if not facets.empty else [])
    default_stag = _default_stagioni(stag_full)

    def _corrente(dim: str, default: list[str]) -> list[str]:
        v = st.session_state.get(_KEY[dim])
        return default if v is None else list(v)

    selezioni = {
        "stagione": _corrente("stagione", default_stag),
        "linea": _corrente("linea", []),
        "cat_omo": _corrente("cat_omo", []),
        "produttore": _corrente("produttore", []),
    }

    opzioni, vuoti = {}, {}
    for dim in _DIM:
        opz, vuoto = _opzioni(facets, selezioni, dim)
        opzioni[dim] = sorted(opz, key=_season_key) if dim == "stagione" else opz
        vuoti[dim] = vuoto

    st.sidebar.header("Filtri")

    linea = st.sidebar.multiselect(
        "Linea", options=opzioni["linea"], default=selezioni["linea"],
        placeholder="Tutte", key=_KEY["linea"])

    stagioni = st.sidebar.multiselect(
        "Stagione", options=opzioni["stagione"], default=selezioni["stagione"],
        placeholder="Tutte", key=_KEY["stagione"],
        help="Seleziona una o più stagioni: per ogni famiglia con almeno due "
             "stagioni viene mostrato il confronto RATING%.")

    cat = st.sidebar.multiselect(
        "Categoria omogenea", options=opzioni["cat_omo"], default=selezioni["cat_omo"],
        placeholder="Tutte", key=_KEY["cat_omo"],
        help="Prime 3 lettere della categoria merceologica (es. ABBTSM -> ABB). "
             "Le opzioni si restringono in base alle altre selezioni.")

    data_label = st.sidebar.radio(
        "Data", (DATA_LABEL_FULL, DATA_LABEL_RIDOTTO), index=0,
        key="filtro_data",
        help="Limite di chiusura calcolato per ogni stagione: AI 31.03 / PE 30.09 "
             "(oppure 28.02 / 31.08).")

    prod = st.sidebar.multiselect(
        "Produttore", options=opzioni["produttore"], default=selezioni["produttore"],
        placeholder="Tutti", key=_KEY["produttore"],
        help="Le opzioni si restringono in base a linea, stagione e categoria.")

    if any(vuoti.values()):
        st.sidebar.warning("Nessun dato per la combinazione selezionata.")

    st.sidebar.caption(
        f"Stagioni: {', '.join(stagioni) or 'tutte'} | "
        f"cutoff {'ridotto' if data_label == DATA_LABEL_RIDOTTO else 'completo'}")

    return {
        "linea": linea,
        "stagioni": stagioni or stag_full,
        "cat_omo": cat,
        "ridotto": data_label == DATA_LABEL_RIDOTTO,
        "data_label": data_label,
        "produttore": prod,
    }


def applica_filtri(data: dict, f: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Applica i filtri e ricalcola le metriche per produttore."""
    from modules.ratings import (aggregate, with_metrics, load_nc, conditions,
                                 add_descrizione, cat_omo as categoria_omoogenea,
                                 apply_cutoff, ripartisci_nc)

    def _filter(df: pd.DataFrame, skip_cat: bool = False) -> pd.DataFrame:
        out = df
        if f.get("linea"):
            out = out[out["linea"].isin(f["linea"])]
        if f.get("cat_omo") and not skip_cat:
            out = out[categoria_omoogenea(out["cat_merc"]).isin(f["cat_omo"])]
        if f.get("produttore"):
            out = out[out["produttore"].isin(f["produttore"])]
        return out

    m = apply_cutoff(_filter(data["mavm01"]), f.get("ridotto", False), "data reg")
    v = apply_cutoff(_filter(data["vevn01"]), f.get("ridotto", False), "data doc")

    stag = f.get("stagioni") or sorted(set(m["stagione"]) | set(v["stagione"]))
    m = m[m["stagione"].isin(stag)]
    v = v[v["stagione"].isin(stag)]

    # Pesi per la ripartizione delle NC 'ALL': tutti i filtri tranne la categoria,
    # altrimenti il peso sarebbe 100% sulla categoria selezionata.
    m_pesi = apply_cutoff(_filter(data["mavm01"], skip_cat=True),
                          f.get("ridotto", False), "data reg")
    m_pesi = m_pesi[m_pesi["stagione"].isin(stag)]

    # Rimanenze: stessi filtri di linea/categoria/produttore, ma nessun taglio
    # per data (i file sono alla data del 31.03/30.09)
    r = _filter(data["rimanenze"])
    r = r[r["stagione"].isin(stag)]

    # NC 'ALL': ripartite tra le categorie del produttore in base al valore
    # acquistato; le NC con categoria specifica restano come oggi.
    nc = ripartisci_nc(load_nc(), m_pesi)
    if f.get("cat_omo"):
        nc = nc[nc["cat_omo"].isin(f["cat_omo"]) | nc["cat_omo"].eq("ALL")]

    metrics = with_metrics(aggregate(m, v, r), nc)

    o = data["ofpd02"]
    if f.get("produttore"):
        o = o[o["produttore"].isin(f["produttore"])]
    if f.get("cat_omo") and "cat_omo" in o.columns:
        o = o[categoria_omoogenea(o["cat_omo"]).isin(f["cat_omo"])]
    cond = conditions(o)
    cond = cond[cond["stagione"].isin(stag)]

    metrics = add_descrizione(metrics, cond, data["produttori"])
    metrics = metrics[metrics["stagione"].isin(stag)]
    return metrics, cond
