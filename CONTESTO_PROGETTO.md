# CONTESTO PROGETTO — Dashboard Rating Produttore

> File di memoria della conversazione: aggiornare ad ogni sessione con stato e decisioni.
> Ultimo aggiornamento: 03/12/2026 — Step 1 completato: filtri semplici (Linea/Stagione/Categoria omogenea/Data/Produttore), confronto per famiglia, cutoff per stagione

---

## 1. Obiettivo (dal documento "Dashboard Rating Produttore Documentazione.docx")

Dashboard **"Rating Produttore"** focalizzata sulle **stagioni completate**:

| Stagione | periodo fino a |
|---|---|
| AI24 | 31/03/2025 |
| AI25 | 31/03/2026 |
| PE24 | 30/09/2024 |
| PE25 | 30/09/2025 |

- Dati **non collegati in tempo reale** al DB Mago4 (snapshot).
- Tutti i valori **imponibili**.
- Dashboard **esportabile e stampabile**.

### Filtri obbligatori
- LINEA
- STAGIONE
- CATEGORIA omogenea
- Data cutoff: 31.03 / 30.09 (default flaggato) oppure 28.02 / 31.08 (seleziona a spunta)

### Formule
- `RATING% = 1 - ((costo del venduto - NC) / valore del venduto)` (comprende Note di Credito da Excel)
- `Invenduto% = (Invenduto / consegnato)`
- `∆ RATING% = AI25 - AI24` (o PE25-PE24, in rosso i negativi)

### Struttura report
1. **Tabella RATING%** — confronto per produttore: RATING% AI24, RATING% AI25, ∆ RATING%, ∆ INVENDUTO% (taula interattiva: ordinamenti modificabili)
2. **Dettaglio performance AI24** (tabela distinta) + grafico produttore*rating
3. **Dettaglio performance AI25** (tabella distinta) + grafico produttore*rating
   - Colonne dettaglio: Cod. produttore, Descrizione, Tot. acquistato/consegnato (MAVM01), Tot. venduto (VEVN01), Invenduto stagionale, Invenduto %, Margine vend. % (VEVN01), RATING% incl. NC, INFO CONDIZIONI (OFPD02)
4. Cliccando un produttore nella tabella RATING% → evidenzia le sue righe nei dettagli stagionali
5. Tabelle esportabili e stampabili

⚠️ "Mantenendo rigorosamente distinte la prima e la seconda uscita" — significato NON chiarito dal cliente (in attesa). Indizio trovato: codici prodotti trasformati tipo `CKL` vs `CKL1`, `MXW1`, `GUE1`, `NKJ1`, `VRM1`, `CCC1` + note "PRIMA USCITA" nei Notes di OFPD02 → sembrano due varianti del produttore legate ai drop (prima/seconda uscita). Da chiarire col cliente.

⚠️ OPZIONE DATI (definita): iniziare con **file Excel** (niente DB SQL per ora). In futuro si passerà a query dirette SQL Server (drive ODBC già installato sul PC).

---

## 2. Fonti dati e tabelle Mago4 (dai file .wrm)

### Fonte 1: Esporti Excel dai report Mago4
| Report | Contenuto | File .wrm | Tabelle/views Mago4 |
|---|---|---|---|
| MAVM01 | Acquistato/consegnato (causali ACQ + ACQ-O + ACQ-O2, valorizzazione "valore movimento") | `Td_MAVM01_...wrm` | MA_InventoryEntriesDetail + MA_InventoryEntries + MA_Items |
| VEVN01 | Venduto, costo del venduto, margine % | `Td_VEVN02_...wrm` | view CI_VwStatVend |
| OFPD02 | INFO CONDIZIONI (Diritto di reso, Contributo saldi, Altre condizioni) | `Td_OFPD02_...wrm` | view CI_VwOrdForArt |

### Fonte 2: Excel manuali
- **Rimanenze alla data** (fornite a parte, al netto dei resi) → excel compilato a mano ogni stagione
- **Note di Credito** interessate → excel ad hoc dichiarato a stagione completata

---

## 3. Decisioni prese con l'utente

1. ✅ Stack: **Python 3.11.15 + Streamlit** (v.1.66.1), pandas 3.1.0, plotly 7.1.0, openpyxl 3.1.5 in venv `.venv`
2. ✅ Partiamo da **file Excel export** dei report Mago4 (non query DB); in futuro db.py sostituirà i lettori Excel
3. ✅ Nomenclatura stagioni: **unico file Excel per tipo di export** con tutte le stagioni: un foglio per stagione, **foglio RINOMINATO con la stagione** (AI24, AI25, PE24, PE25); fallback su campo interno `Stag` se il foglio resta "Foglio1"
4. ✅ VEVN01 corretto caricato e analizzato (il .wrm esportato è a volte nominato Td_VEVN02, ma il report UTIizzato reale dalla società è VEVN01 - confermato 04/11): export a dettaglio articolo, `Prod` per riga (295 produttori), colonne `Linea, Stag, Cat merc, Qta, Incasso con IVA, Imponibile, Costo del venduto, Margine %`; resi = righe negative (venduto netto). Il file caricato contiene solo AI25 (esempio)
5. ✅ Cutoff 28.02/31.08: **secondo workbook ridotto** `<report>_cutoff.xlsx` con fogli `AI25_28` / `PE25_31` (suffix nel nome foglio; il reader ricava il cutoff dal suffix)
6. ✅ I tre file in `data/` sono esempi con sole AI25: lettori generici su stagione
7. ✅ UI completata su dati esempio (04/11): tabella RATING% con schema esatto del documento (Cod. produttore, Produttore descrizione, RATING% x2, ∆ RATING%, ∆ INVENDUTO%, negativi in rosso), descrizione marca da OFPD02 nelle metrics, highlight produttore anche nel grafico, export report completo in un unico workbook, CSS @media print per Ctrl+P pulito
8. ✅ Grafico ∆: direzione fixata secondo il documento: ∆ RATING% = nuova meno vecchia (AI25−AI24), ∆ INVENDUTO% = vecchia meno nuova (AI24−AI25)
9. ✅ Modalità demo (`modules/demo.py`): genera in memoria una famiglia AI24 sintetica (seed 24, rumore su acq/venduto/costo/NC) per mostrare la vista comparativa finché non arrivano i workbook reali; niente file su disco; auto-disattivata se AI24 reale esiste già
10. ✅ Template creati per il cliente: `data/rimanenze.xlsx` (stagione|produttore|linea|cat_merc|rimanenza, al netto dei resi) e `data/note_credito.xlsx` (stagione|produttore|linea|cat_merc|nc) — foglio "dati" + foglio "istruzioni"; il reader `load_nc` li legge già
11. ✅ Smoke test `tests/smoke_app.py`: 31 check automatici con AppTest (pipeline, demo, schema tabella, selezione produttore via session_state, grafici, export) — TUTTI PASS
12. ✅ **Step 1 (03/12) — filtri semplici**: sidebar con soli 5 filtri nell'ordine Linea, Stagione, Categoria omogenea, Data, Produttore. Rimosso il radio "famiglia stagione"; `demo.py` non è più presente. Default Stagione = ultime due della famiglia con chiusura più recente (AI24+AI25, perché AI25 chiude il 31.03.2026): il vecchio `stag_all[-2:]` selezionava erroneamente PE24+PE25.
13. ✅ **Stagione** = multiselect reale con le 4 stagioni presenti negli export; default le ultime due (AI25+AI24); vuoto = tutte. **Confronto per famiglia** (scelta dell'utente): una tabella RATING% per coppia disponibile (AI24vsAI25, PE24vsPE25) e tab di dettaglio per ogni stagione selezionata; stagioni senza coppia → vista singola senza delta.
14. ✅ **Categoria omogenea** = prime 3 lettere di `Cat Merc` (es. ABBTSM→ABB); il multiselect mostra solo codici a 3 lettere e filtra per prefisso. Coerente con la colonna `Cat Omo` di OFPD02.
15. ✅ **Data** = radio con due opzioni: `Fino al 31.03 (AI) / 30.09 (PE)` (default) oppure `Fino al 28.02 (AI) / 31.08 (PE)`. Limite calcolato **per stagione** (AI = anno+1, PE = anno del codice) su `Data Registraz`/`Data Doc`; non una data globale. Niente workbook `_cutoff`. Verificato sui 4 export reali: 0 righe tagliate col limite pieno, 0 date mancanti; col ridotto si escludono solo 0,04%–6,21% righe di marzo/settembre.
16. ✅ **Aspetto/composizione**: riepilogo "Filtri attivi" nel corpo pagina (visibile in stampa, dove la sidebar è nascosta); widget con chiavi fisse; selezione produttore da qualsiasi tabella evidenziata in tutti i dettagli. Export: solo "Export Excel RATING% ..." per coppia e "Export Excel {stagione}" in fondo a ogni tab; il pulsante "Export Excel report completo" (workbook unico) è stato rimosso su richiesta.
17. ✅ **Ordine viste (decisione finale 03/12)**: tabella RATING% per prima (è il risultato richiesto dal documento e la sorgente del click), poi tab di dettaglio per stagione con **istogramma produttori × rating → tabella di dettaglio**. Dopo un tentativo con gli istogrammi in cima alla pagina si è tornati indietro: con ~300 produttori per stagione i grafici in cima occupavano troppo spazio e il loop click-in-tabella → verifica-in-grafico diventava scomodo. Grafico e tabella convivono nello stesso tab, con evidenziazione visibile senza scorrere. Il pulsante Export della stagione sta in fondo al tab; il pulsante "Export Excel report completo" è stato rimosso.
18. ✅ **Step 2 (03/12) — dati reali nella tabella RATING%**: 6 colonne esatte del documento: `Cod. produttore` (MAVM01), `Produttore descrizione` (nuovo `data/database produttori.xlsx`, 1622 codici, copre 301/301 produttori MAVM01), `RATING% (comprensivo NC) - prec.`, `RATING% (comprensivo NC) - successiva`, `∆ RATING% = successiva − precedente`, `∆ INVENDUTO% = precedente − successiva` (negativi in rosso). Invertito l'ordine delle colonne 3-4 rispetto al vecchio codice.
19. ✅ **NC reali**: `load_nc()` legge `NOTE CREDITO PER STAGIONE.xlsx` e applica **solo** i marchi mappati a mano in `data/mappa_nc_marchi.xlsx`. L'utente ha compilato tutti i 42 marchi il 03/12: **73 righe NC applicate, totale 263.737,70 €**, nessun marchio non mappato (l'avviso nell'app quindi non compare). `cat merc = ALL` vale per tutte le categorie e viene conteggiato una volta per produttore; ABB/SAB/SNK solo se inclusi nel filtro categoria. `filtri._CACHE_VERSION` bumpata a `7` per invalidare la cache dopo l'aggiunta di rimanenze/produttori/NC.
20. ✅ **Rimanenze integrate**: `readers.read_rimanenze()` legge i 4 file in `data/RIMANENZE/` (`Valore alla data`, già al netto dei resi); `invenduto` non è più `acquistato − venduto` ma la rimanenza, e `Invenduto% = rimanenza / consegnato`. Con cutoff ridotto le rimanenze restano quelle al 31.03/30.09, con avviso a schermo.
21. ✅ **Fix visualizzazione 03/12**: pandas 3.1 non interpreta più le stringhe di formato passate come valori del dict a `Styler.format` (mostrava letteralmente `%.2f` / `None`). `tabella_rating.style_tabella()` ora usa formatter callable e `na_rep=""`: numeri a 2 decimali, `+` sui delta. Aggiunto check sull'HTML generato. Inoltre `INFO CONDIZIONI` non è più costruito da flag booleani ma è il **testo semplice di tutte le colonne N-Q di OFPD02** (`Notes`, `Diritto Di reso`, `Contributo Saldi`, `Altre Cond`): per ogni riga si raccolgono i testi non vuoti (ripuliti da `_x000D_`), per produttore si uniscono i valori distinti con ' / '. Verificati presenti es. 'SC 3 PER BON ANTICIPATO', 'TOTALE A FINE STAGIONE', '0,5 X CONTRIBUTO NO RESI', 'SC 10'.

---

## 4. Struttura progetto creata

```
Rating Produttore/
├── .venv/                      # Python 3.11.15, ambiente pronto
├── app.py                      # UI completa (filtri, tabelle, grafici, export, CSS stampa)
├── requirements.txt            # streamlit, pandas, plotly, openpyxl
├── data/                       # ⭐ 03/12: export REALI, un file per stagione
│   ├── mavm01/mavm01-{AI24,AI25,PE24,PE25}.xlsx
│   ├── vevn01/vevn01-{AI24,AI25,PE24,PE25}.xlsx
│   ├── ofpd02/ofpd02-{AI24,AI25,PE24,PE25}.xlsx
│   ├── RIMANENZE/<stagione>_RIMANENZA NETTA <data>.xlsx   # 4 file, da integrare
│   └── NOTE CREDITO PER STAGIONE.xlsx                      # 73 righe, da integrare
├── modules/
│   ├── __init__.py
│   ├── readers.py              # lettori MAVM01/VEVN01/OFPD02 (marca inclusa)
│   ├── ratings.py              # aggregazione, metrics, rating_table, condizioni
│   │                           # + cat_omo / season_end / apply_cutoff / season_pairs
│   └── ui/{__init__,filtri,tabella_rating,dettaglio}.py
└── tests/
    └── smoke_app.py            # check AppTest (eseguire: .\.venv\Scripts\python tests\smoke_app.py)
```

Comando per lanciare:
```
.\.venv\Scripts\python -m streamlit run app.py
```

---

## 5. Struttura degli export Excel (analisi esempi)

### MAVM01 (76.240 righe, header riga 1)
Colonne: `Data Registraz, Causale, Deposito ( fase 1 ), Deposito ( fase 2 ), Data Doc, Numero Doc,
UrlNumero Doc Fornitore, Articolo / Prodotto, Barcode, Li nea, Stag, Taglia, Cod Col, Colore, Descrizione,
Prod, Cat Merc, UM, Q.tà, Valore Unitario (val movimento), Imponibile`
- Causali presenti: ACQ, ACQ-O, ACQ-O2 (esattamente quelle richieste dal documento)
- `Prod` = cod. produttore (SLW, ADI, CHA ...), `Stag` = stagione (AI25), `Li nea` = linea
- ⚠️ Righe datate 2020 hanno `Li nea`/`Stag`/`Taglia` NaN (prodotti no-TREND) → gestire con fillriggered
- Imponibile = valore movimento

### VEVN01 (campion sbagliato: 17 righe, solo "Totale cat.", Produttore NaN)
- Colonne: `Descrizione, Cat merc, Produttore, Qta, Incasso netto con IVA, Imponibile, IVA,
  Costo del venduto, Margine %`
- Nel WRM ci sono opzioni: "Visualizza dettaglio articoli" (askdettaglio) e "Visualizzo
  dettaglio marchio" (AskVisDetMar) + "Totale marchio PROD - CompanyName" rows
- **Da capire col file corretto**: come arrivare a venduto/costo per produttore

### OFPD02 (2.913 righe, header riga 1)
Colonne: `FL_Ragione Sociale, Descrizione Marchio, Data Ordine, Numero Ordine, Cat Omo, Tipo Art,
Cat Merc, Valore Deposito, Valore Consegnato, Totale Sconti, Pagamento, Consegn prevista,
Consegn conferm, Notes, Diritto Di reso, Contributo Saldi, Altre Cond`
- `Tipo Art` encoda **marca+stagione**: es. CKLAI25, CON1AI25, NKJ1AI26 → estrazione cod produttore (prefisso) e stagione (suffisso AI25/PE26)
- Ha righe "totale ordine" subordinate
- Ragione Sociale = fornitore, Descrizione Marchio = marca estesa

### Strutture reali scoperte il 03/12 (per i prossimi step)
- `NOTE CREDITO PER STAGIONE.xlsx` (foglio `NC`, 73 righe): `stagione | Fornitore | Marchio | cat merc | Importo (imp)`.
  ⚠️ `cat merc` contiene valori a 3 lettere (ALL, ABB, SAB, SNK) = categoria omogenea; la marca (non il cod. produttore) va mappata a `Prod` tramite OFPD02 `Descrizione Marchio`. Il vecchio `load_nc()` cerca ancora `data/note_credito.xlsx` con colonne `produttore|nc`: **NC oggi non applicati (valgono 0)**.
- `data/RIMANENZE/<stagione>_RIMANENZA NETTA <data>.xlsx`: `Categ merc | Produt tore | Articolo / Prodotto | Barcode | Li nea | Stag | Tag | Cod Col | Colore | Descrizione | giacenza netta | Valore unitario | Valore alla data`. ⚠️ Oggi `invenduto = acquistato − venduto` (non la rimanenza: da sostituire).
- `Cat Omo` di OFPD02 contiene già i codici a 3 lettere (ABB, FIT, SNK, MON, CAL…), coerenti con `Cat Merc[:3]`.

---

## 6. Regole di matching tra fonti

- **Prod (MAVM01)** ↔ cod produttere estratto da `Tipo Art` (OFPD02) ↔ Produttore (VEVN01)
- **Linea** da MAVM01 (`Li nea`) — Việt doc mostra anche FltLinea nei filtri del WRM MAVM01
- **Cat Merc / Categoria omogenea**: MAVM01 e VEVN01 usano cat merc (6 lettere, es. PISSAN);
  OFPD02 distingue `Cat Omo` (3 lettere es. ABB) da `Cat Merc` (6, es. ABBCAP). Il filtro documento
  ("CATEGORIA omogenea") probabilmente corrisponde a Cat Merc precifisso 3 lettere o Cat Omo — DA CHIARIRE
- Stagione: `Stag` (MAVM01), dal nome foglio (file unico per toutte le stagioni),

---

## 7. Stato attuale / prossimi passi

### ✅ Fatto
- [x] Analisi documento Word + 3 file .wrm
- [x] Setup ambiente (.venv con streamlit/pandas/plotly/openpyxl + smoke test OK)
- [x] Scheletro progetto (cartelle data/modules/ui, app.py stub, modules vuoti)
- [x] Analisi struttura export MAVM01 + OFPD02 + VEVN01 (corretto, dettaglio per produttore)
- [x] Convenzione file LOCKATE (Decisioni 3-5): workbook per report, foglio/stagione, cutoff workbook ridotto
- [x] `modules/readers.py` — lettori MAVM01 (causali ACQ*), VEVN01 (imponibile+costo), OFPD02 (Tipo Art → produttore/stagione + Descrizione Marchio); stagione a livello riga con fallback sul nome foglio; supporto workbook cutoff
- [x] `modules/ratings.py` — aggregazione per (stagione, produttore), invenduto/invenduto%/margine%/rating% (formula con NC), add_descrizione (marca in metrics), rating_table di confronto + delta (direzione fixata: ∆RATING = nuova−vecchia, ∆INVENDUTO = vecchia−nuova), condizioni da OFPD02, filter_values, load_nc
- [x] `app.py` UI completa e TESTATA con AppTest: filtri sidebar (radio AI/PE, checkbox cutoff ridotto, checkbox demo AI24, multiselect linea/cat merc/produttore), tabella RATING% con schema documento (ordinabile, click-produttore), tab dettagli con highlight della selezione anche nei grafici, export Excel (comparativo + per stagione + report completo), CSS @media print
- [x] Interazione verificata: selezione produttore in tabella → info + highlight nei dettagli + barra evidenziata nei grafici
- [x] `modules/demo.py` — AI24 sintetica in-memory per la vista comparativa (checkbox sidebar, avviso a schermo, auto-esclusa se AI24 reale)
- [x] Template `data/rimanenze.xlsx` e `data/note_credito.xlsx` (struttura attesa dai readers)
- [x] `tests/smoke_app.py` — 31 check AppTest TUTTI PASS (04/11/2026)
- [x] Bug fix sessione 04/11: (1) "Descrizione Marchio" mai letta da readers → descrizioni ora 300/301; (2) merge/aritmetica rating_table con descrizione; (3) direzione ∆ conforme al doc; (4) Styler.map element-wise (crash TypeError con delta in pandas 3)

### ⏳ Stato dati (03/12)
- [x] Workbook completi con TUTTE le stagioni dei 3 export: presenti come file per stagione (`<report>-AI24.xlsx` ecc.)
- [x] File rimanenze reali presenti in `data/RIMANENZE/` (4 stagioni) — **da integrare** in `ratings.py` (oggi invenduto = acq−venduto, non conforme al documento)
- [x] `NOTE CREDITO PER STAGIONE.xlsx` presente — **da integrare**: `load_nc()` legge ancora il vecchio nome/struttura, quindi i NC non sono applicati
- [ ] Chiarire se il cutoff ridotto (28.02/31.08) debba influenzare anche le rimanenze (oggi disponibili solo al 31.03/30.09)

### 📋 Aperte (da chiarire col cliente)
- Significato "prima vs seconda uscita" (sospetta: codici trasformati tipo CKL vs CKL1)
- Map cat merc (6 lettere, es. PISSAN) vs "CATEGORIA omogenea" (3 lettere es. ABB): il filtro dashboard usa il prefisso 3-lettera
- Anno di chiusura stagionale: AI25 = 31/03/2026 confermato?
- Nota: con gli esempi ATTUALI l'invenduto risulta spesso NEGATIVO (venduto>acquistato) perché MAVM01 e VEVN01 coprono finestre diverse — si risolve arrivando il file rimanenze (vedi sopra)

### 📋 Prossimi step (dopo Step 1)
- **Step 2 — Note di credito**: aggiornare `load_nc()` per leggere `NOTE CREDITO PER STAGIONE.xlsx` (stagione, marca→produttore via OFPD02, cat→categoria omogenea, Importo (imp)) e applicarle al RATING%.
- **Step 3 — Rimanenze**: reader per `data/RIMANENZE/` e sostituire "invenduto = acq−venduto" con `Valore alla data` al netto dei resi; verificare l'impatto su `∆ INVENDUTO%`.
- Eventuale allineamento ordine colonne tabella comparativa al documento (AI24 prima di AI25): oggi mostra AI25 prima (comportamento storico), da confermare con l'utente.
- db.py con query SQL Server (replicare Selezioni/Where dei .wrm)
- Eventuale export PDF dedicato (oggi: solo Ctrl+P con CSS + export Excel per singola tabella)
