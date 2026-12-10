import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Send, Sparkles, UserRound } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { api, type ChatResponse, label, type Memory, post, schemeName } from '../lib/api';
import { ErrorNote, VerdictBadge } from '../components/ui';

interface Turn {
  role: 'user' | 'assistant';
  text: string;
  data?: ChatResponse;
}

const STARTERS = [
  'I am a 45 year old widow in Tamil Nadu with no regular income',
  'Scholarships for an SC girl studying engineering in Karnataka',
  'I am a small farmer in Maharashtra, what support can I get?',
  'Loans for a woman starting a tailoring business',
];

const HISTORY_KEY = 'sevai_chat';

// Markdown from the model (bold, lists, tables). Raw HTML is not rendered.
function Rich({ text }: { text: string }) {
  return (
    <div className="prose-chat">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
    </div>
  );
}

export default function Chat() {
  const [params] = useSearchParams();
  const scheme = params.get('scheme');
  const [turns, setTurns] = useState<Turn[]>(() => {
    try {
      return JSON.parse(sessionStorage.getItem(HISTORY_KEY) || '[]');
    } catch {
      return [];
    }
  });
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [memory, setMemory] = useState<Memory | null>(null);
  const end = useRef<HTMLDivElement>(null);

  const loadMemory = () => api<Memory>('/api/memory').then(setMemory).catch(() => {});
  useEffect(() => {
    loadMemory();
  }, []);
  useEffect(() => {
    sessionStorage.setItem(HISTORY_KEY, JSON.stringify(turns.slice(-30)));
    end.current?.scrollIntoView({ behavior: 'smooth' });
  }, [turns]);

  const send = async (message: string) => {
    if (!message.trim() || busy) return;
    const history = turns.slice(-6).map((t) => `${t.role}: ${t.text.slice(0, 250)}`);
    setTurns((t) => [...t, { role: 'user', text: message }]);
    setText('');
    setBusy(true);
    setError(null);
    try {
      const data = await post<ChatResponse>('/api/chat', { message, history, current_scheme: scheme });
      setTurns((t) => [...t, { role: 'assistant', text: data.reply || '', data }]);
      loadMemory();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const attrs = Object.entries(memory?.attributes || {});

  return (
    <div className="max-w-6xl mx-auto px-4 py-8 grid lg:grid-cols-[1fr_280px] gap-6">
      <div className="bg-white border border-gray-200 rounded-2xl flex flex-col min-h-[70vh]">
        <div className="px-5 py-4 border-b border-gray-100">
          <h1 className="font-bold text-lg">Ask Sev-ai</h1>
          <p className="text-xs text-gray-500">
            Describe yourself in plain words: state, age, income, occupation, studies. A declaration is enough; no proof needed to explore.
          </p>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-5">
          {turns.length === 0 && (
            <div className="text-center py-10">
              <Sparkles className="w-10 h-10 text-blue-600 mx-auto" />
              <p className="mt-3 font-semibold">What do you need help with?</p>
              <div className="mt-5 grid sm:grid-cols-2 gap-2 max-w-2xl mx-auto">
                {STARTERS.map((s) => (
                  <button key={s} onClick={() => send(s)} className="text-left text-sm border border-gray-200 hover:border-blue-300 rounded-xl px-4 py-3">
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}

          {turns.map((t, i) =>
            t.role === 'user' ? (
              <div key={i} className="flex justify-end">
                <div className="bg-blue-600 text-white rounded-2xl rounded-br-sm px-4 py-2.5 max-w-[80%]">{t.text}</div>
              </div>
            ) : (
              <div key={i} className="space-y-3">
                <div className="bg-gray-50 border border-gray-100 rounded-2xl rounded-bl-sm px-4 py-3 max-w-[95%] text-gray-800 overflow-x-auto">
                  <Rich text={t.text || 'Here are the schemes that match what you told me:'} />
                </div>
                {t.data && t.data.results.length > 0 && (
                  <div className="grid sm:grid-cols-2 gap-2">
                    {t.data.results.slice(0, 6).map((r) => (
                      <Link key={r.id} to={`/schemes/${r.id}`} className="border border-gray-200 hover:border-blue-300 rounded-xl p-3 bg-white">
                        <div className="flex items-start justify-between gap-2">
                          <span className="font-semibold text-sm leading-snug">{schemeName(r.name)}</span>
                          <VerdictBadge v={r.verdict} />
                        </div>
                        <div className="text-xs text-gray-500 mt-1">
                          {r.state || 'All India'}
                          {r.missing && r.missing.length > 0 && <> · needs: {r.missing.map(label).join(', ')}</>}
                        </div>
                      </Link>
                    ))}
                  </div>
                )}
                {t.data && t.data.questions.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {t.data.questions.map((q) => (
                      <button key={q.attribute} onClick={() => setText(q.question + ' ')} className="text-xs bg-blue-50 text-blue-700 rounded-full px-3 py-1.5">
                        {q.question} <span className="text-blue-400">(unlocks {q.unblocks_schemes})</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ),
          )}
          {busy && (
            <div className="flex items-center gap-2 text-sm text-gray-500">
              <span className="w-4 h-4 rounded-full border-2 border-blue-600 border-t-transparent animate-spin" /> Looking through 3,397 schemes…
            </div>
          )}
          <ErrorNote error={error} />
          <div ref={end} />
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            send(text);
          }}
          className="border-t border-gray-100 p-3 flex gap-2"
        >
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Ask Sev-ai anything about schemes…"
            className="flex-1 border border-gray-300 rounded-xl px-4 py-3 focus:outline-none focus:ring-2 focus:ring-blue-500"
            aria-label="Message"
          />
          <button disabled={busy || !text.trim()} className="bg-blue-600 disabled:opacity-50 text-white rounded-xl px-4" aria-label="Send">
            <Send className="w-5 h-5" />
          </button>
        </form>
      </div>

      <aside className="space-y-4">
        <div className="bg-white border border-gray-200 rounded-2xl p-5">
          <div className="flex items-center gap-2 font-bold">
            <UserRound className="w-5 h-5 text-blue-600" /> What Sev-ai knows
          </div>
          {attrs.length === 0 ? (
            <p className="text-sm text-gray-500 mt-2">Nothing yet. Facts you mention are remembered for this browser only.</p>
          ) : (
            <dl className="mt-3 space-y-1.5 text-sm">
              {attrs.map(([k, v]) => (
                <div key={k} className="flex justify-between gap-2">
                  <dt className="text-gray-500">{label(k)}</dt>
                  <dd className="font-medium text-right">{typeof v === 'boolean' ? (v ? 'Yes' : 'No') : label(String(v))}</dd>
                </div>
              ))}
            </dl>
          )}
          <Link to="/profile" className="mt-4 inline-block text-sm text-blue-600 font-semibold">
            Edit profile →
          </Link>
        </div>
        {turns.length > 0 && (
          <button
            onClick={() => {
              setTurns([]);
              sessionStorage.removeItem(HISTORY_KEY);
            }}
            className="text-sm text-gray-500 hover:text-gray-800"
          >
            Start a new conversation
          </button>
        )}
      </aside>
    </div>
  );
}
