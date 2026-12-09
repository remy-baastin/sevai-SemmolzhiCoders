/* The masking stage: full on-device record -> minimal wire payload.
 *
 * Enforced by construction, not by judgement. The SLM extracts everything;
 * this stage (a) verifies what is verifiable, (b) derives non-identifying
 * attributes from identifying ones (DOB -> age, address -> state), and
 * (c) lets ONLY the closed attribute whitelist through. A model can forget
 * to mask something; a whitelist cannot -- and the server refuses identifier
 * keys anyway, as the last wall.
 */

import * as V from "./validators.js";

const GENDERS = ["male", "female", "transgender"];
const CASTES = ["general", "obc", "sc", "st", "pvtg", "dnt"];
const EDU_LEVELS = ["below_10th", "class_10th", "class_12th", "diploma",
                    "undergraduate", "postgraduate", "doctorate"];

export function minimize(record) {
  const attributes = {};
  const provenance = {};
  const withheld = [];   // {what, shown, note}
  const verification = [];
  const doc = record.document_type || "unknown_document";

  // --- name: identifier, never derived from, never sent
  if (record.name) withheld.push({ what: "Name", shown: record.name,
    note: "identifier — never sent" });

  // --- DOB / year of birth -> age
  let dob = null;
  if (record.dob) {
    const m = String(record.dob).match(/(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{4})/);
    if (m) dob = { day: +m[1], month: +m[2], year: +m[3], approx: false };
  }
  if (!dob && record.year_of_birth) {
    dob = { year: +record.year_of_birth, approx: true };
  }
  if (dob && dob.year > 1900 && dob.year <= new Date().getFullYear()) {
    const age = V.ageFromDOB(dob);
    if (age >= 0 && age <= 120) {
      attributes.age = age;
      provenance.age = { document: doc,
        method: dob.approx ? "derived_from_year_of_birth" : "derived_from_dob" };
      withheld.push({ what: "Date of birth", shown: record.dob || String(record.year_of_birth),
        note: "identifier — only derived age is sent" });
    }
  }

  // --- gender: enum-coerced (tolerant of case/whitespace, strict on meaning)
  const g = String(record.gender || "").trim().toLowerCase();
  if (GENDERS.includes(g)) {
    attributes.gender = g;
    provenance.gender = { document: doc, method: "slm_extracted" };
  }

  // --- id_number: verify if it claims to be an Aadhaar, then withhold
  if (record.id_number) {
    const digits = String(record.id_number).replace(/\D/g, "");
    let note = "identifier — never sent";
    if (digits.length === 12) {
      const ok = V.verhoeffValid(digits);
      verification.push({ check: "Aadhaar Verhoeff checksum", passed: ok });
      note = ok ? "Verhoeff-valid — confirms document type; never sent"
                : "12 digits but FAILS checksum — likely OCR misread; never sent";
    }
    withheld.push({ what: "Document number",
      shown: digits.length >= 4 ? "…" + digits.slice(-4) : record.id_number, note });
  }

  // --- address -> state (canonicalised; pincode corroborates)
  let state = null;
  const claimed = record.state ? V.findStates(String(record.state)) : [];
  if (claimed.length) state = claimed[0].state;
  if (!state && record.address_text) {
    const hits = V.findStates(String(record.address_text));
    if (hits.length) state = hits[0].state;
  }
  const pin = String(record.pincode || "").match(/^\d{6}$/) ? record.pincode : null;
  if (pin) {
    const pinState = V.stateFromPincode(pin);
    if (!state && pinState) state = pinState;
    if (state && pinState) verification.push({
      check: `pincode ${pin} agrees with state`, passed: pinState === state });
  }
  if (state) {
    attributes.state = state;
    provenance.state = { document: doc, method: "address/pincode, gazetteer-canonicalised" };
  }
  if (record.address_text) withheld.push({ what: "Address", shown: record.address_text,
    note: "identifier — only the state is sent" });

  // --- education
  const edu = record.education || {};
  if (EDU_LEVELS.includes(edu.level)) {
    attributes.education_level = edu.level;
    provenance.education_level = { document: doc, method: "slm_extracted" };
    const boardStates = V.findStates(String(edu.board_or_university || ""));
    if (boardStates.length) {
      attributes.education_state = boardStates[0].state;
      provenance.education_state = { document: doc, method: "board name" };
    }
  }

  // --- income, caste (whitelisted attributes when present and valid)
  const income = Number(record.annual_income_rupees);
  if (Number.isFinite(income) && income > 0 && income < 1e10) {
    attributes.annual_income = Math.round(income);
    provenance.annual_income = { document: doc, method: "slm_extracted" };
  }
  const caste = String(record.caste_category || "").trim().toLowerCase();
  if (CASTES.includes(caste)) {
    attributes.caste_category = caste;
    provenance.caste_category = { document: doc, method: "slm_extracted" };
  }

  // --- relations: kept local, shown, not sent
  const relations = (edu.subjects || []).filter(s => s && s.name && s.marks <= 100);

  return {
    payload: { attributes, provenance, documents_held: [doc] },
    withheld, verification, relations,
    examResult: edu.result || null,
  };
}
