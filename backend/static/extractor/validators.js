/* Deterministic extraction & validation. Runs entirely in the browser.
 *
 * The design rule mirrored from the backend: models guess, validators decide.
 * Here nearly everything is validator-grade -- an Aadhaar number must pass
 * the Verhoeff checksum, a DOB must parse to a plausible date, a state must
 * come from the official gazetteer or the pincode prefix map. Nothing in
 * this file "recognises documents"; it answers 20 fixed questions against
 * whatever text OCR produced.
 */

// ---- Verhoeff checksum (Aadhaar's own validation algorithm) ----
const VERHOEFF_D = [
  [0,1,2,3,4,5,6,7,8,9],[1,2,3,4,0,6,7,8,9,5],[2,3,4,0,1,7,8,9,5,6],
  [3,4,0,1,2,8,9,5,6,7],[4,0,1,2,3,9,5,6,7,8],[5,9,8,7,6,0,4,3,2,1],
  [6,5,9,8,7,1,0,4,3,2],[7,6,5,9,8,2,1,0,4,3],[8,7,6,5,9,3,2,1,0,4],
  [9,8,7,6,5,4,3,2,1,0]];
const VERHOEFF_P = [
  [0,1,2,3,4,5,6,7,8,9],[1,5,7,6,2,8,3,0,9,4],[5,8,0,3,7,9,6,1,4,2],
  [8,9,1,6,0,4,3,5,2,7],[9,4,5,3,1,2,6,8,7,0],[4,2,8,6,5,7,3,9,0,1],
  [2,7,9,3,8,0,6,4,1,5],[7,0,4,6,9,1,3,2,5,8]];

export function verhoeffValid(digits) {
  let c = 0;
  const arr = digits.split("").reverse().map(Number);
  for (let i = 0; i < arr.length; i++) c = VERHOEFF_D[c][VERHOEFF_P[i % 8][arr[i]]];
  return c === 0;
}

// ---- Gazetteer (mirrors backend pipeline/vocab/states.py) ----
export const STATES = [
  "Andhra Pradesh","Arunachal Pradesh","Assam","Bihar","Chhattisgarh","Goa",
  "Gujarat","Haryana","Himachal Pradesh","Jharkhand","Karnataka","Kerala",
  "Madhya Pradesh","Maharashtra","Manipur","Meghalaya","Mizoram","Nagaland",
  "Odisha","Punjab","Rajasthan","Sikkim","Tamil Nadu","Telangana","Tripura",
  "Uttar Pradesh","Uttarakhand","West Bengal","Andaman and Nicobar Islands",
  "Chandigarh","Dadra and Nagar Haveli and Daman and Diu","Delhi",
  "Jammu and Kashmir","Ladakh","Lakshadweep","Puducherry"];

const STATE_ALIASES = { "orissa":"Odisha","pondicherry":"Puducherry",
  "uttaranchal":"Uttarakhand","tamilnadu":"Tamil Nadu" };

// Pincode prefix -> state. Coarse (2-digit zones with known 3-digit
// exceptions); used as corroborating evidence, never alone at full trust.
const PIN_EXCEPTIONS = { "160":"Chandigarh","403":"Goa","605":"Puducherry",
  "533":"Andhra Pradesh","682":"Kerala","737":"Sikkim","744":"Andaman and Nicobar Islands",
  "790":"Arunachal Pradesh","793":"Meghalaya","795":"Manipur","796":"Mizoram",
  "797":"Nagaland","799":"Tripura" };
const PIN_ZONES = { "11":"Delhi","12":"Haryana","13":"Haryana","14":"Punjab",
  "15":"Punjab","17":"Himachal Pradesh","18":"Jammu and Kashmir","19":"Jammu and Kashmir",
  "20":"Uttar Pradesh","21":"Uttar Pradesh","22":"Uttar Pradesh","23":"Uttar Pradesh",
  "24":"Uttarakhand","25":"Uttar Pradesh","26":"Uttar Pradesh","27":"Uttar Pradesh",
  "28":"Uttar Pradesh","30":"Rajasthan","31":"Rajasthan","32":"Rajasthan",
  "33":"Rajasthan","34":"Rajasthan","36":"Gujarat","37":"Gujarat","38":"Gujarat",
  "39":"Gujarat","40":"Maharashtra","41":"Maharashtra","42":"Maharashtra",
  "43":"Maharashtra","44":"Maharashtra","45":"Madhya Pradesh","46":"Madhya Pradesh",
  "47":"Madhya Pradesh","48":"Madhya Pradesh","49":"Chhattisgarh","50":"Telangana",
  "51":"Andhra Pradesh","52":"Andhra Pradesh","53":"Andhra Pradesh","56":"Karnataka",
  "57":"Karnataka","58":"Karnataka","59":"Karnataka","60":"Tamil Nadu","61":"Tamil Nadu",
  "62":"Tamil Nadu","63":"Tamil Nadu","64":"Tamil Nadu","67":"Kerala","68":"Kerala",
  "69":"Kerala","70":"West Bengal","71":"West Bengal","72":"West Bengal",
  "73":"West Bengal","74":"West Bengal","75":"Odisha","76":"Odisha","77":"Odisha",
  "78":"Assam","80":"Bihar","81":"Bihar","82":"Jharkhand","83":"Jharkhand",
  "84":"Bihar","85":"Bihar" };

export function stateFromPincode(pin) {
  return PIN_EXCEPTIONS[pin.slice(0,3)] || PIN_ZONES[pin.slice(0,2)] || null;
}

export function findStates(text) {
  const hits = [];
  const lower = text.toLowerCase();
  for (const s of STATES) {
    const i = lower.indexOf(s.toLowerCase());
    if (i >= 0) hits.push({ state: s, evidence: text.slice(i, i + s.length) });
  }
  for (const [alias, canon] of Object.entries(STATE_ALIASES)) {
    if (lower.includes(alias)) hits.push({ state: canon, evidence: alias });
  }
  return hits;
}

// ---- Field extractors: each returns {value, evidence} or null ----

export function findDOB(text) {
  // "DOB: 31/07/2005", "Date of Birth : 31-07-2005", also bare dd/mm/yyyy
  const labelled = text.match(/(?:DOB|Date of Birth|D\.O\.B\.?)[^0-9]{0,8}(\d{2})[\/\-.](\d{2})[\/\-.](\d{4})/i);
  const bare = text.match(/\b(\d{2})[\/\-.](\d{2})[\/\-.](\d{4})\b/);
  const m = labelled || bare;
  if (!m) {
    const yob = text.match(/Year of Birth[^0-9]{0,8}(\d{4})/i);
    if (yob) return { value: { year: +yob[1] }, evidence: yob[0], approx: true };
    return null;
  }
  const [ , dd, mm, yyyy ] = m.map(Number);
  if (mm < 1 || mm > 12 || dd < 1 || dd > 31 || yyyy < 1900 || yyyy > new Date().getFullYear()) return null;
  return { value: { day: dd, month: mm, year: yyyy }, evidence: m[0], approx: false };
}

export function ageFromDOB(dob) {
  const now = new Date();
  let age = now.getFullYear() - dob.year;
  if (!dob.approx && dob.month !== undefined) {
    const hadBirthday = now.getMonth() + 1 > dob.month ||
      (now.getMonth() + 1 === dob.month && now.getDate() >= dob.day);
    if (!hadBirthday) age -= 1;
  }
  return age;
}

export function findGender(text) {
  const m = text.match(/\b(male|female|transgender|पुरुष|महिला)\b/i);
  if (!m) return null;
  const raw = m[1].toLowerCase();
  const value = raw === "पुरुष" ? "male" : raw === "महिला" ? "female" : raw;
  return { value, evidence: m[0] };
}

export function findAadhaarNumber(text) {
  // 4-4-4 digit groups, not part of a longer digit run (VID is 16 digits).
  const re = /(?<!\d)(\d{4})\s?(\d{4})\s?(\d{4})(?!\s?\d)/g;
  for (const m of text.matchAll(re)) {
    const digits = m[1] + m[2] + m[3];
    if (verhoeffValid(digits)) return { value: digits, evidence: m[0] };
  }
  return null;
}

export function findPincode(text) {
  const m = text.match(/\b([1-9]\d{5})\b/);
  return m ? { value: m[1], evidence: m[0] } : null;
}

// ---- Document type inference (open-set; for provenance, not routing) ----
export function inferDocType(text, aadhaarFound) {
  const t = text.toLowerCase();
  if (aadhaarFound || t.includes("unique identification") || t.includes("uidai") || t.includes("aadhaar"))
    return { type: "aadhaar", confidence: aadhaarFound ? 0.95 : 0.7 };
  if (/mark(s| )sheet|marks statement|board of|examination/i.test(text))
    return { type: "marksheet", confidence: 0.7 };
  if (/income certificate/i.test(text)) return { type: "income_certificate", confidence: 0.8 };
  if (/caste|community certificate/i.test(text)) return { type: "caste_certificate", confidence: 0.7 };
  if (/ration card/i.test(text)) return { type: "ration_card", confidence: 0.8 };
  return { type: "unknown_document", confidence: 0.3 };
}

// ---- Marksheet extractors ----------------------------------------------
// A marksheet evidences education_level and education_state (both already in
// the rule vocabulary). It does NOT evidence is_student -- a certificate
// proves qualification, not current enrolment -- so we deliberately never
// derive that from it.

export function findEducationLevel(text) {
  // Order matters: "10+2" and "Class XII" must win before a bare "10".
  const levels = [
    [/higher secondary|senior secondary|class\s*xii\b|class\s*12|hsc\b|12th|10\s*\+\s*2|intermediate/i, "class_12th"],
    [/secondary school|class\s*x\b|class\s*10|sslc\b|matric|10th/i, "class_10th"],
    [/\bdiploma\b/i, "diploma"],
    [/bachelor|b\.?\s?tech|b\.?\s?e\b|b\.?\s?sc|b\.?\s?com|b\.?\s?a\b/i, "undergraduate"],
    [/master|m\.?\s?tech|m\.?\s?sc|mba\b|m\.?\s?a\b|post\s?graduate/i, "postgraduate"],
  ];
  for (const [re, level] of levels) {
    const m = text.match(re);
    if (m) return { value: level, evidence: m[0] };
  }
  return null;
}

export function findEducationState(text) {
  // Central boards pin no state; a state named alongside "Board" does.
  if (/central board of secondary education|cbse|cisce|icse|national institute of open schooling|nios/i.test(text))
    return { value: null, central: true, evidence: "central board" };
  const nearBoard = text.match(/board[^.\n]{0,80}/gi) || [];
  for (const chunk of nearBoard.concat(text)) {
    const hits = findStates(typeof chunk === "string" ? chunk : "");
    if (hits.length) return { value: hits[0].state, central: false, evidence: hits[0].evidence };
  }
  return null;
}

const NOT_SUBJECTS = /roll|reg(istration)?|code|total|grand|date|result|division|percent|marks obtained|maximum|candidate|mother|father|school|board|certif/i;

export function extractSubjectMarks(lines) {
  // Relation extraction from OCR line structure: a line that reads as
  // "<subject words> ... <2-3 digit number>" pairs a subject with its marks.
  // Kept entirely on-device; shown to the user as proof the *relations*
  // survived OCR, not just the words.
  const pairs = [];
  for (const line of lines) {
    const m = line.match(/^\s*\d{0,3}\s*([A-Za-z][A-Za-z .&()\/-]{2,40}?)\s+(\d{2,3})(?:\s|$)/);
    if (!m) continue;
    const subject = m[1].trim();
    const marks = +m[2];
    if (NOT_SUBJECTS.test(subject) || marks > 100) continue;
    pairs.push({ subject, marks });
  }
  return pairs;
}

export function findResult(text) {
  const m = text.match(/\b(PASS(ED)?|FAIL(ED)?|QUALIFIED)\b/i);
  return m ? m[0].toUpperCase() : null;
}
