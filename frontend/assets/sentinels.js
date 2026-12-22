(() => {
  const API_BASE = (window.location.hostname.endsWith(".onrender.com") && window.location.hostname !== "sentinelproof.onrender.com")
    ? "https://sentinelproof.onrender.com"
    : "";
  const HISTORY_KEY = "sentinels_session_history_v1";
  const MAX_HISTORY = 8;
  const GAUGE_CIRCUMFERENCE = 2 * Math.PI * 42;

  let lastResult = null;
  let lastClaimAttempt = "";
  let cachedGroundTruth = [];
  let elapsedTimer = null;
  let stageTimer = null;

  // Helpers
  const $ = (id) => document.getElementById(id);

  function showToast(message, type = "info") {
    const region = $("toast-region");
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    region.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity 0.2s ease";
      setTimeout(() => el.remove(), 220);
    }, 3400);
  }

  function safeUrl(raw) {
    try {
      const url = new URL(raw);
      return url.protocol === "https:" || url.protocol === "http:" ? url : null;
    } catch {
      return null;
    }
  }

  function reviewerHeaders() {
    const token = ($("reviewer-token")?.value || "").trim();
    return token ? { "X-Reviewer-Token": token } : {};
  }

  function setServiceState(state, label) {
    const pill = $("service-status");
    const text = $("service-status-label");
    if (!pill || !text) return;
    pill.dataset.state = state;
    text.textContent = label;
    $("cold-start-banner").hidden = state !== "waking";
  }

  // Health & Cold-Start Monitor
  async function checkServiceHealth(retriesLeft = 4) {
    const slowTimer = setTimeout(() => {
      setServiceState("waking", "Waking service…");
    }, 3000);

    try {
      const res = await fetch(`${API_BASE}/api/health`, { cache: "no-store", signal: AbortSignal.timeout(15000) });
      clearTimeout(slowTimer);
      if (res.ok) {
        setServiceState("online", "Service online");
        return true;
      }
      if ([502, 503, 504].includes(res.status) && retriesLeft > 0) {
        setServiceState("waking", "Waking service…");
        setTimeout(() => checkServiceHealth(retriesLeft - 1), 6000);
        return false;
      }
      setServiceState("offline", "Service unavailable");
      return false;
    } catch {
      clearTimeout(slowTimer);
      if (retriesLeft > 0) {
        setServiceState("waking", "Waking service…");
        setTimeout(() => checkServiceHealth(retriesLeft - 1), 6000);
      } else {
        setServiceState("offline", "Connection error");
      }
      return false;
    }
  }

  // Navigation Tabs
  function switchTab(name) {
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      const active = btn.dataset.tab === name;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", String(active));
    });
    $("view-investigate").hidden = name !== "investigate";
    $("view-investigate").classList.toggle("active", name === "investigate");
    $("view-reviewer").hidden = name !== "reviewer";
    $("view-reviewer").classList.toggle("active", name === "reviewer");
  }

  function switchSubtab(name) {
    document.querySelectorAll(".subtab").forEach((btn) => {
      const active = btn.dataset.subtab === name;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    ["overview", "sources", "report", "trace"].forEach((key) => {
      const panel = $(`subtab-${key}`);
      if (panel) {
        panel.hidden = key !== name;
        panel.classList.toggle("active", key === name);
      }
    });
  }

  // Progress State
  function startProgress() {
    const start = Date.now();
    $("loading-elapsed").textContent = "0s";
    const steps = Array.from(document.querySelectorAll(".progress-step"));
    steps.forEach((s, i) => {
      s.classList.toggle("active", i === 0);
      s.classList.remove("done");
    });

    elapsedTimer = setInterval(() => {
      const sec = Math.floor((Date.now() - start) / 1000);
      $("loading-elapsed").textContent = `${sec}s`;
      if (sec === 12) $("cold-start-banner").hidden = false;
    }, 1000);

    let idx = 0;
    stageTimer = setInterval(() => {
      if (idx < steps.length - 1) {
        steps[idx].classList.remove("active");
        steps[idx].classList.add("done");
        idx += 1;
        steps[idx].classList.add("active");
      }
    }, 4500);
  }

  function stopProgress() {
    clearInterval(elapsedTimer);
    clearInterval(stageTimer);
    elapsedTimer = null;
    stageTimer = null;
    if ($("service-status").dataset.state === "online") {
      $("cold-start-banner").hidden = true;
    }
  }

  // Session History (real results only, stored locally)
  function readHistory() {
    try {
      const parsed = JSON.parse(localStorage.getItem(HISTORY_KEY) || "[]");
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }

  function saveHistoryItem(data, elapsedSec) {
    const items = readHistory().filter((item) => item.claim !== data.claim);
    items.unshift({
      claim: data.claim,
      assessment: data.assessment || "INCONCLUSIVE",
      confidence: typeof data.confidence === "number" ? data.confidence : 0,
      sourcesCount: Array.isArray(data.search_results) ? data.search_results.length : 0,
      elapsedSec,
      savedAt: new Date().toISOString(),
      payload: data,
    });
    try {
      localStorage.setItem(HISTORY_KEY, JSON.stringify(items.slice(0, MAX_HISTORY)));
    } catch {
      // Ignore storage quota issues.
    }
    renderHistory();
  }

  function renderHistory() {
    const container = $("session-history");
    const clearBtn = $("clear-history-btn");
    const items = readHistory();
    container.replaceChildren();
    clearBtn.hidden = items.length === 0;

    if (items.length === 0) {
      const note = document.createElement("p");
      note.className = "muted-note";
      note.textContent = "Verified claims from this browser session will appear here for quick recall.";
      container.appendChild(note);
      return;
    }

    items.forEach((item) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "history-item";
      const claimEl = document.createElement("span");
      claimEl.className = "history-claim";
      claimEl.textContent = item.claim;
      const meta = document.createElement("span");
      meta.className = "history-meta";
      const pct = Math.round((item.confidence || 0) * 100);
      meta.textContent = `${item.assessment} · ${pct}% · ${item.sourcesCount} src`;
      btn.append(claimEl, meta);
      btn.addEventListener("click", () => {
        $("claim-input").value = item.claim;
        updateCharCounter();
        renderResult(item.payload, item.elapsedSec);
        switchTab("investigate");
      });
      container.appendChild(btn);
    });
  }

  // Source Card Builder (safe DOM, zero innerHTML injection)
  function createSourceCard(source) {
    const url = safeUrl(source?.source);
    if (!url) return null;
    const card = document.createElement("a");
    card.className = "source-card";
    card.href = url.href;
    card.target = "_blank";
    card.rel = "noopener noreferrer";

    const domain = document.createElement("span");
    domain.className = "source-domain";
    const host = document.createElement("span");
    host.textContent = url.hostname.replace(/^www\./, "");
    const arrow = document.createElement("span");
    arrow.setAttribute("aria-hidden", "true");
    arrow.textContent = "↗";
    domain.append(host, arrow);

    const title = document.createElement("span");
    title.className = "source-title";
    title.textContent = source.title || url.hostname;

    const snippet = document.createElement("span");
    snippet.className = "source-snippet";
    snippet.textContent = source.content || "Retrieved evidence source.";

    card.append(domain, title, snippet);
    return card;
  }

  // Render Verification Result
  function renderResult(data, elapsedSec = null) {
    lastResult = data;
    $("empty-state").hidden = true;
    $("result-container").hidden = false;

    const assessment = (data.assessment || "INCONCLUSIVE").toUpperCase();
    const isSupported = assessment === "SUPPORTED";
    const isContra = assessment === "CONTRADICTING" || assessment === "UNSUPPORTED" || assessment === "FALSE";

    $("verdict-card").dataset.verdict = assessment;
    const assessEl = $("res-assessment");
    assessEl.textContent = assessment.replace(/_/g, " ");
    assessEl.className = `verdict-badge ${isSupported ? "supported" : isContra ? "contradicting" : "inconclusive"}`;

    $("res-decision").textContent = (data.decision || "REVIEW_ONLY").replace(/_/g, " ");
    $("res-subject").textContent = data.subject || "General";
    $("res-claim").textContent = data.claim || "";
    $("res-reason").textContent = data.decision_reason || "Processed by verification agents.";
    $("res-claim-id").textContent = data.claim_id ? `ID ${String(data.claim_id).slice(0, 8)}` : "";

    const rawConf = typeof data.confidence === "number" ? Math.max(0, Math.min(1, data.confidence)) : 0;
    const pct = Math.round(rawConf * 100);
    $("res-confidence").textContent = `${pct}%`;
    const fill = $("gauge-fill");
    fill.style.strokeDasharray = String(GAUGE_CIRCUMFERENCE);
    fill.style.strokeDashoffset = String(GAUGE_CIRCUMFERENCE * (1 - rawConf));
    fill.style.stroke = isSupported ? "#16a34a" : isContra ? "#dc2626" : "#d97706";

    const sources = Array.isArray(data.search_results) ? data.search_results : [];
    const validCards = sources.map(createSourceCard).filter(Boolean);
    $("res-source-count").textContent = `${validCards.length} source${validCards.length === 1 ? "" : "s"}`;
    $("sources-tab-count").textContent = String(validCards.length);
    $("res-duration").textContent = elapsedSec !== null ? `${elapsedSec.toFixed(1)}s` : "Cached session";

    const sourcesEl = $("res-sources");
    const previewEl = $("res-sources-preview");
    sourcesEl.replaceChildren();
    previewEl.replaceChildren();
    if (validCards.length === 0) {
      const msg = document.createElement("p");
      msg.className = "muted-note";
      msg.textContent = "No verifiable external source links were returned.";
      sourcesEl.appendChild(msg);
      previewEl.appendChild(msg.cloneNode(true));
    } else {
      validCards.forEach((card) => sourcesEl.appendChild(card));
      sources.slice(0, 2).map(createSourceCard).filter(Boolean).forEach((card) => previewEl.appendChild(card));
    }

    // Missing Information
    const missingEl = $("res-missing");
    missingEl.replaceChildren();
    const missing = Array.isArray(data.missing_information) ? data.missing_information : [];
    if (missing.length === 0) {
      const li = document.createElement("li");
      li.textContent = "No critical gaps flagged by the evaluator.";
      missingEl.appendChild(li);
    } else {
      missing.forEach((item) => {
        const li = document.createElement("li");
        li.textContent = String(item);
        missingEl.appendChild(li);
      });
    }

    // Database Matches & Contradictions
    const contraEl = $("res-contradictions");
    contraEl.replaceChildren();
    const contradictions = Array.isArray(data.contradictions) ? data.contradictions : [];
    const matches = Array.isArray(data.database_matches) ? data.database_matches : [];
    if (contradictions.length === 0 && matches.length === 0) {
      const note = document.createElement("p");
      note.className = "muted-note";
      note.textContent = "No matching or contradicting records found in the verified archive.";
      contraEl.appendChild(note);
    } else {
      contradictions.forEach((c) => {
        const div = document.createElement("div");
        div.className = "mini-item";
        div.textContent = `Contradiction: ${c.claim || c.reason || JSON.stringify(c)}`;
        contraEl.appendChild(div);
      });
      matches.forEach((m) => {
        const div = document.createElement("div");
        div.className = "mini-item";
        div.textContent = `Archive match: ${m.claim || m.subject || JSON.stringify(m)}`;
        contraEl.appendChild(div);
      });
    }

    // Report
    $("res-report").textContent = data.verification_report || "No detailed report returned.";

    // Execution History / Trace
    const traceEl = $("res-history");
    traceEl.replaceChildren();
    const history = Array.isArray(data.history) ? data.history : [];
    if (history.length === 0) {
      const li = document.createElement("li");
      li.className = "muted-note";
      li.textContent = "No agent trace entries returned.";
      traceEl.appendChild(li);
    } else {
      history.forEach((entry) => {
        const li = document.createElement("li");
        li.className = "trace-item";
        const agent = document.createElement("span");
        agent.className = "trace-agent";
        agent.textContent = entry.agent || entry.stage || "agent";
        const detail = document.createElement("span");
        detail.textContent = entry.details || entry.message || entry.status || JSON.stringify(entry);
        li.append(agent, detail);
        traceEl.appendChild(li);
      });
    }

    switchSubtab("overview");
  }

  // Submit Claim
  async function submitClaim(event) {
    if (event) event.preventDefault();
    const claim = $("claim-input").value.trim();
    if (!claim) {
      $("claim-error-text").textContent = "Enter a factual claim to verify.";
      $("claim-error").hidden = false;
      $("claim-input").focus();
      return;
    }

    lastClaimAttempt = claim;
    const verifyBtn = $("verify-btn");
    const errorEl = $("claim-error");
    errorEl.hidden = true;
    verifyBtn.disabled = true;
    $("verify-btn-label").textContent = "Verifying…";
    $("empty-state").hidden = true;
    $("result-container").hidden = true;
    $("loading-panel").hidden = false;
    startProgress();
    const t0 = performance.now();

    try {
      const response = await fetch(`${API_BASE}/api/verify`, {
        method: "POST",
        headers: { ...reviewerHeaders(), "Content-Type": "application/json" },
        body: JSON.stringify({ claim, archive: $("archive-claim").checked }),
        signal: AbortSignal.timeout(120000),
      });

      const contentType = response.headers.get("content-type") || "";
      const payload = contentType.includes("application/json") ? await response.json() : null;

      if (!response.ok) {
        const detail =
          response.status === 429
            ? "Rate limit reached (20 checks/min). Please wait a moment and retry."
            : payload?.detail || `Verification failed (HTTP ${response.status}).`;
        throw new Error(detail);
      }

      const elapsedSec = (performance.now() - t0) / 1000;
      setServiceState("online", "Service online");
      renderResult(payload, elapsedSec);
      saveHistoryItem(payload, elapsedSec);
      showToast("Verification complete.", "success");
    } catch (err) {
      $("loading-panel").hidden = true;
      if (!lastResult) $("empty-state").hidden = false;
      const msg =
        err?.name === "TimeoutError"
          ? "The request timed out while waiting for evidence providers. Please retry."
          : err?.message || "Could not complete claim verification.";
      $("claim-error-text").textContent = msg;
      errorEl.hidden = false;
      showToast(msg, "error");
    } finally {
      stopProgress();
      $("loading-panel").hidden = true;
      verifyBtn.disabled = false;
      $("verify-btn-label").textContent = "Verify Claim";
    }
  }

  // Reviewer Desk Functions
  async function loadDiagnostics() {
    try {
      const res = await fetch(`${API_BASE}/api/diagnostics`, { headers: reviewerHeaders() });
      if (!res.ok) return;
      const d = await res.json();
      $("diag-success-rate").textContent = d.success_rate ?? "Unavailable";
      $("diag-total-calls").textContent = String(d.total_calls ?? 0);
      $("diag-fallbacks").textContent = `${d.retries_attempted ?? 0} / ${d.fallback_activations ?? 0}`;
    } catch {
      // Ignore diagnostics failure.
    }
  }

  function renderGroundTruthTable(records) {
    const tbody = $("gt-table-body");
    tbody.replaceChildren();
    if (records.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 4;
      td.className = "table-empty";
      td.textContent = "No matching records found.";
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }

    records.slice().reverse().forEach((r) => {
      const tr = document.createElement("tr");
      const idCell = document.createElement("td");
      idCell.textContent = String(r.id);
      const subjCell = document.createElement("td");
      subjCell.textContent = r.subject || "General";
      const claimCell = document.createElement("td");
      claimCell.textContent = r.claim || "";
      const statusCell = document.createElement("td");
      const badge = document.createElement("span");
      badge.className = "status-supported";
      badge.textContent = r.verification_status || "VERIFIED";
      statusCell.appendChild(badge);
      tr.append(idCell, subjCell, claimCell, statusCell);
      tbody.appendChild(tr);
    });
  }

  async function loadGroundTruth() {
    try {
      const res = await fetch(`${API_BASE}/api/ground-truth`, { headers: reviewerHeaders() });
      if (!res.ok) throw new Error(res.status === 401 ? "Invalid reviewer token." : "Reviewer access unavailable.");
      const records = await res.json();
      cachedGroundTruth = Array.isArray(records) ? records : [];
      $("gt-count").textContent = String(cachedGroundTruth.length);
      filterGroundTruth();
    } catch (err) {
      const tbody = $("gt-table-body");
      tbody.replaceChildren();
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 4;
      td.className = "table-empty";
      td.textContent = err.message;
      tr.appendChild(td);
      tbody.appendChild(tr);
    }
  }

  function filterGroundTruth() {
    const q = ($("gt-search").value || "").trim().toLowerCase();
    if (!q) {
      renderGroundTruthTable(cachedGroundTruth);
      return;
    }
    const filtered = cachedGroundTruth.filter((r) =>
      `${r.id} ${r.subject || ""} ${r.claim || ""} ${r.verification_status || ""}`.toLowerCase().includes(q)
    );
    renderGroundTruthTable(filtered);
  }

  async function loadFlaggedClaims() {
    const listEl = $("flagged-list");
    listEl.replaceChildren();
    try {
      const res = await fetch(`${API_BASE}/api/flagged`, { headers: reviewerHeaders() });
      if (!res.ok) throw new Error(res.status === 401 ? "Invalid reviewer token." : "Reviewer access unavailable.");
      const items = await res.json();
      const pending = Array.isArray(items) ? items.filter((i) => i.status === "PENDING_REVIEW") : [];

      if (pending.length === 0) {
        const note = document.createElement("p");
        note.className = "muted-note";
        note.textContent = "No pending conflicts in the review queue.";
        listEl.appendChild(note);
        return;
      }

      pending.forEach((item) => {
        const card = document.createElement("div");
        card.className = "flagged-card";

        const p1 = document.createElement("p");
        p1.innerHTML = "";
        const b1 = document.createElement("strong");
        b1.textContent = `Flagged #${item.id}: `;
        p1.append(b1, document.createTextNode(item.claim || ""));

        const p2 = document.createElement("p");
        const b2 = document.createElement("strong");
        b2.textContent = "Contradicts: ";
        p2.append(b2, document.createTextNode(item.contradicting_ground_truth_claim || "Existing record"));

        const p3 = document.createElement("p");
        const b3 = document.createElement("strong");
        b3.textContent = "Assessment: ";
        p3.append(b3, document.createTextNode(item.alpha_assessment || "FLAGGED"));

        const actions = document.createElement("div");
        actions.className = "flagged-actions";

        const select = document.createElement("select");
        [
          ["OVERWRITE_GROUND_TRUTH", "Overwrite ground truth"],
          ["KEEP_ORIGINAL", "Keep original record"],
          ["DISCARD", "Discard flagged claim"],
        ].forEach(([val, text]) => {
          const opt = document.createElement("option");
          opt.value = val;
          opt.textContent = text;
          select.appendChild(opt);
        });

        const notes = document.createElement("input");
        notes.type = "text";
        notes.placeholder = "Reviewer justification…";

        const submit = document.createElement("button");
        submit.type = "button";
        submit.className = "btn btn-small btn-primary";
        submit.textContent = "Resolve";
        submit.addEventListener("click", () => resolveConflict(item.id, select.value, notes.value, submit));

        actions.append(select, notes, submit);
        card.append(p1, p2, p3, actions);
        listEl.appendChild(card);
      });
    } catch (err) {
      const note = document.createElement("p");
      note.className = "muted-note";
      note.textContent = err.message;
      listEl.appendChild(note);
    }
  }

  async function resolveConflict(flagId, action, notes, button) {
    button.disabled = true;
    try {
      const res = await fetch(`${API_BASE}/api/flagged/${flagId}/resolve`, {
        method: "POST",
        headers: { ...reviewerHeaders(), "Content-Type": "application/json" },
        body: JSON.stringify({ action, notes }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || "Resolution failed.");
      }
      showToast(`Conflict #${flagId} resolved (${action}).`, "success");
      loadFlaggedClaims();
      loadGroundTruth();
    } catch (err) {
      showToast(err.message, "error");
      button.disabled = false;
    }
  }

  function updateCharCounter() {
    const len = ($("claim-input").value || "").length;
    $("char-counter").textContent = `${len} / 4000`;
  }

  // Event Wiring
  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".nav-tab, [data-tab-trigger]").forEach((el) => {
      el.addEventListener("click", (e) => {
        if (el.tagName === "A") e.preventDefault();
        switchTab(el.dataset.tab || el.dataset.tabTrigger);
      });
    });

    document.querySelectorAll(".subtab").forEach((btn) => {
      btn.addEventListener("click", () => switchSubtab(btn.dataset.subtab));
    });

    document.querySelectorAll("[data-jump-subtab]").forEach((btn) => {
      btn.addEventListener("click", () => switchSubtab(btn.dataset.jumpSubtab));
    });

    document.querySelectorAll(".example-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        $("claim-input").value = chip.dataset.claim;
        updateCharCounter();
        $("claim-input").focus();
      });
    });

    $("claim-form").addEventListener("submit", submitClaim);
    $("claim-input").addEventListener("input", updateCharCounter);
    $("claim-input").addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") submitClaim();
    });

    $("clear-btn").addEventListener("click", () => {
      $("claim-input").value = "";
      $("claim-error").hidden = true;
      updateCharCounter();
      $("claim-input").focus();
    });

    $("retry-btn").addEventListener("click", () => {
      if (lastClaimAttempt) $("claim-input").value = lastClaimAttempt;
      submitClaim();
    });

    $("copy-report-btn").addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText($("res-report").textContent || "");
        showToast("Report copied to clipboard.", "success");
      } catch {
        showToast("Could not copy report.", "error");
      }
    });

    $("archive-claim").addEventListener("change", () => {
      $("archive-badge").hidden = !$("archive-claim").checked;
    });

    $("clear-history-btn").addEventListener("click", () => {
      localStorage.removeItem(HISTORY_KEY);
      renderHistory();
      showToast("Session history cleared.");
    });

    $("load-all-reviewer-btn").addEventListener("click", () => {
      if (!($("reviewer-token").value || "").trim()) {
        showToast("Enter your reviewer token first.", "error");
        $("reviewer-token").focus();
        return;
      }
      loadDiagnostics();
      loadFlaggedClaims();
      loadGroundTruth();
    });

    $("refresh-flagged-btn").addEventListener("click", loadFlaggedClaims);
    $("refresh-gt-btn").addEventListener("click", loadGroundTruth);
    $("gt-search").addEventListener("input", filterGroundTruth);

    $("theme-toggle").addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      if (next === "dark") document.documentElement.dataset.theme = "dark";
      else delete document.documentElement.dataset.theme;
      try { localStorage.setItem("sentinels_theme", next); } catch { /* ignore */ }
    });

    renderHistory();
    updateCharCounter();
    checkServiceHealth();
  });
})();
