/* In-browser SLM extraction (WebLLM / WebGPU).
 *
 * Role flip after real-world testing: the model reads, validators verify.
 * The SLM sees the raw OCR text and extracts EVERYTHING it can into one
 * fixed schema -- including identifiers. That full record never leaves the
 * device; the masking stage (minimize.js) decides what crosses the wire.
 *
 * The model runs fully client-side: weights are downloaded once from the
 * WebLLM CDN and cached by the browser; inference happens on the user's GPU.
 */

const MODELS = {
  fast: "Qwen2.5-0.5B-Instruct-q4f16_1-MLC",     // ~350 MB
  better: "Qwen2.5-1.5B-Instruct-q4f16_1-MLC",   // ~950 MB
};

let enginePromise = null;
let activeModel = null;

export function webgpuAvailable() {
  return !!navigator.gpu;
}

export async function loadEngine(which, onProgress) {
  const model = MODELS[which] || MODELS.fast;
  if (enginePromise && activeModel === model) return enginePromise;
  activeModel = model;
  enginePromise = (async () => {
    const webllm = await import("https://esm.run/@mlc-ai/web-llm");
    return webllm.CreateMLCEngine(model, {
      initProgressCallback: (p) => onProgress?.(p.text || ""),
    });
  })();
  return enginePromise;
}

// One schema for every document type: the SLM is never told what kind of
// document it is looking at -- it answers the same questions regardless.
const EXTRACTION_PROMPT = `You read OCR text from a photo of an Indian document (any kind: Aadhaar, marksheet, income/caste certificate, ration card, anything else). OCR text is noisy: words may be misspelled or split. Extract what is actually present.

Return ONLY a JSON object with exactly these keys (null when not present):
{
 "document_type": "aadhaar|marksheet|income_certificate|caste_certificate|ration_card|voter_id|pan|driving_licence|other",
 "name": "person's full name",
 "dob": "DD/MM/YYYY",
 "year_of_birth": 1990,
 "gender": "male|female|transgender",
 "id_number": "the document's own number, digits/letters as printed",
 "address_text": "full address as printed",
 "state": "Indian state/UT name if visible anywhere",
 "pincode": "6 digits",
 "education": {"level": "class_10th|class_12th|diploma|undergraduate|postgraduate|doctorate",
               "board_or_university": "...", "year": 2022,
               "subjects": [{"name": "...", "marks": 92}], "result": "PASS|FAIL"},
 "annual_income_rupees": 120000,
 "caste_category": "general|obc|sc|st|pvtg|dnt",
 "occupation": "...",
 "other_facts": ["any other clearly stated facts"]
}

Rules: never guess a value that is not in the text; misread digits are worse than null; copy numbers exactly as printed.`;

// OCR text beyond this adds noise, not signal, and slows a small model.
const MAX_OCR_CHARS = 5000;
const MAX_TOKENS = 700;
const TIMEOUT_MS = 90_000;

export async function extractWithSLM(engine, ocrText, onToken) {
  // Streaming, with three ways out: the JSON object closes (we stop the
  // model ourselves), the token cap hits, or the watchdog fires. A frozen
  // "extracting…" with no exit is a demo-killer; this cannot hang.
  const chunks = await engine.chat.completions.create({
    messages: [
      { role: "system", content: EXTRACTION_PROMPT },
      { role: "user", content: "OCR TEXT:\n" + ocrText.slice(0, MAX_OCR_CHARS) },
    ],
    temperature: 0,
    max_tokens: MAX_TOKENS,
    stream: true,
  });

  let text = "", depth = 0, started = false, tokens = 0;
  const watchdog = setTimeout(() => engine.interruptGenerate(), TIMEOUT_MS);
  try {
    for await (const chunk of chunks) {
      const piece = chunk.choices[0]?.delta?.content || "";
      text += piece;
      tokens += 1;
      if (tokens % 10 === 0) onToken?.(tokens);
      for (const ch of piece) {
        if (ch === "{") { depth += 1; started = true; }
        else if (ch === "}") depth -= 1;
      }
      if (started && depth <= 0) {   // complete JSON object -- stop the model
        engine.interruptGenerate();
        break;
      }
    }
  } finally {
    clearTimeout(watchdog);
  }

  const match = text.match(/\{[\s\S]*\}/);
  if (!match) throw new Error("model produced no JSON (got: " + text.slice(0, 80) + "…)");
  return JSON.parse(match[0]);
}
