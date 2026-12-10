// one random id per browser: the server keeps a separate, expiring memory per id
const SEVAI_SID = (() => {
  let id = localStorage.getItem("sevai_session");
  if (!id) { id = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2) + Date.now()).replace(/[^A-Za-z0-9_-]/g, ""); localStorage.setItem("sevai_session", id); }
  return id;
})();
const sfetch = (url, opts = {}) => fetch(url, { ...opts, headers: { ...(opts.headers || {}), "X-Session-Id": SEVAI_SID } });

/* Orchestration: image -> OCR -> SLM extraction (everything) -> masking
 * (derive + whitelist) -> minimal payload -> server.
 *
 * All three stages run in this tab. The image, the OCR text, and the full
 * extracted record never leave the device; stage 3's whitelist is the only
 * path to the network, and the server re-rejects identifier keys anyway.
 */

import * as V from "./validators.js";
import { minimize } from "./minimize.js";
import { webgpuAvailable, loadEngine, extractWithSLM } from "./slm.js";

const $ = (id) => document.getElementById(id);
let lastPayload = null;

function status(msg) { $("status").textContent = msg; }

// Warm the local model while the user is still picking a file, so stage 2
// starts hot. Re-warms if they switch models.
function warm() {
  if (!webgpuAvailable()) return;
  loadEngine($("model").value, (t) => {
    if (!$("preview").src) status("Preparing local model in background — " + t);
  }).then(() => { if (!$("preview").src) status("Local model ready. Choose a photo."); })
    .catch(() => {});
}
window.addEventListener("load", warm);
$("model").addEventListener("change", warm);

$("file").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  $("preview").src = URL.createObjectURL(file);
  $("processed").innerHTML = "";
  $("payload").textContent = "";
  $("serverReply").textContent = "";
  $("send").disabled = true;

  try {
    // Stage 1: OCR, on-device.
    status("Stage 1/3 — reading image on your device (nothing uploaded)…");
    const worker = await Tesseract.createWorker("eng");
    const { data } = await worker.recognize(file);
    await worker.terminate();
    const ocrText = data.text;

    // Stage 2: SLM reads the noisy text and extracts everything it can.
    // Any stage-2 failure (no WebGPU, timeout, bad JSON) degrades to the
    // pattern fallback -- the demo always produces *something*.
    let record;
    if (webgpuAvailable()) {
      try {
        const which = $("model").value;
        status(`Stage 2/3 — loading local model (${which}); first time downloads weights…`);
        const engine = await loadEngine(which, (t) => status("Stage 2/3 — " + t));
        const t0 = performance.now();
        status("Stage 2/3 — local model extracting… (streaming)");
        record = await extractWithSLM(engine, ocrText, (n) =>
          status(`Stage 2/3 — extracting… ${n} tokens, ${((performance.now() - t0) / 1000).toFixed(0)}s`));
        record._extraction = `slm_on_device (${((performance.now() - t0) / 1000).toFixed(1)}s)`;
      } catch (err) {
        status("Local model failed (" + err.message + ") — pattern fallback.");
        record = patternFallback(ocrText);
        record._extraction = "pattern_fallback (SLM failed)";
      }
    } else {
      status("WebGPU unavailable in this browser — using pattern fallback (weaker).");
      record = patternFallback(ocrText);
      record._extraction = "pattern_fallback";
    }

    // Stage 3: masking — derive, verify, whitelist.
    const { payload, withheld, verification, relations, examResult } = minimize(record);
    render(record, withheld, verification, relations, examResult, ocrText);

    lastPayload = payload;
    $("payload").textContent = JSON.stringify(payload, null, 2);
    const n = Object.keys(payload.attributes).length;
    $("send").disabled = n === 0;
    status(n ? `Done. ${n} attribute(s) ready to send — nothing sent yet.`
             : "Nothing extractable validated. Try a clearer photo.");
  } catch (err) {
    status("Error: " + err.message);
  }
});

// Kept as the no-WebGPU fallback only; no longer the primary path.
function patternFallback(text) {
  const dob = V.findDOB(text);
  const aad = V.findAadhaarNumber(text);
  const edu = V.findEducationLevel(text);
  return {
    document_type: V.inferDocType(text, !!aad).type,
    dob: dob && !dob.approx ? `${dob.value.day}/${dob.value.month}/${dob.value.year}` : null,
    year_of_birth: dob?.approx ? dob.value.year : null,
    gender: V.findGender(text)?.value || null,
    id_number: aad?.value || null,
    address_text: null,
    state: V.findStates(text)[0]?.state || null,
    pincode: V.findPincode(text)?.value || null,
    education: edu ? { level: edu.value, subjects: [] } : null,
  };
}

function render(record, withheld, verification, relations, examResult, ocrText) {
  const sentKeys = new Set(Object.keys(lastPayloadSafe()));
  const rows = Object.entries(flatten(record))
    .filter(([k, v]) => v !== null && v !== "" && k !== "_extraction")
    .map(([k, v]) =>
      `<tr><td><b>${esc(k)}</b></td><td>${esc(v)}</td></tr>`).join("");
  const keep = withheld.map(w =>
    `<li><b>${w.what}</b> <code>${esc(w.shown)}</code> — ${w.note}</li>`).join("");
  const checks = verification.map(c =>
    `<li>${c.passed ? "✅" : "❌"} ${esc(c.check)}</li>`).join("");
  const relRows = relations.map(r =>
    `<tr><td>${esc(r.name)}</td><td>${r.marks}</td></tr>`).join("");

  $("processed").innerHTML = `
    <p>Extraction: <b>${record._extraction}</b> · detected type: <b>${esc(record.document_type || "?")}</b></p>
    <h4>Full record (this device only)</h4>
    <table>${rows}</table>
    ${checks ? `<h4>Verification</h4><ul>${checks}</ul>` : ""}
    ${relRows ? `<h4>Relations preserved (on-device)</h4>
       <table><tr><th>subject</th><th>marks</th></tr>${relRows}</table>
       ${examResult ? `<p>Result: <b>${esc(examResult)}</b></p>` : ""}` : ""}
    <h4>Masked — found but NEVER sent</h4><ul class="withheld">${keep}</ul>
    <details><summary>Raw OCR text (stays on device)</summary><pre>${esc(ocrText)}</pre></details>`;
}

function lastPayloadSafe() { return lastPayload?.attributes || {}; }

function flatten(obj, prefix = "") {
  const out = {};
  for (const [k, v] of Object.entries(obj || {})) {
    if (v && typeof v === "object" && !Array.isArray(v)) Object.assign(out, flatten(v, prefix + k + "."));
    else if (Array.isArray(v)) out[prefix + k] = v.length ? JSON.stringify(v).slice(0, 120) : null;
    else out[prefix + k] = v;
  }
  return out;
}

$("send").addEventListener("click", async () => {
  $("serverReply").textContent = "sending…";
  const res = await sfetch("/api/profile/attributes", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(lastPayload),
  });
  const body = await res.json();
  $("serverReply").textContent = `HTTP ${res.status}\n\n` + JSON.stringify(body, null, 2);
});

function esc(s) {
  return String(s).replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
}
