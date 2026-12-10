import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, ClipboardList, ExternalLink, MapPin, MessageCircle } from 'lucide-react';
import { api, getApplications, label, saveApplications, schemeName, type SchemeDetail, splitDocuments } from '../lib/api';
import { ErrorNote, Spinner, VerdictBadge } from '../components/ui';

function Section({ title, text }: { title: string; text: string | null }) {
  if (!text) return null;
  return (
    <section className="bg-white border border-gray-200 rounded-2xl p-6">
      <h2 className="font-bold text-lg">{title}</h2>
      <p className="mt-3 text-gray-700 whitespace-pre-line leading-relaxed">{text}</p>
    </section>
  );
}

export default function SchemeDetailPage() {
  const { id = '' } = useParams();
  const nav = useNavigate();
  const [s, setS] = useState<SchemeDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tracked, setTracked] = useState(false);

  useEffect(() => {
    setS(null);
    api<SchemeDetail>(`/api/schemes/${id}`).then(setS).catch((e) => setError(e.message));
    setTracked(getApplications().some((a) => a.id === id));
  }, [id]);

  if (error) return <div className="max-w-4xl mx-auto px-4 py-10"><ErrorNote error={error} /></div>;
  if (!s) return <div className="max-w-4xl mx-auto px-4 py-10"><Spinner /></div>;

  const docs = splitDocuments(s.documents);
  const v = s.verdict;

  const track = () => {
    const apps = getApplications();
    if (!apps.some((a) => a.id === s.id)) {
      apps.unshift({
        id: s.id,
        name: schemeName(s.name),
        state: s.state,
        status: 'Preparing documents',
        docs: docs.map((text) => ({ text, done: false })),
        reference: '',
        updated: new Date().toISOString(),
        official_url: s.official_url,
      });
      saveApplications(apps);
    }
    nav('/applications');
  };

  return (
    <div className="max-w-4xl mx-auto px-4 py-10 space-y-5">
      <button onClick={() => nav(-1)} className="text-sm text-gray-500 hover:text-gray-800 inline-flex items-center gap-1">
        <ArrowLeft className="w-4 h-4" /> Back
      </button>

      <div className="bg-white border border-gray-200 rounded-2xl p-6">
        <div className="flex flex-wrap gap-2 items-center text-xs">
          {s.categories.map((c) => (
            <Link key={c} to={`/schemes?category=${encodeURIComponent(c)}`} className="font-bold uppercase tracking-wide text-blue-600">
              {c}
            </Link>
          ))}
        </div>
        <h1 className="mt-3 text-2xl md:text-3xl font-extrabold leading-tight">{schemeName(s.name)}</h1>
        <div className="mt-2 text-sm text-gray-500 flex items-center gap-1">
          <MapPin className="w-4 h-4" /> {s.state || 'All India'} · {s.level === 'Central' ? 'Central government scheme' : 'State government scheme'}
        </div>

        <div className="mt-5 rounded-xl bg-gray-50 border border-gray-200 p-4">
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold">For you:</span>
            <VerdictBadge v={v.verdict} />
          </div>
          <p className="text-sm text-gray-600 mt-2">
            {v.verdict === 'unverified' && 'The eligibility rules for this scheme have not been checked automatically yet. Read the eligibility section below.'}
            {v.verdict === 'needs_info' && (
              <>
                Add these to your profile to get a verdict: <b>{(v.missing || []).map(label).join(', ')}</b>.{' '}
                <Link to="/profile" className="text-blue-600 underline">Update profile</Link>
              </>
            )}
            {v.verdict === 'eligible' && 'Based on your profile, you meet every condition the rules can check.'}
            {v.verdict === 'likely_eligible' && 'You meet every condition we could check automatically. Confirm the remaining conditions below yourself before applying.'}
            {v.verdict === 'ineligible' && <>Not met: {(v.failed || []).join('; ')}</>}
          </p>
          {v.verify_manually && v.verify_manually.length > 0 && (
            <p className="text-xs text-gray-500 mt-2">Check these yourself: {v.verify_manually.join('; ')}</p>
          )}
        </div>

        <div className="mt-5 flex flex-wrap gap-2">
          <button onClick={track} className="inline-flex items-center gap-2 bg-blue-600 hover:bg-blue-700 text-white font-semibold px-5 py-2.5 rounded-xl">
            <ClipboardList className="w-4 h-4" /> {tracked ? 'Open in my applications' : 'Track my application'}
          </button>
          <a href={s.official_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 bg-white border border-gray-300 font-semibold px-5 py-2.5 rounded-xl">
            Official page <ExternalLink className="w-4 h-4" />
          </a>
          <Link to={`/chat?scheme=${s.id}`} className="inline-flex items-center gap-2 bg-white border border-gray-300 font-semibold px-5 py-2.5 rounded-xl">
            <MessageCircle className="w-4 h-4" /> Ask about this scheme
          </Link>
        </div>
      </div>

      <Section title="Benefits" text={s.benefits} />
      <Section title="Who can apply" text={s.eligibility} />
      {docs.length > 0 ? (
        <section className="bg-white border border-gray-200 rounded-2xl p-6">
          <h2 className="font-bold text-lg">Documents you'll need</h2>
          <ul className="mt-3 space-y-2">
            {docs.map((d) => (
              <li key={d} className="flex gap-2 text-gray-700">
                <span className="mt-2 w-1.5 h-1.5 rounded-full bg-blue-600 shrink-0" /> {d}
              </li>
            ))}
          </ul>
        </section>
      ) : (
        <Section title="Documents you'll need" text={s.documents} />
      )}
      <Section title="How to apply" text={s.application} />
      <Section title="About the scheme" text={s.details} />
    </div>
  );
}
