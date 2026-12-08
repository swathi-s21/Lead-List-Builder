import { req } from '../api';
import { Notice, useAction } from '../components/ui';

export default function DataSources({ onImported }: { onImported: () => void }) {
  const { busy, note, run } = useAction();
  const upload = (file: File) => run(async () => {
    const form = new FormData();
    form.append('file', file);
    const r = await req('/import', 'POST', form);
    onImported();
    return `${r.added} companies added, ${r.skipped} skipped (duplicates or rows without a name and website).`;
  });
  return (
    <section>
      <h2>Import a company CSV</h2>
      <p>Works offline. Use exports from Apollo, Hunter, a public directory, or your own list.</p>
      <p className="muted">Columns: <code>name, website, industry, size, location, funding, evidence, reason, signal</code>.
        Only <code>name</code> and <code>website</code> are required. Duplicates are matched by domain and never overwrite existing records.</p>
      <input type="file" accept=".csv,text/csv" disabled={busy} onChange={e => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = ''; }} />
      <Notice note={note} />
    </section>
  );
}
