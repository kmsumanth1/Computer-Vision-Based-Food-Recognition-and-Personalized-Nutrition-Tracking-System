import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react';
import { Bot, Send, Sparkles, Trash2 } from 'lucide-react';
import PageContainer from '../components/layout/PageContainer';
import Button, { buttonClasses } from '../components/common/Button';
import { chatService, type ChatTurn } from '../services/chat';
import { parseApiError } from '../utils/apiError';
import { cn } from '../utils/cn';

interface Msg {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  error?: boolean;
}

const SUGGESTIONS = [
  'How many calories do I have left today?',
  'Suggest a high-protein dinner under 500 kcal',
  'How many calories are in a masala dosa?',
  'Is my protein intake enough today?',
];

/** Keeps only complete user/assistant pairs, so a failed answer never leaves a dangling question. */
function toHistory(msgs: Msg[]): ChatTurn[] {
  const out: ChatTurn[] = [];
  for (let i = 0; i < msgs.length - 1; i++) {
    const a = msgs[i];
    const b = msgs[i + 1];
    if (a.role === 'user' && b.role === 'assistant' && !b.error) {
      out.push({ role: 'user', content: a.content }, { role: 'assistant', content: b.content });
      i++;
    }
  }
  return out.slice(-6);
}

export default function Chat() {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const nextId = useRef(1);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, loading]);

  async function send(text?: string) {
    const message = (text ?? input).trim();
    if (!message || loading) return;

    const history = toHistory(messages);
    setMessages((m) => [...m, { id: nextId.current++, role: 'user', content: message }]);
    setInput('');
    setLoading(true);
    try {
      const reply = await chatService.send(message, history);
      setMessages((m) => [...m, { id: nextId.current++, role: 'assistant', content: reply }]);
    } catch (e) {
      const text = parseApiError(e, 'The assistant couldn’t answer. Please try again.').message;
      setMessages((m) => [...m, { id: nextId.current++, role: 'assistant', content: text, error: true }]);
    } finally {
      setLoading(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void send();
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void send();
    }
  }

  return (
    <PageContainer
      title="Nutrition Assistant"
      description="Ask about your calories, meals and nutrition."
      actions={
        messages.length > 0 ? (
          <button
            type="button"
            className={buttonClasses('secondary', 'md')}
            onClick={() => setMessages([])}
            disabled={loading}
          >
            <Trash2 className="h-4 w-4" aria-hidden />
            Clear chat
          </button>
        ) : undefined
      }
    >
      <section className="card flex h-[calc(100dvh-15rem)] min-h-[26rem] flex-col overflow-hidden" aria-label="Chat">
        <div className="flex-1 space-y-3 overflow-y-auto p-4 sm:p-6" aria-live="polite">
          {messages.length === 0 && !loading ? (
            <div className="flex h-full flex-col items-center justify-center text-center">
              <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-black/5 text-ink">
                <Sparkles className="h-6 w-6" aria-hidden />
              </div>
              <h2 className="text-lg font-semibold text-ink">Ask me anything about your nutrition</h2>
              <p className="mt-1 max-w-md text-sm text-ink-mute">
                I can use what you’ve logged today and your calorie targets to answer.
              </p>
              <div className="mt-5 grid w-full max-w-xl gap-2 sm:grid-cols-2">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => void send(s)}
                    className="rounded-xl border border-black/10 bg-white px-3.5 py-2.5 text-left text-sm text-ink transition hover:bg-black/5"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <>
              {messages.map((m) => (
                <div key={m.id} className={cn('flex gap-2', m.role === 'user' && 'justify-end')}>
                  {m.role === 'assistant' && (
                    <div className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-black/5 text-ink">
                      <Bot className="h-4 w-4" aria-hidden />
                    </div>
                  )}
                  <div
                    className={cn(
                      'max-w-[85%] whitespace-pre-wrap break-words rounded-2xl px-4 py-2.5 text-[0.95rem] leading-relaxed',
                      m.role === 'user'
                        ? 'rounded-br-md bg-ink text-white'
                        : m.error
                          ? 'rounded-bl-md bg-red-50 text-red-700'
                          : 'rounded-bl-md bg-black/5 text-ink',
                    )}
                  >
                    {m.content}
                  </div>
                </div>
              ))}
              {loading && (
                <div className="flex gap-2">
                  <div className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-black/5 text-ink">
                    <Bot className="h-4 w-4" aria-hidden />
                  </div>
                  <div className="flex items-center gap-1 rounded-2xl rounded-bl-md bg-black/5 px-4 py-3" aria-label="Assistant is typing">
                    <span className="h-2 w-2 animate-pulse rounded-full bg-ink-mute" />
                    <span className="h-2 w-2 animate-pulse rounded-full bg-ink-mute [animation-delay:150ms]" />
                    <span className="h-2 w-2 animate-pulse rounded-full bg-ink-mute [animation-delay:300ms]" />
                  </div>
                </div>
              )}
            </>
          )}
          <div ref={bottomRef} />
        </div>

        <form onSubmit={onSubmit} className="flex items-end gap-2 border-t border-black/10 p-3 sm:p-4">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={onKeyDown}
            rows={1}
            maxLength={1000}
            placeholder="Ask about calories or nutrition…"
            aria-label="Your message"
            className="max-h-32 min-h-[2.75rem] flex-1 resize-none rounded-xl border border-black/10 bg-white px-3.5 py-2.5 text-[0.95rem] text-ink outline-none focus:border-black/30"
          />
          <Button type="submit" disabled={loading || !input.trim()} leftIcon={<Send className="h-4 w-4" />}>
            Send
          </Button>
        </form>
      </section>
    </PageContainer>
  );
}