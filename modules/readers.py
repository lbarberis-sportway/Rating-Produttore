"""Lettori degli export Excel dei report Mago4.

Convenzione input:
- workbook per report in data/<report>/ (eventualmente suffisso -esempio)
- un foglio per stagione, rinominato con la stagione (AI24, AI25, PE24, PE25);
  se il foglio resta "Foglio1" la stagione si ricava dal campo interno `Stag`
- cutoff ridotto (28.02/31.08) in <report>_cutoff.xlsx con fogli tipo AI25_28 / PE25_31

Output MAVER: DataFrame con colonne
  stagione        str  (AI25 / PE26 ...; OFPD02 di solito chiama l'anno di consegna)
  cutoff          str  ("full" per il normale, "28" / "31" per i ridotti)
  produttore      str  (cod. MA_Producers)
  linea           str
  cat_merc        str
  qta             float (resi negativi)
  imponibile      float
  costo_venduto   float (solo VEVN01, MAVM01 -> 0)
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent.parent
DATA_DIR = BASE / "data"

_SEASON_FILES = {"mavm01": "mavm01", "vevn01": "vevn01", "ofpd02": "ofpd02"}


def _norm(col) -> str:
    return re.sub(r"\s+", " ", str(col)).strip().lower()


def _season_from_sheet(sheet: str) -> tuple[str, str]:
    """AI25_28 -> ("AI25", "28"); AI25 -> ("AI25", "full"); Foglio1 -> ("", "full")."""
    m = re.match(r"^\s*(AI|PE)[-_.]?(\d{2})(?:[-_.](\d{1,2}))?\s*$", str(sheet), re.IGNORECASE)
    if m:
        return f"{m.group(1).upper()}{m.group(2)}", m.group(3) or "full"
    return "", "full"


def _sheet_season_col(df: pd.DataFrame) -> str:
    for c in df.columns:
        if _norm(c) in ("stag",):
            vals = df[c].dropna().astype(str).str.strip()
            vals = vals[vals.str.match(r"^(AI|PE)[-_. ]?\d{2}$", case=False)]
            if not vals.empty:
                return vals.iloc[0].upper().replace("-", "")
    return ""


def _read_all_sheets(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    xl = pd.ExcelFile(path)
    parts = []
    for sheet, df in xl.parse(sheet_name=None).items():
        if df.empty:
            continue
        df = df.copy()
        df.columns = [_norm(c) for c in df.columns]
        stag, cutoff = _season_from_sheet(sheet)
        if not stag:
            stag = _sheet_season_col(df)
        df["stagione"] = stag
        df["cutoff"] = cutoff
        parts.append(df)
    if not parts:
        return pd.DataFrame()
    out = pd.concat(parts, ignore_index=True)
    out.columns = [_norm(c) for c in out.columns]
    return out


def _find(cols, *names) -> str | None:
    """Trova la colonna: prima match esatto sulla versione normalizzata,
    poi fallback per prefisso (utente per `q.tà`, `cat. merc.` ecc)."""
    norm_names = [_norm(n) for n in names]
    for nn in norm_names:               # 1) esatto
        if nn in cols:
            return nn
    for nn in norm_names:               # 2) prefisso
        for c in cols:
            if c.startswith(nn):
                return c
    return None


def _str(df: pd.DataFrame, col: str | None) -> pd.Series:
    if col is None:
        return pd.Series("", index=df.index)
    return df[col].fillna("").astype(str).str.strip()


def _num(df: pd.DataFrame, col: str | None, default: float = 0.0) -> pd.Series:
    if col is None:
        return pd.Series(default, index=df.index)
    return pd.to_numeric(df[col], errors="coerce").fillna(default)


def _load(report: str) -> pd.DataFrame:
    """Legge i workbook del report presenti in data/<report>/.

    Accetta qualsiasi nome che cominci con il report (es. mavm01-AI25.xlsx,
    mavm01.xlsx, *_cutoff.xlsx per il ridotto); li legge tutti e concatena i
    dati, così ogni stagione può stare nel suo file. Il suffisso -esempio
    (dati demo) vale solo se non ci sono export reali.
    """
    folder = DATA_DIR / report
    if not folder.exists():
        return pd.DataFrame()
    files = [p for p in sorted(folder.glob(f"{report}*.xlsx"))
             if not p.name.startswith("~$")]  # file di blocco temporanei di Excel
    real = [p for p in files if not p.stem.endswith("-esempio")]
    if real:
        files = real
    parts = [df for df in (_read_all_sheets(p) for p in files) if not df.empty]
    if not parts:
        return pd.DataFrame()
    return pd.concat(parts, ignore_index=True)


# ---------------------------------------------------------------------------
# MAVM01 - Valorizzazione movimenti di magazzino (acquistato)
# ---------------------------------------------------------------------------

CAUSALI_ACQ = {"ACQ", "ACQ-O", "ACQ-O2"}


# colonne attese in output (usate anche per i DataFrame vuoti quando manca il file)
_MAVM01_COLS = ["stagione", "cutoff", "produttore", "linea", "cat_merc",
                "articolo", "qta", "imponibile", "costo_venduto", "data reg"]
_VEVN01_COLS = ["stagione", "cutoff", "produttore", "linea", "cat_merc",
                "articolo", "qta", "imponibile", "costo_venduto", "data doc"]
_OFPD02_COLS = ["stagione", "cutoff", "produttore", "linea", "cat_merc", "cat_omo",
                "fornitore", "descrizione marchio", "notes", "valore deposito",
                "valore consegnato", "totale sconti", "diritto di reso",
                "contributo saldi", "altre cond"]


def _empty(cols: list[str]) -> pd.DataFrame:
    """DataFrame vuoto ma con lo schema atteso, cosi' il resto della pipeline
    non va in KeyError quando un export manca del tutto."""
    return pd.DataFrame({c: pd.Series(dtype=object) for c in cols})


def read_mavm01() -> pd.DataFrame:
    """Acquistato (acq + acq-o + acq-o2) valorizzato per movimento."""
    df = _load("mavm01")
    if df.empty:
        return _empty(_MAVM01_COLS)
    caus = _find(df.columns, "causale")
    da = _find(df.columns, "data registraz", "data registrazione")
    stag_c = _find(df.columns, "stag", "stagione")
    df = df[df[caus].astype(str).str.strip().str.strip().str.upper().isin(CAUSALI_ACQ)].copy()
    # stagione: conta il valore a livello riga (Stag); fallback sul nome foglio
    stag_row = _str(df, stag_c) if stag_c else pd.Series("", index=df.index)
    stag = stag_row.replace({"nan": "", "None": ""})
    stag = stag.where(stag != "", df["stagione"]).str.replace("-", "", regex=False)
    out = pd.DataFrame({
        "stagione": stag,
        "cutoff": df["cutoff"],
        "produttore": _str(df, _find(df.columns, "prod", "produttore")),
        "linea": _str(df, _find(df.columns, "li nea", "linea", "col. linea")),
        "cat_merc": _str(df, _find(df.columns, "cat merc", "cat. merc.")),
        "articolo": _str(df, _find(df.columns, "articolo / prodotto", "articolo", "produkt")),
        "qta": _num(df, _find(df.columns, "q.t", "qta"), 0),
        "imponibile": _num(df, _find(df.columns, "imponibile"), 0),
        "costo_venduto": 0.0,
        "data reg": pd.to_datetime(df[da], dayfirst=True, errors="coerce") if da else pd.NaT,
    })
    out["produttore"] = out["produttore"].replace({"nan": "", "None": ""})
    return out


# ---------------------------------------------------------------------------
# VEVN01 - Statistica venduto per produttore
# (l'estrazione reale e' il report VEVN01; il file .wrm esportato dal
#  gestionale a volte si chiama Td_VEVN02, i nomi dei dati restano vevn01)
# ---------------------------------------------------------------------------

def read_vevn01() -> pd.DataFrame:
    """Venduto per (stagione, produttore): Imponibile e Costo del venduto."""
    df = _load("vevn01")
    if df.empty:
        return _empty(_VEVN01_COLS)
    da = _find(df.columns, "data doc", "data documento")
    stag_c = _find(df.columns, "stag", "stagione")
    stag_row = _str(df, stag_c) if stag_c else pd.Series("", index=df.index)
    stag_row = stag_row.replace({"nan": "", "None": ""})
    stag = stag_row.where(stag_row != "", df["stagione"]).str.replace("-", "", regex=False)
    out = pd.DataFrame({
        "stagione": stag,
        "cutoff": df["cutoff"],
        "produttore": _str(df, _find(df.columns, "prod", "produttore")),
        "linea": _str(df, _find(df.columns, "linea", "li nea")),
        "cat_merc": _str(df, _find(df.columns, "cat merc", "cat. merc.")),
        "articolo": _str(df, _find(df.columns, "articolo / prodotto", "articolo")),
        "qta": _num(df, _find(df.columns, "qta"), 0),
        "imponibile": _num(df, _find(df.columns, "imponibile"), 0),
        "costo_venduto": _num(df, _find(df.columns, "costo del venduto", "costo venduto"), 0),
        "data doc": pd.to_datetime(df[da], dayfirst=True, errors="coerce") if da else pd.NaT,
    })
    out["produttore"] = out["produttore"].replace({"nan": "", "None": ""})
    return out


# ---------------------------------------------------------------------------
# OFPD02 - Ordini a fornitore / INFO CONDIZIONI
# ---------------------------------------------------------------------------

_SEASON_CODE = re.compile(r"^(AI|PE)(\d{2})$", re.IGNORECASE)


def _tipo_art_split(tipo) -> tuple[str, str]:
    """'NKJ1AI26' -> ('NKJ1','AI26'); 'CKLAI25' -> ('CKL','AI25'); altro -> ('','')."""
    t = str(tipo).strip().upper()
    m = _SEASON_CODE.match(t[-4:]) if len(t) >= 4 else None
    if m:
        return t[:-4], f"{m.group(1).upper()}{m.group(2)}"
    return "", ""


def read_ofpd02() -> pd.DataFrame:
    """Ordini e info condizionali: produttore+stagione estrapolati da Tipo Art."""
    df = _load("ofpd02")
    if df.empty:
        return _empty(_OFPD02_COLS)
    prods, stags = zip(*df[_find(df.columns, "tipo art")].map(_tipo_art_split))
    prods = pd.Series(prods, index=df.index)
    stags = pd.Series(stags, index=df.index)
    # stagione: quella da Tipo Art e' quella dell'articolo ordinato
    stag = stags.replace("", pd.NaT)
    out = pd.DataFrame({
        "stagione": stag.fillna(df["stagione"]).astype(str).replace("NaT", ""),
        "cutoff": df["cutoff"],
        "produttore": prods.where(prods != "", ""),
        "linea": "",
        "cat_merc": _str(df, _find(df.columns, "cat. merc.", "cat merc")),
        "cat_omo": _str(df, _find(df.columns, "cat omo", "categoria omogenea")),
        "fornitore": _str(df, _find(df.columns, "ragione sociale", "fornitore")),
        "descrizione marchio": _str(df, _find(df.columns, "descrizione marchio", "marchio")),
        "notes": _str(df, _find(df.columns, "notes", "note")),
        "valore deposito": _num(df, _find(df.columns, "valore deposito")),
        "valore consegnato": _num(df, _find(df.columns, "valore consegnato")),
        "totale sconti": _num(df, _find(df.columns, "totale sconti")),
        "diritto di reso": _str(df, _find(df.columns, "diritto di reso")),
        "contributo saldi": _str(df, _find(df.columns, "contributo saldi")),
        "altre cond": _str(df, _find(df.columns, "altre cond", "altre condizioni")),
    })
    return out


# ---------------------------------------------------------------------------
# Database produttori (codice -> descrizione) e rimanenze alla data
# ---------------------------------------------------------------------------

def _code_str(v) -> str:
    """Codice produttore come stringa: 151 (float/int) -> '151', '210-' -> '210-'."""
    if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip().lower() in ("nan", "none", ""):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def read_produttori() -> pd.DataFrame:
    """Codice/descrizione produttori da data/database produttori.xlsx."""
    p = DATA_DIR / "database produttori.xlsx"
    cols = ["produttore", "descrizione"]
    if not p.exists():
        return pd.DataFrame(columns=cols)
    df = pd.read_excel(p)
    df.columns = [_norm(c) for c in df.columns]
    cod = _find(df.columns, "codice produttore", "cod produttore", "codice")
    des = _find(df.columns, "descrizione produttore", "descrizione")
    if cod is None or des is None:
        return pd.DataFrame(columns=cols)
    out = pd.DataFrame({
        "produttore": df[cod].map(_code_str).str.upper(),
        "descrizione": df[des].fillna("").astype(str).str.strip(),
    })
    return out[(out["produttore"] != "") & (out["descrizione"] != "")].drop_duplicates("produttore")


_RIMANENZE_COLS = ["stagione", "produttore", "linea", "cat_merc", "rimanenza"]


def read_rimanenze() -> pd.DataFrame:
    """Rimanenze nette alla data da data/RIMANENZE/<stagione>_RIMANENZA...xlsx."""
    folder = DATA_DIR / "RIMANENZE"
    if not folder.exists():
        return _empty(_RIMANENZE_COLS)
    parts = []
    for p in sorted(folder.glob("*.xlsx")):
        if p.name.startswith("~$"):      # file di blocco temporanei di Excel
            continue
        m = re.match(r"^\s*(AI|PE)[-_. ]?(\d{2})", p.name, re.IGNORECASE)
        stag = f"{m.group(1).upper()}{m.group(2)}" if m else ""
        df = pd.read_excel(p)
        df.columns = [_norm(c) for c in df.columns]
        out = pd.DataFrame({
            "stagione": stag,
            "produttore": _str(df, _find(df.columns, "produt tore", "produttore", "prod")).str.upper(),
            "linea": _str(df, _find(df.columns, "li nea", "linea")),
            "cat_merc": _str(df, _find(df.columns, "categ merc", "cat merc", "cat. merc.")),
            "rimanenza": _num(df, _find(df.columns, "valore alla data")),
        })
        out = out[out["produttore"] != ""]
        parts.append(out)
    if not parts:
        return _empty(_RIMANENZE_COLS)
    out = pd.concat(parts, ignore_index=True)
    return out[out["stagione"] != ""]
