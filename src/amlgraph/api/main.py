"""FastAPI service exposing the AML detection pipeline over HTTP.

`GET /` — analyst console (static HTML/JS, no build step).
`GET /healthz` — liveness plus network size.
`GET /alerts` — accounts whose combined risk score clears a threshold.
`GET /accounts/{account_id}/risk` — the risk score breakdown for one account.
`GET /accounts/{account_id}/case-file` — the full SAR-style case file.
`GET /communities` — detected network communities (mule-network candidates).
`GET /communities/{id}/graph` — nodes/edges of one community, for the console's graph view.
`GET /eval` — hybrid vs rules-only baseline precision/recall on this network.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from amlgraph.casefile.generator import generate_case_file, render_sar_export
from amlgraph.data.synthetic import generate_synthetic_network
from amlgraph.graph.analysis import (
    compute_centrality,
    detect_communities,
    detect_cycles,
    filter_cycles_by_amount_similarity,
)
from amlgraph.graph.builder import build_weighted_digraph
from amlgraph.models import AmlTypology
from amlgraph.scoring.evaluation import evaluate_scoring
from amlgraph.scoring.features import compute_account_features
from amlgraph.scoring.hybrid import compute_risk_score
from amlgraph.scoring.model import AnomalyModel

logger = logging.getLogger("amlgraph")

app = FastAPI(title="AML Fraud Graph", version="0.1.0")

_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def console() -> FileResponse:
    return FileResponse(_STATIC_DIR / "index.html")


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"error": "internal_error"})


# --- Build the network, train the model, run graph analysis once at startup
_network = generate_synthetic_network()
_accounts_by_id = {a.account_id: a for a in _network.accounts}
_as_of = max(t.timestamp for t in _network.transactions) + timedelta(days=1)

_tx_by_account: dict[str, list] = {}
for _tx in _network.transactions:
    _tx_by_account.setdefault(_tx.from_account, []).append(_tx)
    _tx_by_account.setdefault(_tx.to_account, []).append(_tx)

_features_by_account = {
    a.account_id: compute_account_features(a, _tx_by_account.get(a.account_id, []), _as_of)
    for a in _network.accounts
}
_labels = [0 if a.typology == AmlTypology.LEGITIMATE else 1 for a in _network.accounts]
_model = AnomalyModel().fit(list(_features_by_account.values()), _labels)

_graph = build_weighted_digraph(_network.transactions)
_communities = detect_communities(_graph, _accounts_by_id)
_centrality = compute_centrality(_graph)
_raw_cycles = detect_cycles(_graph)
_cycles = filter_cycles_by_amount_similarity(_graph, _raw_cycles)

_risk_scores = {
    account_id: compute_risk_score(features, _model)
    for account_id, features in _features_by_account.items()
}


class RiskScoreView(BaseModel):
    account_id: str
    rule_score: float
    model_score: float
    combined_score: float
    triggered_rules: list[str]


@app.get("/healthz")
def healthz() -> dict:
    return {
        "status": "ok",
        "accounts": len(_network.accounts),
        "transactions": len(_network.transactions),
        "communities": len(_communities),
    }


@app.get("/alerts", response_model=list[RiskScoreView])
def alerts(min_score: float = 0.5, limit: int = 20) -> list[RiskScoreView]:
    ranked = sorted(_risk_scores.values(), key=lambda r: -r.combined_score)
    filtered = [r for r in ranked if r.combined_score >= min_score][:limit]
    return [
        RiskScoreView(
            account_id=r.account_id, rule_score=r.rule_score, model_score=r.model_score,
            combined_score=r.combined_score, triggered_rules=r.triggered_rules,
        )
        for r in filtered
    ]


@app.get("/accounts/{account_id}/risk", response_model=RiskScoreView)
def account_risk(account_id: str) -> RiskScoreView:
    score = _risk_scores.get(account_id)
    if score is None:
        raise HTTPException(status_code=404, detail=f"unknown account: {account_id}")
    return RiskScoreView(
        account_id=score.account_id, rule_score=score.rule_score, model_score=score.model_score,
        combined_score=score.combined_score, triggered_rules=score.triggered_rules,
    )


@app.get("/accounts/{account_id}/case-file", response_class=PlainTextResponse)
def account_case_file(account_id: str) -> str:
    account = _accounts_by_id.get(account_id)
    score = _risk_scores.get(account_id)
    if account is None or score is None:
        raise HTTPException(status_code=404, detail=f"unknown account: {account_id}")

    case_file = generate_case_file(
        account, score, _communities, _centrality, _cycles,
        _tx_by_account.get(account_id, []), datetime.now(UTC),
    )
    return render_sar_export(case_file)


@app.get("/communities")
def communities() -> dict:
    return {
        "count": len(_communities),
        "communities": [
            {
                "community_id": c.community_id,
                "size": len(c.account_ids),
                "density": round(c.density, 4),
                "dominant_typology": c.dominant_typology.value if c.dominant_typology else None,
            }
            for c in _communities
            if len(c.account_ids) > 1
        ],
    }


@app.get("/communities/{community_id}/graph")
def community_graph(community_id: int) -> dict:
    community = next((c for c in _communities if c.community_id == community_id), None)
    if community is None:
        raise HTTPException(status_code=404, detail=f"unknown community: {community_id}")

    member_set = set(community.account_ids)
    nodes = [
        {
            "account_id": account_id,
            "typology": _accounts_by_id[account_id].typology.value,
            "combined_score": round(_risk_scores[account_id].combined_score, 4)
            if account_id in _risk_scores
            else 0.0,
        }
        for account_id in community.account_ids
    ]
    edges = [
        {
            "source": source,
            "target": target,
            "count": data["count"],
            "total_amount": data["total_amount"],
        }
        for source, target, data in _graph.edges(data=True)
        if source in member_set and target in member_set
    ]
    return {"community_id": community_id, "nodes": nodes, "edges": edges}


@app.get("/eval")
def eval_scoring() -> dict:
    result = evaluate_scoring(list(_features_by_account.values()), _labels)
    return {
        "threshold": result.threshold,
        "n_test": result.n_test,
        "n_positive": result.n_positive,
        "baseline_precision": result.baseline_precision,
        "baseline_recall": result.baseline_recall,
        "hybrid_precision": result.hybrid_precision,
        "hybrid_recall": result.hybrid_recall,
    }
