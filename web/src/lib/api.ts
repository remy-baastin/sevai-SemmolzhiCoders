// API client. One random session id per browser: the server keeps a separate,
// expiring record for it (derived attributes only, never documents).

export function sessionId(): string {
  let id = localStorage.getItem('sevai_session');
  if (!id) {
    id = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2) + Date.now()).replace(/[^A-Za-z0-9_-]/g, '');
    localStorage.setItem('sevai_session', id);
  }
  return id;
}

export async function api<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', 'X-Session-Id': sessionId(), ...(init.headers || {}) },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = (data && (data.detail?.message || data.detail || data.error)) || `Request failed (${res.status})`;
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
  }
  return data as T;
}

export const post = <T = any>(path: string, body: unknown) => api<T>(path, { method: 'POST', body: JSON.stringify(body) });

// ---- types -----------------------------------------------------------------

export interface SchemeCard {
  id: string;
  name: string;
  state: string | null;
  level: string | null;
  categories: string[];
}

export interface Verdict {
  verdict: 'eligible' | 'likely_eligible' | 'ineligible' | 'needs_info' | 'unverified';
  note?: string;
  matched?: number;
  missing?: string[];
  failed?: string[];
  verify_manually?: string[];
}

export interface SchemeDetail extends SchemeCard {
  details: string | null;
  benefits: string | null;
  eligibility: string | null;
  documents: string | null;
  application: string | null;
  tags: string | null;
  official_url: string;
  verdict: Verdict;
}

export interface ChatResult extends Partial<SchemeCard>, Verdict {
  id: string;
  name: string;
}

export interface ChatResponse {
  mode: string;
  reply: string | null;
  results: ChatResult[];
  profile: Record<string, unknown>;
  declared: Record<string, unknown>;
  questions: { attribute: string; question: string; unblocks_schemes: number }[];
}

export interface Memory {
  attributes: Record<string, unknown>;
  provenance: Record<string, { document: string | null; method: string }>;
  documents_held: string[];
  stored_at: string | null;
}

export interface AttributeSpec {
  type: 'categorical' | 'numeric' | 'boolean' | 'ordered' | 'set';
  values?: string[];
  min?: number;
  max?: number;
}

export const schemeName = (n: string) => n.replace(/^"|"$/g, '').replace(/""/g, '"');

export const label = (s: string) =>
  s.replace(/_/g, ' ').replace(/\b(sc|st|obc|bpl|pvtg|dnt)\b/gi, (m) => m.toUpperCase()).replace(/^\w/, (c) => c.toUpperCase());

// ---- applications (kept on this device only) ---------------------------------

export const APP_STEPS = ['Preparing documents', 'Applied', 'Under review', 'Approved', 'Rejected'] as const;
export type AppStep = (typeof APP_STEPS)[number];

export interface TrackedApplication {
  id: string;
  name: string;
  state: string | null;
  status: AppStep;
  docs: { text: string; done: boolean }[];
  reference: string;
  updated: string;
  official_url: string;
}

const APPS_KEY = 'sevai_applications';

export function getApplications(): TrackedApplication[] {
  try {
    return JSON.parse(localStorage.getItem(APPS_KEY) || '[]');
  } catch {
    return [];
  }
}

export function saveApplications(apps: TrackedApplication[]) {
  localStorage.setItem(APPS_KEY, JSON.stringify(apps));
}

const DOC_WORD = /\b(Certificate|Card|Photo|Photograph|Passbook|Form|Receipt|Declaration|Slip|Number|Copy|Proof|Statement|Letter|Record|Records|Bill|Marksheet)\b(?=\s+(?!Number\b|No\b)[A-Z])/g;

export function splitDocuments(text: string | null): string[] {
  if (!text) return [];
  return text
    .replace(DOC_WORD, '$1\n') // "...Certificate Self-declaration" -> new item
    .replace(/\)\s+(?=[A-Z])/g, ')\n') // "(Voter ID, PAN) Bank Passbook" -> new item
    .split(/(?<=[.;])\s+(?=[A-Z0-9])|\n+/)
    .map((s) => s.replace(/^[\s\d.)-]+/, '').trim())
    .filter((s) => s.length > 3)
    .slice(0, 20);
}
