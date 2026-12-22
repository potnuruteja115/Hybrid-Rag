"use strict";
const $ = (id) => document.getElementById(id);
const escapeHTML = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
let config = {},
  current = "",
  watch = 0;
function error(message = "") {
  $("error").hidden = !message;
  $("error").textContent = message;
  if (message) $("error").scrollIntoView({ block: "nearest" });
}
async function send(url, body = null, authorization = false) {
  const headers = {};
  if (authorization)
    headers.Authorization = "Bearer " + (config.live ? $("key").value : $("team").value);
  if (body) headers["Content-Type"] = "application/json";
  const r = await fetch(url, {
    headers,
    method: body ? "POST" : "GET",
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    const d = await r.json().catch(() => ({}));
    throw Error(d.detail || "Request failed (" + r.status + ")");
  }
  return r;
}
async function api(...args) {
  return (await send(...args)).json();
}
function bind(form, fn) {
  $(form).onsubmit = async (e) => {
    e.preventDefault();
    error();
    const btn = e.target.querySelector("button[type=submit]");
    btn.disabled = true;
    try {
      await fn();
    } catch (ex) {
      error(ex.message);
    } finally {
      btn.disabled = false;
    }
  };
}
for (const row of document.querySelectorAll(".choices")) {
  row.onclick = (e) => {
    if (e.target.tagName === "BUTTON") {
      $(row.dataset.target).value = e.target.textContent;
      $(row.dataset.target).focus();
    }
  };
}
function sources(evidence) {
  return evidence
    .map((h, i) => {
      const link = h.url || "/sources/" + h.id;
      return (
        '<div class="quote">' +
        escapeHTML(h.quote) +
        '</div><a target="_blank" rel="noopener noreferrer" href="' +
        escapeHTML(link) +
        '">[' +
        (i + 1) +
        "] " +
        escapeHTML(h.title) +
        "</a> <small>" +
        escapeHTML(h.source || "") +
        "</small>"
      );
    })
    .join("");
}
function counts(data) {
  $("documents").textContent = data.documents;
  $("chunks").textContent = data.chunks;
}
bind("askForm", async () => {
  $("answer").innerHTML = "<h2>Searching documents…</h2>";
  $("matches").textContent = "";
  try {
    const data = await api("/rag/ask", {
      question: $("question").value,
      mode: $("mode").value,
      model_assist: $("ragModel").checked,
    });
    counts(data);
    $("answer").innerHTML =
      '<div class="line"><h2>' +
      (data.refused ? "Insufficient evidence" : "Answer and citations") +
      "</h2><small>" +
      escapeHTML(data.method) +
      "</small></div>" +
      (data.refused ? "<p>" + escapeHTML(data.answer) + "</p>" : sources(data.claims)) +
      '<p class="hint">' +
      (data.refused
        ? "A nearest match may still be unrelated. Try a more specific question."
        : "Every quote is checked against the indexed text. Review the source for context.") +
      "</p>";
    $("matches").innerHTML =
      data.matches
        .map(
          (r, i) =>
            '<div class="match"><strong><a target="_blank" rel="noopener" href="/sources/' +
            r.id +
            '">' +
            (i + 1) +
            ". " +
            escapeHTML(r.title) +
            "</a></strong><small>" +
            escapeHTML(r.section) +
            " · BM25 " +
            (r.keyword_rank || "—") +
            " · Dense " +
            (r.dense_rank || "—") +
            "</small><small>" +
            escapeHTML(r.source) +
            "</small></div>",
        )
        .join("") || '<p class="hint">No matching passages.</p>';
  } catch (e) {
    $("answer").innerHTML = "<h2>Search stopped</h2>";
    throw e;
  }
});
$("reindex").onclick = async () => {
  $("reindex").disabled = true;
  $("indexNote").textContent = "Updating…";
  try {
    counts(await api("/rag/reindex", {}));
    $("indexNote").textContent = "Updated. Run a new search.";
  } catch (e) {
    $("indexNote").textContent = e.message;
  } finally {
    $("reindex").disabled = false;
  }
};
async function init() {
  config = await api("/info");
  counts(config);
  $("environment").textContent = config.live ? "Live providers" : "Local demo";
  document.querySelectorAll(".live").forEach((el) => (el.hidden = !config.live));

}
init().catch((e) => error(e.message));
