# ADR 0005 — Nessun Redis, nessuna blockchain

## Stato
Accettata

## Contesto
`ADR-0001` spiega già perché questo repository usa `networkx` invece di un
vero database a grafo (Neo4j) — quella è la domanda "serve un motore a
grafo dedicato?". Restano due domande distinte, sollevate esplicitamente:
serve un sistema stile Redis? Serve una blockchain?

## Decisione: Redis — non nello scope attuale, utile in un caso preciso e diverso da quello di `psd3-open-banking-gw`
Non aggiunto. Il servizio FastAPI ricalcola community, centralità, cicli e
punteggi di rischio **una sola volta all'avvio** (vedi `api/main.py`,
variabili a livello di modulo `_communities`, `_risk_scores`, ecc.) e li
serve da memoria per ogni richiesta — non c'è una cache da invalidare
perché non c'è un secondo calcolo da evitare finché il processo resta in
piedi. Questo è diverso dal motivo per cui `psd3-open-banking-gw` (vedi il
suo ADR-0005) *userebbe* Redis: lì il problema è stato condiviso fra
repliche (rate limiting, replay protection); qui, a singola istanza,
quel problema non esiste ancora.

Il caso in cui Redis servirebbe davvero qui è diverso: **una pipeline che
ricalcola i punteggi di rischio in modo incrementale** (nuove transazioni
in streaming, non un batch rigenerato a ogni avvio). In quello scenario
Redis (o una cache equivalente) servirebbe a evitare di ricalcolare da zero
community detection e centralità per l'intera rete a ogni nuova
transazione — invaliderebbe selettivamente solo le community toccate. Non
implementato qui perché il generatore sintetico produce un batch statico,
non uno stream continuo — costruire l'invalidazione incrementale contro
dati che non cambiano mai a runtime sarebbe stato codice non verificabile.

## Decisione: blockchain — non pertinente
Non aggiunta. L'antifrode/AML è un problema di **analisi su dati che la
banca già possiede in modo autoritativo**, non un problema di consenso fra
parti che non si fidano l'una dell'altra: la rete di transazioni analizzata
qui vive nei sistemi della banca, non su un ledger condiviso fra entità
indipendenti. Un ledger distribuito risolverebbe un problema che questo
repository non ha — replicare lo stato fra parti senza autorità centrale —
mentre il vero problema (riconoscere pattern sospetti in una rete di conti)
è analitico, non di consenso. Stessa conclusione, per ragioni analoghe, in
`ADR-0005` di `psd3-open-banking-gw` e nell'ADR equivalente di
`credit-risk-mlops`.

## Conseguenze
- Nessun cambiamento di codice da questo ADR: documenta una scelta di non
  aggiungere complessità, non introduce un adattatore da sostituire in
  futuro come nel caso di `psd3-open-banking-gw`.
- Se questo servizio evolvesse verso l'elaborazione di transazioni in
  streaming, il primo cambiamento architetturale non sarebbe Redis in sé,
  ma passare da "ricalcola tutto a ogni avvio" a "aggiorna
  incrementalmente le community toccate da ogni nuova transazione" — Redis
  (o una cache equivalente con invalidazione selettiva) sarebbe lo
  strumento per quel problema specifico, non un'aggiunta generica.
