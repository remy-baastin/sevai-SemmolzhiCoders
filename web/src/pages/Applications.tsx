import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ExternalLink, Trash2 } from 'lucide-react';
import { APP_STEPS, type AppStep, getApplications, saveApplications, type TrackedApplication } from '../lib/api';

const TONE: Record<AppStep, string> = {
  'Preparing documents': 'bg-amber-100 text-amber-700',
  Applied: 'bg-blue-100 text-blue-700',
  'Under review': 'bg-purple-100 text-purple-700',
  Approved: 'bg-green-100 text-green-700',
  Rejected: 'bg-red-100 text-red-700',
};

export default function Applications() {
  const [apps, setApps] = useState<TrackedApplication[]>([]);
  useEffect(() => setApps(getApplications()), []);

  const update = (id: string, patch: Partial<TrackedApplication>) => {
    const next = apps.map((a) => (a.id === id ? { ...a, ...patch, updated: new Date().toISOString() } : a));
    setApps(next);
    saveApplications(next);
  };
  const remove = (id: string) => {
    const next = apps.filter((a) => a.id !== id);
    setApps(next);
    saveApplications(next);
  };

  const count = (s: AppStep) => apps.filter((a) => a.status === s).length;
  const needsAction = apps.filter((a) => a.status === 'Preparing documents' || a.status === 'Rejected').length;

  return (
    <div className="max-w-5xl mx-auto px-4 py-10 space-y-6">
      <div>
        <h1 className="text-3xl font-extrabold">My applications</h1>
        <p className="text-gray-500 mt-1">Track the schemes you are applying for. Saved on this device only.</p>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[
          ['Tracked', apps.length, 'text-gray-900'],
          ['Under review', count('Under review') + count('Applied'), 'text-purple-700'],
          ['Approved', count('Approved'), 'text-green-700'],
          ['Action needed', needsAction, 'text-amber-700'],
        ].map(([l, n, c]) => (
          <div key={l as string} className="bg-white border border-gray-200 rounded-2xl p-4">
            <div className={`text-3xl font-extrabold ${c}`}>{n}</div>
            <div className="text-sm text-gray-500">{l}</div>
          </div>
        ))}
      </div>

      {apps.length === 0 && (
        <div className="bg-white border border-dashed border-gray-300 rounded-2xl p-10 text-center text-gray-500">
          Nothing tracked yet. Open a scheme and press <b>Track my application</b>.{' '}
          <Link to="/schemes" className="text-blue-600 underline">Browse schemes</Link>
        </div>
      )}

      {apps.map((a) => {
        const done = a.docs.filter((d) => d.done).length;
        return (
          <div key={a.id} className="bg-white border border-gray-200 rounded-2xl p-5 space-y-4">
            <div className="flex flex-wrap items-start gap-3">
              <div className="flex-1 min-w-[220px]">
                <Link to={`/schemes/${a.id}`} className="font-bold hover:text-blue-700">{a.name}</Link>
                <div className="text-xs text-gray-500 mt-0.5">
                  {a.state || 'All India'} · updated {new Date(a.updated).toLocaleDateString('en-IN')}
                </div>
              </div>
              <span className={`text-xs font-semibold rounded-full px-3 py-1 ${TONE[a.status]}`}>{a.status}</span>
            </div>

            <div className="flex flex-wrap gap-3 items-end text-sm">
              <label>
                <span className="text-gray-600 text-xs">Status</span>
                <select value={a.status} onChange={(e) => update(a.id, { status: e.target.value as AppStep })} className="block mt-1 border border-gray-300 rounded-lg px-3 py-2 bg-white">
                  {APP_STEPS.map((s) => <option key={s}>{s}</option>)}
                </select>
              </label>
              <label className="flex-1 min-w-[200px]">
                <span className="text-gray-600 text-xs">Application / reference number</span>
                <input value={a.reference} onChange={(e) => update(a.id, { reference: e.target.value })} placeholder="From the official portal, once you apply"
                  className="block w-full mt-1 border border-gray-300 rounded-lg px-3 py-2" />
              </label>
              <a href={a.official_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-blue-600 font-semibold py-2">
                Apply on official page <ExternalLink className="w-4 h-4" />
              </a>
            </div>

            {a.docs.length > 0 && (
              <div>
                <div className="text-sm font-semibold">Documents ({done}/{a.docs.length} ready)</div>
                <div className="h-1.5 bg-gray-100 rounded-full mt-2 overflow-hidden">
                  <div className="h-full bg-green-500" style={{ width: `${(done / a.docs.length) * 100}%` }} />
                </div>
                <ul className="mt-3 space-y-1.5">
                  {a.docs.map((d, i) => (
                    <li key={i}>
                      <label className="flex gap-2 text-sm text-gray-700 cursor-pointer">
                        <input type="checkbox" checked={d.done} className="mt-1"
                          onChange={() => update(a.id, { docs: a.docs.map((x, j) => (j === i ? { ...x, done: !x.done } : x)) })} />
                        <span className={d.done ? 'line-through text-gray-400' : ''}>{d.text}</span>
                      </label>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <button onClick={() => remove(a.id)} className="text-xs text-gray-400 hover:text-red-600 inline-flex items-center gap-1">
              <Trash2 className="w-3.5 h-3.5" /> Stop tracking
            </button>
          </div>
        );
      })}
    </div>
  );
}
