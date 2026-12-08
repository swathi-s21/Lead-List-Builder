import { useEffect, useState } from 'react';
import { Company, ICP, Status, req } from '../api';
import { Field, Notice, useAction } from '../components/ui';

const KINDS: [string, string, keyof Status][] = [
  ['accessibility', 'Homepage accessibility monitoring', 'scanning'],
  ['discovery', 'Saved ICP discovery (live search)', 'search'],
  ['radar', 'Company signal monitoring (live search)', 'search'],
];

export default function Automation({ status, companies }: { status: Status; companies: Company[] }) {
  const [data, setData] = useState<any>({ schedules: [], runs: [] });
  const [profiles, setProfiles] = useState<ICP[]>([]);
  const [kind, setKind] = useState('accessibility');
  const [target, setTarget] = useState('');
  const [hours, setHours] = useState(168);
  const { busy, note, run } = useAction();

  const load = async () => {
    const [d, p] = await Promise.all([req('/automation'), req<ICP[]>('/profiles')]);
    setData(d); setProfiles(p);
  };
  useEffect(() => { run(load); const t = setInterval(() => load().catch(() => {}), 10000); return () => clearInterval(t); }, []);

  const needs = KINDS.find(k => k[0] === kind)![2];
  const validHours = Number.isInteger(hours) && hours >= 1 && hours <= 720;
  const create = () => run(async () => {
    await req('/automation', 'POST', { kind, hours, profile_id: kind === 'discovery' ? Number(target) : null, domain: kind === 'discovery' ? null : target });
    await load();
    return 'Paused schedule created. Enable it or use Run now.';
  });
  const act = (path: string, method: string, msg: string) => run(async () => { await req(path, method); await load(); return msg; });

  return (
    <>
      <section>
        <h2>Create a schedule</h2>
        <p className="muted">Jobs run only while the backend is running, one at a time. Missed runs are not replayed after a restart.</p>
        <div className="grid">
          <Field label="Job type">
            <select value={kind} onChange={e => { setKind(e.target.value); setTarget(''); }}>
              {KINDS.map(([v, l, cap]) => <option key={v} value={v}>{l}{status[cap] ? '' : ' — unavailable'}</option>)}
            </select>
          </Field>
          <Field label="Target">
            <select value={target} onChange={e => setTarget(e.target.value)}>
              <option value="">Select target</option>
              {kind === 'discovery'
                ? profiles.map(p => <option key={p.id} value={p.id}>{p.name || p.industry}</option>)
                : companies.map(c => <option key={c.domain} value={c.domain}>{c.name}</option>)}
            </select>
          </Field>
          <Field label="Every (hours)"><input type="number" min={1} max={720} value={hours} onChange={e => setHours(Number(e.target.value))} /></Field>
        </div>
        {!status[needs] && <p className="notice info">{needs === 'search'
          ? 'This job type needs BRAVE_SEARCH_API_KEY. You can still create it paused, but runs will fail until search is configured.'
          : 'Scanning is unavailable on this machine; runs will fail until Playwright and axe-core are installed.'}</p>}
        <button disabled={busy || !target || !validHours} onClick={create}>Create paused schedule</button>
        <Notice note={note} />
      </section>
      <section>
        <h2>Schedules</h2>
        {!data.schedules.length && <p className="muted">No schedules yet.</p>}
        {data.schedules.map((s: any) => (
          <div className="card" key={s.id}>
            <b>#{s.id} {s.kind} · {s.target}</b>
            <small>Every {s.hours} h · {s.enabled ? 'Enabled' : 'Paused'} · Next run: {s.next_run ? new Date(s.next_run).toLocaleString() : '—'}</small>
            <div className="row">
              <button className="secondary" disabled={busy} onClick={() => act(`/automation/${s.id}?enabled=${!s.enabled}`, 'PATCH', s.enabled ? 'Schedule paused.' : 'Schedule enabled.')}>{s.enabled ? 'Pause' : 'Enable'}</button>
              <button disabled={busy} onClick={() => act(`/automation/${s.id}/run`, 'POST', 'Run finished; see history below.')}>Run now</button>
            </div>
          </div>
        ))}
      </section>
      <section>
        <h2>Recent runs</h2>
        <p className="muted">{data.runs.filter((r: any) => r.status === 'Completed').length} completed · {data.runs.filter((r: any) => r.status === 'Failed').length} failed (latest 100)</p>
        {data.runs.map((r: any) => (
          <details key={r.id}>
            <summary>Schedule #{r.schedule_id} · <b>{r.status}</b> · {new Date(r.started).toLocaleString()}</summary>
            <pre>{r.result ? JSON.stringify(JSON.parse(r.result), null, 2) : 'In progress'}</pre>
          </details>
        ))}
      </section>
    </>
  );
}
