# -*- coding: utf-8 -*-
"""Smoke test AppTest: filtri, NC mappate, rimanenze, tabella RATING% documento."""
from __future__ import annotations

import re
import sys
from io import BytesIO
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from modules.ratings import (apply_cutoff, cat_omo, filter_values, load_all, load_nc,  # noqa: E402
                             nc_rows, nc_sconosciuti, rating_table, ripartisci_nc,
                             season_end, season_pairs, single_seasons, _nc_mappa)
from modules.ui import filtri  # noqa: E402
from modules.ui.filtri import _opzioni  # noqa: E402


def check(name, cond, extra=""):
    print(("PASS  " if cond else "FAIL  ") + name + (f"  [{extra}]" if extra else ""))
    if not cond:
        raise SystemExit(f"FAILED: {name} {extra}")


# --- 1) pipeline base -------------------------------------------------------
data = load_all()
metrics = data["metrics"]
check("load_all: metrics non vuota", not metrics.empty)
check("load_all: quattro stagioni reali",
      set(metrics["stagione"]) == {"AI24", "AI25", "PE24", "PE25"},
      str(sorted(set(metrics["stagione"]))))
check("load_all: rimanenze e database produttori caricati",
      not data["rimanenze"].empty and not data["produttori"].empty,
      f"rimanenze={len(data['rimanenze'])}, produttori={len(data['produttori'])}")
facets = data["facets"]
check("load_all: tabella facets presente",
      not facets.empty and set(facets.columns) == {"stagione", "linea", "cat_omo", "produttore"},
      f"{facets.shape}")
sel_baf = {"stagione": [], "linea": [], "cat_omo": [], "produttore": ["BAF"]}
opz_baf, vuoto_baf = _opzioni(facets, sel_baf, "cat_omo")
check("facets: BAF ha poche categorie (MON dagli acquisti)",
      "WEL" in opz_baf and "MON" in opz_baf and len(opz_baf) < 10, str(opz_baf))
sel_mon = {"stagione": [], "linea": [], "cat_omo": ["MON"], "produttore": []}
opz_mon, _ = _opzioni(facets, sel_mon, "produttore")
check("facets: MON restringe i produttori", "BAF" in opz_mon and len(opz_mon) < 200,
      f"{len(opz_mon)} produttori")
sel_inval = {"stagione": [], "linea": [], "cat_omo": ["ZZZ"], "produttore": ["BAF"]}
opz_inval, vuoto_inval = _opzioni(facets, sel_inval, "produttore")
check("facets: combinazione vuota mantiene selezione e segnala vuoto",
      "BAF" in opz_inval and vuoto_inval, str(opz_inval))

sub = metrics[metrics["stagione"] == "AI25"]
ragg = data["rimanenze"].groupby(["stagione", "produttore"])["rimanenza"].sum()
campione = sub.iloc[0]
atteso = ragg.get(("AI25", campione["produttore"]), 0)
check("rimanenze: invenduto = Valore alla data (non acq-venduto)",
      abs(float(campione["invenduto"]) - float(atteso)) < 0.01,
      f"{campione['invenduto']} vs {atteso}")
db_desc = dict(zip(data["produttori"]["produttore"], data["produttori"]["descrizione"]))
check("descrizione: presa dal database produttori",
      campione["descrizione"] == db_desc.get(campione["produttore"], "") != "",
      str(campione["descrizione"]))

# --- 2) filtri e note di credito --------------------------------------------
check("cat_omo: ABBTSM -> ABB, PISSAN -> PIS",
      list(cat_omo(pd.Series(["ABBTSM", "PISSAN", None])))[:2] == ["ABB", "PIS"])
check("season_end: AI25 pieno 31.03.2026", season_end("AI25") == pd.Timestamp("2026-03-31"))
check("season_end: PE25 ridotto 31.08.2025",
      season_end("PE25", True) == pd.Timestamp("2025-08-31"))
small = pd.DataFrame({
    "stagione": ["AI25", "AI25", "PE25", "PE25", "AI25"],
    "data reg": [pd.Timestamp("2026-02-15"), pd.Timestamp("2026-03-15"),
                 pd.Timestamp("2025-08-15"), pd.Timestamp("2025-09-15"), None],
})
check("apply_cutoff: pieno conserva tutte le righe", len(apply_cutoff(small, False, "data reg")) == 5)
check("apply_cutoff: ridotto taglia solo oltre il limite della propria stagione",
      len(apply_cutoff(small, True, "data reg")) == 3)
check("season_pairs: due coppie per famiglia",
      season_pairs(["AI24", "AI25", "PE24", "PE25"]) == [("AI25", "AI24"), ("PE25", "PE24")])
check("single_seasons: famiglie miste isolate",
      single_seasons(["AI25", "PE25"]) == ["AI25", "PE25"])

vals = filter_values(data["mavm01"], data["vevn01"])
check("filtri: categoria omogenea a 3 lettere",
      "ABB" in vals["cat_omo"] and all(len(c) == 3 for c in vals["cat_omo"]))
check("filtri: default AI24+AI25 (famiglia con chiusura piu' recente)",
      filtri._default_stagioni(["AI24", "AI25", "PE24", "PE25"]) == ["AI24", "AI25"])

mappa_test = _nc_mappa(pd.DataFrame({"Marchio": ["GLOBE", "X", ""],
                                     "Codice Produttore": ["GLB", "", "YYY"]}))
check("NC: mappatura manuale marchio -> codice", mappa_test == {"GLOBE": "GLB"}, str(mappa_test))
nc_test = pd.DataFrame({"stagione": ["AI25", "AI25"],
                        "Marchio": ["GLOBE", "NON MAPPATO"],
                        "cat merc": ["ALL", "ABB"],
                        "Importo (imp)": [100.0, 50.0]})
nc_out = nc_rows(nc_test, mappa_test)
check("NC: solo marchi mappati, categoria ALL conservata",
      len(nc_out) == 1 and nc_out.iloc[0]["nc"] == 100.0 and nc_out.iloc[0]["cat_omo"] == "ALL",
      str(nc_out.to_dict("records")))
mancanti = nc_sconosciuti()
check("NC: tutti i marchi mappati dall'utente", len(mancanti) == 0, f"{len(mancanti)} marchi")
nc_applicate = load_nc()
check("NC: tutte le 73 righe applicate",
      len(nc_applicate) == 73 and abs(nc_applicate["nc"].sum() - 263737.70) < 0.05,
      f"{len(nc_applicate)} righe, {nc_applicate['nc'].sum():.2f}")

# --- NC 'ALL': ripartizione per valore acquistato (esempio UNA) -------------
nc_una = load_nc()
nc_una = nc_una[nc_una["produttore"].eq("UNA") & nc_una["stagione"].eq("AI25")]
m_una = data["mavm01"]
m_una = m_una[m_una["produttore"].astype(str).str.upper().eq("UNA")
              & m_una["stagione"].eq("AI25")].copy()
m_una["cat_omo"] = cat_omo(m_una["cat_merc"])
imp_cat = m_una.groupby("cat_omo")["imponibile"].sum().clip(lower=0)
val_una = float(nc_una["nc"].iloc[0])
atteso_bas = val_una * float(imp_cat["BAS"]) / float(imp_cat.sum())
rip = ripartisci_nc(nc_una, m_una)
check("NC ALL: divisa tra le categorie del produttore",
      set(rip["cat_omo"]) == {"BAS", "FIT", "GOL"}
      and abs(float(rip["nc"].sum()) - val_una) < 0.01,
      str(rip.to_dict("records")))
check("NC ALL: quota BAS proporzionale al valore acquistato",
      abs(float(rip.loc[rip["cat_omo"].eq("BAS"), "nc"].iloc[0]) - atteso_bas) < 0.01,
      f"{atteso_bas:.2f}")

f_bas = {"linea": [], "stagioni": ["AI25"], "cat_omo": ["BAS"],
         "ridotto": False, "produttore": ["UNA"]}
met_bas, _ = filtri.applica_filtri(data, f_bas)
val_bas = float(met_bas.loc[met_bas["produttore"].eq("UNA"), "nc"].sum())
check("filtri: con categoria BAS solo la quota della NC",
      abs(val_bas - atteso_bas) < 0.02, f"{val_bas:.2f} vs {atteso_bas:.2f}")
met_tutte, _ = filtri.applica_filtri(data, {**f_bas, "cat_omo": []})
val_tutte = float(met_tutte.loc[met_tutte["produttore"].eq("UNA"), "nc"].sum())
check("filtri: senza categoria la NC totale resta invariata",
      abs(val_tutte - val_una) < 0.02, f"{val_tutte:.2f} vs {val_una:.2f}")

# --- 3) tabella RATING% (schema documento) ---------------------------------
t = rating_table(metrics, "AI24", "AI25")
for c in ["produttore", "descrizione", "rating % AI24", "rating % AI25",
          "delta rating %", "delta invenduto %"]:
    check(f"rating_table: colonna '{c}'", c in t.columns)
check("rating_table: ∆ RATING% = AI25 - AI24",
      abs((t["rating % AI25"] - t["rating % AI24"] - t["delta rating %"]).fillna(0).max()) < 0.02)
check("rating_table: ∆ INVENDUTO% = AI24 - AI25",
      abs((t["invenduto % AI24"] - t["invenduto % AI25"] - t["delta invenduto %"]).fillna(0).max()) < 0.02)

# margine vend %: (Σ imponibile venduto - Σ costo del venduto) / Σ imponibile venduto
_vend = metrics["venduto"].replace(0, float("nan"))
_marg_atteso = ((metrics["venduto"] - metrics["costo"]) / _vend * 100).round(2).fillna(0.0)
check("margine vend %: formula su somme per produttore/stagione",
      (_marg_atteso - metrics["margine %"]).abs().max() < 0.01)

# --- 4) AppTest end-to-end --------------------------------------------------
at = AppTest.from_file(str(BASE / "app.py"), default_timeout=300)
at.run()
check("app: nessun errore", not len(at.exception), str(at.exception[0]) if at.exception else "")
check("app: logo presente e usato come favicon",
      (BASE / "logo.png").exists()
      and "page_icon=\"logo.png\"" in (BASE / "app.py").read_text(encoding="utf-8"))

subs = [h.body for h in at.main.subheader]
heads = " ".join(subs)
body = " ".join(str(getattr(x, "value", "")) for x in at.main.markdown)
warnings = " ".join(str(getattr(x, "value", "")) for x in at.main.warning)
check("app: riepilogo filtri attivi", "Filtri attivi" in body)
check("app: nessun avviso NC non attribuiti", "NC non attribuiti" not in warnings, warnings)
check("app: tabella RATING% dual-stagione", "AI24 vs AI25" in heads)
check("app: dettagli AI24 e AI25",
      "Dettaglio performance AI24" in heads and "Dettaglio performance AI25" in heads)
idx_rating = next((i for i, s in enumerate(subs) if s.startswith("RATING %")), -1)
idx_chart = next((i for i, s in enumerate(subs) if "Istogramma" in s), -1)
idx_table = next((i for i, s in enumerate(subs) if s.startswith("Tabella dettaglio")), -1)
check("app: ordine RATING% -> istogramma -> tabella dettaglio",
      0 <= idx_rating < idx_chart < idx_table, str(subs))
labels = [str(getattr(w, "label", "")) for w in at.sidebar.multiselect]
check("app: 4 multiselect (linea, stagione, cat. omogenea, produttore)",
      len(at.sidebar.multiselect) == 4, str(labels))
check("app: 1 radio per la data", len(at.sidebar.radio) == 1)

# opzioni a cascata: selezionare BAF restringe la categoria
at.session_state["filtro_produttore"] = ["BAF"]
at.run()
check("app: nessun errore con filtro produttore", not len(at.exception))
cat_w = next(w for w in at.sidebar.multiselect if "Categoria" in getattr(w, "label", ""))
opz_cat = list(cat_w.options)
check("app: opzioni categoria ristrette dal produttore BAF",
      "WEL" in opz_cat and "MON" in opz_cat and len(opz_cat) < 10, str(opz_cat))
at.session_state["filtro_cat_omo"] = ["ABB"]  # combinazione senza righe BAF
at.run()
check("app: avviso per combinazione senza dati",
      any("Nessun dato" in str(w.value) for w in at.sidebar.warning))
at.session_state["filtro_cat_omo"] = []
at.session_state["filtro_produttore"] = []
at.run()
check("app: nessun errore dopo ripristino filtri", not len(at.exception))

tmain = None
for df in at.main.dataframe:
    cols = set(df.value.columns)
    if "Cod. produttore" in cols and "∆ RATING%" in cols:
        tmain = df
        break
check("app: tabella comparativa con schema documento", tmain is not None)
if tmain:
    vcols = list(tmain.value.columns)
    check("app: schema conforme al doc (prime 6)",
          vcols[:6] == ["Cod. produttore", "Produttore descrizione",
                        "RATING% (comprensivo NC) - AI24",
                        "RATING% (comprensivo NC) - AI25",
                        "∆ RATING%", "∆ INVENDUTO%"], str(vcols[:6]))
    at.session_state["sel_produttore_AI24_AI25"] = {"selection": {"rows": [0], "columns": []}}
    at.run()
    check("app: nessun errore dopo selezione riga", not len(at.exception))
    infos = " ".join(str(i.value) for i in at.main.info)
    check("app: selezione produttore riconosciuta", "selezionat" in infos.lower(), infos)
    check("app: due grafici (uno per stagione)", len(at.main.get("plotly_chart")) == 2)

# selezione di tutte le stagioni -> due tabelle comparative e quattro dettagli
at.session_state["filtro_stagioni"] = ["AI24", "AI25", "PE24", "PE25"]
at.run()
check("app: nessun errore con quattro stagioni", not len(at.exception))
heads2 = " ".join(h.body for h in at.main.subheader)
check("app: confronto per famiglia AI", "AI24 vs AI25" in heads2)
check("app: confronto per famiglia PE", "PE24 vs PE25" in heads2)
check("app: quattro grafici di dettaglio", len(at.main.get("plotly_chart")) == 4)

at.session_state["filtro_data"] = filtri.DATA_LABEL_RIDOTTO
at.run()
check("app: nessun errore con cutoff ridotto", not len(at.exception))
body2 = " ".join(str(getattr(x, "value", "")) for x in at.main.markdown)
check("app: riepilogo mostra cutoff ridotto", "28.02" in body2)

# --- 5) export Excel del dettaglio -----------------------------------------
from modules.ui import dettaglio  # noqa: E402
from modules.ui.tabella_rating import _table, style_tabella  # noqa: E402

cond = filtri.applica_filtri(data, {
    "linea": [], "stagioni": ["AI24", "AI25"], "cat_omo": [],
    "ridotto": False, "produttore": []})[1]
gob = cond[(cond["stagione"] == "AI24") & (cond["produttore"] == "GOB")]
check("condizioni: INFO CONDIZIONI e' testo semplice da Notes (N)",
      "SC 3 PER BON ANTICIPATO" in " ".join(gob["condizioni"].astype(str)),
      str(gob["condizioni"].tolist()[:2]))
tutte_cond = " ".join(cond["condizioni"].astype(str))
check("condizioni: includono anche reso/saldi/altre (O-Q)",
      "TOTALE A FINE STAGIONE" in tutte_cond and "0,5 X CONTRIBUTO NO RESI" in tutte_cond
      and "SC 10" in tutte_cond)

tbl = _table(metrics, "AI24", "AI25")
html = style_tabella(tbl).to_html()
check("formattazione: nessun '%.2f' o 'None' nell'HTML",
      "%.2f" not in html and "%+.2f" not in html and ">None<" not in html)
check("formattazione: numeri a 2 decimali nell'HTML",
      re.search(r">-?\d+\.\d{2}<", html) is not None)
buf = BytesIO()
with pd.ExcelWriter(buf, engine="openpyxl") as xl:
    tbl.to_excel(xl, sheet_name="RATING% AI24 vs AI25", index=False)
    d = dettaglio.dettaglio_tabella(metrics, cond, "AI24")
    d.to_excel(xl, sheet_name="AI24", index=False)
wb = __import__("openpyxl").load_workbook(BytesIO(buf.getvalue()))
check("export report: foglio comparativo + dettaglio",
      set(wb.sheetnames).issuperset({"RATING% AI24 vs AI25", "AI24"}), str(wb.sheetnames))
det_cols = list(pd.read_excel(BytesIO(buf.getvalue()), sheet_name="AI24").columns)
check("export dettaglio: INFO CONDIZIONI presente", "INFO CONDIZIONI" in det_cols, str(det_cols))

# dettaglio ed export: la colonna Margine vend % usa la stessa formula
m24 = metrics[metrics["stagione"].eq("AI24")]
d24 = dettaglio.dettaglio_tabella(m24, cond, "AI24")
check("dettaglio: colonna Marca rimossa", "Marca" not in d24.columns, str(list(d24.columns)))
check("dettaglio: formato euro con al massimo 2 decimali",
      dettaglio._fmt_euro(1234.5678) == "1.234,57 €" and dettaglio._fmt_euro(0) == "0,00 €")
check("dettaglio: formato % fino a 2 decimali senza zeri inutili",
      dettaglio._fmt_pct(42.567) == "42,57" and dettaglio._fmt_pct(42.5) == "42,5"
      and dettaglio._fmt_pct(42.0) == "42")
_html = dettaglio.style_dettaglio(d24).to_html()
check("dettaglio: tre colonne importo formattate in €",
      "€" in _html and all(c in _html for c in dettaglio.EURO_COLS))
_html_sel = dettaglio.style_dettaglio(d24, ["UNA"]).to_html()
check("dettaglio: testo nero sulla riga evidenziata",
      "background-color: #fff3c4" in _html_sel and "color: #000000" in _html_sel)
camp = d24.iloc[0]
src = m24[m24["produttore"].eq(camp["Cod. produttore"])].iloc[0]
check("dettaglio: Margine vend % = (venduto - costo)/venduto",
      abs(float(camp["Margine vend %"]) - float(src["margine %"])) < 0.01,
      f"{camp['Cod. produttore']}: {camp['Margine vend %']}")
exp = dettaglio.export_frame(m24, cond, "AI24")
check("export: colonna Margine vend % presente", "Margine vend %" in exp.columns,
      str(list(exp.columns)))
check("export: Margine vend % conforme al dettaglio",
      abs(float(exp.iloc[0]["Margine vend %"]) - float(m24.iloc[0]["margine %"])) < 0.01)
check("export: colonna Marca rimossa", "marca" not in exp.columns, str(list(exp.columns)))

# grafico: evidenziare senza aggiungere una seconda barra (rating non raddoppiato)
fig = dettaglio.build_grafico_rating(m24, "AI24", ["UNA"])
check("grafico: una sola traccia bar", len(fig.data) == 1 and fig.data[0].type == "bar")
xs = list(fig.data[0].x)
idx = xs.index("UNA")
larghezze = list(fig.data[0].marker.line.width)
check("grafico: bordo solo sul produttore selezionato",
      larghezze[idx] == 3 and all(w == 0 for i, w in enumerate(larghezze) if i != idx))
check("grafico: colore del bordo evidenziato",
      fig.data[0].marker.line.color[idx] == "#b45309")
check("grafico: numero di barre invariato",
      len(fig.data[0].y) == len(m24[m24["produttore"].ne("")]))

print("\nTUTTI I CHECK SUPERATI")
