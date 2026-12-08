import { useEffect, useState } from 'react';
import { req } from '../api';
import { Metrics, Notice, useAction } from '../components/ui';

export default function Overview() {
  const [o, setO] = useState<any>(null);
  const { note, run } = useAction();
  useEffect(() => { run(async () => setO(await req('/overview'))); }, []);
  if (!o) return <Notice note={note} />;
  const maxIndustry = Math.max(1, ...o.industries.map((s: any) => s.total));
  const maxCampaign = Math.max(1, ...o.campaign.industries.map(([, v]: [string, number]) => v));
  return (
    <>
      <Metrics items={[
        ['Companies in repository', o.repository],
        ['Uncontacted candidates', o.candidates],
        ['Already contacted', o.contacted, `${o.demo_history} simulated records`],
        ['Industries', o.industries.length],
        ['Campaign emails sent', o.campaign.emails_sent, 'reported'],
        ['Campaign reference entries', o.campaign.reference_entries, 'reported'],
      ]} />
      <section>
        <h2>Repository by industry</h2>
        <p className="muted">Bar length is total companies; the darker part is uncontacted candidates.</p>
        <div className="bars">
          {o.industries.map((s: any) => (
            <div className="bar" key={s.industry}>
              <span>{s.industry}</span>
              <div className="track" style={{ width: `${(s.total / maxIndustry) * 100}%` }}>
                <i style={{ width: `${(s.candidates / s.total) * 100}%` }} />
              </div>
              <small>{s.candidates} of {s.total}</small>
            </div>
          ))}
        </div>
      </section>
      <section>
        <h2>Reported campaign history</h2>
        <p className="muted">{o.campaign.note}</p>
        <div className="bars">
          {o.campaign.industries.map(([k, v]: [string, number]) => (
            <div className="bar" key={k}>
              <span>{k}</span>
              <div className="track" style={{ width: `${(v / maxCampaign) * 100}%` }}><i style={{ width: '100%' }} /></div>
              <small>{v}</small>
            </div>
          ))}
        </div>
      </section>
    </>
  );
}
