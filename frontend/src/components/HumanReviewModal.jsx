import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  X,
  ShieldAlert,
  ArrowRight,
  History,
  Check,
  Loader2,
} from 'lucide-react';
import { CONDITION_CLASSES } from '../utils/gradingCalculator';

const QUICK_REASONS = [
  'Lighting glare / shadow misclassified as rot',
  'Dry outer tunic peel only, inner flesh healthy',
  'Confirmed soft rot / Aspergillus black mold',
  'Visible green shoot emergence at neck',
  'Mechanical harvest cut verified by inspector',
];

export function CroppedBulbPreview({ imageUrl, bbox, size = 112 }) {
  const canvasRef = useRef(null);

  useEffect(() => {
    if (!imageUrl || !bbox || !canvasRef.current) return;
    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      const [x1, y1, x2, y2] = bbox;
      const pad = 14;
      const sx = Math.max(0, x1 - pad);
      const sy = Math.max(0, y1 - pad);
      const sw = Math.min(img.naturalWidth - sx, x2 - x1 + pad * 2);
      const sh = Math.min(img.naturalHeight - sy, y2 - y1 + pad * 2);

      canvas.width = size;
      canvas.height = size;
      ctx.fillStyle = '#0f172a';
      ctx.fillRect(0, 0, size, size);

      if (sw > 0 && sh > 0) {
        const scale = Math.min(size / sw, size / sh);
        const dw = sw * scale;
        const dh = sh * scale;
        const dx = (size - dw) / 2;
        const dy = (size - dh) / 2;
        ctx.drawImage(img, sx, sy, sw, sh, dx, dy, dw, dh);
      }
    };
    img.src = imageUrl;
  }, [imageUrl, bbox, size]);

  return (
    <canvas
      ref={canvasRef}
      width={size}
      height={size}
      className="rounded-xl border border-slate-200 bg-slate-900 shadow-2xs"
    />
  );
}

export function HumanReviewQueue({
  inspection,
  onOpenModalForBulb,
  onSelectBulb,
}) {
  if (!inspection) return null;

  const flaggedBulbs = (inspection.bulbs || []).filter((b) => b.is_flagged_for_review);
  const pendingCount = flaggedBulbs.filter((b) => !b.review_resolved).length;
  const auditLogs = inspection.audit_logs || [];

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div
            className={`flex h-9 w-9 items-center justify-center rounded-xl ${
              pendingCount > 0 ? 'bg-amber-100 text-amber-700' : 'bg-emerald-100 text-emerald-700'
            }`}
          >
            {pendingCount > 0 ? (
              <ShieldAlert className="h-4.5 w-4.5" />
            ) : (
              <CheckCircle2 className="h-4.5 w-4.5" />
            )}
          </div>
          <div>
            <h3 className="text-sm font-bold text-slate-900">
              Human-in-the-Loop Review Queue
            </h3>
            <p className="text-xs text-slate-500">
              Detections with AI confidence &lt; 70% are automatically isolated for inspector audit
            </p>
          </div>
        </div>

        <span
          className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ring-1 ${
            pendingCount > 0
              ? 'bg-amber-50 text-amber-800 ring-amber-200'
              : 'bg-emerald-50 text-emerald-700 ring-emerald-200'
          }`}
        >
          {pendingCount > 0
            ? `${pendingCount} Pending Override / Confirm`
            : 'All Flagged Bulbs Verified'}
        </span>
      </div>

      {flaggedBulbs.length === 0 ? (
        <div className="mt-4 rounded-xl border border-slate-100 bg-slate-50 px-4 py-5 text-center text-xs text-slate-500">
          All detected bulbs exceeded the 70% AI confidence threshold. No manual intervention required.
        </div>
      ) : (
        <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
          {flaggedBulbs.map((bulb) => {
            const confPct = Math.round(bulb.confidence * 100);
            return (
              <div
                key={bulb.id}
                onMouseEnter={() => onSelectBulb && onSelectBulb(bulb.id)}
                className={`flex items-center gap-3.5 rounded-xl border p-3 transition ${
                  bulb.review_resolved
                    ? 'border-emerald-200 bg-emerald-50/30'
                    : 'border-amber-200 bg-amber-50/40 hover:border-amber-300'
                }`}
              >
                <CroppedBulbPreview
                  imageUrl={inspection.image_url}
                  bbox={bulb.bbox}
                  size={84}
                />

                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-slate-900">
                      Bulb #{bulb.bulb_index} • {Number(bulb.diameter_mm).toFixed(1)} mm
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                        bulb.review_resolved
                          ? 'bg-emerald-100 text-emerald-800'
                          : 'bg-amber-100 text-amber-800'
                      }`}
                    >
                      {bulb.review_resolved ? 'Resolved' : `${confPct}% Conf`}
                    </span>
                  </div>

                  <div className="mt-1 flex items-center gap-1.5 text-xs">
                    <span className="text-slate-500">AI:</span>
                    <span className="font-semibold text-slate-800">{bulb.condition_class}</span>
                    {bulb.inspector_override && (
                      <>
                        <ArrowRight className="h-3 w-3 text-slate-400" />
                        <span className="font-bold text-indigo-700">
                          {bulb.inspector_override}
                        </span>
                      </>
                    )}
                  </div>

                  {/* Confidence bar */}
                  <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                    <div
                      className={`h-full rounded-full ${
                        bulb.review_resolved ? 'bg-emerald-500' : 'bg-amber-500'
                      }`}
                      style={{ width: `${confPct}%` }}
                    />
                  </div>

                  <div className="mt-2.5 flex items-center justify-between gap-2">
                    <span className="truncate text-[11px] text-slate-500">
                      Grade: <strong className="text-slate-800">{bulb.grade}</strong>
                    </span>
                    <button
                      type="button"
                      onClick={() => onOpenModalForBulb(bulb)}
                      className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold transition ${
                        bulb.review_resolved
                          ? 'border border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                          : 'bg-slate-900 text-white hover:bg-slate-800'
                      }`}
                    >
                      {bulb.review_resolved ? 'Edit Decision' : 'Review & Override'}
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Audit Trail Mini-Log */}
      {auditLogs.length > 0 && (
        <div className="mt-4 border-t border-slate-100 pt-3">
          <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            <History className="h-3.5 w-3.5" />
            Inspector Override Audit Trail
          </div>
          <div className="space-y-1.5">
            {auditLogs.slice(0, 4).map((log) => (
              <div
                key={log.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-1.5 text-[11px]"
              >
                <span className="text-slate-700">
                  <strong>Bulb #{log.bulb_index}</strong>: {log.previous_value} →{' '}
                  <strong className="text-indigo-700">{log.new_value}</strong>{' '}
                  <span className="text-slate-500">({log.reason})</span>
                </span>
                <span className="font-mono text-[10px] text-slate-400">
                  {log.inspector_name} • {new Date(log.timestamp).toLocaleTimeString()}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export default function HumanReviewModal({
  isOpen,
  bulb,
  inspection,
  onClose,
  onSubmitOverride,
  isSubmitting,
}) {
  const [selectedClass, setSelectedClass] = useState(
    bulb?.inspector_override || bulb?.condition_class || 'Healthy'
  );
  const [reason, setReason] = useState(bulb?.override_reason || '');
  const [error, setError] = useState(null);

  if (!isOpen || !bulb || !inspection) return null;

  const handleOverride = async (confirmOnly = false) => {
    if (!confirmOnly && !reason.trim()) {
      setError('Audit reason note is mandatory when overriding an AI prediction.');
      return;
    }
    setError(null);
    await onSubmitOverride({
      inspectionId: inspection.id,
      bulbId: bulb.id,
      newCondition: selectedClass,
      reason: reason.trim() || 'Inspector verified AI prediction',
      confirmOnly,
    });
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
      <div className="w-full max-w-lg overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-100 text-amber-700">
              <AlertTriangle className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-900">
                Human-in-the-Loop Review — Bulb #{bulb.bulb_index}
              </h3>
              <p className="text-[11px] text-slate-500">
                Lot {inspection.lot_number} • Dynamic lot re-grading on submit
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4.5 w-4.5" />
          </button>
        </div>

        {/* Body */}
        <div className="space-y-4 p-5">
          <div className="flex items-center gap-4 rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
            <CroppedBulbPreview
              imageUrl={inspection.image_url}
              bbox={bulb.bbox}
              size={112}
            />
            <div className="flex-1 space-y-1.5 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-slate-500">AI Prediction</span>
                <span className="font-bold text-slate-900">{bulb.condition_class}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-500">AI Confidence</span>
                <span className="font-mono font-bold text-amber-700">
                  {Math.round(bulb.confidence * 100)}%
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-500">Equatorial Diameter</span>
                <span className="font-mono font-semibold text-slate-800">
                  {Number(bulb.diameter_mm).toFixed(1)} mm
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-500">Current Grade</span>
                <span className="font-bold text-slate-900">{bulb.grade}</span>
              </div>
            </div>
          </div>

          {/* Override Class Selector */}
          <div>
            <label className="mb-2 block text-xs font-semibold text-slate-700">
              Select Verified Condition Class
            </label>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {CONDITION_CLASSES.map((cls) => {
                const active = selectedClass === cls;
                return (
                  <button
                    key={cls}
                    type="button"
                    onClick={() => setSelectedClass(cls)}
                    className={`rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                      active
                        ? 'border-slate-900 bg-slate-900 text-white shadow-xs'
                        : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                    }`}
                  >
                    {cls}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Mandatory Audit Note */}
          <div>
            <label
              htmlFor="override-reason"
              className="mb-1.5 block text-xs font-semibold text-slate-700"
            >
              Mandatory Audit Note <span className="text-rose-600">*</span>
            </label>
            <textarea
              id="override-reason"
              rows={2}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Enter physical inspection finding for audit traceability..."
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs text-slate-800 outline-none focus:border-slate-400"
            />
            <div className="mt-2 flex flex-wrap gap-1.5">
              {QUICK_REASONS.slice(0, 3).map((qr) => (
                <button
                  key={qr}
                  type="button"
                  onClick={() => setReason(qr)}
                  className="rounded-md bg-slate-100 px-2 py-1 text-[10px] font-medium text-slate-600 hover:bg-slate-200"
                >
                  + {qr}
                </button>
              ))}
            </div>
          </div>

          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">
              {error}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 bg-slate-50 px-5 py-3.5">
          <button
            type="button"
            disabled={isSubmitting}
            onClick={() => handleOverride(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50"
          >
            <Check className="h-3.5 w-3.5 text-emerald-600" />
            Confirm AI ({bulb.condition_class})
          </button>

          <button
            type="button"
            disabled={isSubmitting}
            onClick={() => handleOverride(false)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-slate-800 disabled:opacity-60"
          >
            {isSubmitting ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Re-grading Lot...
              </>
            ) : (
              <>
                Apply Override & Re-grade
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
