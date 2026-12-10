import { Link } from 'react-router-dom';
import { CircleCheck, CircleHelp, CircleX, MapPin, CircleDashed } from 'lucide-react';
import { type SchemeCard, type Verdict, schemeName } from '../lib/api';

const VERDICTS: Record<Verdict['verdict'], { text: string; cls: string; Icon: any }> = {
  eligible: { text: 'Eligible', cls: 'bg-green-100 text-green-700', Icon: CircleCheck },
  likely_eligible: { text: 'Likely eligible', cls: 'bg-emerald-50 text-emerald-700', Icon: CircleCheck },
  needs_info: { text: 'Need more info', cls: 'bg-amber-100 text-amber-700', Icon: CircleHelp },
  ineligible: { text: 'Not eligible', cls: 'bg-red-100 text-red-700', Icon: CircleX },
  unverified: { text: 'Check manually', cls: 'bg-gray-100 text-gray-600', Icon: CircleDashed },
};

export function VerdictBadge({ v }: { v?: Verdict['verdict'] }) {
  if (!v) return null;
  const { text, cls, Icon } = VERDICTS[v] || VERDICTS.unverified;
  return (
    <span className={`inline-flex items-center gap-1 text-xs font-semibold rounded-full px-2.5 py-1 ${cls}`}>
      <Icon className="w-3.5 h-3.5" /> {text}
    </span>
  );
}

export function SchemeTile({ s, verdict }: { s: SchemeCard; verdict?: Verdict['verdict'] }) {
  return (
    <Link
      to={`/schemes/${s.id}`}
      className="group bg-white border border-gray-200 rounded-2xl p-5 hover:border-blue-300 hover:shadow-md transition flex flex-col gap-3"
    >
      <div className="flex items-center gap-2 flex-wrap">
        <span className="text-[11px] font-bold tracking-wide uppercase text-blue-600">
          {s.categories?.[0] || 'Scheme'}
        </span>
        {verdict && <VerdictBadge v={verdict} />}
      </div>
      <h3 className="font-semibold text-gray-900 leading-snug group-hover:text-blue-700">{schemeName(s.name)}</h3>
      <div className="mt-auto flex items-center gap-1 text-xs text-gray-500">
        <MapPin className="w-3.5 h-3.5" />
        {s.state || 'All India'} · {s.level === 'Central' ? 'Central scheme' : 'State scheme'}
      </div>
    </Link>
  );
}

export function ErrorNote({ error }: { error: string | null }) {
  if (!error) return null;
  return (
    <div className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl px-4 py-3">
      {error}
      {/fail|unreach|502|503/i.test(error) && ' · The server may be waking up (free hosting); try again in a minute.'}
    </div>
  );
}

export function Spinner({ text = 'Loading…' }: { text?: string }) {
  return (
    <div className="flex items-center gap-2 text-sm text-gray-500 py-6">
      <span className="w-4 h-4 rounded-full border-2 border-blue-600 border-t-transparent animate-spin" /> {text}
    </div>
  );
}
