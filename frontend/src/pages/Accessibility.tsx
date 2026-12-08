import { useEffect, useState } from 'react';
import { Company, Status, req } from '../api';
import { Field, Metrics, Notice, useAction } from '../components/ui';

export default function Accessibility({ status, companies }: { status: Status; companies: Company[] }) {
  const [domain, setDomain] = useState('');
  const [path, setPath] = useState('/');
  const [history, setHistory] = useState<any[]>([]);
  const { busy, note, setNote, run } = useAction();
  const load = async () => setHistory(await req('/accessibility'));
  useEffect(() => { run(load); }, []);

  const scan = () => {
    setNote({ text: 'Scanning the public page… this can take up to a minute.', kind: 'info' });
    run(async () => {
      const r = await req(`/accessibility/${encodeURIComponent(domain)}/scan`, 'POST', { path });
      await load();
      return `Scan finished: ${r.status}.`;
    });
  };
  const shown = history.filter(s => !domain || s.domain === domain);
  return (
    <>
      <section>
        <p className="muted">Not a compliance determination: automated tools find only part of the barriers, and manual testing is required.
          Scans need an internet connection. Only scan public pages you are permitted to assess.</p>
        {!status.scanning && <p className="notice info">Scanning is unavailable: install Playwright with Chromium, and axe-core (npm install in frontend).</p>}
        <div className="row">
          <Field label="Company">
            <select value={domain} onChange={e => setDomain(e.target.value)}>
              <option value="">All companies</option>
              {companies.map(c => <option key={c.domain} value={c.domain}>{c.name}</option>)}
            </select>
          </Field>
          <Field label="Page path"><input value={path} onChange={e => setPath(e.target.value)} /></Field>
          <button disabled={!domain || busy || !status.scanning} onClick={scan}>Run accessibility scan</button>
        </div>
        <Notice note={note} />
      </section>
      <section>
        <h2>Assessment history</h2>
        {!shown.length && <p className="muted">{domain ? 'This company has not been assessed yet.' : 'No scans yet.'}</p>}
        {shown.map(s => (
          <div className="card" key={s.id}>
            <h3>{s.domain} — {s.status}</h3>
            <small>{new Date(s.scanned_at).toLocaleString()} · <a href={s.url} target="_blank" rel="noreferrer">{s.url}</a></small>
            {s.result.error ? <p className="notice error">{s.result.error}</p> : (
              <>
                <Metrics items={Object.entries(s.result.counts || {}).map(([k, v]) => [`${k} rules`, String(v)] as [string, string])} />
                <p className="muted">Counts are violated rules, not affected elements. {s.result.incomplete} rules need manual review.
                  Findings are added to Opportunity Radar as unreviewed signals.</p>
                {s.result.violations?.map((v: any) => (
                  <details key={v.id}>
                    <summary><b>{v.impact}</b>: {v.help} ({v.node_count} elements)</summary>
                    <p>{v.description} <a href={v.helpUrl} target="_blank" rel="noreferrer">Rule guidance</a></p>
                    <ul>{v.nodes.map((n: any, i: number) => <li key={i}><code>{JSON.stringify(n.target)}</code><small>{n.summary}</small></li>)}</ul>
                  </details>
                ))}
              </>
            )}
          </div>
        ))}
      </section>
    </>
  );
}
