"""Analyst case file: assembles every signal about one account — score,
community, centrality, cycle membership, recent transactions — into a
single reviewable unit, plus a SAR-style (Suspicious Activity Report)
export an analyst could actually file.

The narrative is built from the same structured signals the case file
already carries, not generated separately — every sentence in it traces
back to a field an analyst (or a test) can check independently. No LLM is
involved: this is exactly the kind of decision `credit-risk-mlops`'s reason
codes make for credit scoring — a template over verified structured data
is more defensible than free-text generation for a document that may
support a regulatory filing.
"""

from __future__ import annotations

from datetime import datetime

from amlgraph.models import (
    Account,
    CaseFile,
    NetworkCommunity,
    RiskScore,
    Transaction,
)

RECENT_TRANSACTIONS_LIMIT = 10
HIGH_CENTRALITY_THRESHOLD = 0.02


def _build_narrative(
    account: Account,
    risk_score: RiskScore,
    community: NetworkCommunity | None,
    centrality: float,
    cycles: list[list[str]],
) -> str:
    parts: list[str] = []

    if risk_score.triggered_rules:
        parts.append(f"Regole attivate: {', '.join(risk_score.triggered_rules)}.")

    if community is not None and len(community.account_ids) > 1:
        parts.append(
            f"Il conto appartiene a una community di {len(community.account_ids)} conti "
            f"(densità interna {community.density:.2f}) — pattern coerente con una rete di mule "
            "se la densità è alta e i conti sono di recente apertura."
        )

    if cycles:
        parts.append(
            f"Il conto è parte di {len(cycles)} ciclo/i di transazioni con importi fra loro simili "
            "— segnale strutturale di possibile fatturazione circolare."
        )

    if centrality >= HIGH_CENTRALITY_THRESHOLD:
        parts.append(
            f"Centralità di intermediazione elevata ({centrality:.4f}): il conto è un punto di "
            "snodo per il flusso di fondi nella rete osservata, indipendentemente dal proprio saldo."
        )

    if not parts:
        parts.append("Nessun segnale strutturale rilevante oltre al punteggio di rischio complessivo.")

    return " ".join(parts)


def generate_case_file(
    account: Account,
    risk_score: RiskScore,
    communities: list[NetworkCommunity],
    centrality: dict[str, float],
    cycles: list[list[str]],
    transactions: list[Transaction],
    generated_at: datetime,
) -> CaseFile:
    """`transactions` should already be filtered to those involving this
    account, same convention as `scoring.features.compute_account_features`."""
    community = next((c for c in communities if account.account_id in c.account_ids), None)
    account_centrality = centrality.get(account.account_id, 0.0)
    account_cycles = [c for c in cycles if account.account_id in c]
    recent = sorted(transactions, key=lambda t: t.timestamp, reverse=True)[:RECENT_TRANSACTIONS_LIMIT]

    narrative = _build_narrative(account, risk_score, community, account_centrality, account_cycles)

    return CaseFile(
        account_id=account.account_id,
        generated_at=generated_at,
        risk_score=risk_score,
        community=community,
        centrality=account_centrality,
        cycle_membership=account_cycles,
        recent_transactions=recent,
        narrative=narrative,
    )


def render_sar_export(case_file: CaseFile) -> str:
    """A SAR-style (Suspicious Activity Report) text export — the format an
    analyst would attach to an internal escalation, not a legally
    compliant SAR filing (that requires the specific fields a jurisdiction's
    FIU form demands, out of scope here — see docs/adr/0004)."""
    lines = [
        f"# Segnalazione — conto {case_file.account_id}",
        f"\nGenerata il {case_file.generated_at.isoformat()}.",
        "\n## Punteggio di rischio",
        f"- regole: {case_file.risk_score.rule_score:.2f}",
        f"- modello: {case_file.risk_score.model_score:.2f}",
        f"- combinato: {case_file.risk_score.combined_score:.2f}",
        f"- regole attivate: {', '.join(case_file.risk_score.triggered_rules) or 'nessuna'}",
        "\n## Analisi strutturale",
        case_file.narrative,
        "\n## Transazioni recenti",
    ]
    for tx in case_file.recent_transactions:
        lines.append(
            f"- {tx.timestamp.isoformat()}: {tx.from_account} → {tx.to_account} "
            f"({tx.amount:.2f} {tx.currency})"
        )
    if case_file.cycle_membership:
        lines.append("\n## Cicli di transazioni coinvolgenti questo conto")
        for cycle in case_file.cycle_membership:
            lines.append(f"- {' → '.join(cycle)} → {cycle[0]}")

    return "\n".join(lines)
