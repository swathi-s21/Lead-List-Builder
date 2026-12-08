import { useEffect, useState } from 'react';
import { API, ICP, SEARCH_OFF, Status, req } from '../api';
import { Field, LiveButton, Metrics, Notice, Pill, useAction } from '../components/ui';

const WALKTHROUGH = [
  ['Overview', 'Show repository coverage and the reported campaign history.'],
  ['Outreach History', 'Show the 12 previously contacted companies; they are excluded from qualification.'],
  ['ICP Builder', 'Generate market opportunities from the repository, use one, and save it as an ICP.'],
  ['Demo Workspace', 'Pick the ICP and review the advisory criteria checks below.'],
  ['ICP Qualification', 'Complete a company\'s facts and evidence URLs, write a rationale, record Match or Reject.'],
  ['Export', 'Download the matches for that ICP as CSV.'],
  ['Opportunity Radar', 'Add a reviewed signal manually and show the heuristic score.'],
  ['Accessibility', 'Run a scan of a public homepage (needs internet), then show findings.'],
  ['Automation', 'Create a paused recurring schedule. Nothing is sent.'],
];

export default function DemoWorkspace({ status, onDataChanged }: { status: Status; onDataChanged: () => void }) {
  const [profiles, setProfiles] = useState<ICP[]>([]);
  const [id, setId] = useState('');
  const [data, setData] = useState<any>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [sources, setSources] = useState<Record<string, any>>({});
  const { busy, note, setNote, run } = useAction();

  async function loadProfiles(selectFirst = false) {
    const p = await req<ICP[]>('/profiles');
    setProfiles(p);
    if (selectFirst && p.length && !id) setId(String(p[0].id));
  }
  useEffect(() => { run(() => loadProfiles(true)); }, []);
  useEffect(() => {
    setData(null); setSelected([]); setSources({});
    // Load without the action runner so a just-shown success message isn't cleared.
    if (id) req('/qualification/' + id).then(setData).catch(e => setNote({ text: e.message, kind: 'error' }));
  }, [id]);

  const prepare = () => run(async () => {
    const r = await req('/demo/setup', 'POST', {});
    await loadProfiles(true);
    if (id) setData(await req('/qualification/' + id));
    onDataChanged();
    return r.added || r.outreach_records ? `Loaded ${r.added} companies and ${r.outreach_records} outreach records.`
      : 'Demo workspace is already prepared; nothing new to load.';
  });
  const reset = () => {
    if (!confirm('Reset all data? This deletes every edit, decision, signal, scan and schedule, then reloads the demo dataset.')) return;
    run(async () => {
      const r = await req('/demo/reset', 'POST', {});
      setId('');
      await loadProfiles();
      setId(String(r.profile_ids[0]));
      onDataChanged();
      return 'Demo data reset to its starting state.';
    });
  };

  const icp = profiles.find(p => String(p.id) === id);
  return (
    <>
      <section>
        <h2>Demo dataset</h2>
        <p>
          44 companies from the public company feed plus 12 simulated outreach records, and four starter ICPs.
          Firmographics are unverified: most sizes are unknown and must be completed during qualification.
        </p>
        {status.mode === 'offline' && (
          <p className="notice info">
            Offline mode: recommendations come from the repository itself, and search-based evidence is turned off.
            Every other step works without credentials.
          </p>
        )}
        <div className="row">
          <button disabled={busy} onClick={prepare}>Prepare demo workspace</button>
          <button disabled={busy} className="secondary" onClick={reset}>Reset demo data</button>
          <Field label="Saved ICP">
            <select disabled={busy} value={id} onChange={e => setId(e.target.value)}>
              <option value="">Select ICP</option>
              {profiles.map(p => <option key={p.id} value={p.id}>{p.name || p.industry} (#{p.id})</option>)}
            </select>
          </Field>
        </div>
        <Notice note={note} />
      </section>

      {data && icp && (
        <section>
          <h2>{icp.name}</h2>
          <dl className="criteria">
            {(['industry', 'location', 'size', 'funding'] as const).map(k => (
              <div key={k}><dt>{k}</dt><dd>{icp[k] || 'Any'}</dd></div>
            ))}
          </dl>
          <Metrics items={[
            ['Eligible candidates', data.rows.length, 'no recorded outreach'],
            ['Industry matches', data.potential, 'advisory'],
            ['Qualified', `${data.qualified} / ${data.target}`],
            ['Remaining to target', data.remaining],
          ]} />
          <progress max={data.target} value={data.qualified} />
          <div className="row">
            <a className="button" href={`${API}/qualification/${id}/export.csv`}>Export matches for this ICP</a>
            <LiveButton available={status.search} offReason={SEARCH_OFF} disabled={busy || !selected.length}
              onClick={() => run(async () => { setSources(await req('/demo/bulk-evidence', 'POST', { domains: selected })); })}>
              Find evidence for selected ({selected.length}/10)
            </LiveButton>
          </div>
          <p className="muted">Checks compare known facts with the ICP text. They are hints, never automatic approval.
            Record decisions in ICP Qualification.</p>
          <div className="scroll">
            <table>
              <thead><tr>{(status.search ? ['Select'] : []).concat(['Company', 'Industry', 'Location', 'Size', 'Funding', 'Decision']).map(k => <th key={k}>{k}</th>)}</tr></thead>
              <tbody>
                {[...data.rows].sort((a: any, b: any) => rank(a) - rank(b)).map((r: any) => (
                  <tr key={r.domain}>
                    {status.search && <td><input type="checkbox" aria-label={'Select ' + r.name}
                      disabled={busy || (!selected.includes(r.domain) && selected.length >= 10)}
                      checked={selected.includes(r.domain)}
                      onChange={e => setSelected(old => e.target.checked ? [...old, r.domain] : old.filter(x => x !== r.domain))} /></td>}
                    <td>{r.name}<small>{r.industry} · {r.location}</small></td>
                    {['industry', 'location', 'size', 'funding'].map(k => <td key={k}><Pill value={r.checks[k]} /></td>)}
                    <td><Pill value={r.decision} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {Object.entries(sources).map(([d, v]) => (
            <section key={d} className="nested">
              <h3>{d}</h3>
              {v.error || Object.entries(v.sources || {}).map(([k, items]: [string, any]) => (
                <div key={k}><b>{k}</b>{items.map((s: any, i: number) =>
                  <p key={i}><a href={s.url} target="_blank" rel="noreferrer">{s.title}</a><small>{s.snippet}</small></p>)}</div>
              ))}
            </section>
          ))}
        </section>
      )}

      <section>
        <h2>Suggested demo walkthrough</h2>
        <ol className="steps">{WALKTHROUGH.map(([t, d]) => <li key={t}><b>{t}</b> — {d}</li>)}</ol>
      </section>
    </>
  );
}

const ORDER: Record<string, number> = { 'Potential match': 0, 'Review needed': 1, Unknown: 2, 'Outside range': 3, Optional: 1 };
function rank(r: any) {
  return (r.decision === 'Match' ? -10 : 0) + (ORDER[r.checks.industry] ?? 2) * 2 + (ORDER[r.checks.location] ?? 2) * 0.5;
}
