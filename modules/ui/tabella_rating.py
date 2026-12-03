"""Tabella RATING% per produttore (confronto due stagioni, interattiva).

Schema richiesto dal documento cliente:
  Cod. produttore | Produttore descrizione | RATING% (comprensivo NC) - AI24 |
  RATING% (comprensivo NC) - AI25 | ∆ RATING% | ∆ INVENDUTO%
(negativi in rosso; ∆ RATING% = successiva - precedente; ∆ INVENDUTO% = precedente - successiva)
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from modules.ratings import rating_table


def widget_key(season_a: str, season_b: str) -> str:
    """Chiave univoca del widget di selezione per una tabella."""
    return (f"sel_produttore_{season_a}_{season_b}" if season_a != season_b
            else f"sel_produttore_{season_a}")


def style_tabella(df: pd.DataFrame):
    """Formatta la tabella e colora in rosso i delta negativi.

    pandas 3.x non interpreta piu' le stringhe di formato passate come valori
    di un dizionario a Styler.format: vanno usate funzioni callable.
    """
    delta_cols = [c for c in df.columns if c.startswith("∆")]
    sty = df.style
    if delta_cols:
        def _rosso(v):
            ok = isinstance(v, (int, float)) and not isinstance(v, bool) and v < 0
            return "color: #b30000" if ok else ""
        sty = sty.map(_rosso, subset=delta_cols)

    fmt = {}
    for c in df.columns:
        if c in delta_cols:
            fmt[c] = lambda v: "" if pd.isna(v) else f"{v:+.2f}"
        elif c.startswith("RATING%"):
            fmt[c] = lambda v: "" if pd.isna(v) else f"{v:.2f}"
        elif pd.api.types.is_numeric_dtype(df[c]):
            fmt[c] = lambda v: "" if pd.isna(v) else f"{v:,.2f}"
    return sty.format(fmt, na_rep="")


def render(metrics: pd.DataFrame, season_a: str, season_b: str,
           titolo: str | None = None, key: str = "sel_produttore") -> str | None:
    """Tabella RATING% per produttore; ritorna il codice produttore selezionato
    (click su una riga) oppure None. `key` deve essere univoco per ogni tabella."""
    st.subheader(titolo or f"RATING % per produttore ({season_a} vs {season_b})")
    st.caption("Ordinamento cliccando sull'intestazione di colonna; clicca su un "
               "produttore per evidenziarlo nei dettagli stagionali.")

    data = _table(metrics, season_a, season_b)
    if data is None or data.empty:
        st.warning("Nessun dato con i filtri correnti")
        return None

    ev = st.dataframe(
        style_tabella(data),
        width="stretch",
        hide_index=True,
        selection_mode="single-row",
        on_select="rerun",
        key=key,
    )
    rows = (ev.get("selection") or {}).get("rows", []) or []
    if not rows:
        return None
    return data.iloc[rows[0]]["Cod. produttore"]


def _table(metrics: pd.DataFrame, a: str, b: str) -> pd.DataFrame | None:
    """Tabella comparativa (schema documento) o tabella singola stagione."""
    if a and b and a != b:
        t = rating_table(metrics, a, b)
        ren = {
            "produttore": "Cod. produttore",
            "descrizione": "Produttore descrizione",
            f"rating % {a}": f"RATING% (comprensivo NC) - {a}",
            f"rating % {b}": f"RATING% (comprensivo NC) - {b}",
            "delta rating %": "∆ RATING%",
            "delta invenduto %": "∆ INVENDUTO%",
        }
        t = t.rename(columns={k: v for k, v in ren.items() if k in t.columns})
        order = ["Cod. produttore", "Produttore descrizione",
                 f"RATING% (comprensivo NC) - {a}", f"RATING% (comprensivo NC) - {b}",
                 "∆ RATING%", "∆ INVENDUTO%"]
        return t[[c for c in order if c in t.columns]].reset_index(drop=True)

    # singola stagione: nessun delta possibile
    t = metrics[metrics["stagione"] == a].copy()
    if t.empty:
        return None
    cols = ["produttore", "descrizione", "acquistato", "venduto", "invenduto",
            "invenduto %", "margine %", "rating %", "nc"]
    t = t[[c for c in cols if c in t.columns]]
    ren = {"produttore": "Cod. produttore", "descrizione": "Produttore descrizione",
           "rating %": f"RATING% (comprensivo NC) - {a}"}
    return t.rename(columns=ren).reset_index(drop=True)
