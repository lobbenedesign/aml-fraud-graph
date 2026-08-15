# ADR 0004 — L'export "SAR" è un template per l'analista, non una segnalazione legale

## Stato
Accettata

## Contesto
Una Suspicious Activity Report (SAR, o in Italia la segnalazione di
operazione sospetta all'UIF) ha un formato specifico definito da ciascuna
unità di informazione finanziaria (FIU) — campi obbligatori, codifiche,
canale di trasmissione regolato. `casefile/generator.py::render_sar_export`
non implementa quel formato: produce un documento markdown strutturato
(punteggio, regole attivate, community, cicli, transazioni recenti) pensato
per l'escalation interna di un analista, non per la trasmissione a un'
autorità.

## Decisione
Il nome della funzione e la sua docstring dichiarano esplicitamente questo
limite ("in stile SAR", non "SAR"): un documento che assembla gli stessi
segnali strutturati che il case file già porta (punteggio di rischio,
regole attivate, community, cicli, transazioni), utile a un analista per
decidere se e come procedere, non un modulo pronto per la trasmissione a
un'autorità di vigilanza.

## Alternative scartate
- **Implementare un formato SAR/UIF specifico.** Richiederebbe di scegliere
  una giurisdizione specifica (i campi UIF italiani non sono gli stessi di
  un SAR FinCEN statunitense) e di trattare come verificato uno schema che
  non lo è — stesso principio di `dora-resilience-platform/docs/adr/0001`
  per le soglie di classificazione incidenti: dichiarare il limite invece
  di trascrivere un formato normativo non validato.
- **Chiamare la funzione semplicemente "case file export" senza menzionare
  affatto SAR.** Avrebbe nascosto l'intento del documento (è pensato per
  somigliare, nella struttura, a cosa un analista AML si aspetta di
  produrre) — la dichiarazione esplicita di cosa NON è, è più onesta di
  ometterne il riferimento.

## Conseguenze
- Nessun rischio che questo output venga scambiato per un documento
  regolamentare pronto all'uso: il nome della funzione e ogni riferimento
  nel README lo dichiarano esplicitamente.
- Estensione naturale per un deployment reale: un adattatore che mappa i
  campi già strutturati di `CaseFile` (punteggio, regole, community,
  transazioni) al formato specifico richiesto dalla FIU della propria
  giurisdizione — cambio isolato in un nuovo modulo, non una riscrittura
  della logica di analisi che genera quei campi.
