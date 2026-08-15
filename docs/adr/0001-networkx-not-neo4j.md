# ADR 0001 — networkx, non un vero Neo4j

## Stato
Accettata

## Contesto
La roadmap originale di questo progetto prevedeva Neo4j come motore a
grafo. Questo ambiente di sviluppo non ha un server Neo4j disponibile (né
Docker per farne girare uno) — lo stesso vincolo dichiarato in
`dora-resilience-platform` per Kubernetes/Terraform. A differenza di quel
caso, però, qui il vincolo non impedisce un'implementazione reale: l'analisi
a grafo di questo progetto (community detection, centralità, rilevamento
cicli) non richiede un database a grafo persistente e distribuito — richiede
un algoritmo su un grafo che sta comodamente in memoria per una rete di
poche migliaia di conti, esattamente il caso d'uso per cui `networkx` (una
libreria Python pura, nessun server) è stato progettato.

## Decisione
`graph/builder.py` e `graph/analysis.py` usano `networkx` per costruire il
grafo delle transazioni ed eseguire community detection (Louvain),
centralità di intermediazione e rilevamento cicli — tutto eseguito
realmente in questo repository, non dichiarato e mai eseguito come
l'infrastruttura di `dora-resilience-platform`.

## Alternative scartate
- **Scrivere query Cypher mai eseguite, dichiarando Neo4j come "non
  disponibile in questo ambiente".** Sarebbe stato onesto quanto l'approccio
  scelto per Terraform/K8s in `dora-resilience-platform`, ma avrebbe
  rinunciato a una demo interamente eseguibile senza una ragione tecnica
  reale — `networkx` risolve lo stesso problema di community
  detection/centralità/cicli senza bisogno di un server esterno.
- **Un database a grafo embedded (es. Kùzu, o SQLite con estensioni a
  grafo).** Validi per un dataset che deve persistere fra esecuzioni o
  superare la memoria disponibile; a questa scala (poche migliaia di
  nodi, rigenerati a ogni esecuzione dal generatore sintetico) sono
  complessità aggiuntiva senza un problema reale da risolvere.

## Conseguenze
- L'intero repository — generazione dati, analisi a grafo, scoring ibrido,
  case file, servizio FastAPI — è eseguito realmente, non solo scritto.
  `make demo` produce numeri misurati, non dichiarazioni.
- Limite dichiarato: `networkx` non è progettato per grafi che non stanno in
  memoria o per query concorrenti ad alta frequenza su un grafo che cresce
  continuamente — un vero deployment con milioni di conti e transazioni in
  streaming continuo userebbe effettivamente un database a grafo dedicato
  (Neo4j, o un motore a grafo distribuito). Questo repository dimostra la
  logica di analisi, non l'infrastruttura di scala.
