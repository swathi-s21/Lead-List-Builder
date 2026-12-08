import { useState } from 'react';
import { API, Company, ICP, OUTREACH_FILTERS, outreachMatch, req } from '../api';
import { Field, Notice, useAction } from '../components/ui';

type View = 'Companies' | 'Outreach History' | 'Watchlist';
type Props = { view: View; rows: Company[]; icp: ICP; setIcp: (v: ICP) => void; reload: () => Promise<void> };
const FILTER_KEYS = ['industry', 'location', 'size', 'funding'] as const;
const OUTREACH = ['Unknown', 'Not contacted', 'Contacted', 'No response', 'Interested', 'Declined'];

/** Comma-separated criteria: a value matches if it contains any of the terms. */
function matches(value: unknown, terms: string) {
  const options = terms.split(',').map(t => t.trim().toLowerCase()).filter(Boolean);
  return !options.length || options.some(t => String(value ?? '').toLowerCase().includes(t));
}

export default function CompanyTable({ view, rows, icp, setIcp, reload }: Props) {
  const [review, setReview] = useState('');
  const { busy, note, run } = useAction();
  const history = view === 'Outreach History';
  const filter = history ? 'contacted' : view === 'Watchlist' ? 'all' : icp.outreach_filter;

  const visible = rows.filter(r =>
    (history || FILTER_KEYS.every(k => matches(r[k], icp[k])))
    && outreachMatch(r, filter)
    && (history || !review || r.review_status === review)
    && (view !== 'Watchlist' || r.watch));

  const patch = (r: Company, values: Record<string, unknown>) =>
    run(async () => { await req('/companies/' + r.domain, 'PATCH', values); await reload(); return `${r.name} updated.`; });
  const text = (r: Company, k: string) => (
    <input key={r.domain + k + r[k]} defaultValue={r[k]} aria-label={`${r.name} ${k}`}
      onBlur={e => { if (e.target.value !== r[k]) patch(r, { [k]: e.target.value }); }} />
  );
  const exportParams = new URLSearchParams(history
    ? { outreach_filter: 'contacted', view }
    : { ...Object.fromEntries(FILTER_KEYS.map(k => [k, icp[k]])), outreach_filter: filter, view, review_status: review });
  const active = !history && FILTER_KEYS.some(k => icp[k]);

  return (
    <section>
      {!history && (
        <div className="grid compact">
          {FILTER_KEYS.map(k => (
            <Field key={k} label={k}><input value={icp[k]} placeholder="Any" onChange={e => setIcp({ ...icp, [k]: e.target.value })} /></Field>
          ))}
          {view === 'Companies' && (
            <Field label="Outreach">
              <select value={icp.outreach_filter} onChange={e => setIcp({ ...icp, outreach_filter: e.target.value })}>
                {OUTREACH_FILTERS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </Field>
          )}
          <Field label="Review status">
            <select value={review} onChange={e => setReview(e.target.value)}>
              {['', 'Candidate', 'Reviewed match', 'Rejected'].map(x => <option key={x} value={x}>{x || 'All'}</option>)}
            </select>
          </Field>
        </div>
      )}
      <div className="toolbar">
        <b>{visible.length} {visible.length === 1 ? 'company' : 'companies'}</b>
        {active && <button className="secondary" onClick={() => setIcp({ ...icp, industry: '', location: '', size: '', funding: '' })}>Clear filters</button>}
        <a className="button" href={`${API}/export?${exportParams}`}>Export visible as CSV</a>
        <button className="secondary" disabled={busy} onClick={() => run(async () => { await reload(); })}>Refresh</button>
      </div>
      <Notice note={note} />
      {history && <p className="muted">Real company names with simulated attempts and no-response outcomes. Actual contact history is unknown.</p>}
      <div className="scroll">
        <table>
          <thead><tr>{['Company', 'Industry', 'Size', 'Location', 'Funding', 'Evidence / notes', 'Signal', 'Outreach', 'Attempts', 'Provenance', 'Review', 'Watch'].map(x => <th key={x}>{x}</th>)}</tr></thead>
          <tbody>
            {visible.map(r => (
              <tr key={r.domain}>
                <td><a href={'https://' + r.domain} target="_blank" rel="noreferrer">{r.name}</a><small>{r.domain}</small></td>
                {FILTER_KEYS.map(k => <td key={k}>{text(r, k)}</td>)}
                <td className="notes">{r.evidence !== 'Unknown' && <a href={r.evidence} target="_blank" rel="noreferrer">Source</a>}<small>{r.reason}</small></td>
                <td>{text(r, 'signal')}</td>
                <td><select value={r.outreach} onChange={e => patch(r, { outreach: e.target.value })}>{OUTREACH.map(x => <option key={x}>{x}</option>)}</select></td>
                <td><input type="number" min="0" step="1" className="narrow" key={r.domain + r.attempts} defaultValue={r.attempts}
                  onBlur={e => { const n = Number(e.target.value); if (Number.isInteger(n) && n >= 0 && n !== r.attempts) patch(r, { attempts: n }); }} /></td>
                <td>
                  <select value={r.outreach_provenance} onChange={e => patch(r, { outreach_provenance: e.target.value })}>
                    {['Unknown', 'Simulated', 'User supplied'].map(x => <option key={x}>{x}</option>)}
                  </select>
                  {!!r.demo_history && <small>Demo record</small>}
                </td>
                <td><select value={r.review_status} onChange={e => patch(r, { review_status: e.target.value })}>
                  {['Candidate', 'Reviewed match', 'Rejected'].map(x => <option key={x}>{x}</option>)}</select></td>
                <td><input type="checkbox" aria-label={`Watch ${r.name}`} checked={!!r.watch} onChange={e => patch(r, { watch: +e.target.checked })} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        {!visible.length && <p className="muted">No companies match.{active && ' Try clearing the filters.'}</p>}
      </div>
    </section>
  );
}
