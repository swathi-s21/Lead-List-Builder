/// <reference types="vite/client" />
export const API: string = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export type Status = { ai_provider: string; ai_ready: boolean; search: boolean; scanning: boolean; mode: string };
export type Company = Record<string, any> & { domain: string; name: string };
export type ICP = {
  id?: number; name: string; industry: string; location: string; size: string; funding: string;
  query: string; outreach_filter: string; capabilities: string; target: number;
};

export const BLANK_ICP: ICP = {
  name: '', industry: '', location: '', size: '', funding: '', query: '', outreach_filter: 'exclude',
  capabilities: 'Accessibility audit, remediation, validation, monitoring, VPAT / ACR', target: 10,
};

export const OUTREACH_FILTERS: [string, string][] = [
  ['exclude', 'Exclude companies already contacted'],
  ['all', 'All companies'],
  ['contacted', 'Only companies already contacted'],
  ['multiple', '3+ attempts'],
  ['signal', 'Contacted, with a recorded signal'],
];

export const SEARCH_OFF = 'Live search is off. Set BRAVE_SEARCH_API_KEY and restart the backend to enable it.';

/** JSON request helper. Throws an Error with the server's detail message on failure. */
export async function req<T = any>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const init: RequestInit = { method };
  if (body instanceof FormData) init.body = body;
  else if (body !== undefined) {
    init.headers = { 'Content-Type': 'application/json' };
    init.body = JSON.stringify(body);
  }
  let res: Response;
  try {
    res = await fetch(API + path, init);
  } catch {
    throw new Error('Backend unavailable. Start it with: python -m uvicorn app:app --workers 1');
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = (data as any).detail;
    throw new Error(typeof d === 'string' ? d : d ? JSON.stringify(d) : `Request failed (${res.status})`);
  }
  return data as T;
}

export const contacted = (r: Company) =>
  ['Contacted', 'No response', 'Interested', 'Declined'].includes(r.outreach) || r.attempts > 0;

export function outreachMatch(r: Company, mode: string) {
  const c = contacted(r);
  return mode === 'all' || (mode === 'exclude' && !c) || (mode === 'contacted' && c)
    || (mode === 'multiple' && c && r.attempts >= 3) || (mode === 'signal' && c && !!r.signal && r.signal !== 'Unknown');
}
