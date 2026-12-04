"""Calcoli di rating, invenduto, margine e confronto tra stagioni.

Pipeline:
  mavm01 + vevn01 -> aggregato per (stagione, produttore) ->
  rating% = 1 - ((costo del venduto - NC) / venduto)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd

from modules import readers

DATA_DIR = readers.DATA_DIR


# ---------------------------------------------------------------------------
# Supporti ai filtri: categoria omogenea, cutoff per stagione, coppie
# ---------------------------------------------------------------------------

def cat_omo(serie: pd.Series) -> pd.Series:
    """Categoria omogenea = prime 3 lettere di Cat Merc (es. ABBTSM -> ABB)."""
    return serie.fillna("").astype(str).str.strip().str.upper().str[:3]


def season_end(stagione: str, ridotto: bool = False) -> pd.Timestamp | None:
    """Data di chiusura calcolata sulla singola stagione.

    AI: 31.03 (28.02 se ridotto) dell'anno successivo al codice;
    PE: 30.09 (31.08 se ridotto) dell'anno del codice.
    """
    m = re.match(r"^\s*(AI|PE)[-_.]?(\d{2})\s*$", str(stagione), re.IGNORECASE)
    if not m:
        return None
    fam = m.group(1).upper()
    anno = 2000 + int(m.group(2))
    if fam == "AI":
        return pd.Timestamp(year=anno + 1, month=2 if ridotto else 3,
                            day=28 if ridotto else 31)
    return pd.Timestamp(year=anno, month=8 if ridotto else 9,
                        day=31 if ridotto else 30)


def apply_cutoff(df: pd.DataFrame, ridotto: bool, date_col: str) -> pd.DataFrame:
    """Taglia le righe oltre la chiusura della LORO stagione (non di una data globale).

    Righe con data mancante o stagione non riconosciuta sono conservate, per non
    perdere dati a causa del filtro.
    """
    if df.empty or date_col not in df.columns:
        return df
    fine = df["stagione"].map(lambda s: season_end(s, ridotto))
    date = pd.to_datetime(df[date_col], dayfirst=True, errors="coerce")
    valida = fine.notna() & date.notna()
    keep = pd.Series(True, index=df.index)
    if valida.any():
        keep.loc[valida] = date.loc[valida] <= fine.loc[valida]
    return df[keep]


def season_pairs(stagioni: list[str]) -> list[tuple[str, str]]:
    """Coppie (recente, precedente) per famiglia: [('AI25','AI24'), ('PE25','PE24')]."""
    out = []
    for fam in ("AI", "PE"):
        ss = sorted({s for s in stagioni if str(s).upper().startswith(fam)},
                    key=lambda s: int(str(s)[-2:]))
        if len(ss) >= 2:
            out.append((ss[-1], ss[-2]))
    return out


def single_seasons(stagioni: list[str]) -> list[str]:
    """Stagioni selezionate che non appartengono a nessuna coppia confrontabile."""
    usate = {s for coppia in season_pairs(stagioni) for s in coppia}
    return sorted((s for s in stagioni if s not in usate),
                  key=lambda s: (str(s)[:2], int(str(s)[-2:]) if str(s)[-2:].isdigit() else 0))


# ---------------------------------------------------------------------------
# Note di credito (Excel + mappatura manuale Marchio -> Cod. produttore)
# ---------------------------------------------------------------------------

_NC_COLS = ["stagione", "produttore", "cat_omo", "nc"]
_NC_FILE = "NOTE CREDITO PER STAGIONE.xlsx"
_NC_MAP_FILE = "mappa_nc_marchi.xlsx"


def _cols_lower(df: pd.DataFrame) -> dict[str, str]:
    return {re.sub(r"\s+", " ", str(c)).strip().lower(): c for c in df.columns}


def _nc_mappa(df: pd.DataFrame | None) -> dict[str, str]:
    """Marchio (uppercase) -> codice produttore dalla colonna compilata a mano."""
    if df is None or df.empty:
        return {}
    cols = _cols_lower(df)
    m_col = cols.get("marchio")
    c_col = cols.get("codice produttore") or cols.get("cod produttore")
    if m_col is None or c_col is None:
        return {}
    out = {}
    for m, c in zip(df[m_col], df[c_col]):
        marchio = str(m).strip().upper()
        codice = str(c).strip().upper()
        if marchio and marchio != "NAN" and codice and codice != "NAN":
            out[marchio] = codice.upper()
    return out


def _leggi_nc() -> tuple[pd.DataFrame, dict[str, str]]:
    p = DATA_DIR / _NC_FILE
    if not p.exists():
        return pd.DataFrame(), {}
    nc = pd.read_excel(p, sheet_name="NC")
    mappa_p = DATA_DIR / _NC_MAP_FILE
    mappa = (_nc_mappa(pd.read_excel(mappa_p, sheet_name="dati"))
             if mappa_p.exists() else {})
    return nc, mappa


def nc_rows(nc: pd.DataFrame, mappa: dict[str, str]) -> pd.DataFrame:
    """Solo NC con marchio mappato; cat='ALL' vale per tutte le categorie."""
    if nc is None or nc.empty or not mappa:
        return pd.DataFrame(columns=_NC_COLS)
    cols = _cols_lower(nc)
    stag_c = cols.get("stagione") or cols.get("stag")
    mar_c = cols.get("marchio")
    cat_c = cols.get("cat merc") or cols.get("cat. merc.") or cols.get("categoria omogenea")
    imp_c = cols.get("importo (imp)") or cols.get("importo") or cols.get("nc")
    if not all([stag_c, mar_c, cat_c, imp_c]):
        return pd.DataFrame(columns=_NC_COLS)
    righe = []
    for s, m, cat, imp in zip(nc[stag_c], nc[mar_c], nc[cat_c], nc[imp_c]):
        cod = mappa.get(str(m).strip().upper())
        if not cod:
            continue
        try:
            valore = float(imp)
        except (TypeError, ValueError):
            valore = 0.0
        if pd.isna(valore):
            valore = 0.0
        righe.append((str(s).strip().upper(), cod, str(cat).strip().upper(), valore))
    return pd.DataFrame(righe, columns=_NC_COLS)


def load_nc() -> pd.DataFrame:
    """NC per (stagione, produttore, categoria omogenea)."""
    nc, mappa = _leggi_nc()
    return nc_rows(nc, mappa)


def nc_sconosciuti() -> list[str]:
    """Marchi delle NC senza codice nella mappatura manuale."""
    nc, mappa = _leggi_nc()
    if nc.empty:
        return []
    cols = _cols_lower(nc)
    mar_c = cols.get("marchio")
    if mar_c is None:
        return []
    return sorted(m for m in set(nc[mar_c].astype(str).str.strip().str.upper())
                  if m and m != "NAN" and m not in mappa)


def ripartisci_nc(nc: pd.DataFrame, mavm01: pd.DataFrame) -> pd.DataFrame:
    """Ripartisce le NC con cat_omo 'ALL' tra le categorie del produttore.

    Il peso e' il VALORE acquistato (imponibile del mavm01) per
    (stagione, produttore, cat_omo), non la quantita'. Le NC con categoria
    specifica restano invariate; se il produttore non ha acquisti la NC resta
    'ALL' per non perderla. Il totale per (stagione, produttore) non cambia.

    `mavm01` va passato filtrato con tutti i filtri attivi TRANNE la categoria
    omogenea: altrimenti il peso sarebbe sempre 100% sulla categoria selezionata
    e la ripartizione non avrebbe effetto.
    """
    if nc is None or nc.empty:
        return pd.DataFrame(columns=_NC_COLS)

    pesi = pd.Series(dtype=float)
    if mavm01 is not None and not mavm01.empty:
        w = mavm01.copy()
        w["produttore"] = w["produttore"].astype(str).str.strip().str.upper()
        w["stagione"] = w["stagione"].astype(str).str.strip().str.upper()
        w["cat_omo"] = cat_omo(w["cat_merc"])
        w["imponibile"] = (pd.to_numeric(w["imponibile"], errors="coerce")
                           .fillna(0).clip(lower=0))
        pesi = w.groupby(["stagione", "produttore", "cat_omo"])["imponibile"].sum()

    righe = []
    for r in nc.itertuples(index=False):
        stagione = str(r.stagione).strip().upper()
        produttore = str(r.produttore).strip().upper()
        categoria = str(r.cat_omo).strip().upper()
        valore = float(r.nc)
        if categoria != "ALL":
            righe.append((stagione, produttore, categoria, valore))
            continue
        try:
            sub = pesi.loc[stagione, produttore]
        except KeyError:
            sub = None
        if sub is None or sub.empty or float(sub.sum()) <= 0:
            righe.append((stagione, produttore, "ALL", valore))
            continue
        tot = float(sub.sum())
        for cat, peso in sub.items():
            if float(peso) > 0:
                righe.append((stagione, produttore, str(cat),
                              valore * float(peso) / tot))
    return pd.DataFrame(righe, columns=_NC_COLS)


# ---------------------------------------------------------------------------
# Aggregazione
# ---------------------------------------------------------------------------

def aggregate(mavm01: pd.DataFrame, vevn01: pd.DataFrame,
              rimanenze: pd.DataFrame | None = None,
              cutoffs: list[str] | None = None, na_max: str | None = None) -> pd.DataFrame:
    """Aggrega acquistato, venduto/costo e rimanenza per (stagione, produttore).

    La rimanenza (Valore alla data, al netto dei resi) sostituisce il vecchio
    calcolo invenduto = acquistato - venduto. I filtri su data/linea/categoria
    vanno applicati a monte.
    """
    m = mavm01.copy()
    v = vevn01.copy()
    if cutoffs is not None:
        m = m[m["cutoff"].isin(cutoffs)]
        v = v[v["cutoff"].isin(cutoffs)]

    if na_max == "auto":
        m = m[_season_end_mask(m["stagione"], m["data reg"])]
        v = v[_season_end_mask(v["stagione"], v["data doc"])]
    elif na_max is not None:
        m = m[m["data reg"].le(na_max)]
        v = v[v["data doc"].le(na_max)]

    mgrp = (m.groupby(["stagione", "produttore"])
              .agg(acquistato=("imponibile", "sum"), qta_acq=("qta", "sum"))
              .reset_index())
    vgrp = (v.groupby(["stagione", "produttore"])
              .agg(venduto=("imponibile", "sum"), costo=("costo_venduto", "sum"),
                   qta_ven=("qta", "sum"))
              .reset_index())

    df = pd.merge(mgrp, vgrp, on=["stagione", "produttore"], how="outer")
    if rimanenze is not None and not rimanenze.empty and "rimanenza" in rimanenze.columns:
        rgrp = (rimanenze.groupby(["stagione", "produttore"])
                        .agg(rimanenza=("rimanenza", "sum")).reset_index())
        df = df.merge(rgrp, on=["stagione", "produttore"], how="left")
    else:
        df["rimanenza"] = pd.NA
    df["produttore"] = df["produttore"].fillna("")
    df = df[(df["produttore"] != "") & (df["stagione"] != "")]
    for c in ["acquistato", "venduto", "costo", "qta_acq", "qta_ven"]:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)
    df["rimanenza"] = pd.to_numeric(df["rimanenza"], errors="coerce")
    return df


def _season_end_mask(stag: pd.Series, dates: pd.Series) -> pd.Series:
    """True se la data e' non oltre la chiusura stagionale (31.03 AI / 30.09 PE)."""
    year = stag.str.extract(r"(\d{2})")[0].astype(float) + 2000
    month_end = pd.Series(3, index=stag.index)
    month_end[stag.str.upper().str.startswith("PE")] = 9
    end = pd.to_datetime(year.astype("Int64").astype(str) + "-"
                         + month_end.astype(str) + "-01", errors="coerce") + pd.offsets.MonthEnd(0)
    return dates.notna() & (dates <= end)


# ---------------------------------------------------------------------------
# Calcoli finali per produttore/season
# ---------------------------------------------------------------------------

def with_metrics(df: pd.DataFrame, nc: pd.DataFrame | None = None) -> pd.DataFrame:
    """Aggiunge invenduto, invenduto%, margine%, rating% (incl. NC).

    Margine vend % = (somma imponibile venduto - somma costo del venduto) /
    somma imponibile venduto, per (stagione, produttore) sui dati filtrati.
    """
    ncmap = {}
    if nc is not None and not nc.empty:
        ncmap = (nc.groupby(["stagione", "produttore"])["nc"].sum().to_dict())
    df["nc"] = [ncmap.get((s, p), 0.0) for s, p in zip(df["stagione"], df["produttore"])]
    # Invenduto stagionale = rimanenza netta alla data (non acquistato - venduto)
    if "rimanenza" in df.columns and df["rimanenza"].notna().any():
        df["invenduto"] = df["rimanenza"].fillna(0)
    else:
        df["invenduto"] = df["acquistato"] - df["venduto"]
    df["invenduto %"] = _r_pct(df["invenduto"], df["acquistato"])
    df["margine %"] = margine_vendita(df["venduto"], df["costo"])
    df["rating %"] = _r_pct(df["venduto"] - df["costo"] + df["nc"], df["venduto"], mult=100)
    return df


def _r_pct(num: pd.Series, den: pd.Series, mult: float = 100.0) -> pd.Series:
    """num/den in % con 2 decimale; 0 quando il denominatore e' nullo."""
    out = (num / den * mult).round(2)
    return out.where(den.ne(0), 0.0)


def margine_vendita(venduto: pd.Series, costo: pd.Series) -> pd.Series:
    """Margine vend % = (Σ imponibile venduto − Σ costo del venduto) / Σ imponibile venduto.

    Unica fonte del valore mostrato nella tabella di dettaglio e nell'export Excel.
    `venduto` e `costo` sono gia' le somme per (stagione, produttore).
    """
    return _r_pct(venduto - costo, venduto)


# ---------------------------------------------------------------------------
# Descrizione produttore (database produttori, fallback marca OFPD02)
# ---------------------------------------------------------------------------

def add_descrizione(metrics: pd.DataFrame,
                    condizioni: pd.DataFrame | None = None,
                    produttori: pd.DataFrame | None = None) -> pd.DataFrame:
    """Colonna 'descrizione' dal database produttori; fallback su OFPD02."""
    if "descrizione" not in metrics.columns:
        metrics["descrizione"] = ""
    if produttori is not None and not produttori.empty:
        db = {str(k).strip().upper(): str(v).strip()
              for k, v in zip(produttori["produttore"], produttori["descrizione"])}
        metrics["descrizione"] = [
            db.get(str(p).strip().upper(), "") for p in metrics["produttore"]]
    if condizioni is not None and not condizioni.empty:
        desc = (condizioni[condizioni["marca"].ne("")]
                .groupby("produttore")["marca"]
                .agg(lambda s: s.mode().iat[0] if not s.mode().empty else ""))
        fallback = metrics["produttore"].map(desc).fillna("")
        metrics["descrizione"] = metrics["descrizione"].where(
            metrics["descrizione"].ne(""), fallback)
    return metrics


# ---------------------------------------------------------------------------
# Tabella di confronto RATING% (AI24 vs AI25 e delta)
# ---------------------------------------------------------------------------

def rating_table(metrics: pd.DataFrame, vecchia: str, nuova: str) -> pd.DataFrame:
    """Confronto per produttore: prima la stagione precedente, poi la successiva.

    Delta RATING% = nuova - vecchia; Delta INVENDUTO% = vecchia - nuova
    (entrambi in rosso se negativi). La rimanenza ha sostituito acq - venduto.
    """
    if "descrizione" not in metrics.columns:
        metrics = metrics.assign(descrizione="")
    cols = ["produttore", "descrizione", "acquistato", "venduto", "costo", "invenduto",
            "invenduto %", "margine %", "rating %", "nc", "rimanenza"]
    cols = [c for c in cols if c in metrics.columns]
    a = metrics[metrics["stagione"] == vecchia][cols].copy()
    a = a.rename(columns={c: f"{c} {vecchia}" for c in cols
                          if c not in ("produttore", "descrizione")})
    b = metrics[metrics["stagione"] == nuova][cols].copy()
    b = b.rename(columns={c: f"{c} {nuova}" for c in cols
                          if c not in ("produttore", "descrizione")})
    t = pd.merge(a, b, on=["produttore", "descrizione"], how="outer")
    t["produttore"] = t["produttore"].fillna("")
    t = t[t["produttore"] != ""]
    ra, rb = f"rating % {vecchia}", f"rating % {nuova}"
    ia, ib = f"invenduto % {vecchia}", f"invenduto % {nuova}"
    if ra in t.columns and rb in t.columns:
        t["delta rating %"] = _delta(t[ra], t[rb])       # nuova - vecchia
    if ia in t.columns and ib in t.columns:
        t["delta invenduto %"] = _delta(t[ib], t[ia])    # vecchia - nuova
    return t.sort_values("produttore").reset_index(drop=True)


def _delta(x: pd.Series, y: pd.Series) -> pd.Series:
    """y - x (rosso se negativo, in UI); NaN se uno dei due e' nullo."""
    return (y - x).round(2).where(x.notna() & y.notna())


# ---------------------------------------------------------------------------
# INFO CONDIZIONI da OFPD02 (per produttore)
# ---------------------------------------------------------------------------

def conditions(ofpd02: pd.DataFrame) -> pd.DataFrame:
    """INFO CONDIZIONI = testo semplice delle colonne N-Q di OFPD02.

    Per ogni riga si raccolgono i testi non vuoti di Notes (N), Diritto Di reso
    (O), Contributo Saldi (P) e Altre Cond (Q); per (stagione, produttore) si
    uniscono i valori distinti con ' / ', senza flag booleani.
    """
    cols = ["stagione", "produttore", "marca", "condizioni", "ordine_val"]
    r = ofpd02.copy()
    if "produttore" not in r.columns:
        return pd.DataFrame(columns=cols)
    r = r[r["produttore"] != ""]
    marca = _find_marca_col(r)
    r["marca"] = r[marca] if marca else ""
    note_cols = [c for c in ("notes", "diritto di reso", "contributo saldi", "altre cond")
                 if c in r.columns]

    def _testo(v) -> str:
        if pd.isna(v):
            return ""
        return (str(v).replace("_x000D_", "")
                     .replace("\n", " | ").strip())

    def _riga(row) -> str:
        valori: list[str] = []
        for c in note_cols:
            v = _testo(row[c])
            if v and v not in valori:
                valori.append(v)
        return " / ".join(valori)

    r["condizioni"] = r.apply(_riga, axis="columns")
    agg = (r.groupby(["stagione", "produttore"])
             .agg(marca=("marca", lambda s: s.mode().iat[0] if not s.mode().empty else ""),
                  ordine_val=("valore consegnato", "sum"),
                  condizioni=("condizioni",
                              lambda s: " / ".join(dict.fromkeys(v for v in s if v))))
             .reset_index())
    return agg[cols]


def _find_marca_col(ofpd02: pd.DataFrame) -> str | None:
    for c in ofpd02.columns:
        if c not in ("notes", "fornitore") and "descrizione" in c and "marchio" in c:
            return c
    return None


# ---------------------------------------------------------------------------
# Valori per filtri
# ---------------------------------------------------------------------------

def filter_values(mavm01: pd.DataFrame, vevn01: pd.DataFrame) -> dict[str, list[str]]:
    """Valori distinti per costruire i filtri della sidebar."""
    linee = sorted(filter(None, pd.concat([mavm01["linea"], vevn01["linea"]]).unique()))
    stag = sorted(filter(None, pd.concat([mavm01["stagione"], vevn01["stagione"]]).unique()))
    cat = sorted(filter(None, pd.concat([mavm01["cat_merc"], vevn01["cat_merc"]]).unique()))
    cat_omo_vals = sorted(filter(None, cat_omo(
        pd.concat([mavm01["cat_merc"], vevn01["cat_merc"]])).unique()))
    prod = sorted(set(mavm01["produttore"]) | set(vevn01["produttore"]))
    prod = [p for p in prod if p]
    return {"linea": linee, "stagione": stag, "cat_merc": cat,
            "cat_omo": cat_omo_vals, "produttore": prod}


def build_facets(mavm01: pd.DataFrame, vevn01: pd.DataFrame) -> pd.DataFrame:
    """Combinazioni distinte (stagione, linea, cat_omo, produttore).

    Unione di MAVM01 e VEVN01: un produttore compare se ha acquisti o vendite.
    Usata per costruire le opzioni dei filtri a cascata.
    """
    cols = ["stagione", "linea", "cat_omo", "produttore"]
    parts = []
    for df in (mavm01, vevn01):
        if df.empty:
            continue
        out = pd.DataFrame({
            "stagione": df["stagione"].astype(str).str.strip(),
            "linea": df["linea"].astype(str).str.strip(),
            "cat_omo": cat_omo(df["cat_merc"]),
            "produttore": df["produttore"].astype(str).str.strip().str.upper(),
        })
        parts.append(out)
    if not parts:
        return pd.DataFrame(columns=cols)
    f = pd.concat(parts, ignore_index=True)
    return f[f["produttore"].ne("") & f["stagione"].ne("")].drop_duplicates().reset_index(drop=True)


# ---------------------------------------------------------------------------
# Caricamento intero pipeline
# ---------------------------------------------------------------------------

def load_all() -> dict[str, pd.DataFrame]:
    """Legge tutti i file, aggrega e calcola; ritorna il dizionario di tabelle."""
    mavm01 = readers.read_mavm01()
    vevn01 = readers.read_vevn01()
    ofpd02 = readers.read_ofpd02()
    rimanenze = readers.read_rimanenze()
    produttori = readers.read_produttori()
    cond = conditions(ofpd02)
    metrics = with_metrics(aggregate(mavm01, vevn01, rimanenze), load_nc())
    metrics = add_descrizione(metrics, cond, produttori)
    facets = build_facets(mavm01, vevn01)
    return {
        "facets": facets,
        "mavm01": mavm01,
        "vevn01": vevn01,
        "ofpd02": ofpd02,
        "rimanenze": rimanenze,
        "produttori": produttori,
        "metrics": metrics,
        "condizioni": cond,
    }
