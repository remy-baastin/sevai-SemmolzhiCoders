import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, FileSearch, MessageCircle, ShieldCheck, Scale, Search } from 'lucide-react';
import { api } from '../lib/api';

interface Facets {
  total: number;
  states: [string, number][];
  categories: [string, number][];
  levels: [string, number][];
}

export default function Home() {
  const [facets, setFacets] = useState<Facets | null>(null);
  useEffect(() => {
    api<Facets>('/api/schemes/facets').then(setFacets).catch(() => {});
  }, []);

  const central = facets?.levels.find((l) => l[0] === 'Central')?.[1];
  const statesCovered = facets ? facets.states.filter((s) => s[0] !== 'All India').length : null;

  return (
    <div>
      <section className="bg-white">
        <div className="max-w-6xl mx-auto px-4 pt-20 pb-16 text-center">
          <span className="inline-block text-[11px] font-bold tracking-widest uppercase text-blue-700 bg-blue-50 rounded-full px-4 py-1.5">
            AI-powered welfare assistant
          </span>
          <h1 className="mt-6 text-5xl md:text-6xl font-extrabold tracking-tight leading-[1.05]">
            By the People
            <br />
            <span className="text-blue-600">For The People.</span>
          </h1>
          <p className="mt-6 text-lg text-gray-600 max-w-2xl mx-auto">
            Don't search for schemes. Tell Sev-ai about yourself, or let it read your certificates
            <b className="text-gray-800"> on your own device</b>, and see exactly which government schemes you can get, and why.
          </p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <Link to="/chat" className="inline-flex items-center gap-2 bg-blue-600 hover:bg-blue-700 text-white font-semibold px-6 py-3 rounded-xl shadow-lg shadow-blue-200">
              <MessageCircle className="w-5 h-5" /> Find my schemes
            </Link>
            <Link to="/profile" className="inline-flex items-center gap-2 bg-white border border-gray-300 hover:border-gray-400 font-semibold px-6 py-3 rounded-xl">
              <ShieldCheck className="w-5 h-5 text-blue-600" /> Build my profile
            </Link>
          </div>
          <div className="mt-12 grid grid-cols-3 max-w-xl mx-auto gap-4">
            {[
              [facets?.total?.toLocaleString('en-IN') ?? '3,397', 'schemes'],
              [statesCovered ?? '30+', 'states & UTs'],
              [central ?? '540+', 'central schemes'],
            ].map(([n, l]) => (
              <div key={l as string}>
                <div className="text-3xl font-extrabold">{n}</div>
                <div className="text-sm text-gray-500">{l}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="max-w-6xl mx-auto px-4 py-16">
        <h2 className="text-2xl font-bold">How it works</h2>
        <div className="mt-6 grid md:grid-cols-3 gap-4">
          {[
            [ShieldCheck, 'Your documents stay with you', 'Upload an Aadhaar, income or caste certificate. Text is read in your browser; only facts like "state: Tamil Nadu" or "income band" are sent.'],
            [Scale, 'Rules decide, not guesses', 'Eligibility comes from each scheme\'s written rules, checked one by one. You see which conditions you meet and what is still missing.'],
            [FileSearch, 'Know what to do next', 'Every scheme shows benefits, required documents and how to apply, with a link to the official page and a tracker for your applications.'],
          ].map(([Icon, title, text]: any) => (
            <div key={title} className="bg-white border border-gray-200 rounded-2xl p-6">
              <Icon className="w-8 h-8 text-blue-600" />
              <h3 className="mt-4 font-bold">{title}</h3>
              <p className="mt-2 text-sm text-gray-600">{text}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="max-w-6xl mx-auto px-4 pb-20">
        <div className="flex items-end justify-between">
          <div>
            <h2 className="text-2xl font-bold">Explore schemes</h2>
            <p className="text-gray-500 text-sm mt-1">Browse by what you need.</p>
          </div>
          <Link to="/schemes" className="text-blue-600 font-semibold text-sm inline-flex items-center gap-1">
            All schemes <ArrowRight className="w-4 h-4" />
          </Link>
        </div>
        <div className="mt-6 grid grid-cols-2 md:grid-cols-4 gap-3">
          {(facets?.categories.slice(0, 12) || []).map(([c, n]) => (
            <Link
              key={c}
              to={`/schemes?category=${encodeURIComponent(c)}`}
              className="bg-white border border-gray-200 hover:border-blue-300 rounded-xl px-4 py-3 flex items-center justify-between gap-2"
            >
              <span className="text-sm font-medium">{c}</span>
              <span className="text-xs text-gray-400">{n}</span>
            </Link>
          ))}
          {!facets && (
            <Link to="/schemes" className="bg-white border border-gray-200 rounded-xl px-4 py-3 text-sm inline-flex items-center gap-2">
              <Search className="w-4 h-4" /> Search all schemes
            </Link>
          )}
        </div>
      </section>
    </div>
  );
}
