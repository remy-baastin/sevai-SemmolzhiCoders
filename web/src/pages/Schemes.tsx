import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Search } from 'lucide-react';
import { api, type SchemeCard } from '../lib/api';
import { ErrorNote, SchemeTile, Spinner } from '../components/ui';

interface Facets {
  states: [string, number][];
  categories: [string, number][];
  levels: [string, number][];
}

const PAGE = 24;

export default function Schemes() {
  const [params, setParams] = useSearchParams();
  const q = params.get('q') || '';
  const state = params.get('state') || '';
  const category = params.get('category') || '';
  const level = params.get('level') || '';

  const [facets, setFacets] = useState<Facets | null>(null);
  const [text, setText] = useState(q);
  const [items, setItems] = useState<SchemeCard[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Facets>('/api/schemes/facets').then(setFacets).catch(() => {});
  }, []);

  const load = (offset: number) => {
    const p = new URLSearchParams({ offset: String(offset), limit: String(PAGE) });
    if (q) p.set('q', q);
    if (state) p.set('state', state);
    if (category) p.set('category', category);
    if (level) p.set('level', level);
    setLoading(true);
    setError(null);
    api<{ total: number; items: SchemeCard[] }>(`/api/schemes?${p}`)
      .then((r) => {
        setTotal(r.total);
        setItems((prev) => (offset === 0 ? r.items : [...prev, ...r.items]));
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    setText(q);
    load(0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, state, category, level]);

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next);
  };

  return (
    <div className="max-w-6xl mx-auto px-4 py-10">
      <h1 className="text-3xl font-extrabold">Explore schemes</h1>
      <p className="text-gray-500 mt-1">
        Browse {facets ? facets.states.reduce((n, s) => n + s[1], 0).toLocaleString('en-IN') : '3,397'} central and state schemes. Search understands plain language, like “money for a girl's wedding”.
      </p>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          set('q', text.trim());
        }}
        className="mt-6 flex gap-2"
      >
        <div className="relative flex-1">
          <Search className="w-5 h-5 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Search schemes: scholarship for SC students, crop insurance, widow pension…"
            className="w-full pl-10 pr-3 py-3 border border-gray-300 rounded-xl bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
            aria-label="Search schemes"
          />
        </div>
        <button className="bg-blue-600 hover:bg-blue-700 text-white font-semibold px-5 rounded-xl">Search</button>
      </form>

      <div className="mt-4 flex flex-wrap gap-2">
        <select value={state} onChange={(e) => set('state', e.target.value)} className="border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white" aria-label="State">
          <option value="">All states</option>
          {facets?.states
            .slice()
            .sort((a, b) => a[0].localeCompare(b[0]))
            .map(([s, n]) => (
              <option key={s} value={s}>
                {s === 'All India' ? 'Central (all India)' : s} ({n})
              </option>
            ))}
        </select>
        <select value={category} onChange={(e) => set('category', e.target.value)} className="border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white max-w-[260px]" aria-label="Category">
          <option value="">All categories</option>
          {facets?.categories.map(([c, n]) => (
            <option key={c} value={c}>
              {c} ({n})
            </option>
          ))}
        </select>
        <select value={level} onChange={(e) => set('level', e.target.value)} className="border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white" aria-label="Level">
          <option value="">Central & state</option>
          <option value="Central">Central only</option>
          <option value="State">State only</option>
        </select>
        {(q || state || category || level) && (
          <button onClick={() => setParams(new URLSearchParams())} className="text-sm text-blue-600 px-2">
            Clear filters
          </button>
        )}
        <span className="ml-auto text-sm text-gray-500 self-center">{total.toLocaleString('en-IN')} schemes</span>
      </div>

      <div className="mt-6">
        <ErrorNote error={error} />
        {!loading && items.length === 0 && !error && (
          <div className="text-gray-500 bg-white border border-dashed border-gray-300 rounded-2xl p-10 text-center">
            No schemes match. Try fewer filters, or ask Sev-ai in plain words.
          </div>
        )}
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {items.map((s) => (
            <SchemeTile key={s.id} s={s} />
          ))}
        </div>
        {loading && <Spinner text={items.length ? 'Loading more…' : 'Loading schemes… (the first load can take a minute while the server wakes up)'} />}
        {!loading && items.length < total && (
          <div className="text-center mt-8">
            <button onClick={() => load(items.length)} className="bg-white border border-gray-300 hover:border-gray-400 font-semibold px-6 py-2.5 rounded-xl">
              Show more ({(total - items.length).toLocaleString('en-IN')} left)
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
