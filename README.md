# aml-fraud-graph

Rilevamento AML/antifrode su rete transazionale: quattro tipologie di
riciclaggio iniettate in un dataset sintetico con ground truth, community
detection e rilevamento cicli via `networkx`, motore ibrido regole+modello
confrontato con una baseline misurata, case file per l'analista con export
in stile SAR.

[![CI](https://img.shields.io/badge/CI-configured-blue)]()
[![Python](https://img.shields.io/badge/python-3.11-blue)]()
[![Coverage](https://img.shields.io/badge/coverage-97%25-green)]()

## In breve

Leggendo articoli online sul mercato bancario mi sono chiesto come potrebbe essere
organizzato davvero uno strumento antifrode che mostra a un analista una **rete** di conti
sospetti invece di una lista piatta di transazioni — le regole da sole vedono singole
transazioni sospette, ma una rete coordinata di conti (smurfing, mule network, layering)
si vede solo guardando il grafo. Questo repository è la mia risposta: community detection
reale su un grafo di transazioni, con un grafo interattivo che l'analista può esplorare
cliccando su ogni rete sospetta.

**A cosa può servire**: è un esempio concreto di come l'analisi a grafo cattura pattern
che le regole isolate non vedono — nel test misurato, il motore ibrido regole+modello ha
recall del 91,9% contro il 2,7% delle sole regole. Utile per chi vuole vedere community
detection, centralità e rilevamento cicli applicati e testati su un caso concreto.

![Onboarding della console](docs/screenshots/onboarding.png)

![Console analista con rete di smurfing selezionata e grafo interattivo](docs/screenshots/console-in-use.png)

---

## Problema

Alcuni pattern di riciclaggio (smurfing, layering, reti di mule,
fatturazione circolare) non sono visibili guardando una transazione alla
volta: sono proprietà della *struttura* della rete — molti mittenti che
convergono su un conto, una catena di passaggi che erode l'origine dei
fondi, un cluster denso di conti che si scambiano denaro fra loro, un
ciclo di importi simili che torna al punto di partenza. Un motore a sole
regole su singola transazione strutturalmente non può vedere questi
pattern. Questo repository dimostra sia perché (numeri misurati, non
un'affermazione) sia come un'analisi a grafo colma quel divario.

## Cosa NON fa questo progetto (dichiarato, non omesso)

- **`networkx`, non Neo4j.** Questo ambiente non ha un server Neo4j
  disponibile; a differenza di `dora-resilience-platform` (dove
  l'infrastruttura mancante blocca davvero l'esecuzione), qui il problema —
  community detection, centralità, cicli su un grafo che sta in memoria —
  non richiede un database a grafo persistente. Vedi `docs/adr/0001`:
  l'intero repository gira per davvero, non solo `networkx` al posto di
  Neo4j come scusa per non eseguire nulla.
- **L'export "SAR" non è una segnalazione legale.** È un documento
  strutturato per l'escalation interna di un analista, non conforme al
  formato specifico di alcuna unità di informazione finanziaria. Vedi
  `docs/adr/0004`.
- **Nessun dato transazionale reale è stato usato.** Rete interamente
  sintetica (`data/synthetic.py`), quattro tipologie iniettate con ground
  truth nota, seed fisso per riproducibilità.

## Architettura

```
┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐
│  Synthetic        │───▶│  Graph builder    │───▶│  Community        │
│  network           │    │  (networkx)       │    │  detection +      │
│  (4 tipologie AML  │    └──────────────────┘    │  centralità +      │
│  + rumore lecito)   │                            │  cicli filtrati    │
└──────────────────┘                              └──────────────────┘
         │                                                   │
         ▼                                                   │
┌──────────────────┐    ┌──────────────────┐                │
│  Feature engine.   │───▶│  Regole +          │◀───────────────┘
│  (velocity,        │    │  AnomalyModel      │
│  net_flow_ratio,   │    │  → RiskScore       │
│  degree, ...)      │    │  ibrido            │
└──────────────────┘    └──────────────────┘
                                    │
                                    ▼
                         ┌──────────────────┐
                         │  Case file +       │
                         │  export SAR-style  │
                         └──────────────────┘
```

## Numeri misurati

Eseguendo `python scripts/demo.py` (rete generata: 378 conti, 1353
transazioni, seed=42):

| Metrica | Valore |
|---|---|
| Community rilevate | 25 totali, **3 a dominanza mule-network** (dimensioni 7, 7, 10 — esattamente i 3 cluster iniettati) |
| Rilevamento cicli | **685 candidati grezzi → 22 dopo filtro per similarità importi** — di cui 5 coincidono con le tipologie circular_invoicing reali (precisione 22,7% contro 0,7% del rilevamento grezzo) |
| Recall baseline (sole regole, soglia 0,5) | **2,7%** |
| Recall motore ibrido (regole + modello) | **91,9%** |
| Precisione motore ibrido | **100,0%** |
| Copertura test | **97%** |
| Test totali | 65, tutti verdi |

Il divario baseline→ibrido (2,7% → 91,9% di recall) non è un caso scelto per
sembrare impressionante: è il numero reale su questo dataset, con queste
quattro regole. Il rilevamento cicli mostra lo stesso schema al contrario —
un algoritmo strutturalmente corretto (`nx.simple_cycles`) che da solo
produce 99,3% di falsi positivi su questa rete, risolto aggiungendo un
secondo filtro indipendente (coerenza degli importi), non aumentando la
complessità dell'algoritmo di base. Vedi `docs/adr/0002` e `docs/adr/0003`
per il processo con cui questi due numeri sono stati trovati.

## Console analista (interfaccia)

`make serve` espone anche una console analista a `http://localhost:8004/`
(HTML/JS statico, nessuna build): tabella alert ordinabile per punteggio di
rischio con soglia regolabile, esplorazione delle community sospette con
**grafo interattivo su canvas** (nodi colorati per tipologia, dimensione
proporzionale al rischio — il tipo di visualizzazione che strumenti come
Chainalysis/Elliptic offrono e che raramente compare in un progetto
pubblico), e visualizzatore del case file SAR-style. Una modale al primo
accesso spiega cosa fa la console e perché esiste, persistita in
`localStorage`. Tema chiaro/scuro con palette dedicata (ambra/rosso, non il
blu indaco generico).

## Come si esegue

```bash
git clone <repo> && cd aml-fraud-graph
make install
make demo     # genera la rete, analisi a grafo, scoring ibrido vs baseline, case file di esempio
make test     # 61 test, coverage report
make serve    # FastAPI su http://localhost:8004
              #   GET /alerts · /accounts/{id}/risk · /accounts/{id}/case-file
              #   GET /communities · /eval · /healthz
```

Oppure via Docker: `docker compose up --build`.

## Cosa ho imparato / limiti noti

- **Un algoritmo strutturalmente corretto può comunque essere quasi inutile
  senza un secondo filtro.** `nx.simple_cycles` fa esattamente quello che
  promette — trova ogni ciclo semplice — ma "ogni ciclo semplice in un
  grafo diretto con 1350 archi" è per lo più rumore incidentale, non
  segnale. Scoperto eseguendo il codice contro la rete reale (685 risultati
  contro i 5 attesi), non anticipato in fase di design.
- **Il divario fra baseline e motore ibrido giustifica la complessità
  aggiunta, non il contrario.** Aggiungere un modello sopra le regole è
  stata una decisione presa *dopo* aver misurato che le regole da sole
  raggiungono il 2,7% di recall — non un'assunzione di partenza che "i
  modelli sono sempre meglio".
- **Separare ground truth e feature non è solo igiene, è quello che rende
  l'esperimento un esperimento.** Il generatore sintetico non passa mai
  `AmlTypology` come feature — solo come etichetta usata dopo, per
  misurare precision/recall. Un errore qui (usare la tipologia come
  feature per sbaglio) avrebbe reso ogni numero di questo README inutile
  senza che nessun test lo segnalasse, se quel test non fosse stato scritto
  esplicitamente.

## Decisioni architetturali

- [`ADR-0001`](docs/adr/0001-networkx-not-neo4j.md) — networkx, non un vero Neo4j
- [`ADR-0002`](docs/adr/0002-cycle-detection-needs-an-amount-similarity-filter.md) — il rilevamento cicli grezzo non basta: serve un filtro per similarità degli importi
- [`ADR-0003`](docs/adr/0003-hybrid-scoring-not-rules-alone.md) — motore ibrido regole+modello, non regole da sole
- [`ADR-0004`](docs/adr/0004-sar-export-is-a-template-not-a-legal-filing.md) — l'export "SAR" è un template per l'analista, non una segnalazione legale
- [`ADR-0005`](docs/adr/0005-no-redis-no-blockchain.md) — perché Redis e blockchain non servono qui, e quando Redis servirebbe davvero

## Nel contesto del portfolio

Sesto repository di [`banca-sandbox`](https://github.com/lobbenedesign/banca-sandbox).
Diversamente da `dora-resilience-platform` (dove un vincolo di ambiente reale
ha limitato cosa poteva essere eseguito), qui il vincolo di ambiente
(nessun Neo4j) non ha impedito una demo interamente eseguibile — `networkx`
risolve lo stesso problema di analisi a grafo senza bisogno di un server
esterno. Stesso standard degli altri repo: numeri misurati non aggettivi,
ADR che documentano il processo di scoperta oltre al risultato, `make demo`
come unico comando richiesto.
