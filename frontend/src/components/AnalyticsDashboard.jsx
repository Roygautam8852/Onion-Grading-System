import React, { useMemo, useState } from 'react';
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Tooltip,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  ReferenceLine,
} from 'recharts';
import {
  FileDown,
  CheckCircle2,
  XCircle,
  AlertCircle,
  Ruler,
  Search,
  Edit3,
  ShieldCheck,
  Clock,
} from 'lucide-react';

const DEFECT_COLORS = {
  Healthy: '#10b981',
  Damaged: '#f59e0b',
  Rotten: '#f43f5e',
  Sprouted: '#8b5cf6',
};

const VERDICT_CONFIG = {
  ACCEPTED: {
    bg: 'border-emerald-200 bg-emerald-50/70',
    badge: 'bg-emerald-600 text-white',
    text: 'text-emerald-900',
    sub: 'Qualifies for standard government procurement price (URS ≤ 10%)',
    icon: CheckCircle2,
  },
  CONDITIONAL: {
    bg: 'border-amber-200 bg-amber-50/70',
    badge: 'bg-amber-500 text-white',
    text: 'text-amber-900',
    sub: 'Conditional Acceptance — subject to secondary sorting / deduction (10% < URS ≤ 20%)',
    icon: AlertCircle,
  },
  REJECTED: {
    bg: 'border-rose-200 bg-rose-50/70',
    badge: 'bg-rose-600 text-white',
    text: 'text-rose-900',
    sub: 'Lot Rejected from procurement center (URS > 20%)',
    icon: XCircle,
  },
};

export default function AnalyticsDashboard({
  inspection,
  rules,
  onDownloadPdf,
  onOpenReviewForBulb,
  onSelectBulb,
  selectedBulbId,
}) {
  const [searchQuery, setSearchQuery] = useState('');
  const [gradeFilter, setGradeFilter] = useState('ALL');
  const [downloading, setDownloading] = useState(false);

  const defectData = useMemo(() => {
    if (!inspection?.defect_breakdown) return [];
    return Object.entries(inspection.defect_breakdown)
      .map(([name, value]) => ({ name, value }))
      .filter((d) => d.value > 0);
  }, [inspection]);

  const sizeHistogramData = useMemo(() => {
    const bins = [
      { range: '<35', label: '<35 mm', min: 0, max: 35, count: 0, tier: 'URS' },
      { range: '35-40', label: '35–40', min: 35, max: 40, count: 0, tier: 'Grade B' },
      { range: '40-45', label: '40–45', min: 40, max: 45, count: 0, tier: 'Grade B' },
      { range: '45-50', label: '45–50', min: 45, max: 50, count: 0, tier: 'Grade A' },
      { range: '50-55', label: '50–55', min: 50, max: 55, count: 0, tier: 'Grade A' },
      { range: '55+', label: '55+ mm', min: 55, max: 999, count: 0, tier: 'Grade A' },
    ];
    for (const b of inspection?.bulbs || []) {
      const d = Number(b.diameter_mm || 0);
      const bin = bins.find((x) => d >= x.min && d < x.max);
      if (bin) bin.count += 1;
    }
    return bins;
  }, [inspection]);

  const filteredBulbs = useMemo(() => {
    return (inspection?.bulbs || []).filter((b) => {
      const cond = (b.inspector_override || b.condition_class).toLowerCase();
      const matchesSearch =
        !searchQuery ||
        `#${b.bulb_index}`.includes(searchQuery) ||
        cond.includes(searchQuery.toLowerCase()) ||
        b.grade.toLowerCase().includes(searchQuery.toLowerCase());
      const matchesGrade = gradeFilter === 'ALL' || b.grade === gradeFilter;
      return matchesSearch && matchesGrade;
    });
  }, [inspection, searchQuery, gradeFilter]);

  if (!inspection) return null;

  const verdict = VERDICT_CONFIG[inspection.lot_verdict] || VERDICT_CONFIG.REJECTED;
  const VerdictIcon = verdict.icon;

  const handleDownload = async () => {
    setDownloading(true);
    try {
      await onDownloadPdf(inspection);
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Executive Lot Verdict Banner */}
      <div
        className={`flex flex-wrap items-center justify-between gap-4 rounded-2xl border p-4 shadow-2xs ${verdict.bg}`}
      >
        <div className="flex items-start gap-3">
          <VerdictIcon className={`mt-0.5 h-6 w-6 shrink-0 ${verdict.text}`} />
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className={`rounded-lg px-2.5 py-0.5 text-xs font-bold ${verdict.badge}`}>
                LOT {inspection.lot_verdict}
              </span>
              <span className="font-mono text-xs font-semibold text-slate-700">
                {inspection.lot_number}
              </span>
              <span className="text-xs text-slate-500">• {inspection.mandi_name}</span>
            </div>
            <p className={`mt-1 text-xs font-medium ${verdict.text}`}>{verdict.sub}</p>
          </div>
        </div>

        <button
          type="button"
          disabled={downloading}
          onClick={handleDownload}
          className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-slate-800 disabled:opacity-60"
        >
          <FileDown className="h-4 w-4 text-emerald-400" />
          {downloading ? 'Generating PDF...' : 'Download Official PDF Report'}
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 gap-3.5 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Total Bulbs
          </p>
          <p className="mt-1.5 font-mono text-2xl font-bold tabular-nums text-slate-900">
            {inspection.total_bulbs}
          </p>
          <p className="mt-1 flex items-center gap-1 text-[11px] text-slate-500">
            <Clock className="h-3 w-3" />
            Inference {inspection.inference_ms || 38.5} ms
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Grade A Share
          </p>
          <div className="mt-1.5 flex items-baseline gap-2">
            <span className="font-mono text-2xl font-bold tabular-nums text-emerald-600">
              {inspection.grade_a_percentage}%
            </span>
            <span className="text-xs font-medium text-slate-500">
              ({inspection.grade_a_count} bulbs)
            </span>
          </div>
          <p className="mt-1 text-[11px] text-slate-500">
            Healthy & ≥ {rules?.size_thresholds_mm?.grade_a_min_diameter ?? 45} mm
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            URS (Rejected)
          </p>
          <div className="mt-1.5 flex items-baseline gap-2">
            <span
              className={`font-mono text-2xl font-bold tabular-nums ${
                inspection.urs_percentage > 20
                  ? 'text-rose-600'
                  : inspection.urs_percentage > 10
                    ? 'text-amber-600'
                    : 'text-slate-900'
              }`}
            >
              {inspection.urs_percentage}%
            </span>
            <span className="text-xs font-medium text-slate-500">
              ({inspection.urs_count} bulbs)
            </span>
          </div>
          <p className="mt-1 text-[11px] text-slate-500">
            Accept threshold ≤ {rules?.tolerances?.max_allowed_urs_pct_for_acceptance ?? 10}%
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Mean Diameter
          </p>
          <div className="mt-1.5 flex items-baseline gap-1.5">
            <span className="font-mono text-2xl font-bold tabular-nums text-slate-900">
              {inspection.avg_diameter_mm}
            </span>
            <span className="text-xs font-semibold text-slate-500">mm</span>
          </div>
          <p className="mt-1 flex items-center gap-1 text-[11px] text-slate-500">
            <Ruler className="h-3 w-3 text-indigo-500" />
            {inspection.calibration?.pixels_per_mm || 4.05} px/mm calibrated
          </p>
        </div>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Defect Distribution Donut Chart */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h3 className="text-sm font-bold text-slate-900">Defect Class Distribution</h3>
              <p className="text-xs text-slate-500">
                Real-time breakdown updates instantly after inspector overrides
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 items-center gap-4 sm:grid-cols-2">
            <div className="h-52 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={defectData}
                    cx="50%"
                    cy="50%"
                    innerRadius={52}
                    outerRadius={78}
                    paddingAngle={4}
                    dataKey="value"
                  >
                    {defectData.map((entry) => (
                      <Cell
                        key={entry.name}
                        fill={DEFECT_COLORS[entry.name] || '#64748b'}
                      />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(val, name) => [`${val} bulbs`, name]}
                    contentStyle={{
                      borderRadius: '12px',
                      border: '1px solid #e2e8f0',
                      fontSize: '12px',
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>

            <div className="space-y-2">
              {['Healthy', 'Damaged', 'Rotten', 'Sprouted'].map((cls) => {
                const count = inspection.defect_breakdown?.[cls] || 0;
                const pct =
                  inspection.total_bulbs > 0
                    ? Math.round((count / inspection.total_bulbs) * 100)
                    : 0;
                return (
                  <div
                    key={cls}
                    className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2 text-xs"
                  >
                    <div className="flex items-center gap-2">
                      <span
                        className="h-2.5 w-2.5 rounded-full"
                        style={{ backgroundColor: DEFECT_COLORS[cls] }}
                      />
                      <span className="font-semibold text-slate-700">{cls}</span>
                    </div>
                    <span className="font-mono font-bold text-slate-900">
                      {count} <span className="text-slate-400">({pct}%)</span>
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* Size Distribution Histogram with Grade A Cutoff Line */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-slate-900">
                Equatorial Diameter Histogram (mm)
              </h3>
              <p className="text-xs text-slate-500">
                Grade A threshold line at {rules?.size_thresholds_mm?.grade_a_min_diameter ?? 45} mm
              </p>
            </div>
            <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700 ring-1 ring-emerald-200">
              Grade A Cutoff: 45–50 bin
            </span>
          </div>

          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={sizeHistogramData} margin={{ top: 24, right: 14, left: -18, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748b' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip
                  formatter={(val) => [`${val} bulbs`, 'Count']}
                  contentStyle={{
                    borderRadius: '12px',
                    border: '1px solid #e2e8f0',
                    fontSize: '12px',
                  }}
                />
                <ReferenceLine
                  x="45–50"
                  stroke="#059669"
                  strokeDasharray="4 4"
                  strokeWidth={2}
                  label={{
                    value: 'Grade A ≥45mm',
                    position: 'top',
                    fill: '#059669',
                    fontSize: 10,
                    fontWeight: 700,
                  }}
                />
                <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                  {sizeHistogramData.map((entry) => (
                    <Cell
                      key={entry.range}
                      fill={
                        entry.tier === 'Grade A'
                          ? '#10b981'
                          : entry.tier === 'Grade B'
                            ? '#0ea5e9'
                            : '#f43f5e'
                      }
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Bulb-by-Bulb Measurement Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xs">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-3.5">
          <div>
            <h3 className="text-sm font-bold text-slate-900">Bulb-by-Bulb Grading Ledger</h3>
            <p className="text-xs text-slate-500">
              SHA-256 Digest:{' '}
              <span className="font-mono text-[11px]">
                {(inspection.sha256_hash || '').slice(0, 20)}...
              </span>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-2.5 py-1.5">
              <Search className="h-3.5 w-3.5 text-slate-400" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Filter bulb or defect..."
                className="w-36 bg-transparent text-xs outline-none"
              />
            </div>

            <div className="flex rounded-xl border border-slate-200 bg-slate-50 p-0.5 text-[11px] font-semibold">
              {['ALL', 'Grade A', 'Grade B', 'URS'].map((g) => (
                <button
                  key={g}
                  type="button"
                  onClick={() => setGradeFilter(g)}
                  className={`rounded-lg px-2.5 py-1 transition ${
                    gradeFilter === g
                      ? 'bg-white text-slate-900 shadow-2xs'
                      : 'text-slate-500 hover:text-slate-800'
                  }`}
                >
                  {g}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Bulb</th>
                <th className="px-4 py-3">Condition</th>
                <th className="px-4 py-3">Diameter (mm)</th>
                <th className="px-4 py-3">AI Confidence</th>
                <th className="px-4 py-3">Grade</th>
                <th className="px-4 py-3">Audit Status</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredBulbs.map((b) => {
                const cond = b.inspector_override || b.condition_class;
                const confPct = Math.round(b.confidence * 100);
                const selected = b.id === selectedBulbId;
                return (
                  <tr
                    key={b.id}
                    onClick={() => onSelectBulb && onSelectBulb(b.id)}
                    className={`cursor-pointer transition ${
                      selected ? 'bg-indigo-50/60' : 'hover:bg-slate-50'
                    }`}
                  >
                    <td className="px-4 py-3 font-mono font-bold text-slate-900">
                      #{b.bulb_index}
                    </td>
                    <td className="px-4 py-3">
                      <span className="inline-flex items-center gap-1.5 font-semibold text-slate-800">
                        <span
                          className="h-2 w-2 rounded-full"
                          style={{ backgroundColor: DEFECT_COLORS[cond] || '#64748b' }}
                        />
                        {cond}
                      </span>
                      {b.inspector_override && (
                        <span className="ml-1.5 rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-700">
                          Override
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 font-mono font-semibold tabular-nums text-slate-800">
                      {Number(b.diameter_mm).toFixed(1)} mm
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-200">
                          <div
                            className={`h-full rounded-full ${
                              b.confidence < 0.7 ? 'bg-amber-500' : 'bg-emerald-500'
                            }`}
                            style={{ width: `${confPct}%` }}
                          />
                        </div>
                        <span
                          className={`font-mono text-[11px] font-semibold ${
                            b.confidence < 0.7 ? 'text-amber-700' : 'text-slate-600'
                          }`}
                        >
                          {confPct}%
                        </span>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-bold ring-1 ${
                          b.grade === 'Grade A'
                            ? 'bg-emerald-50 text-emerald-700 ring-emerald-200'
                            : b.grade === 'Grade B'
                              ? 'bg-sky-50 text-sky-700 ring-sky-200'
                              : 'bg-rose-50 text-rose-700 ring-rose-200'
                        }`}
                      >
                        {b.grade}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-[11px]">
                      {b.inspector_override ? (
                        <span className="font-medium text-indigo-700">Overridden</span>
                      ) : b.is_flagged_for_review ? (
                        b.review_resolved ? (
                          <span className="font-medium text-emerald-700">Verified</span>
                        ) : (
                          <span className="font-semibold text-amber-700">Needs Review</span>
                        )
                      ) : (
                        <span className="inline-flex items-center gap-1 text-slate-500">
                          <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" />
                          Auto-Pass
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onOpenReviewForBulb(b);
                        }}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
                      >
                        <Edit3 className="h-3 w-3" />
                        Override
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
