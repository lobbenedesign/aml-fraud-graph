const STORAGE_KEY = "amlgraph.onboarding.dismissed.v1";
const THEME_KEY = "amlgraph.theme";

const TYPOLOGY_COLORS = {
  legitimate: "#4fb37a",
  smurfing: "#e0973b",
  layering: "#d9534f",
  mule_network: "#c74fd9",
  circular_invoicing: "#4f9ed9",
};

let sortKey = "combined_score";
let sortDir = -1;
let selectedAccountId = null;

function riskClass(score) {
  if (score >= 0.75) return "risk-high";
  if (score >= 0.5) return "risk-mid";
  return "risk-low";
}

async function fetchJson(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url} failed: ${res.status}`);
  return res.json();
}

function initOnboarding() {
  const backdrop = document.getElementById("onboarding-backdrop");
  const dismissBtn = document.getElementById("onboarding-dismiss");
  let dismissed = false;
  try {
    dismissed = !!window.localStorage.getItem(STORAGE_KEY);
  } catch {
    dismissed = false;
  }
  if (!dismissed) backdrop.hidden = false;

  dismissBtn.addEventListener("click", () => {
    backdrop.hidden = true;
    try {
      window.localStorage.setItem(STORAGE_KEY, "1");
    } catch {
      // ignore
    }
  });
}

function initTheme() {
  let theme = "dark";
  try {
    theme = window.localStorage.getItem(THEME_KEY) || "dark";
  } catch {
    // ignore
  }
  document.documentElement.setAttribute("data-theme", theme);
  const btn = document.getElementById("theme-toggle");
  btn.textContent = theme === "dark" ? "☀︎" : "☾";
  btn.addEventListener("click", () => {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    btn.textContent = next === "dark" ? "☀︎" : "☾";
    try {
      window.localStorage.setItem(THEME_KEY, next);
    } catch {
      // ignore
    }
  });
}

async function loadStats() {
  const [health, evalResult] = await Promise.all([fetchJson("/healthz"), fetchJson("/eval")]);
  const strip = document.getElementById("stat-strip");
  strip.innerHTML = "";
  const items = [
    ["conti nella rete", health.accounts],
    ["transazioni", health.transactions],
    ["reti sospette", health.communities],
    ["precision ibrido", `${(evalResult.hybrid_precision * 100).toFixed(1)}%`],
    ["recall ibrido", `${(evalResult.hybrid_recall * 100).toFixed(1)}%`],
  ];
  for (const [label, value] of items) {
    const div = document.createElement("div");
    div.className = "stat-item";
    div.innerHTML = `<span class="stat-value">${value}</span><span class="stat-label">${label}</span>`;
    strip.appendChild(div);
  }
  document.getElementById("eval-summary").textContent =
    `soglia ${evalResult.threshold} · ${evalResult.n_test} conti valutati, ${evalResult.n_positive} positivi`;
}

let allAlerts = [];

function renderAlerts() {
  const tbody = document.querySelector("#alerts-table tbody");
  tbody.innerHTML = "";
  const sorted = [...allAlerts].sort((a, b) => {
    const av = a[sortKey];
    const bv = b[sortKey];
    if (av < bv) return -1 * sortDir;
    if (av > bv) return 1 * sortDir;
    return 0;
  });
  for (const alert of sorted) {
    const tr = document.createElement("tr");
    tr.dataset.accountId = alert.account_id;
    if (alert.account_id === selectedAccountId) tr.classList.add("selected");
    tr.innerHTML = `
      <td>${alert.account_id}</td>
      <td><span class="risk-pill ${riskClass(alert.combined_score)}">${alert.combined_score.toFixed(2)}</span></td>
      <td class="rules-cell">${alert.triggered_rules.join(", ") || "—"}</td>
    `;
    tr.addEventListener("click", () => selectAccount(alert.account_id));
    tbody.appendChild(tr);
  }
}

async function loadAlerts() {
  const minScore = document.getElementById("min-score").value;
  allAlerts = await fetchJson(`/alerts?min_score=${minScore}&limit=50`);
  renderAlerts();
}

async function selectAccount(accountId) {
  selectedAccountId = accountId;
  renderAlerts();
  document.getElementById("case-file-account").textContent = `— ${accountId}`;
  const pre = document.getElementById("case-file");
  pre.textContent = "Caricamento...";
  try {
    const res = await fetch(`/accounts/${encodeURIComponent(accountId)}/case-file`);
    pre.textContent = await res.text();
  } catch {
    pre.textContent = "Impossibile caricare il case file.";
  }
}

let communityGraphs = {};

async function loadCommunities() {
  const data = await fetchJson("/communities");
  document.getElementById("communities-count").textContent = `${data.count} totali`;
  const list = document.getElementById("communities-list");
  list.innerHTML = "";
  for (const c of data.communities) {
    const li = document.createElement("li");
    li.innerHTML = `<span>Rete #${c.community_id} — ${c.size} conti</span><span class="muted">${c.dominant_typology ?? "mista"}</span>`;
    li.addEventListener("click", () => selectCommunity(c.community_id, li));
    list.appendChild(li);
  }
  if (data.communities.length > 0) {
    selectCommunity(data.communities[0].community_id, list.firstChild);
  }
}

async function selectCommunity(communityId, liEl) {
  document.querySelectorAll(".communities-list li").forEach((el) => el.classList.remove("selected"));
  if (liEl) liEl.classList.add("selected");
  const graph = await fetchJson(`/communities/${communityId}/graph`);
  drawGraph(graph);
}

function drawGraph(graph) {
  const canvas = document.getElementById("graph-canvas");
  const ctx = canvas.getContext("2d");
  const width = canvas.width;
  const height = canvas.height;
  ctx.clearRect(0, 0, width, height);

  const n = graph.nodes.length;
  if (n === 0) return;
  const cx = width / 2;
  const cy = height / 2;
  const radius = Math.min(width, height) / 2 - 40;
  const positions = {};
  graph.nodes.forEach((node, i) => {
    const angle = (2 * Math.PI * i) / n;
    positions[node.account_id] = {
      x: cx + radius * Math.cos(angle),
      y: cy + radius * Math.sin(angle),
    };
  });

  const style = getComputedStyle(document.documentElement);
  ctx.strokeStyle = style.getPropertyValue("--border").trim() || "#333";
  ctx.lineWidth = 1;
  for (const edge of graph.edges) {
    const a = positions[edge.source];
    const b = positions[edge.target];
    if (!a || !b) continue;
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.globalAlpha = Math.min(0.9, 0.25 + edge.count / 10);
    ctx.stroke();
    ctx.globalAlpha = 1;
  }

  for (const node of graph.nodes) {
    const pos = positions[node.account_id];
    const color = TYPOLOGY_COLORS[node.typology] || "#999";
    const r = 5 + node.combined_score * 6;
    ctx.beginPath();
    ctx.arc(pos.x, pos.y, r, 0, 2 * Math.PI);
    ctx.fillStyle = color;
    ctx.fill();
  }

  const legend = document.getElementById("graph-legend");
  const seen = new Set(graph.nodes.map((n) => n.typology));
  legend.innerHTML = "";
  for (const typology of seen) {
    const span = document.createElement("span");
    span.innerHTML = `<span class="dot" style="background:${TYPOLOGY_COLORS[typology] || "#999"}"></span>${typology}`;
    legend.appendChild(span);
  }
}

function initSorting() {
  document.querySelectorAll("#alerts-table th[data-sort]").forEach((th) => {
    th.addEventListener("click", () => {
      const key = th.dataset.sort;
      if (sortKey === key) {
        sortDir *= -1;
      } else {
        sortKey = key;
        sortDir = -1;
      }
      renderAlerts();
    });
  });
}

function initThresholdSlider() {
  const slider = document.getElementById("min-score");
  const label = document.getElementById("min-score-value");
  slider.addEventListener("input", () => {
    label.textContent = Number(slider.value).toFixed(2);
  });
  slider.addEventListener("change", loadAlerts);
}

async function main() {
  initOnboarding();
  initTheme();
  initSorting();
  initThresholdSlider();
  await Promise.all([loadStats(), loadAlerts(), loadCommunities()]);
}

main();
