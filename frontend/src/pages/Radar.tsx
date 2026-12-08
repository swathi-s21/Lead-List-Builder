import { useEffect, useState } from 'react';
import { SEARCH_OFF, Status, req } from '../api';
import { Field, LiveButton, Notice, useAction } from '../components/ui';

const BLANK = { title: '', source: '', date: '', kind: 'Accessibility', reason: '', reviewed: false };
const KINDS = ['Accessibility', 'Product release', 'Business change', 'Hiring', 'Procurement', 'Other'];

export default function Radar({ status }: { status: Status }) {
  const [rows, setRows] = useState<any[]>([]);
  const [domain, setDomain] = useState('');
  const [form, setForm] = useState<any>(BLANK);
  const [editing, setEditing] = useState<number | null>(null);
  const [filter, setFilter] = useState('signals');
  const { busy, note, run } = useAction();
  const load = async () => setRows(await req('/radar'));
  useEffect(() => { run(load); }, []);

  const save = () => run(async () => {
    const body = { ...form, date: form.date || null };
    if (editing) await req(`/radar/${domain}/signals/${editing}`, 'PATCH', body);
    else await req(`/radar/${domain}/signals`, 'POST', body);
    setForm(BLANK); setEditing(null);
    await load();
    return 'Signal saved.';
  });

  const visible = rows.filter(r => filter === 'all' || (filter === 'signals' && r.signals.length)
    || (filter === 'reengage' && r.attempts > 0 && r.signals.some((s: any) => s.reviewed && s.date)));
  const company = rows.find(r => r.domain === domain);
  return (
    <>
      <section>
        <h2>Record a business signal</h2>
        <p className="muted">Scores are heuristics. Fit reflects review status (100 reviewed match, 0 rejected); opportunity rewards
          reviewed evidence, recency and a written reason. Neither predicts buying intent.</p>
        <div className="row">
          <Field label="Company">
            <select value={domain} onChange={e => { setDomain(e.target.value); setForm(BLANK); setEditing(null); }}>
              <option value="">Select company</option>
              {rows.map(r => <option key={r.domain} value={r.domain}>{r.name}</option>)}
            </select>
          </Field>
          <LiveButton available={status.search} offReason={SEARCH_OFF} disabled={!domain || busy}
            onClick={() => run(async () => { const r = await req(`/radar/${domain}/discover`, 'POST'); await load(); return `${r.added} signal candidates found. ${r.note}`; })}>
            Search public signals
          </LiveButton>
        </div>
        <Notice note={note} />
        {company && (
          <form onSubmit={e => { e.preventDefault(); save(); }}>
            <h3>{editing ? 'Review signal' : `Add evidence for ${company.name}`}</h3>
            <div className="grid">
              <Field label="Title"><input required value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} /></Field>
              <Field label="Source URL"><input required type="url" value={form.source} placeholder="https://…" onChange={e => setForm({ ...form, source: e.target.value })} /></Field>
              <Field label="Event date"><input type="date" value={form.date} onChange={e => setForm({ ...form, date: e.target.value })} /></Field>
              <Field label="Kind"><select value={form.kind} onChange={e => setForm({ ...form, kind: e.target.value })}>{KINDS.map(k => <option key={k}>{k}</option>)}</select></Field>
            </div>
            <Field label="Why it matters"><input value={form.reason} onChange={e => setForm({ ...form, reason: e.target.value })} /></Field>
            <label className="check"><input type="checkbox" checked={form.reviewed} onChange={e => setForm({ ...form, reviewed: e.target.checked })} />
              I reviewed the company relevance and evidence</label>
            <div className="row">
              <button disabled={busy}>Save signal</button>
              {editing && <button type="button" className="secondary" onClick={() => { setForm(BLANK); setEditing(null); }}>Cancel</button>}
            </div>
          </form>
        )}
      </section>
      <section>
        <div className="toolbar">
          <h2>Opportunity repository</h2>
          <select value={filter} onChange={e => setFilter(e.target.value)} aria-label="Radar filter">
            <option value="signals">Companies with signals</option>
            <option value="all">All companies</option>
            <option value="reengage">Previously contacted, with a reviewed dated signal</option>
          </select>
        </div>
        {!visible.length && <p className="muted">No signals yet. Select a company above and add one.</p>}
        {visible.map(r => (
          <div className="card" key={r.domain}>
            <h3>{r.name}</h3>
            <p className="muted">Fit: {r.fit_score ?? 'Unknown'} · Opportunity: {r.opportunity_score ?? 'Unknown'} · Outreach: {r.outreach} ({r.outreach_provenance})</p>
            {r.signals.map((s: any) => (
              <div className="signal" key={s.id}>
                <b>{s.title}</b>
                <small>{s.kind} · {s.date || 'Date unknown'} · {s.reviewed ? 'Reviewed' : 'Unreviewed'} · Score {s.score ?? '—'}</small>
                {s.reason && <p>{s.reason}</p>}
                <a href={s.source} target="_blank" rel="noreferrer">Evidence</a>{' '}
                <button className="chip" onClick={() => { setDomain(r.domain); setEditing(s.id); setForm({ ...s, date: s.date || '', reviewed: !!s.reviewed }); window.scrollTo(0, 0); }}>Review / edit</button>
              </div>
            ))}
          </div>
        ))}
      </section>
    </>
  );
}
