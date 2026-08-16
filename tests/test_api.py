"""FastAPI service tests. Uses the module-level app instance (network,
model and graph analysis built once at import time)."""

from fastapi.testclient import TestClient

from amlgraph.api.main import app

client = TestClient(app)


class TestHealthz:
    def test_reports_ok_with_network_size(self):
        response = client.get("/healthz")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok"
        assert body["accounts"] > 0
        assert body["transactions"] > 0


class TestAlertsEndpoint:
    def test_returns_ranked_alerts_above_the_threshold(self):
        response = client.get("/alerts", params={"min_score": 0.5})
        assert response.status_code == 200
        alerts = response.json()
        assert alerts
        scores = [a["combined_score"] for a in alerts]
        assert scores == sorted(scores, reverse=True)
        assert all(s >= 0.5 for s in scores)

    def test_respects_the_limit_parameter(self):
        response = client.get("/alerts", params={"min_score": 0.0, "limit": 5})
        assert len(response.json()) == 5


class TestAccountRiskEndpoint:
    def test_known_account_returns_a_score(self):
        response = client.get("/accounts/smurf-0-collector/risk")
        assert response.status_code == 200
        body = response.json()
        assert body["account_id"] == "smurf-0-collector"
        assert "many_senders" in body["triggered_rules"]

    def test_unknown_account_is_404(self):
        response = client.get("/accounts/does-not-exist/risk")
        assert response.status_code == 404


class TestCaseFileEndpoint:
    def test_returns_a_sar_style_markdown_document(self):
        response = client.get("/accounts/smurf-0-collector/case-file")
        assert response.status_code == 200
        assert "## Punteggio di rischio" in response.text
        assert "smurf-0-collector" in response.text

    def test_unknown_account_is_404(self):
        response = client.get("/accounts/does-not-exist/case-file")
        assert response.status_code == 404


class TestCommunitiesEndpoint:
    def test_returns_communities_with_dominant_typology(self):
        response = client.get("/communities")
        assert response.status_code == 200
        body = response.json()
        assert body["count"] > 0
        assert any(c["dominant_typology"] == "mule_network" for c in body["communities"])


class TestEvalEndpoint:
    def test_hybrid_outperforms_baseline_on_recall(self):
        response = client.get("/eval")
        assert response.status_code == 200
        body = response.json()
        assert body["hybrid_recall"] > body["baseline_recall"]


class TestCommunityGraphEndpoint:
    def test_returns_nodes_and_edges_for_a_known_community(self):
        community_id = client.get("/communities").json()["communities"][0]["community_id"]
        response = client.get(f"/communities/{community_id}/graph")
        assert response.status_code == 200
        body = response.json()
        assert body["community_id"] == community_id
        assert body["nodes"]
        account_ids = {n["account_id"] for n in body["nodes"]}
        for edge in body["edges"]:
            assert edge["source"] in account_ids
            assert edge["target"] in account_ids

    def test_unknown_community_is_404(self):
        response = client.get("/communities/999999/graph")
        assert response.status_code == 404


class TestConsole:
    def test_serves_the_analyst_console_html(self):
        response = client.get("/")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert "Console analista" in response.text

    def test_serves_static_assets(self):
        response = client.get("/static/app.js")
        assert response.status_code == 200
