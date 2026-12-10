import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { FileScan, Lock, RefreshCw, Save, Trash2 } from 'lucide-react';
import { api, type AttributeSpec, label, type Memory, post } from '../lib/api';
import { ErrorNote, Spinner } from '../components/ui';

// The fields people can answer quickly; the full vocabulary lives at /api/attributes.
const FIELDS = [
  'state', 'residence_area', 'age', 'gender', 'caste_category', 'annual_income', 'bpl',
  'occupation', 'employment_sector', 'is_student', 'education_level', 'marital_status',
  'minority', 'disability',
];

type Values = Record<string, string>;

export default function Profile() {
  const [vocab, setVocab] = useState<Record<string, AttributeSpec> | null>(null);
  const [memory, setMemory] = useState<Memory | null>(null);
  const [values, setValues] = useState<Values>({});
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showReader, setShowReader] = useState(false);

  const loadMemory = async () => {
    const m = await api<Memory>('/api/memory');
    setMemory(m);
    const v: Values = {};
    Object.entries(m.attributes || {}).forEach(([k, val]) => (v[k] = String(val)));
    setValues(v);
  };

  useEffect(() => {
    Promise.all([api<Record<string, AttributeSpec>>('/api/attributes').then(setVocab), loadMemory()]).catch((e) => setError(e.message));
    const onFocus = () => loadMemory().catch(() => {});
    window.addEventListener('focus', onFocus);
    return () => window.removeEventListener('focus', onFocus);
  }, []);

  const save = async () => {
    setBusy(true);
    setError(null);
    setSaved(null);
    const attributes: Record<string, unknown> = {};
    for (const [k, raw] of Object.entries(values)) {
      if (raw === '' || !vocab?.[k]) continue;
      const t = vocab[k].type;
      attributes[k] = t === 'numeric' ? Number(raw) : t === 'boolean' ? raw === 'true' : raw;
    }
    const provenance: Record<string, unknown> = {};
    Object.keys(attributes).forEach((k) => {
      provenance[k] = memory?.provenance?.[k] && String(memory.attributes?.[k]) === values[k]
        ? memory.provenance[k]
        : { document: null, method: 'self_declared_in_form' };
    });
    try {
      if (Object.keys(attributes).length === 0) {
        await api('/api/memory', { method: 'DELETE' });
        await loadMemory();
        setSaved('Profile cleared.');
        return;
      }
      // the form shows the whole profile, so saving replaces it (cleared fields are removed)
      await api('/api/memory', { method: 'DELETE' });
      const r = await post<{ accepted: Record<string, unknown>; rejected: Record<string, string> }>('/api/profile/attributes', {
        attributes,
        provenance,
        documents_held: memory?.documents_held || [],
      });
      await loadMemory();
      const rej = Object.entries(r.rejected);
      setSaved(`Saved ${Object.keys(r.accepted).length} facts.` + (rej.length ? ` Not saved: ${rej.map(([k, why]) => `${label(k)} (${why})`).join(', ')}` : ''));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const forget = async () => {
    await api('/api/memory', { method: 'DELETE' });
    setValues({});
    await loadMemory();
    setSaved('Everything the server held for this browser was deleted.');
  };

  if (!vocab) return <div className="max-w-6xl mx-auto px-4 py-10">{error ? <ErrorNote error={error} /> : <Spinner />}</div>;

  return (
    <div className="max-w-6xl mx-auto px-4 py-10 grid lg:grid-cols-[1fr_340px] gap-6">
      <div className="space-y-6">
        <div>
          <h1 className="text-3xl font-extrabold">My profile</h1>
          <p className="text-gray-500 mt-1">
            These facts decide your eligibility. Fill in what you know, or read them from a certificate on this device.
          </p>
        </div>

        <section className="bg-white border border-gray-200 rounded-2xl p-6">
          <div className="flex items-center gap-2">
            <FileScan className="w-5 h-5 text-blue-600" />
            <h2 className="font-bold">Read a document on this device</h2>
          </div>
          <p className="text-sm text-gray-600 mt-2">
            Upload an Aadhaar, income, caste or marks certificate. Text recognition and a small AI model run <b>in your browser</b>;
            only the facts you approve (state, age, income, category…) are sent. The first run downloads the model (350–950 MB) and
            needs a recent Chrome or Edge.
          </p>
          {!showReader ? (
            <button onClick={() => setShowReader(true)} className="mt-4 bg-blue-600 hover:bg-blue-700 text-white font-semibold px-5 py-2.5 rounded-xl">
              Open document reader
            </button>
          ) : (
            <>
              <iframe src="/extractor/" title="On-device document reader" className="mt-4 w-full h-[760px] border border-gray-200 rounded-xl" />
              <div className="mt-2 flex flex-wrap gap-4 text-sm">
                <button onClick={() => loadMemory()} className="text-blue-600 inline-flex items-center gap-1">
                  <RefreshCw className="w-4 h-4" /> I've sent the facts: refresh my profile
                </button>
                <a href="/extractor/" target="_blank" rel="noreferrer" className="text-gray-600 underline">Open the reader full screen</a>
              </div>
            </>
          )}
        </section>

        <section className="bg-white border border-gray-200 rounded-2xl p-6">
          <h2 className="font-bold">Or fill it in yourself</h2>
          <div className="mt-4 grid sm:grid-cols-2 gap-4">
            {FIELDS.filter((f) => vocab[f]).map((f) => {
              const spec = vocab[f];
              const val = values[f] ?? '';
              const onChange = (v: string) => setValues({ ...values, [f]: v });
              const prov = memory?.provenance?.[f];
              return (
                <label key={f} className="text-sm">
                  <span className="text-gray-600">{label(f)}</span>
                  {spec.type === 'numeric' ? (
                    <input type="number" min={spec.min} max={spec.max} value={val} onChange={(e) => onChange(e.target.value)}
                      className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2" placeholder={f === 'annual_income' ? 'e.g. 150000' : ''} />
                  ) : spec.type === 'boolean' ? (
                    <select value={val} onChange={(e) => onChange(e.target.value)} className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 bg-white">
                      <option value="">Not specified</option>
                      <option value="true">Yes</option>
                      <option value="false">No</option>
                    </select>
                  ) : (
                    <select value={val} onChange={(e) => onChange(e.target.value)} className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 bg-white">
                      <option value="">Not specified</option>
                      {(spec.values || []).map((v) => (
                        <option key={v} value={v}>
                          {label(v)}
                        </option>
                      ))}
                    </select>
                  )}
                  {prov && (
                    <span className="text-[11px] text-gray-400">
                      from {prov.document ? prov.document : prov.method === 'self_declared_in_chat' ? 'chat' : 'this form'}
                    </span>
                  )}
                </label>
              );
            })}
          </div>
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <button onClick={save} disabled={busy} className="inline-flex items-center gap-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white font-semibold px-5 py-2.5 rounded-xl">
              <Save className="w-4 h-4" /> {busy ? 'Saving…' : 'Save profile'}
            </button>
            <Link to="/chat" className="text-sm text-blue-600 font-semibold">
              Find my schemes →
            </Link>
          </div>
          {saved && <p className="mt-3 text-sm text-green-700">{saved}</p>}
          <div className="mt-3"><ErrorNote error={error} /></div>
        </section>
      </div>

      <aside className="space-y-4">
        <div className="bg-white border border-gray-200 rounded-2xl p-5">
          <div className="flex items-center gap-2 font-bold">
            <Lock className="w-5 h-5 text-blue-600" /> What the server stores
          </div>
          <p className="text-xs text-gray-500 mt-2">
            This is everything, live from <code>GET /api/memory</code>. No name, photo, document or number. It is kept for this browser only and expires after 24 hours.
          </p>
          <pre className="mt-3 text-[11px] bg-gray-50 border border-gray-200 rounded-lg p-3 overflow-auto max-h-80">
            {JSON.stringify(memory, null, 1)}
          </pre>
          <button onClick={forget} className="mt-3 inline-flex items-center gap-1 text-sm text-red-600">
            <Trash2 className="w-4 h-4" /> Forget everything
          </button>
        </div>
      </aside>
    </div>
  );
}
