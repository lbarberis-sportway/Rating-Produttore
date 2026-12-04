"""Dettaglio performance stagione per produttore + grafico produttore*rating."""
from __future__ import annotations

from io import BytesIO

import pandas as pd
import plotly.express as px
import streamlit as st

CSV_COLS = ["produttore", "descrizione", "acquistato", "venduto", "invenduto",
            "invenduto %", "margine %", "rating %", "nc"]

EURO_COLS = ["Tot. acquistato", "Tot. venduto", "Invenduto stagionale"]


def _fmt_euro(v) -> str:
    """Importo in euro con al massimo 2 decimali, formato italiano (1.234,56 €)."""
    if pd.isna(v):
        return ""
    return f"{float(v):,.2f}".translate(str.maketrans({",": ".", ".": ","})) + " €"


def _fmt_pct(v) -> str:
    """Percentuale con al massimo 2 decimali, senza zeri inutili (42,5 / 42 / 0)."""
    if pd.isna(v):
        return ""
    return f"{float(v):.2f}".rstrip("0").rstrip(".").replace(".", ",")


def dettaglio_tabella(metrics: pd.DataFrame, cond: pd.DataFrame | None,
                      stagione: str) -> pd.DataFrame | None:
    """Tabella di dettaglio di una stagione con colonne rinominate
    (schema documento: Cod. produttore, Descrizione, tot., invenduto, margini,
    rating, INFO CONDIZIONI)."""
    d = metrics.copy()
    if cond is not None and not cond.empty:
        c = cond[cond["stagione"] == stagione][["stagione", "produttore", "condizioni"]]
        d = d.merge(c, on=["stagione", "produttore"], how="left")
    if "condizioni" not in d.columns:
        d["condizioni"] = ""
    d = d.fillna({"condizioni": ""})
    d = d.sort_values("rating %", ascending=False).reset_index(drop=True)
    d.insert(0, "n", d.index + 1)

    cols = {"n": "N", "produttore": "Cod. produttore", "descrizione": "Descrizione",
            "acquistato": "Tot. acquistato", "venduto": "Tot. venduto",
            "invenduto": "Invenduto stagionale", "invenduto %": "Invenduto %",
            "margine %": "Margine vend %", "rating %": "RATING % (comprensivo NC)",
            "condizioni": "INFO CONDIZIONI"}
    d = d.rename(columns=cols)
    return d[[c for c in cols.values() if c in d.columns]]


def render_dettaglio(metrics: pd.DataFrame,
                     cond: pd.DataFrame,
                     stagione: str,
                     evidenzia: list[str] | None = None) -> None:
    """Dettaglio di una stagione: prima l'istogramma, poi la tabella."""
    st.subheader(f"Dettaglio performance {stagione}")
    if metrics.empty:
        st.info("Nessun produttore con i filtri attuali")
        return

    st.subheader(f"Istogramma produttori × rating — {stagione}")
    _grafico_rating(metrics, stagione, evidenzia)

    st.subheader(f"Tabella dettaglio {stagione}")
    d_show = dettaglio_tabella(metrics, cond, stagione)
    st.dataframe(style_dettaglio(d_show, evidenzia), width="stretch", hide_index=True)


def style_dettaglio(d: pd.DataFrame, evidenzia: list[str] | None = None):
    """Stile della tabella dettaglio: importi in euro e riga selezionata evidenziata."""
    def _evidenzia(row):
        if evidenzia and row["Cod. produttore"] in evidenzia:
            return ["background-color: #fff3c4; color: #000000"] * len(row)
        return [""] * len(row)

    fmt = {c: _fmt_euro for c in EURO_COLS if c in d.columns}
    fmt.update({c: _fmt_pct for c in d.columns if "%" in c})
    return d.style.apply(_evidenzia, axis=1).format(fmt, na_rep="")


def build_grafico_rating(metrics: pd.DataFrame, stagione: str,
                         evidenzia: list[str] | None = None):
    """Costruisce il grafico produttore × rating.

    Il produttore selezionato viene evidenziato con un bordo sulla barra
    esistente: nessuna seconda traccia, quindi la lunghezza non cambia.
    """
    g = metrics[metrics["produttore"].ne("")]
    if g.empty:
        return None
    gr = px.bar(g, x="produttore", y="rating %",
                color="rating %", color_continuous_scale="RdYlGn",
                labels={"produttore": "Produttore", "rating %": "RATING %"},
                title=f"{stagione} — produttore × rating")
    gr.update_layout(height=420, xaxis_tickangle=-90)
    if evidenzia:
        selezionati = set(evidenzia)
        produttori = g["produttore"].astype(str)
        gr.data[0].marker.line.color = [
            "#b45309" if p in selezionati else "rgba(0,0,0,0)" for p in produttori
        ]
        gr.data[0].marker.line.width = [
            3 if p in selezionati else 0 for p in produttori
        ]
    return gr


def _grafico_rating(metrics: pd.DataFrame, stagione: str,
                    evidenzia: list[str] | None = None) -> None:
    """Mostra il grafico con l'evidenziazione senza aggiungere barre."""
    gr = build_grafico_rating(metrics, stagione, evidenzia)
    if gr is not None:
        st.plotly_chart(gr, width="stretch")


def export_frame(metrics: pd.DataFrame, cond: pd.DataFrame | None,
                 stagione: str) -> pd.DataFrame:
    """DataFrame esportato: 'Margine vend %' con la stessa etichetta della tabella.

    Il valore e' quello di ratings.margine_vendita, cioe'
    (somma imponibile venduto - somma costo del venduto) / somma imponibile venduto.
    """
    cols = [c for c in CSV_COLS if c in metrics.columns]
    out = metrics[cols].rename(columns={"margine %": "Margine vend %"})
    if cond is not None and not cond.empty:
        c = cond[cond["stagione"] == stagione][["produttore", "condizioni"]]
        out = out.merge(c, on="produttore", how="left")
        out = out.fillna({"condizioni": ""})
    return out


def render_export(metrics: pd.DataFrame, cond: pd.DataFrame | None,
                  stagione: str) -> None:
    """Bottone di export Excel per il dettaglio della stagione (con condizioni)."""
    buf = BytesIO()
    export_frame(metrics, cond, stagione).to_excel(buf, index=False, engine="openpyxl")
    st.download_button(f"Export Excel {stagione}", data=buf.getvalue(),
                       key=f"dwn_dettaglio_{stagione}",
                       file_name=f"rating_produttore_{stagione}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def render_export_comparativo(rating_tbl: pd.DataFrame, season_a: str, season_b: str) -> None:
    """Export della tabella di confronto RATING%."""
    buf = BytesIO()
    rating_tbl.to_excel(buf, index=False, engine="openpyxl")
    st.download_button(f"Export Excel RATING% {season_a} vs {season_b}",
                       data=buf.getvalue(),
                       key=f"dwn_rating_{season_a}_{season_b}",
                       file_name=f"rating_confronto_{season_a}_{season_b}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
