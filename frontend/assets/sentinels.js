document.getElementById("claim-form").addEventListener("submit", event => {
      event.preventDefault();
      submitClaim();
    });

    async function submitClaim() {
      const claimInput = document.getElementById("claim-input");
      const claim = claimInput.value.trim();
      if (!claim) {
        alert("Please enter a claim string.");
        return;
      }

      const verifyBtn = document.getElementById("verify-btn");
      const loading = document.getElementById("loading-indicator");
      const resultContainer = document.getElementById("result-container");

      const error = document.getElementById("claim-error");
      error.hidden = true;
      verifyBtn.disabled = true;
      loading.style.display = "inline";
      resultContainer.style.display = "none";

      try {
        const response = await fetch("/api/verify", {
          method: "POST",
          headers: { ...reviewerHeaders(), "Content-Type": "application/json" },
          body: JSON.stringify({ claim, archive: document.getElementById("archive-claim").checked }),
        });

        if (!response.ok) {
          const errData = await response.json();
          throw new Error(errData.detail || "Verification failed");
        }

        const data = await response.json();

        document.getElementById("res-claim").textContent = data.claim;
        document.getElementById("res-subject").textContent = data.subject || "General";

        const assessEl = document.getElementById("res-assessment");
        assessEl.textContent = data.assessment || "INCONCLUSIVE";
        assessEl.className = data.assessment === "SUPPORTED" ? "status-supported" : "status-unsupported";

        document.getElementById("res-confidence").textContent = (data.confidence * 100).toFixed(1) + "%";

        const decisionEl = document.getElementById("res-decision");
        decisionEl.textContent = data.decision || "Pending review";
        if (data.decision === "INSERT") decisionEl.className = "status-supported";
        else if (data.decision === "FLAG") decisionEl.className = "status-flag";
        else decisionEl.className = "status-unsupported";

        document.getElementById("res-reason").textContent = data.decision_reason || "Processed by agent gatekeeper.";
        document.getElementById("res-report").textContent = data.verification_report || "No report generated.";

        const sources = document.getElementById("res-sources");
        sources.replaceChildren();
        for (const source of data.search_results ?? []) {
          const item = document.createElement("li");
          let url;
          try { url = new URL(source.source); } catch { continue; }
          if (url.protocol !== "https:" && url.protocol !== "http:") continue;
          const link = document.createElement("a");
          link.href = url.href;
          link.textContent = source.title || url.hostname;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          item.appendChild(link);
          sources.appendChild(item);
        }
        if (!sources.childElementCount) sources.textContent = "No source links returned.";
        resultContainer.style.display = "block";
      } catch (err) {
        error.textContent = err.message;
        error.hidden = false;
      } finally {
        verifyBtn.disabled = false;
        loading.style.display = "none";
      }
    }

    function escapeHtml(value) {
      const span = document.createElement("span");
      span.textContent = String(value ?? "");
      return span.innerHTML;
    }

    function reviewerHeaders() {
      const value = document.getElementById("reviewer-token").value.trim();
      return value ? { "X-Reviewer-Token": value } : {};
    }

    async function loadGroundTruth() {
      const tbody = document.getElementById("gt-table-body");
      const countEl = document.getElementById("gt-count");
      try {
        const response = await fetch("/api/ground-truth", { headers: reviewerHeaders() });
        if (!response.ok) throw new Error("Reviewer access unavailable.");
        const records = await response.json();
        countEl.textContent = records.length;

        if (records.length === 0) {
          tbody.innerHTML = '<tr><td colspan="4" style="padding: 8px; text-align: center; color: #777;">No records in Ground Truth database.</td></tr>';
          return;
        }

        let html = "";
        // Show newest records first
        records.slice().reverse().forEach(r => {
          html += `
            <tr style="border-bottom: 1px solid #eee;">
              <td style="padding: 6px 10px; font-weight: bold;">${r.id}</td>
              <td style="padding: 6px 10px;">${escapeHtml(r.subject)}</td>
              <td style="padding: 6px 10px;">${escapeHtml(r.claim)}</td>
              <td style="padding: 6px 10px; font-weight: bold; color: #155724;">${escapeHtml(r.verification_status)}</td>
            </tr>
          `;
        });
        tbody.innerHTML = html;
      } catch (err) {
        tbody.innerHTML = '<tr><td colspan="4" style="padding: 8px; text-align: center; color: red;">Failed to load records.</td></tr>';
      }
    }

    async function loadFlaggedClaims() {
      const listEl = document.getElementById("flagged-list");
      try {
        const response = await fetch("/api/flagged", { headers: reviewerHeaders() });
        if (!response.ok) throw new Error("Reviewer access unavailable.");
        const items = await response.json();
        const pending = items.filter(i => i.status === "PENDING_REVIEW");

        if (pending.length === 0) {
          listEl.innerHTML = '<p style="color: #777;">No pending conflicts currently in queue.</p>';
          return;
        }

        let html = "";
        pending.forEach(item => {
          html += `
            <div class="flagged-card">
              <div><strong>Flagged Claim #${item.id}:</strong> "${escapeHtml(item.claim)}"</div>
              <div><strong>Contradicts Ground Truth Fact:</strong> "${escapeHtml(item.contradicting_ground_truth_claim || 'Existing record')}"</div>
              <div><strong>Alpha Assessment:</strong> ${escapeHtml(item.alpha_assessment)}</div>
              <div style="margin-top: 8px;">
                <label style="display:inline-block; margin-right: 6px;">Action:</label>
                <select id="action-${item.id}" style="width: auto; display:inline-block; margin-right: 8px;">
                  <option value="OVERWRITE_GROUND_TRUTH">OVERWRITE_GROUND_TRUTH (Replace old fact)</option>
                  <option value="KEEP_ORIGINAL">KEEP_ORIGINAL (Retain original fact)</option>
                  <option value="DISCARD">DISCARD (Reject flagged claim)</option>
                </select>
                <input type="text" id="notes-${item.id}" placeholder="Reviewer notes..." style="width: 250px; display:inline-block; margin-right: 8px;" />
                <button onclick="resolveConflict(${item.id})">Submit Resolution</button>
              </div>
            </div>
          `;
        });
        listEl.innerHTML = html;
      } catch (err) {
        listEl.innerHTML = '<p style="color: red;">Error loading flagged queue.</p>';
      }
    }

    async function resolveConflict(flagId) {
      const action = document.getElementById(`action-${flagId}`).value;
      const notes = document.getElementById(`notes-${flagId}`).value;

      try {
        const response = await fetch(`/api/flagged/${flagId}/resolve`, {
          method: "POST",
          headers: { ...reviewerHeaders(), "Content-Type": "application/json" },
          body: JSON.stringify({ action: action, notes: notes }),
        });
        if (!response.ok) throw new Error("Resolution failed");
        alert("Conflict successfully resolved!");
        loadFlaggedClaims();
        loadGroundTruth();
      } catch (err) {
        alert("Error resolving conflict: " + err.message);
      }
    }
