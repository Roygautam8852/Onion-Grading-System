import axios from 'axios';
import {
  DEFAULT_GRADING_RULES,
  recalculateInspectionLot,
} from '../utils/gradingCalculator';
import {
  generateSampleInspectionAsset,
  generateSimulatedDetectionsForImage,
} from '../utils/sampleGenerator';
import {
  generateInspectionPdfBlob,
  triggerPdfDownload,
} from '../utils/clientPdfGenerator';

const apiClient = axios.create({
  baseURL: '/api',
  timeout: 15000,
});

const STORAGE_KEYS = {
  HISTORY: 'oniongrade_mock_history_v1',
  RULES: 'oniongrade_mock_rules_v1',
  MODE: 'oniongrade_api_mode_v1',
};

async function computeSha256(textOrBuffer) {
  try {
    const data =
      typeof textOrBuffer === 'string'
        ? new TextEncoder().encode(textOrBuffer)
        : textOrBuffer;
    const hashBuffer = await crypto.subtle.digest('SHA-256', data);
    const hashArray = Array.from(new Uint8Array(hashBuffer));
    return hashArray.map((b) => b.toString(16).padStart(2, '0')).join('');
  } catch {
    return 'a94a8fe5ccb19ba61c4c0873d391e987982fbbd3e7b5a1983f9a1c3f1c7d8241';
  }
}

function getImageDimensions(dataUrl) {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve({ width: img.naturalWidth || 960, height: img.naturalHeight || 600 });
    img.onerror = () => resolve({ width: 960, height: 600 });
    img.src = dataUrl;
  });
}

function readFileAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

function loadStoredRules() {
  try {
    const raw = localStorage.getItem(STORAGE_KEYS.RULES);
    return raw ? JSON.parse(raw) : DEFAULT_GRADING_RULES;
  } catch {
    return DEFAULT_GRADING_RULES;
  }
}

function saveStoredRules(rules) {
  try {
    localStorage.setItem(STORAGE_KEYS.RULES, JSON.stringify(rules));
  } catch {
    // ignore storage quota
  }
}

function seedInitialHistory() {
  const rules = loadStoredRules();
  const sample1 = generateSampleInspectionAsset(0);
  const sample2 = generateSampleInspectionAsset(1);

  const insp1 = recalculateInspectionLot(
    {
      id: 'INSP-2026-8401',
      lot_number: 'LOT-LSG-2026-0842',
      mandi_name: 'Lasalgaon APMC, Nashik (MH)',
      inspector_name: 'Gautam Kumar',
      input_mode: 'batch_upload',
      image_url: sample1.dataUrl,
      image_width: sample1.imageWidth,
      image_height: sample1.imageHeight,
      calibration: sample1.calibration,
      bulbs: sample1.bulbs,
      audit_logs: [],
      rule_version: rules.rule_version,
      sha256_hash: '7f83b1657ff1fc53b92dc18148a1d65dfc2d4b1fa3d677284addd200126d9069',
      inference_ms: 42.6,
      created_at: new Date(Date.now() - 1000 * 60 * 42).toISOString(),
    },
    rules
  );

  const insp2 = recalculateInspectionLot(
    {
      id: 'INSP-2026-8398',
      lot_number: 'LOT-MHU-2026-0319',
      mandi_name: 'Mahuva APMC, Bhavnagar (GJ)',
      inspector_name: 'Gautam Kumar',
      input_mode: 'webcam',
      image_url: sample2.dataUrl,
      image_width: sample2.imageWidth,
      image_height: sample2.imageHeight,
      calibration: sample2.calibration,
      bulbs: sample2.bulbs,
      audit_logs: [
        {
          id: 'AUD-101',
          bulb_index: 5,
          inspector_name: 'Gautam Kumar',
          action: 'CLASS_OVERRIDE',
          previous_value: 'Rotten',
          new_value: 'Damaged',
          reason: 'Surface peel abrasion only, inner scale firm',
          timestamp: new Date(Date.now() - 1000 * 60 * 115).toISOString(),
        },
      ],
      rule_version: rules.rule_version,
      sha256_hash: '3c2f7a81e2c5f9b4a8e9c1d4b0a2f567890123456789abcdef0123456789abcd',
      inference_ms: 38.4,
      created_at: new Date(Date.now() - 1000 * 60 * 125).toISOString(),
    },
    rules
  );

  return [insp1, insp2];
}

function loadHistory() {
  try {
    const raw = localStorage.getItem(STORAGE_KEYS.HISTORY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed) && parsed.length > 0) return parsed;
    }
  } catch {
    // fallback
  }
  const seeded = seedInitialHistory();
  saveHistory(seeded);
  return seeded;
}

function saveHistory(list) {
  try {
    // Keep up to 15 recent inspections in localStorage to avoid exceeding 5MB dataURL limit
    localStorage.setItem(STORAGE_KEYS.HISTORY, JSON.stringify(list.slice(0, 15)));
  } catch {
    try {
      localStorage.setItem(STORAGE_KEYS.HISTORY, JSON.stringify(list.slice(0, 5)));
    } catch {
      // ignore
    }
  }
}

export function getApiMode() {
  return localStorage.getItem(STORAGE_KEYS.MODE) || 'mock';
}

export function setApiMode(mode) {
  localStorage.setItem(STORAGE_KEYS.MODE, mode);
}

export async function checkBackendHealth() {
  try {
    const res = await apiClient.get('/rules', { timeout: 2000 });
    return { online: res.status === 200 };
  } catch {
    return { online: false };
  }
}

/**
 * POST /api/inspect/upload
 * Supports single or batch images. In Mock Mode, simulates realistic YOLO-Seg + OpenCV calibration.
 */
export async function inspectBatchUpload({ files, metadata, presetDetections = null }) {
  const mode = getApiMode();

  if (mode === 'live') {
    const formData = new FormData();
    files.forEach((f) => formData.append('files', f));
    formData.append('lot_number', metadata.lot_number);
    formData.append('mandi_name', metadata.mandi_name);
    formData.append('inspector_name', metadata.inspector_name);
    const { data } = await apiClient.post('/inspect/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return data;
  }

  // Mock / Standalone Mode
  await new Promise((r) => setTimeout(r, 750));
  const rules = loadStoredRules();
  const history = loadHistory();
  const results = [];

  for (let i = 0; i < files.length; i++) {
    const file = files[i];
    const dataUrl = typeof file === 'string' ? file : await readFileAsDataUrl(file);
    const dims = await getImageDimensions(dataUrl);
    const sha256 = await computeSha256(dataUrl.slice(0, 4096) + (file.name || `batch-${i}`));

    const sim = presetDetections
      ? presetDetections
      : generateSimulatedDetectionsForImage(
          dims.width,
          dims.height,
          `${metadata.lot_number}-${file.name || i}-${Date.now()}`
        );

    const inspection = recalculateInspectionLot(
      {
        id: `INSP-${new Date().getFullYear()}-${Math.floor(1000 + Math.random() * 9000)}`,
        lot_number: files.length > 1 ? `${metadata.lot_number}-B${i + 1}` : metadata.lot_number,
        mandi_name: metadata.mandi_name,
        inspector_name: metadata.inspector_name,
        input_mode: 'batch_upload',
        source_filename: file.name || `sample_lot_${i + 1}.jpg`,
        image_url: dataUrl,
        image_width: dims.width,
        image_height: dims.height,
        calibration: sim.calibration,
        bulbs: sim.bulbs,
        audit_logs: [],
        rule_version: rules.rule_version,
        sha256_hash: sha256,
        inference_ms: Number((34 + Math.random() * 14).toFixed(1)),
        created_at: new Date().toISOString(),
      },
      rules
    );

    results.push(inspection);
  }

  saveHistory([...results, ...history]);
  return results;
}

/**
 * POST /api/inspect/webcam
 */
export async function inspectWebcamSnapshot({ dataUrl, metadata, presetDetections = null }) {
  const mode = getApiMode();

  if (mode === 'live') {
    const res = await fetch(dataUrl);
    const blob = await res.blob();
    const formData = new FormData();
    formData.append('file', blob, 'webcam_snapshot.jpg');
    formData.append('lot_number', metadata.lot_number);
    formData.append('mandi_name', metadata.mandi_name);
    formData.append('inspector_name', metadata.inspector_name);
    const { data } = await apiClient.post('/inspect/webcam', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return data;
  }

  await new Promise((r) => setTimeout(r, 650));
  const rules = loadStoredRules();
  const dims = await getImageDimensions(dataUrl);
  const sha256 = await computeSha256(dataUrl.slice(0, 4096) + metadata.lot_number);

  const sim = presetDetections
    ? presetDetections
    : generateSimulatedDetectionsForImage(
        dims.width,
        dims.height,
        `${metadata.lot_number}-webcam-${Date.now()}`
      );

  const inspection = recalculateInspectionLot(
    {
      id: `INSP-${new Date().getFullYear()}-${Math.floor(1000 + Math.random() * 9000)}`,
      lot_number: metadata.lot_number,
      mandi_name: metadata.mandi_name,
      inspector_name: metadata.inspector_name,
      input_mode: 'webcam',
      source_filename: 'webrtc_live_capture.jpg',
      image_url: dataUrl,
      image_width: dims.width,
      image_height: dims.height,
      calibration: sim.calibration,
      bulbs: sim.bulbs,
      audit_logs: [],
      rule_version: rules.rule_version,
      sha256_hash: sha256,
      inference_ms: Number((31 + Math.random() * 12).toFixed(1)),
      created_at: new Date().toISOString(),
    },
    rules
  );

  const history = loadHistory();
  saveHistory([inspection, ...history]);
  return inspection;
}

/**
 * GET /api/inspections
 */
export async function fetchInspectionsHistory() {
  if (getApiMode() === 'live') {
    const { data } = await apiClient.get('/inspections');
    return data;
  }
  return loadHistory();
}

/**
 * POST /api/inspections/{id}/override
 */
export async function submitHumanOverride({
  inspectionId,
  bulbId,
  newCondition,
  reason,
  inspectorName,
  confirmOnly = false,
}) {
  if (getApiMode() === 'live') {
    const { data } = await apiClient.post(`/inspections/${inspectionId}/override`, {
      bulb_id: bulbId,
      new_condition: newCondition,
      reason,
      inspector_name: inspectorName,
      confirm_only: confirmOnly,
    });
    return data;
  }

  await new Promise((r) => setTimeout(r, 200));
  const rules = loadStoredRules();
  const history = loadHistory();
  let updatedInspection = null;

  const nextHistory = history.map((insp) => {
    if (insp.id !== inspectionId) return insp;

    let targetBulbIndex = null;
    let prevClass = null;

    const updatedBulbs = insp.bulbs.map((b) => {
      if (b.id !== bulbId) return b;
      targetBulbIndex = b.bulb_index;
      prevClass = b.inspector_override || b.condition_class;
      return {
        ...b,
        inspector_override: confirmOnly ? null : newCondition,
        review_resolved: true,
        override_reason: reason,
        reviewed_by: inspectorName,
        reviewed_at: new Date().toISOString(),
      };
    });

    const auditEntry = {
      id: `AUD-${Date.now().toString().slice(-5)}`,
      bulb_index: targetBulbIndex,
      inspector_name: inspectorName,
      action: confirmOnly ? 'AI_CONFIRMED' : 'CLASS_OVERRIDE',
      previous_value: prevClass,
      new_value: confirmOnly ? prevClass : newCondition,
      reason: reason || (confirmOnly ? 'Inspector confirmed AI prediction' : 'Manual review override'),
      timestamp: new Date().toISOString(),
    };

    updatedInspection = recalculateInspectionLot(
      {
        ...insp,
        bulbs: updatedBulbs,
        audit_logs: [auditEntry, ...(insp.audit_logs || [])],
      },
      rules
    );
    return updatedInspection;
  });

  saveHistory(nextHistory);
  return updatedInspection;
}

/**
 * GET /api/inspections/{id}/report
 */
export async function downloadInspectionReport(inspection) {
  if (getApiMode() === 'live') {
    const response = await apiClient.get(`/inspections/${inspection.id}/report`, {
      responseType: 'blob',
    });
    triggerPdfDownload(
      new Blob([response.data], { type: 'application/pdf' }),
      `OnionGrade_${inspection.lot_number}_${inspection.id}.pdf`
    );
    return;
  }

  const blob = generateInspectionPdfBlob(inspection);
  triggerPdfDownload(blob, `OnionGrade_${inspection.lot_number}_${inspection.id}.pdf`);
}

/**
 * GET /api/rules & PUT /api/rules
 */
export async function fetchGradingRules() {
  if (getApiMode() === 'live') {
    const { data } = await apiClient.get('/rules');
    return data;
  }
  return loadStoredRules();
}

export async function updateGradingRules(nextRules) {
  if (getApiMode() === 'live') {
    const { data } = await apiClient.put('/rules', nextRules);
    return data;
  }
  saveStoredRules(nextRules);
  // Recalculate stored inspections against new rules
  const history = loadHistory().map((insp) => recalculateInspectionLot(insp, nextRules));
  saveHistory(history);
  return nextRules;
}
