/** Incident dossiers — traffic police / smart-city-admin. */

import { useEffect, useState } from 'react';
import { ChevronRight, Eye, AlertTriangle, RefreshCw, ShieldAlert, UserCheck } from 'lucide-react';
import { useRoles } from '../store';
import { timeAgo, titleCase } from '../lib/api';

interface WatchlistAlert {
  match_id: string;
  target_name: string;
  target_type: string;
  bus_id: string;
  road_segment_id: string;
  confidence: number;
  matched_at: string;
}

export function Incidents() {
  const incidents = useRoles((s) => s.incidents);
  const loading = useRoles((s) => s.loading);
  const load = useRoles((s) => s.load);
  const openDetail = useRoles((s) => s.openDetail);
  const [watchlistAlerts, setWatchlistAlerts] = useState<WatchlistAlert[]>([]);

  useEffect(() => {
    fetch('/api/incidents/watchlist/matches')
      .then((res) => res.json())
      .then((data) => setWatchlistAlerts(data))
      .catch(() => {});
  }, []);

  return (
    <div className="flex h-full flex-col">
      <header className="flex shrink-0 items-center justify-between border-b border-line px-4 py-3 lg:px-6">
        <div>
          <h1 className="text-base font-medium tracking-tight text-ink">Incidents & Police Watchlist</h1>
          <p className="text-[11px] text-muted">{incidents.length} incidents · {watchlistAlerts.length} active watchlist matches</p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          className="flex h-10 w-10 items-center justify-center rounded-full bg-surface2 text-muted"
          aria-label="Refresh"
        >
          <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
        </button>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto p-4 lg:p-6">
        {/* Watchlist Re-Identification Banner */}
        {watchlistAlerts.length > 0 && (
          <div className="mb-6 mx-auto max-w-3xl rounded-xl border border-amber-300 bg-amber-50/80 p-4">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-amber-900">
              <Eye size={16} className="text-amber-600 animate-pulse" />
              ⭐ LIVE WATCHLIST RE-IDENTIFICATION MATCH (FLEET ALERT)
            </div>
            <div className="mt-3 space-y-2">
              {watchlistAlerts.map((match) => (
                <div key={match.match_id} className="flex items-start justify-between rounded-lg bg-white p-3 border border-amber-200">
                  <div>
                    <span className="font-semibold text-sm text-ink">{match.target_name}</span>
                    <p className="text-xs text-muted mt-0.5">
                      Detected by onboard bus camera <span className="font-mono text-ink">{match.bus_id}</span> on <span className="font-mono text-ink">{match.road_segment_id}</span>
                    </p>
                    <p className="text-[11px] text-emerald-600 font-medium mt-1">
                      Confidence: {(match.confidence * 100).toFixed(0)}% · Real-time fleet alert dispatched to Police Command
                    </p>
                  </div>
                  <span className="rounded bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800 uppercase">
                    {match.target_type}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="mx-auto max-w-3xl divide-y divide-line">
          {incidents.length === 0 && !loading && (
            <p className="px-6 py-12 text-center text-sm text-muted">No incidents reported.</p>
          )}

          {incidents.map((incident) => (
            <button
              key={incident.incident_id}
              type="button"
              onClick={() => openDetail('incident', incident.incident_id)}
              className="flex w-full items-start gap-3 px-4 py-3.5 text-left hover:bg-surface2 lg:rounded-xl lg:px-3"
            >
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-red-200 bg-red-50 text-red-600">
                <ShieldAlert size={17} />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium text-ink">
                  {titleCase(incident.incident_class)}
                </span>
                <span className="mt-0.5 block truncate text-[12px] text-ink/70">
                  {incident.narrative}
                </span>
                <span className="mt-0.5 block font-mono text-[11px] text-muted">
                  {incident.road_segment_id ?? 'unlocated'} · {timeAgo(incident.ts)} ago ·{' '}
                  {incident.reported_by_bus}
                </span>
              </span>
              <ChevronRight size={17} className="mt-1 shrink-0 text-muted" />
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
