// Generates realistic sample inspection tray images (with ArUco 40mm / Coin 25mm calibration markers)
// and deterministic mock YOLO segmentation detections when running without the FastAPI backend.

const SAMPLE_PRESETS = [
  {
    id: 'lot-nashik-premium',
    title: 'Sample Lot #1 — Lasalgaon Red Onion Batch (With ArUco 40mm)',
    calibrationType: 'ArUco 4x4 (40.0 mm)',
    pixelsPerMm: 4.12,
    bulbs: [
      { cx: 230, cy: 185, rx: 112, ry: 98, angle: -12, condition: 'Healthy', conf: 0.96, diameter: 52.4 },
      { cx: 475, cy: 170, rx: 105, ry: 94, angle: 18, condition: 'Healthy', conf: 0.94, diameter: 48.9 },
      { cx: 715, cy: 190, rx: 98, ry: 88, angle: -6, condition: 'Healthy', conf: 0.91, diameter: 45.6 },
      { cx: 215, cy: 425, rx: 108, ry: 96, angle: 24, condition: 'Healthy', conf: 0.93, diameter: 50.1 },
      { cx: 455, cy: 410, rx: 86, ry: 78, angle: -20, condition: 'Healthy', conf: 0.88, diameter: 40.2 },
      { cx: 670, cy: 430, rx: 92, ry: 84, angle: 10, condition: 'Damaged', conf: 0.62, diameter: 43.8 },
      { cx: 830, cy: 335, rx: 74, ry: 68, angle: 35, condition: 'Sprouted', conf: 0.64, diameter: 34.1 },
    ],
  },
  {
    id: 'lot-mahuva-mixed',
    title: 'Sample Lot #2 — Mahuva Mixed Grade & Defect Audit (With ₹5 Coin)',
    calibrationType: 'Indian ₹5 Coin (25.0 mm)',
    pixelsPerMm: 3.96,
    bulbs: [
      { cx: 210, cy: 175, rx: 114, ry: 102, angle: 15, condition: 'Healthy', conf: 0.95, diameter: 54.8 },
      { cx: 455, cy: 165, rx: 96, ry: 86, angle: -15, condition: 'Rotten', conf: 0.91, diameter: 46.2 },
      { cx: 705, cy: 180, rx: 82, ry: 76, angle: 8, condition: 'Healthy', conf: 0.87, diameter: 39.8 },
      { cx: 205, cy: 420, rx: 64, ry: 58, angle: -22, condition: 'Healthy', conf: 0.89, diameter: 31.2 },
      { cx: 425, cy: 425, rx: 102, ry: 92, angle: 28, condition: 'Damaged', conf: 0.58, diameter: 49.0 },
      { cx: 650, cy: 415, rx: 94, ry: 85, angle: -8, condition: 'Sprouted', conf: 0.84, diameter: 45.4 },
      { cx: 825, cy: 360, rx: 88, ry: 80, angle: 14, condition: 'Rotten', conf: 0.63, diameter: 42.3 },
    ],
  },
];

function createPolygonPoints(cx, cy, rx, ry, angleDeg, numPoints = 18, seed = 1) {
  const rad = (angleDeg * Math.PI) / 180;
  const cos = Math.cos(rad);
  const sin = Math.sin(rad);
  const pts = [];
  for (let i = 0; i < numPoints; i++) {
    const theta = (i / numPoints) * Math.PI * 2;
    const jitter = 1 + 0.04 * Math.sin(theta * 3 + seed * 1.7) + 0.025 * Math.cos(theta * 5 - seed);
    const lx = rx * jitter * Math.cos(theta);
    const ly = ry * jitter * Math.sin(theta);
    const px = cx + lx * cos - ly * sin;
    const py = cy + lx * sin + ly * cos;
    pts.push([Math.round(px), Math.round(py)]);
  }
  return pts;
}

function drawRealisticOnion(ctx, bulb, idx) {
  const { cx, cy, rx, ry, angle, condition } = bulb;
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate((angle * Math.PI) / 180);

  // Soft drop shadow on inspection tray
  ctx.save();
  ctx.translate(6, 10);
  ctx.beginPath();
  ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2);
  ctx.fillStyle = 'rgba(15, 23, 42, 0.22)';
  ctx.fill();
  ctx.restore();

  // Base onion body gradient
  const grad = ctx.createRadialGradient(-rx * 0.25, -ry * 0.25, rx * 0.1, 0, 0, rx * 1.05);
  if (condition === 'Rotten') {
    grad.addColorStop(0, '#a8557a');
    grad.addColorStop(0.55, '#6b2140');
    grad.addColorStop(1, '#3b0a1e');
  } else if (condition === 'Damaged') {
    grad.addColorStop(0, '#d96b96');
    grad.addColorStop(0.6, '#9d2c59');
    grad.addColorStop(1, '#581231');
  } else {
    grad.addColorStop(0, '#e37ca6');
    grad.addColorStop(0.55, '#9f2857');
    grad.addColorStop(1, '#58102d');
  }

  ctx.beginPath();
  ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2);
  ctx.fillStyle = grad;
  ctx.fill();

  // Papery tunic longitudinal veins
  ctx.strokeStyle = 'rgba(255, 228, 240, 0.22)';
  ctx.lineWidth = 1.5;
  for (let v = -3; v <= 3; v++) {
    ctx.beginPath();
    ctx.ellipse(0, 0, Math.abs(v) * (rx * 0.25) + 8, ry * 0.96, 0, -Math.PI / 2, Math.PI / 2, v < 0);
    ctx.stroke();
  }

  // Stem neck & root basal plate
  ctx.beginPath();
  ctx.ellipse(0, -ry + 6, 12, 7, 0, 0, Math.PI * 2);
  ctx.fillStyle = '#d6b384';
  ctx.fill();

  // Defect visual cues
  if (condition === 'Damaged') {
    // Exposed fleshy scale cut
    ctx.beginPath();
    ctx.ellipse(rx * 0.28, ry * 0.12, rx * 0.24, ry * 0.16, 0.4, 0, Math.PI * 2);
    ctx.fillStyle = '#fde2ec';
    ctx.fill();
    ctx.strokeStyle = '#7f1d1d';
    ctx.lineWidth = 2;
    ctx.stroke();
  } else if (condition === 'Rotten') {
    // Black Aspergillus mold + sunken lesion
    ctx.beginPath();
    ctx.ellipse(-rx * 0.18, ry * 0.18, rx * 0.3, ry * 0.22, -0.3, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(24, 24, 27, 0.78)';
    ctx.fill();
    for (let s = 0; s < 14; s++) {
      ctx.beginPath();
      ctx.arc(
        -rx * 0.18 + Math.cos(s * 1.9) * (rx * 0.2),
        ry * 0.18 + Math.sin(s * 2.3) * (ry * 0.15),
        2.2 + (idx % 2),
        0,
        Math.PI * 2
      );
      ctx.fillStyle = '#18181b';
      ctx.fill();
    }
  } else if (condition === 'Sprouted') {
    // Green vegetative shoot from neck
    ctx.beginPath();
    ctx.moveTo(-5, -ry + 4);
    ctx.quadraticCurveTo(-12, -ry - 26, -4, -ry - 42);
    ctx.quadraticCurveTo(8, -ry - 26, 6, -ry + 4);
    ctx.closePath();
    ctx.fillStyle = '#22c55e';
    ctx.fill();
    ctx.strokeStyle = '#15803d';
    ctx.lineWidth = 1.5;
    ctx.stroke();
  }

  // Subtle specular highlight
  ctx.beginPath();
  ctx.ellipse(-rx * 0.32, -ry * 0.28, rx * 0.2, ry * 0.1, -0.5, 0, Math.PI * 2);
  ctx.fillStyle = 'rgba(255, 255, 255, 0.18)';
  ctx.fill();

  ctx.restore();
}

function drawArucoMarker(ctx, x, y, size) {
  ctx.save();
  ctx.translate(x, y);
  // White card border
  ctx.fillStyle = '#ffffff';
  ctx.shadowColor = 'rgba(0,0,0,0.2)';
  ctx.shadowBlur = 8;
  ctx.fillRect(-10, -10, size + 20, size + 28);
  ctx.shadowBlur = 0;

  // Black marker square
  ctx.fillStyle = '#09090b';
  ctx.fillRect(0, 0, size, size);

  // 4x4 ArUco pattern inside
  const cell = size / 6;
  const pattern = [
    [1, 0, 1, 1],
    [0, 1, 0, 1],
    [1, 1, 0, 0],
    [0, 0, 1, 1],
  ];
  ctx.fillStyle = '#ffffff';
  for (let r = 0; r < 4; r++) {
    for (let c = 0; c < 4; c++) {
      if (pattern[r][c] === 1) {
        ctx.fillRect((c + 1) * cell, (r + 1) * cell, cell, cell);
      }
    }
  }
  ctx.fillStyle = '#334155';
  ctx.font = 'bold 10px monospace';
  ctx.fillText('ARUCO 40mm', -2, size + 13);
  ctx.restore();
}

function drawCoinMarker(ctx, cx, cy, radius) {
  ctx.save();
  ctx.beginPath();
  ctx.arc(cx + 2, cy + 3, radius, 0, Math.PI * 2);
  ctx.fillStyle = 'rgba(0,0,0,0.25)';
  ctx.fill();

  const grad = ctx.createRadialGradient(cx - 10, cy - 10, 4, cx, cy, radius);
  grad.addColorStop(0, '#fde68a');
  grad.addColorStop(0.7, '#d97706');
  grad.addColorStop(1, '#92400e');
  ctx.beginPath();
  ctx.arc(cx, cy, radius, 0, Math.PI * 2);
  ctx.fillStyle = grad;
  ctx.fill();
  ctx.lineWidth = 3;
  ctx.strokeStyle = '#cbd5e1';
  ctx.stroke();

  ctx.fillStyle = '#78350f';
  ctx.font = 'bold 13px sans-serif';
  ctx.textAlign = 'center';
  ctx.fillText('₹5', cx, cy + 4);
  ctx.font = 'bold 9px monospace';
  ctx.fillStyle = '#334155';
  ctx.fillText('25.0 mm', cx, cy + radius + 14);
  ctx.restore();
}

/**
 * Renders a sample inspection tray PNG DataURL + returns its exact calibration & bulb detections.
 */
export function generateSampleInspectionAsset(presetIndex = 0) {
  const preset = SAMPLE_PRESETS[presetIndex % SAMPLE_PRESETS.length];
  const width = 960;
  const height = 600;

  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');

  // Matte light-gray APMC inspection tray background
  const bgGrad = ctx.createLinearGradient(0, 0, width, height);
  bgGrad.addColorStop(0, '#e2e8f0');
  bgGrad.addColorStop(1, '#cbd5e1');
  ctx.fillStyle = bgGrad;
  ctx.fillRect(0, 0, width, height);

  // Subtle tray grid lines
  ctx.strokeStyle = 'rgba(148, 163, 184, 0.25)';
  ctx.lineWidth = 1;
  for (let gx = 40; gx < width; gx += 40) {
    ctx.beginPath();
    ctx.moveTo(gx, 0);
    ctx.lineTo(gx, height);
    ctx.stroke();
  }
  for (let gy = 40; gy < height; gy += 40) {
    ctx.beginPath();
    ctx.moveTo(0, gy);
    ctx.lineTo(width, gy);
    ctx.stroke();
  }

  // Reference marker
  let markerBox;
  if (preset.calibrationType.includes('ArUco')) {
    drawArucoMarker(ctx, 42, 38, 92);
    markerBox = { x: 42, y: 38, w: 92, h: 92, label: 'ArUco ID:0 (40.0 mm)' };
  } else {
    drawCoinMarker(ctx, 86, 84, 49);
    markerBox = { x: 37, y: 35, w: 98, h: 98, label: '₹5 Coin (25.0 mm)' };
  }

  // Draw bulbs & construct detection payload
  const bulbs = preset.bulbs.map((b, idx) => {
    drawRealisticOnion(ctx, b, idx);
    const polygon = createPolygonPoints(b.cx, b.cy, b.rx, b.ry, b.angle, 18, idx + 1);
    const xs = polygon.map((p) => p[0]);
    const ys = polygon.map((p) => p[1]);
    const x1 = Math.max(0, Math.min(...xs) - 4);
    const y1 = Math.max(0, Math.min(...ys) - 4);
    const x2 = Math.min(width, Math.max(...xs) + 4);
    const y2 = Math.min(height, Math.max(...ys) + 4);

    return {
      id: `bulb-${Date.now()}-${idx + 1}`,
      bulb_index: idx + 1,
      condition_class: b.condition,
      confidence: b.conf,
      diameter_mm: b.diameter,
      bbox: [x1, y1, x2, y2],
      mask_polygon: polygon,
      inspector_override: null,
      review_resolved: false,
      override_reason: null,
    };
  });

  const dataUrl = canvas.toDataURL('image/jpeg', 0.92);
  return {
    title: preset.title,
    dataUrl,
    imageWidth: width,
    imageHeight: height,
    calibration: {
      method: preset.calibrationType,
      pixels_per_mm: preset.pixelsPerMm,
      marker_bbox: markerBox,
    },
    bulbs,
  };
}

/**
 * Generates deterministic simulated YOLO + OpenCV calibration detections for ANY user-uploaded image
 * or live webcam snapshot when FastAPI backend is not running.
 */
export function generateSimulatedDetectionsForImage(imageWidth = 960, imageHeight = 600, seedStr = '') {
  let hash = 0;
  for (let i = 0; i < seedStr.length; i++) {
    hash = (hash * 31 + seedStr.charCodeAt(i)) % 100000;
  }

  const count = 6 + (hash % 3); // 6 to 8 bulbs
  const cols = 3;
  const rows = Math.ceil(count / cols);
  const cellW = imageWidth / cols;
  const cellH = imageHeight / rows;

  const conditionsPool = ['Healthy', 'Healthy', 'Healthy', 'Healthy', 'Damaged', 'Rotten', 'Sprouted'];
  const bulbs = [];

  for (let i = 0; i < count; i++) {
    const col = i % cols;
    const row = Math.floor(i / cols);
    const offsetX = (((hash + i * 37) % 30) - 15) * (imageWidth / 960);
    const offsetY = (((hash + i * 53) % 26) - 13) * (imageHeight / 600);

    const cx = cellW * (col + 0.5) + offsetX;
    const cy = cellH * (row + 0.5) + offsetY;
    const scaleFactor = Math.min(imageWidth / 960, imageHeight / 600);
    const rx = (75 + ((hash + i * 19) % 34)) * scaleFactor;
    const ry = rx * (0.86 + ((i % 3) * 0.04));
    const angle = ((hash + i * 41) % 70) - 35;

    const cond = conditionsPool[(hash + i * 3) % conditionsPool.length];
    // Guarantee at least 1-2 low confidence predictions (< 0.70) so Phase 10 Human Review UI is always testable
    const isLowConf = i === 1 || i === count - 1;
    const conf = isLowConf
      ? Number((0.54 + ((hash + i * 7) % 14) / 100).toFixed(2))
      : Number((0.83 + ((hash + i * 11) % 15) / 100).toFixed(2));

    const diameter = Number((33.5 + ((hash + i * 29) % 25)).toFixed(1));
    const polygon = createPolygonPoints(cx, cy, rx, ry, angle, 16, i + 1);
    const xs = polygon.map((p) => p[0]);
    const ys = polygon.map((p) => p[1]);

    bulbs.push({
      id: `bulb-${Date.now()}-${i + 1}`,
      bulb_index: i + 1,
      condition_class: cond,
      confidence: conf,
      diameter_mm: diameter,
      bbox: [
        Math.max(4, Math.min(...xs) - 4),
        Math.max(4, Math.min(...ys) - 4),
        Math.min(imageWidth - 4, Math.max(...xs) + 4),
        Math.min(imageHeight - 4, Math.max(...ys) + 4),
      ],
      mask_polygon: polygon,
      inspector_override: null,
      review_resolved: false,
      override_reason: null,
    });
  }

  return {
    calibration: {
      method: hash % 2 === 0 ? 'ArUco 4x4 (40.0 mm)' : 'Indian ₹5 Coin (25.0 mm)',
      pixels_per_mm: 4.05,
      marker_bbox: {
        x: Math.round(imageWidth * 0.04),
        y: Math.round(imageHeight * 0.05),
        w: Math.round(imageWidth * 0.095),
        h: Math.round(imageWidth * 0.095),
        label: hash % 2 === 0 ? 'ArUco ID:0 (40.0 mm)' : '₹5 Coin (25.0 mm)',
      },
    },
    bulbs,
  };
}
