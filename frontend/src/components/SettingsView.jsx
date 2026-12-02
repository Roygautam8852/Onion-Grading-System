import React, { useState } from 'react';
import {
  Save,
  RotateCcw,
  ShieldCheck,
  Server,
  Cpu,
  CheckCircle2,
} from 'lucide-react';
import { DEFAULT_GRADING_RULES } from '../utils/gradingCalculator';

export default function SettingsView({
  rules,
  onSaveRules,
  apiMode,
  onSetApiMode,
}) {
  const [draft, setDraft] = useState(rules || DEFAULT_GRADING_RULES);
  const [savedBanner, setSavedBanner] = useState(false);

  const handleSizeChange = (key, val) => {
    setDraft((prev) => ({
      ...prev,
      size_thresholds_mm: {
        ...prev.size_thresholds_mm,
        [key]: Number(val),
      },
    }));
  };

  const handleToleranceChange = (key, val) => {
    setDraft((prev) => ({
      ...prev,
      tolerances: {
        ...prev.tolerances,
        [key]: Number(val),
      },
    }));
  };

  const handleSave = async (e) => {
    e.preventDefault();
    await onSaveRules(draft);
    setSavedBanner(true);
    setTimeout(() => setSavedBanner(false), 2500);
  };

  const handleReset = async () => {
    setDraft(DEFAULT_GRADING_RULES);
    await onSaveRules(DEFAULT_GRADING_RULES);
    setSavedBanner(true);
    setTimeout(() => setSavedBanner(false), 2500);
  };

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      {/* API Integration Mode Card */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
        <h2 className="text-base font-bold text-slate-900">Backend Connection Mode</h2>
        <p className="mt-0.5 text-xs text-slate-500">
          Run completely standalone with client-side YOLO/calibration simulation, or connect to Phase 11 FastAPI at <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[11px]">http://localhost:8000</code>.
        </p>

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <button
            type="button"
            onClick={() => onSetApiMode('mock')}
            className={`flex items-start gap-3 rounded-xl border p-4 text-left transition ${
              apiMode === 'mock'
                ? 'border-indigo-500 bg-indigo-50/50 ring-1 ring-indigo-500'
                : 'border-slate-200 hover:bg-slate-50'
            }`}
          >
            <Cpu className="mt-0.5 h-5 w-5 text-indigo-600" />
            <div>
              <p className="text-xs font-bold text-slate-900">SaaS Simulation Mode (Standalone)</p>
              <p className="mt-0.5 text-[11px] text-slate-500">
                Full Phase 9 & 10 interactive experience without waiting for FastAPI or YOLO weights.
              </p>
            </div>
          </button>

          <button
            type="button"
            onClick={() => onSetApiMode('live')}
            className={`flex items-start gap-3 rounded-xl border p-4 text-left transition ${
              apiMode === 'live'
                ? 'border-emerald-500 bg-emerald-50/50 ring-1 ring-emerald-500'
                : 'border-slate-200 hover:bg-slate-50'
            }`}
          >
            <Server className="mt-0.5 h-5 w-5 text-emerald-600" />
            <div>
              <p className="text-xs font-bold text-slate-900">Live FastAPI Backend (/api/*)</p>
              <p className="mt-0.5 text-[11px] text-slate-500">
                Dispatches multipart uploads, overrides, and PDF requests to FastAPI on port 8000.
              </p>
            </div>
          </button>
        </div>
      </div>

      {/* Configurable Regulatory Grading Rules */}
      <form
        onSubmit={handleSave}
        className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900">
                Regulatory Grading Policy ({draft.rule_version})
              </h2>
              <p className="text-xs text-slate-500">{draft.standard_authority}</p>
            </div>
          </div>

          {savedBanner && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700 ring-1 ring-emerald-200">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Rules saved & active lots re-graded
            </span>
          )}
        </div>

        <div className="mt-5 grid grid-cols-1 gap-5 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-semibold text-slate-700">
              Grade A Minimum Diameter (mm)
            </label>
            <input
              type="number"
              step="0.5"
              value={draft.size_thresholds_mm.grade_a_min_diameter}
              onChange={(e) => handleSizeChange('grade_a_min_diameter', e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 font-mono text-sm font-semibold text-slate-900 outline-none focus:border-slate-400"
            />
            <p className="mt-1 text-[11px] text-slate-500">
              Default ICAR-DOGR premium threshold: 45.0 mm
            </p>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700">
              Grade B Minimum / URS Cutoff (mm)
            </label>
            <input
              type="number"
              step="0.5"
              value={draft.size_thresholds_mm.grade_b_min_diameter}
              onChange={(e) => handleSizeChange('grade_b_min_diameter', e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 font-mono text-sm font-semibold text-slate-900 outline-none focus:border-slate-400"
            />
            <p className="mt-1 text-[11px] text-slate-500">
              Bulbs below this diameter are classified URS (default 35.0 mm)
            </p>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700">
              Max URS % for Lot ACCEPTANCE
            </label>
            <input
              type="number"
              step="0.5"
              value={draft.tolerances.max_allowed_urs_pct_for_acceptance}
              onChange={(e) =>
                handleToleranceChange('max_allowed_urs_pct_for_acceptance', e.target.value)
              }
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 font-mono text-sm font-semibold text-slate-900 outline-none focus:border-slate-400"
            />
            <p className="mt-1 text-[11px] text-slate-500">Standard procurement pass: ≤ 10.0%</p>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700">
              Max URS % before Lot REJECTION
            </label>
            <input
              type="number"
              step="0.5"
              value={draft.tolerances.max_allowed_urs_pct_for_conditional}
              onChange={(e) =>
                handleToleranceChange('max_allowed_urs_pct_for_conditional', e.target.value)
              }
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 font-mono text-sm font-semibold text-slate-900 outline-none focus:border-slate-400"
            />
            <p className="mt-1 text-[11px] text-slate-500">
              Conditional zone between 10% and 20%; rejected above 20%
            </p>
          </div>

          <div className="sm:col-span-2">
            <label className="block text-xs font-semibold text-slate-700">
              Human-in-the-Loop Confidence Flag Threshold ({Math.round((draft.confidence_review_threshold ?? 0.7) * 100)}%)
            </label>
            <input
              type="range"
              min="0.5"
              max="0.95"
              step="0.05"
              value={draft.confidence_review_threshold ?? 0.7}
              onChange={(e) =>
                setDraft((prev) => ({
                  ...prev,
                  confidence_review_threshold: Number(e.target.value),
                }))
              }
              className="mt-2 w-full accent-slate-900"
            />
          </div>
        </div>

        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
          <button
            type="button"
            onClick={handleReset}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset ICAR Defaults
          </button>
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-slate-800"
          >
            <Save className="h-3.5 w-3.5" />
            Save Rules & Recalculate
          </button>
        </div>
      </form>
    </div>
  );
}
