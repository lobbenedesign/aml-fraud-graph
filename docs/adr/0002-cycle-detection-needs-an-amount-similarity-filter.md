# ADR 0002 — Il rilevamento cicli grezzo non basta: serve un filtro per similarità degli importi

## Stato
Accettata

## Contesto
Un ciclo semplice nel grafo delle transazioni (A→B→C→A) è la firma
strutturale della fatturazione circolare — ma eseguendo `detect_cycles` sulla
rete sintetica reale (non su un caso di test scritto a priori), sono emersi
**685 cicli semplici** entro lunghezza 5, di cui solo 5 coincidevano con le
5 tipologie di fatturazione circolare effettivamente iniettate. Il resto
sono cicli incidentali: con 250 conti legittimi e ~1200 transazioni casuali
fra coppie casuali, alcuni cicli si formano per puro caso — non sono un
segnale, sono rumore strutturale di qualunque grafo diretto abbastanza
denso.

## Decisione
`graph/analysis.py::filter_cycles_by_amount_similarity` applica un secondo
filtro, indipendente dalla struttura: mantiene solo i cicli i cui importi
di arco hanno un coefficiente di variazione basso (≤ 0,15, calibrato
osservando che gli importi iniettati nella fatturazione circolare variano
del ±3% mentre le transazioni legittime coinvolte per caso in un ciclo
strutturale non hanno alcuna ragione di avere importi simili fra loro).
Con questo filtro, i 685 cicli grezzi si riducono a 22 candidati, di cui i
5 reali e 17 falsi positivi residui — una precisione del 22,7% invece che
dello 0,7% del rilevamento cicli grezzo, misurata eseguendo il codice, non
stimata.

## Il processo, non solo il risultato
Questo filtro non era nel design iniziale: è stato aggiunto dopo aver
eseguito `detect_cycles` sulla rete reale e aver visto 685 risultati contro
5 attesi — lo stesso schema di scoperta empirica documentato in
`document-intelligence-rag/docs/adr/0003` (stemming) e
`credit-risk-mlops/docs/adr/0001` (calibrazione del tasso di default): un
numero implausibile emerso eseguendo il codice, non un problema anticipato
a tavolino.

## Alternative scartate
- **Limitare la lunghezza massima del ciclo a un valore più basso (es. 3).**
  Avrebbe ridotto il rumore ma anche perso cicli reali di lunghezza 4 —
  la fatturazione circolare iniettata usa cicli di lunghezza 3-4 apposta
  per riflettere che uno schema reale non ha una lunghezza fissa.
- **Aumentare la soglia minima di importo per considerare un ciclo
  sospetto.** Non avrebbe distinto un ciclo di importi simili da uno di
  importi casuali della stessa entità — il segnale reale è la *coerenza*
  degli importi, non la loro grandezza.

## Conseguenze
- I 17 falsi positivi residui dopo il filtro sono un limite dichiarato, non
  nascosto: un ciclo di importi simili può accadere per coincidenza anche
  fra transazioni legittime (es. pagamenti ricorrenti di importo fisso che
  chiudono per caso un anello). Un vero deployment aggiungerebbe una
  verifica temporale (i pagamenti in un ciclo di fatturazione circolare
  avvengono in una finestra ravvicinata, non sparsi su mesi) — non
  implementata qui, dichiarata come estensione naturale.
- `tests/test_graph_analysis.py::TestFilterCyclesByAmountSimilarity`
  blocca questo comportamento con casi minimi (un ciclo con importi simili
  sopravvive, uno con importi molto diversi viene scartato).
