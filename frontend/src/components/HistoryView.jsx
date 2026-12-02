import React, { useMemo, useState } from 'react';
import {
  Search,
  FileDown,
  ArrowUpRight,
  Calendar,
  Camera,
  UploadCloud,
  ShieldCheck,
} from 'lucide-react';

export default function HistoryView({
  history = [],
  activeInspectionId,
  onSelectInspection,
  onDownloadPdf,
}) {
  const [query, setQuery] = useState('');
  const [verdictFilter, setVerdictFilter] = useState('ALL');

  const filtered = useMemo(() => {
    return history.filter((item) => {
      const q = query.toLowerCase();
      const matchesQuery =
        !q ||
        item.lot_number.toLowerCase().includes(q) ||
        item.mandi_name.toLowerCase().includes(q) ||
        item.inspector_name.toLowerCase().includes(q) ||
        item.id.toLowerCase().includes(q);
      const matchesVerdict = verdictFilter === 'ALL' || item.lot_verdict === verdictFilter;
      return matchesQuery && matchesVerdict;
    });
  }, [history, query, verdictFilter]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs">
        <div>
          <h2 className="text-base font-bold text-slate-900">Inspection History & Audit Archive</h2>
          <p className="text-xs text-slate-500">
            Select any recorded lot to view its segmentation overlay, override logs, or download its PDF certificate
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5">
            <Search className="h-3.5 w-3.5 text-slate-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search Lot ID, Mandi, Inspector..."
              className="w-52 bg-transparent text-xs outline-none"
            />
          </div>

          <div className="flex rounded-xl border border-slate-200 bg-slate-50 p-0.5 text-[11px] font-semibold">
            {['ALL', 'ACCEPTED', 'CONDITIONAL', 'REJECTED'].map((v) => (
              <button
                key={v}
                type="button"
                onClick={() => setVerdictFilter(v)}
                className={`rounded-lg px-2.5 py-1 transition ${
                  verdictFilter === v
                    ? 'bg-white text-slate-900 shadow-2xs'
                    : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                {v}
              </button>
            ))}
          </div>
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center text-xs text-slate-500">
          No inspection lots match your search filter.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {filtered.map((item) => {
            const isActive = item.id === activeInspectionId;
            return (
              <div
                key={item.id}
                className={`flex flex-col overflow-hidden rounded-2xl border bg-white shadow-2xs transition hover:shadow-md ${
                  isActive ? 'border-slate-900 ring-1 ring-slate-900' : 'border-slate-200'
                }`}
              >
                <div className="relative h-40 bg-slate-950">
                  <img
                    src={item.image_url}
                    alt={item.lot_number}
                    className="h-full w-full object-cover opacity-90"
                  />
                  <div className="absolute top-2.5 left-2.5 flex items-center gap-1.5">
                    <span
                      className={`rounded-lg px-2 py-0.5 text-[10px] font-bold shadow-xs ${
                        item.lot_verdict === 'ACCEPTED'
                          ? 'bg-emerald-600 text-white'
                          : item.lot_verdict === 'CONDITIONAL'
                            ? 'bg-amber-500 text-white'
                            : 'bg-rose-600 text-white'
                      }`}
                    >
                      {item.lot_verdict}
                    </span>
                    <span className="inline-flex items-center gap-1 rounded-lg bg-slate-900/80 px-2 py-0.5 text-[10px] font-medium text-white backdrop-blur-xs">
                      {item.input_mode === 'webcam' ? (
                        <Camera className="h-3 w-3 text-emerald-400" />
                      ) : (
                        <UploadCloud className="h-3 w-3 text-sky-400" />
                      )}
                      {item.input_mode === 'webcam' ? 'WebRTC' : 'Upload'}
                    </span>
                  </div>
                </div>

                <div className="flex flex-1 flex-col p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="font-mono text-sm font-bold text-slate-900">
                        {item.lot_number}
                      </h3>
                      <p className="mt-0.5 text-xs text-slate-500">{item.mandi_name}</p>
                    </div>
                    <span className="font-mono text-[10px] text-slate-400">{item.id}</span>
                  </div>

                  <div className="mt-3 grid grid-cols-3 gap-2 rounded-xl bg-slate-50 p-2.5 text-center text-xs">
                    <div>
                      <p className="text-[10px] text-slate-400">Bulbs</p>
                      <p className="font-mono font-bold text-slate-900">{item.total_bulbs}</p>
                    </div>
                    <div>
                      <p className="text-[10px] text-slate-400">Grade A</p>
                      <p className="font-mono font-bold text-emerald-600">
                        {item.grade_a_percentage}%
                      </p>
                    </div>
                    <div>
                      <p className="text-[10px] text-slate-400">URS</p>
                      <p className="font-mono font-bold text-rose-600">{item.urs_percentage}%</p>
                    </div>
                  </div>

                  <div className="mt-3 flex items-center justify-between text-[11px] text-slate-500">
                    <span className="flex items-center gap-1">
                      <Calendar className="h-3 w-3" />
                      {new Date(item.created_at).toLocaleString()}
                    </span>
                    <span className="flex items-center gap-1 text-emerald-700">
                      <ShieldCheck className="h-3 w-3" />
                      SHA-256
                    </span>
                  </div>

                  <div className="mt-4 flex items-center gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => onSelectInspection(item)}
                      className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-slate-900 px-3 py-2 text-xs font-semibold text-white transition hover:bg-slate-800"
                    >
                      Open in Studio
                      <ArrowUpRight className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => onDownloadPdf(item)}
                      title="Download PDF Report"
                      className="inline-flex items-center justify-center rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
                    >
                      <FileDown className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
