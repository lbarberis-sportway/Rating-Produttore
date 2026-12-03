"""Dettaglio performance stagione per produttore + grafico produttore*rating."""
from __future__ import annotations

from io import BytesIO

import pandas as pd
import plotly.express as px
import streamlit as st

CSV_COLS = ["produttore", "descrizione", "acquistato", "venduto", "invenduto",
            "invenduto %", "margine %", "rating %", "nc"]


def dettaglio_tabella(metrics: pd.DataFrame, cond: pd.DataFrame | None,
                      stagione: str) -> pd.DataFrame | None:
    """Tabella di dettaglio di una stagione con colonne rinominate
    (schema documento: Cod. produttore, Descrizione, tot., invenduto, margini,
    rating, INFO CONDIZIONI)."""
    d = metrics.copy()
    if cond is not None and not cond.empty:
        c = cond[cond["stagione"] == stagione][["stagione", "produttore", "marca", "condizioni"]]
        d = d.merge(c, on=["stagione", "produttore"], how="left")
    if "marca" not in d.columns:
        d["marca"] = ""
    if "condizioni" not in d.columns:
        d["condizioni"] = ""
    d = d.fillna({"marca": "", "condizioni": ""})
    d = d.sort_values("rating %", ascending=False).reset_index(drop=True)
    d.insert(0, "n", d.index + 1)

    cols = {"n": "N", "produttore": "Cod. produttore", "descrizione": "Descrizione",
            "marca": "Marca", "acquistato": "Tot. acquistato", "venduto": "Tot. venduto",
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

    def _evidenzia(row):
        if evidenzia and row["Cod. produttore"] in evidenzia:
            return ["background-color: #fff3c4"] * len(row)
        return [""] * len(row)

    sty = d_show.style.apply(_evidenzia, axis=1).format(na_rep="")
    st.dataframe(sty, width="stretch", hide_index=True)


def _grafico_rating(metrics: pd.DataFrame, stagione: str,
                    evidenzia: list[str] | None = None) -> None:
    """Grafico produttore x rating; se un produttore e' selezionato in tabella
    RATING% la sua barra viene evidenziata."""
    g = metrics[metrics["produttore"].ne("")]
    if g.empty:
        return
    gr = px.bar(g, x="produttore", y="rating %",
                color="rating %", color_continuous_scale="RdYlGn",
                labels={"produttore": "Produttore", "rating %": "RATING %"},
                title=f"{stagione} — produttore × rating")
    gr.update_layout(height=420, xaxis_tickangle=-90)
    if evidenzia:
        sel = g[g["produttore"].isin(evidenzia)]
        if not sel.empty:
            gr.add_bar(x=sel["produttore"], y=sel["rating %"], name="Selezionato",
                       marker_color="#f59e0b", marker_line_color="#b45309",
                       marker_line_width=2,
                       hovertemplate="%{x}<br>Rating %{y:.2f}%<extra></extra>")
            gr.update_layout(showlegend=False)
    st.plotly_chart(gr, width="stretch")


def render_export(metrics: pd.DataFrame, cond: pd.DataFrame | None,
                  stagione: str) -> None:
    """Bottone di export Excel per il dettaglio della stagione (con condizioni)."""
    cols = [c for c in CSV_COLS if c in metrics.columns]
    if cond is not None and not cond.empty:
        c = cond[cond["stagione"] == stagione][["stagione", "produttore", "marca", "condizioni"]]
        cols = cols + ["marca", "condizioni"]
        metrics = metrics.merge(c[["produttore", "marca", "condizioni"]],
                                on="produttore", how="left")
        metrics = metrics.fillna({"marca": "", "condizioni": ""})
    buf = BytesIO()
    metrics[cols].to_excel(buf, index=False, engine="openpyxl")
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
