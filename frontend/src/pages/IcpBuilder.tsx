import { useEffect, useState } from 'react';
import { ICP, OUTREACH_FILTERS, SEARCH_OFF, Status, req } from '../api';
import { Field, LiveButton, Notice, useAction } from '../components/ui';

type Props = { status: Status; icp: ICP; setIcp: (v: ICP) => void; onUse: (v: ICP) => void; onDataChanged: () => void };
const TEXT_FIELDS: [keyof ICP, string, string][] = [
  ['name', 'ICP name', 'e.g. Education platforms (North America)'],
  ['industry', 'Industry', 'Comma-separated, e.g. Education technology, Government software'],
  ['location', 'Location', 'Comma-separated, e.g. United States, Canada'],
  ['size', 'Employee range', 'e.g. 50-1000 (leave blank if unknown)'],
  ['funding', 'Funding', 'Optional'],
  ['query', 'Search query', 'Used only for live public search'],
];

export default function IcpBuilder({ status, icp, setIcp, onUse, onDataChanged }: Props) {
  const [segments, setSegments] = useState<any[]>([]);
  const [provider, setProvider] = useState('');
  const [profiles, setProfiles] = useState<ICP[]>([]);
  const { busy, note, run } = useAction();
  const set = (k: keyof ICP, v: string | number) => setIcp({ ...icp, [k]: v });

  useEffect(() => { req<ICP[]>('/profiles').then(setProfiles).catch(() => {}); }, []);

  return (
    <>
      <section>
        <h2>1. Product capabilities</h2>
        <textarea rows={2} value={icp.capabilities} onChange={e => set('capabilities', e.target.value)} />
        <div className="row">
          <button disabled={busy} onClick={() => run(async () => {
            const r = await req('/recommend', 'POST', icp);
            setSegments(r.segments);
            setProvider(r.provider);
            return `${r.segments.length} market opportunities generated (${r.provider === 'offline' ? 'offline repository analysis' : r.provider}).`;
          })}>Generate market opportunities</button>
          {!status.ai_ready && <small className="tag">AI provider "{status.ai_provider}" is missing credentials</small>}
        </div>
        <Notice note={note} />
        {segments.length > 0 && (
          <>
            <h3>Market opportunities {provider === 'offline' && <small className="tag">from repository data</small>}</h3>
            <div className="cards">
              {segments.map((s, i) => (
                <div className="card" key={i}>
                  <b>{s.industry}</b> <span className="pill muted">{s.strategy}</span>
                  <p>{s.reason}</p>
                  {s.location && <small>Locations in data: {s.location}</small>}
                  <button onClick={() => setIcp({
                    ...icp, name: s.industry + (s.location ? ` (${s.location})` : ''), industry: s.industry,
                    location: s.location, size: s.size, funding: s.funding, query: s.query,
                  })}>Use as ICP</button>
                </div>
              ))}
            </div>
          </>
        )}
      </section>

      <section>
        <h2>2. Ideal customer profile</h2>
        {profiles.length > 0 && (
          <div className="row">
            <small>Load a saved ICP:</small>
            {profiles.map(p => <button className="chip" key={p.id} onClick={() => setIcp({ ...icp, ...p })}>{p.name || p.industry}</button>)}
          </div>
        )}
        <div className="grid">
          {TEXT_FIELDS.map(([k, label, hint]) => (
            <Field key={k} label={label}><input value={String(icp[k] ?? '')} placeholder={hint} onChange={e => set(k, e.target.value)} /></Field>
          ))}
          <Field label="Qualification target">
            <input type="number" min={1} max={500} value={icp.target} onChange={e => set('target', Number(e.target.value))} />
          </Field>
          <Field label="Outreach filter">
            <select value={icp.outreach_filter} onChange={e => set('outreach_filter', e.target.value)}>
              {OUTREACH_FILTERS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </Field>
        </div>
        <div className="row">
          <button disabled={busy} onClick={() => run(async () => {
            const r = await req('/profiles', 'POST', icp);
            setProfiles(await req('/profiles'));
            return `ICP saved (#${r.id}). Select it in Demo Workspace or ICP Qualification.`;
          })}>Save ICP</button>
          <button className="secondary" onClick={() => onUse(icp)}>View matching companies</button>
          <LiveButton available={status.search} offReason={SEARCH_OFF} disabled={busy || !icp.query}
            onClick={() => run(async () => {
              const r = await req('/discover', 'POST', icp);
              onDataChanged();
              return `${r.added} new candidates added. ${r.note}`;
            })}>Search public sources</LiveButton>
        </div>
      </section>
    </>
  );
}
