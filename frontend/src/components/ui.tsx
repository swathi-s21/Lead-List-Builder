import { ReactNode, useState } from 'react';

export type Note = { text: string; kind: 'ok' | 'error' | 'info' } | null;

/** Message state plus a runner that sets busy, catches errors and reports them. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note>(null);
  async function run(fn: () => Promise<string | void>) {
    setBusy(true);
    setNote(null);
    try {
      const msg = await fn();
      if (msg) setNote({ text: msg, kind: 'ok' });
    } catch (e) {
      setNote({ text: e instanceof Error ? e.message : String(e), kind: 'error' });
    } finally {
      setBusy(false);
    }
  }
  return { busy, note, setNote, run };
}

export function Notice({ note }: { note: Note }) {
  if (!note) return null;
  return <p role="status" className={'notice ' + note.kind}>{note.text}</p>;
}

export function Metrics({ items }: { items: [string, ReactNode, string?][] }) {
  return (
    <div className="metrics">
      {items.map(([label, value, hint]) => (
        <div className="metric" key={label}>
          <small>{label}</small>
          <strong>{value}</strong>
          {hint && <small>{hint}</small>}
        </div>
      ))}
    </div>
  );
}

/** A button for a live-only feature: disabled with an explanation when the feature is off. */
export function LiveButton({ available, offReason, children, disabled, onClick }: {
  available: boolean; offReason: string; children: ReactNode; disabled?: boolean; onClick: () => void;
}) {
  return (
    <span className="live-button">
      <button disabled={disabled || !available} onClick={onClick} title={available ? undefined : offReason}>{children}</button>
      {!available && <small className="tag">Live only</small>}
    </span>
  );
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}</label>;
}

const CHECK_CLASS: Record<string, string> = {
  'Potential match': 'good', 'Review needed': 'warn', 'Outside range': 'bad', Unknown: 'muted', Optional: 'muted',
  Match: 'good', Reject: 'bad', Pending: 'muted',
};
export function Pill({ value }: { value: string }) {
  return <span className={'pill ' + (CHECK_CLASS[value] || 'muted')}>{value}</span>;
}
