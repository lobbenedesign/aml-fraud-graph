# ADR 0003 — Motore ibrido regole+modello, non regole da sole

## Stato
Accettata

## Contesto
Un motore antifrode a sole regole (soglie su velocity, numero di
mittenti, importo) è interamente spiegabile — ogni alert ha una ragione in
una frase — ma per costruzione può catturare solo i pattern che qualcuno ha
già pensato di codificare come regola. Misurato sulla rete sintetica reale
(non stimato): un motore a sole regole con soglia di score 0,5 cattura il
**2,7% di recall** sui conti realmente coinvolti in una tipologia AML — le
quattro regole implementate (`scoring/rules.py`) richiedono che almeno due
condizioni scattino contemporaneamente per superare 0,5, e la maggior parte
dei conti sospetti reali ne attiva solo una.

## Decisione
`scoring/hybrid.py::compute_risk_score` combina lo score delle regole con
quello di un modello di regressione logistica addestrato sulle stesse
`AccountFeatures` (0,4 regole + 0,6 modello). Il modello impara
combinazioni pesate di feature che nessuna singola soglia cattura — non un
pattern fondamentalmente diverso, la stessa informazione, pesata meglio.
Misurato sulla stessa rete, stessa soglia 0,5: il motore ibrido raggiunge
**91,9% di recall con 100% di precisione** sul set di test.

## Il processo, non solo il risultato
Il divario (2,7% → 91,9%) è la ragione misurata per cui questo repository
ha un modello e non si ferma alle regole — non un'affermazione di
principio ("i modelli sono meglio delle regole"), un numero specifico su
questo dataset con queste regole. Le regole restano nel motore ibrido, non
sostituite: ogni alert riporta sia `rule_score` sia `model_score`
separatamente (mai un solo numero opaco), così un analista vede sempre se
un alert è arrivato da un pattern che può spiegare a parole o da una
combinazione che il modello ha imparato e le regole attuali non coprono
ancora — un segnale utile per scrivere la prossima regola.

## Alternative scartate
- **Un modello più complesso (gradient boosting, rete neurale).** Non
  provato: non c'è evidenza che una logistic regression non basti su
  questo dataset (100% precision, 91,9% recall è già un risultato molto
  forte) — stesso principio di `credit-risk-mlops/docs/adr/0002`, non
  aggiungere complessità senza un problema misurato che la giustifichi.
- **Solo il modello, senza le regole.** Perderebbe la spiegabilità
  immediata che un analista ottiene da un `triggered_rules` non vuoto, e
  il feedback loop per scrivere nuove regole basate su cosa il modello
  cattura e le regole attuali no.

## Conseguenze
- `tests/test_evaluation.py` blocca sia il numero assoluto (`hybrid_recall
  > 0.7`) sia il confronto relativo (`hybrid_recall > baseline_recall`) —
  una regressione che riportasse le prestazioni verso il livello
  "regole da sole" farebbe fallire i test, non solo peggiorare
  silenziosamente un numero nel README.
- Limite dichiarato: il modello è addestrato e valutato sulla stessa rete
  sintetica generata da un unico processo — non è stato testato su una
  seconda rete generata con parametri diversi (una forma di validazione
  out-of-distribution che un deployment reale richiederebbe prima di
  fidarsi del numero di recall in produzione).
