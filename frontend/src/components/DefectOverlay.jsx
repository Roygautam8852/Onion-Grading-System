import React, { useState } from 'react';
import {
  Layers,
  Box,
  Tag,
  Ruler,
  AlertTriangle,
  Eye,
  EyeOff,
} from 'lucide-react';

const GRADE_STYLES = {
  'Grade A': {
    stroke: '#10b981',
    fill: 'rgba(16, 185, 129, 0.22)',
    badgeBg: '#059669',
    pill: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  },
  'Grade B': {
    stroke: '#0ea5e9',
    fill: 'rgba(14, 165, 233, 0.22)',
    badgeBg: '#0284c7',
    pill: 'bg-sky-50 text-sky-700 ring-sky-200',
  },
  URS: {
    stroke: '#f43f5e',
    fill: 'rgba(244, 63, 94, 0.24)',
    badgeBg: '#e11d48',
    pill: 'bg-rose-50 text-rose-700 ring-rose-200',
  },
};

export default function DefectOverlay({
  inspection,
  selectedBulbId,
  onSelectBulb,
  onOpenReviewForBulb,
}) {
  const [showMasks, setShowMasks] = useState(true);
  const [showBoxes, setShowBoxes] = useState(true);
  const [showLabels, setShowLabels] = useState(true);
  const [showCalibration, setShowCalibration] = useState(true);

  if (!inspection) return null;

  const imgW = inspection.image_width || 960;
  const imgH = inspection.image_height || 600;
  const bulbs = inspection.bulbs || [];
  const cal = inspection.calibration;
  const selectedBulb = bulbs.find((b) => b.id === selectedBulbId) || null;

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xs">
      {/* Overlay Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 bg-slate-50/70 px-4 py-2.5">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold text-slate-800">
            YOLO-Seg & Calibration Overlay
          </span>
          {cal && (
            <span className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-0.5 font-mono text-[11px] font-medium text-slate-600 ring-1 ring-slate-200">
              <Ruler className="h-3 w-3 text-indigo-600" />
              S = {cal.pixels_per_mm} px/mm ({cal.method})
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {[
            { label: 'Masks', active: showMasks, toggle: () => setShowMasks((v) => !v), icon: Layers },
            { label: 'Boxes', active: showBoxes, toggle: () => setShowBoxes((v) => !v), icon: Box },
            { label: 'Labels', active: showLabels, toggle: () => setShowLabels((v) => !v), icon: Tag },
            { label: 'Marker', active: showCalibration, toggle: () => setShowCalibration((v) => !v), icon: Ruler },
          ].map((btn) => {
            const Icon = btn.icon;
            return (
              <button
                key={btn.label}
                type="button"
                onClick={btn.toggle}
                className={`inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-medium transition ${
                  btn.active
                    ? 'bg-slate-900 text-white'
                    : 'bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-100'
                }`}
              >
                <Icon className="h-3 w-3" />
                {btn.label}
                {btn.active ? <Eye className="h-2.5 w-2.5 opacity-70" /> : <EyeOff className="h-2.5 w-2.5 opacity-70" />}
              </button>
            );
          })}
        </div>
      </div>

      {/* Image + SVG Overlay Container */}
      <div className="relative bg-slate-950">
        <div className="relative mx-auto w-full" style={{ aspectRatio: `${imgW} / ${imgH}` }}>
          <img
            src={inspection.image_url}
            alt={`Inspection ${inspection.lot_number}`}
            className="h-full w-full object-contain"
          />

          <svg
            viewBox={`0 0 ${imgW} ${imgH}`}
            className="absolute inset-0 h-full w-full"
          >
            {/* Calibration Reference Marker Box */}
            {showCalibration && cal?.marker_bbox && (
              <g>
                <rect
                  x={cal.marker_bbox.x}
                  y={cal.marker_bbox.y}
                  width={cal.marker_bbox.w}
                  height={cal.marker_bbox.h}
                  fill="rgba(99, 102, 241, 0.14)"
                  stroke="#6366f1"
                  strokeWidth="2.5"
                  strokeDasharray="6 4"
                  rx="6"
                />
                <rect
                  x={cal.marker_bbox.x}
                  y={Math.max(0, cal.marker_bbox.y - 22)}
                  width="155"
                  height="20"
                  rx="4"
                  fill="#4f46e5"
                />
                <text
                  x={cal.marker_bbox.x + 6}
                  y={Math.max(14, cal.marker_bbox.y - 8)}
                  fill="#ffffff"
                  fontSize="11"
                  fontWeight="700"
                  fontFamily="monospace"
                >
                  {cal.marker_bbox.label}
                </text>
              </g>
            )}

            {/* Onion Detections */}
            {bulbs.map((bulb) => {
              const style = GRADE_STYLES[bulb.grade] || GRADE_STYLES.URS;
              const isSelected = bulb.id === selectedBulbId;
              const isUncertain = bulb.is_flagged_for_review && !bulb.review_resolved;
              const [x1, y1, x2, y2] = bulb.bbox || [0, 0, 50, 50];
              const pointsAttr = (bulb.mask_polygon || [])
                .map((p) => `${p[0]},${p[1]}`)
                .join(' ');
              const condLabel = bulb.inspector_override || bulb.condition_class;
              const labelText = `#${bulb.bulb_index} ${condLabel} • ${Number(bulb.diameter_mm).toFixed(1)}mm`;
              const labelWidth = Math.max(125, labelText.length * 6.8 + 16);

              return (
                <g
                  key={bulb.id}
                  onClick={() => onSelectBulb && onSelectBulb(bulb.id)}
                  className="cursor-pointer"
                >
                  {/* Polygon Segmentation Mask */}
                  {showMasks && pointsAttr && (
                    <polygon
                      points={pointsAttr}
                      fill={isSelected ? 'rgba(250, 204, 21, 0.30)' : style.fill}
                      stroke={isSelected ? '#facc15' : style.stroke}
                      strokeWidth={isSelected ? 3.5 : 2}
                    />
                  )}

                  {/* Bounding Box */}
                  {showBoxes && (
                    <rect
                      x={x1}
                      y={y1}
                      width={Math.max(10, x2 - x1)}
                      height={Math.max(10, y2 - y1)}
                      fill="transparent"
                      stroke={isUncertain ? '#f59e0b' : style.stroke}
                      strokeWidth={isSelected ? 3 : 1.75}
                      strokeDasharray={isUncertain ? '5 4' : undefined}
                      rx="6"
                    />
                  )}

                  {/* Label Pill */}
                  {showLabels && (
                    <g>
                      <rect
                        x={x1}
                        y={Math.max(2, y1 - 24)}
                        width={labelWidth}
                        height="21"
                        rx="5"
                        fill={isUncertain ? '#d97706' : style.badgeBg}
                      />
                      <text
                        x={x1 + 7}
                        y={Math.max(16, y1 - 9)}
                        fill="#ffffff"
                        fontSize="11"
                        fontWeight="700"
                        fontFamily="sans-serif"
                      >
                        {labelText}
                      </text>
                    </g>
                  )}

                  {/* Review Flag Indicator Badge */}
                  {isUncertain && (
                    <g>
                      <circle cx={x2 - 8} cy={y1 + 8} r="10" fill="#f59e0b" stroke="#fff" strokeWidth="2" />
                      <text
                        x={x2 - 8}
                        y={y1 + 12}
                        textAnchor="middle"
                        fill="#fff"
                        fontSize="12"
                        fontWeight="800"
                      >
                        !
                      </text>
                    </g>
                  )}
                </g>
              );
            })}
          </svg>
        </div>
      </div>

      {/* Legend & Selected Bulb Inspector Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 bg-white px-4 py-3">
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <span className="flex items-center gap-1.5 font-medium text-slate-600">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" />
            Grade A (Healthy ≥45mm)
          </span>
          <span className="flex items-center gap-1.5 font-medium text-slate-600">
            <span className="h-2.5 w-2.5 rounded-full bg-sky-500" />
            Grade B (35–45mm)
          </span>
          <span className="flex items-center gap-1.5 font-medium text-slate-600">
            <span className="h-2.5 w-2.5 rounded-full bg-rose-500" />
            URS (Defect / &lt;35mm)
          </span>
          <span className="flex items-center gap-1.5 font-medium text-amber-700">
            <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />
            Flagged (&lt;70% Conf)
          </span>
        </div>

        {selectedBulb && (
          <div className="flex items-center gap-2 rounded-xl bg-slate-50 px-3 py-1.5 text-xs ring-1 ring-slate-200">
            <span className="font-bold text-slate-900">Bulb #{selectedBulb.bulb_index}</span>
            <span className="text-slate-600">
              {selectedBulb.inspector_override || selectedBulb.condition_class} •{' '}
              <span className="font-mono font-semibold">{selectedBulb.diameter_mm} mm</span> •{' '}
              {Math.round(selectedBulb.confidence * 100)}% conf
            </span>
            <span
              className={`rounded-md px-1.5 py-0.5 text-[10px] font-bold ring-1 ${
                (GRADE_STYLES[selectedBulb.grade] || GRADE_STYLES.URS).pill
              }`}
            >
              {selectedBulb.grade}
            </span>
            {onOpenReviewForBulb && (
              <button
                type="button"
                onClick={() => onOpenReviewForBulb(selectedBulb)}
                className="ml-1 font-semibold text-indigo-600 hover:text-indigo-800"
              >
                Override
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
