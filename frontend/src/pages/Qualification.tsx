import { useEffect, useState } from 'react';
import { API, ICP, SEARCH_OFF, Status, req } from '../api';
import { Field, LiveButton, Metrics, Notice, Pill, useAction } from '../components/ui';

const FIELDS = ['name', 'industry', 'size', 'location'] as const;
const blankish = (v: string) => !v || ['unknown', 'n/a'].includes(v.trim().toLowerCase());

export default function Qualification({ status, onDataChanged }: { status: Status; onDataChanged: () => void }) {
  const [profiles, setProfiles] = useState<ICP[]>([]);
  const [id, setId] = useState('');
  const [data, setData] = useState<any>(null);
  const [domain, setDomain] = useState('');
  const [values, setValues] = useState<Record<string, string>>({});
  const [evidence, setEvidence] = useState<Record<string, string>>({});
  const [reason, setReason] = useState('');
  const [sources, setSources] = useState<Record<string, any[]>>({});
  const { busy, note, run } = useAction();

  useEffect(() => { run(async () => setProfiles(await req('/profiles'))); }, []);
  const load = async (p = id) => setData(await req('/qualification/' + p));
  useEffect(() => { setData(null); setDomain(''); setSources({}); if (id) run(() => load(id)); }, [id]);

  function select(d: string) {
    setDomain(d);
    setSources({});
    const r = data.rows.find((x: any) => x.domain === d);
    if (!r) return;
    setValues(Object.fromEntries(FIELDS.map(k => [k, r[k]])));
    setEvidence(r.field_evidence || {});
    setReason(r.qualification_reason || '');
  }
  const decide = (decision: string) => run(async () => {
    const r = data.rows.find((x: any) => x.domain === domain);
    const changed = Object.fromEntries(FIELDS.filter(k => values[k] !== r[k]).map(k => [k, values[k]]));
    if (Object.keys(changed).length) await req('/companies/' + domain, 'PATCH', changed);
    await req(`/qualification/${id}/${domain}`, 'PUT', { decision, evidence, reason });
    await load();
    onDataChanged();
    return `${r.name}: ${decision} saved.`;
  });

  const icp = profiles.find(p => String(p.id) === id);
  const row = data?.rows.find((x: any) => x.domain === domain);
  return (
    <>
      <section>
        <Field label="Saved ICP">
          <select value={id} onChange={e => setId(e.target.value)}>
            <option value="">Select saved ICP</option>
            {profiles.map(p => <option key={p.id} value={p.id}>{p.name || p.industry} (#{p.id})</option>)}
          </select>
        </Field>
        {!row && <Notice note={note} />}
        {data && icp && (
          <>
            <dl className="criteria">
              {(['industry', 'location', 'size', 'funding'] as const).map(k => <div key={k}><dt>{k}</dt><dd>{icp[k] || 'Any'}</dd></div>)}
            </dl>
            <Metrics items={[['Qualified', `${data.qualified} / ${data.target}`], ['Rejected', data.rejected], ['Eligible', data.rows.length]]} />
            <progress max={data.target} value={data.qualified} />
            <p><a className="button" href={`${API}/qualification/${id}/export.csv`}>Export this ICP's matches</a></p>
            <p className="muted">Companies with recorded outreach are excluded. Unknown outreach history is not proof of no prior contact.
              Changing a company's name, industry, size or location resets its decision to Pending.</p>
          </>
        )}
      </section>

      {data && (
        <section>
          <h2>Review a company</h2>
          <Field label="Company">
            <select value={domain} onChange={e => select(e.target.value)}>
              <option value="">Select company</option>
              {data.rows.map((r: any) => <option key={r.domain} value={r.domain}>
                {r.name} — {r.decision}{r.checks.industry === 'Potential match' ? ' · industry match' : ''}</option>)}
            </select>
          </Field>
          {row && (
            <>
              <p>
                <a href={'https://' + row.domain} target="_blank" rel="noreferrer">{row.domain}</a>{' '}
                · Industry <Pill value={row.checks.industry} /> · Location <Pill value={row.checks.location} />
              </p>
              <div className="row">
                <LiveButton available={status.search} offReason={SEARCH_OFF} disabled={busy}
                  onClick={() => run(async () => { setSources(await req('/enrichment/' + domain, 'POST')); })}>Find public evidence</LiveButton>
                <button className="secondary" onClick={() => setEvidence(Object.fromEntries(FIELDS.map(k => [k, evidence[k] || 'https://' + domain])))}>
                  Use company website for empty evidence
                </button>
              </div>
              <div className="review-grid">
                {FIELDS.map(k => (
                  <div className="review-field" key={k}>
                    <Field label={k}>
                      <input className={blankish(values[k]) ? 'missing' : ''} value={values[k] || ''}
                        onChange={e => setValues({ ...values, [k]: e.target.value })} />
                    </Field>
                    <Field label="Evidence URL">
                      <input type="url" value={evidence[k] || ''} placeholder="https://…" onChange={e => setEvidence({ ...evidence, [k]: e.target.value })} />
                    </Field>
                    {(sources[k] || []).map((s: any, i: number) => (
                      <div className="source" key={i}>
                        <a href={s.url} target="_blank" rel="noreferrer">{s.title}</a><small>{s.snippet}</small>
                        <button className="chip" onClick={() => setEvidence({ ...evidence, [k]: s.url })}>Use this source</button>
                      </div>
                    ))}
                  </div>
                ))}
              </div>
              <Field label="Fit rationale against this ICP">
                <textarea rows={3} value={reason} onChange={e => setReason(e.target.value)} />
              </Field>
              <div className="row">
                {['Match', 'Reject', 'Pending'].map(d => <button key={d} disabled={busy} className={d === 'Match' ? '' : 'secondary'} onClick={() => decide(d)}>{d}</button>)}
              </div>
              <Notice note={note} />
            </>
          )}
        </section>
      )}
    </>
  );
}
