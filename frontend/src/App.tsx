import { useCallback, useEffect, useState } from 'react';
import { BLANK_ICP, Company, ICP, Status, req } from './api';
import DemoWorkspace from './pages/DemoWorkspace';
import Overview from './pages/Overview';
import IcpBuilder from './pages/IcpBuilder';
import Qualification from './pages/Qualification';
import CompanyTable from './pages/CompanyTable';
import Radar from './pages/Radar';
import Accessibility from './pages/Accessibility';
import Automation from './pages/Automation';
import DataSources from './pages/DataSources';

const TABS = ['Demo Workspace', 'Overview', 'ICP Builder', 'ICP Qualification', 'Companies', 'Outreach History',
  'Watchlist', 'Opportunity Radar', 'Accessibility', 'Automation', 'Data Sources'] as const;
type Tab = typeof TABS[number];

const SUBTITLES: Record<Tab, string> = {
  'Demo Workspace': 'Prepare the dataset, pick an ICP and track qualification progress.',
  Overview: 'Repository coverage and reported campaign history.',
  'ICP Builder': 'Turn product capabilities into a saved ideal customer profile.',
  'ICP Qualification': 'Review each company against one saved ICP and record a decision.',
  Companies: 'Uncontacted candidates by default. Edit fields inline; changes save on blur.',
  'Outreach History': 'Companies with recorded outreach. Excluded from qualification.',
  Watchlist: 'Companies you are tracking.',
  'Opportunity Radar': 'Business signals per company, reviewed by a person before scoring.',
  Accessibility: 'Preliminary automated WCAG checks on one public page per scan.',
  Automation: 'Recurring jobs, paused by default. No outreach is ever sent.',
  'Data Sources': 'Import companies from a CSV file.',
};

export default function App() {
  const [tab, setTab] = useState<Tab>('Demo Workspace');
  const [status, setStatus] = useState<Status | null>(null);
  const [rows, setRows] = useState<Company[]>([]);
  const [icp, setIcp] = useState<ICP>(BLANK_ICP);
  const [error, setError] = useState('');

  const reload = useCallback(async () => {
    try {
      const [s, c] = await Promise.all([req<Status>('/status'), req<Company[]>('/companies')]);
      setStatus(s);
      setRows(c);
      setError('');
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);
  useEffect(() => { reload(); }, [reload]);

  const st: Status = status || { ai_provider: 'offline', ai_ready: true, search: false, scanning: false, mode: 'offline' };
  const useIcp = (next: ICP) => { setIcp(next); setTab('Companies'); };

  return (
    <>
      <header>
        <div>
          <b>LEAD LIST BUILDER</b>
          <span>Wally AX · Discovery workspace</span>
        </div>
        {status && (
          <div className="badges" aria-label="Feature status">
            <span className={'badge ' + (st.ai_ready ? 'on' : 'off')}>AI: {st.ai_provider}</span>
            <span className={'badge ' + (st.search ? 'on' : 'off')}>Search: {st.search ? 'live' : 'off'}</span>
            <span className={'badge ' + (st.scanning ? 'on' : 'off')}>Scans: {st.scanning ? 'ready' : 'off'}</span>
          </div>
        )}
      </header>
      <nav>
        {TABS.map(t => <button key={t} className={tab === t ? 'active' : ''} onClick={() => setTab(t)}>{t}</button>)}
      </nav>
      <main>
        <h1>{tab}</h1>
        <p className="muted">{SUBTITLES[tab]}</p>
        {error && <p className="notice error">{error}</p>}
        {tab === 'Demo Workspace' && <DemoWorkspace status={st} onDataChanged={reload} />}
        {tab === 'Overview' && <Overview />}
        {tab === 'ICP Builder' && <IcpBuilder status={st} icp={icp} setIcp={setIcp} onUse={useIcp} onDataChanged={reload} />}
        {tab === 'ICP Qualification' && <Qualification status={st} onDataChanged={reload} />}
        {(tab === 'Companies' || tab === 'Outreach History' || tab === 'Watchlist') &&
          <CompanyTable view={tab} rows={rows} icp={icp} setIcp={setIcp} reload={reload} />}
        {tab === 'Opportunity Radar' && <Radar status={st} />}
        {tab === 'Accessibility' && <Accessibility status={st} companies={rows} />}
        {tab === 'Automation' && <Automation status={st} companies={rows} />}
        {tab === 'Data Sources' && <DataSources onImported={reload} />}
      </main>
    </>
  );
}
