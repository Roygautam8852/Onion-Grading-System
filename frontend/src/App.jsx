import React, { useEffect, useState } from 'react';
import {
  UploadCloud,
  Camera,
  FileDown,
  BarChart3,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  AlertCircle,
  Sparkles,
} from 'lucide-react';
import Sidebar from './components/Sidebar';
import TopHeader from './components/TopHeader';
import ImageUploader from './components/ImageUploader';
import WebcamCapture from './components/WebcamCapture';
import DefectOverlay from './components/DefectOverlay';
import HumanReviewModal, { HumanReviewQueue } from './components/HumanReviewModal';
import AnalyticsDashboard from './components/AnalyticsDashboard';
import HistoryView from './components/HistoryView';
import SettingsView from './components/SettingsView';
import {
  checkBackendHealth,
  downloadInspectionReport,
  fetchGradingRules,
  fetchInspectionsHistory,
  getApiMode,
  inspectBatchUpload,
  inspectWebcamSnapshot,
  setApiMode,
  submitHumanOverride,
  updateGradingRules,
} from './services/api';
import { MANDI_OPTIONS } from './utils/gradingCalculator';

export default function App() {
  const [activeTab, setActiveTab] = useState('inspect');
  const [inputMode, setInputMode] = useState('upload'); // 'upload' | 'webcam'
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [metadata, setMetadata] = useState({
    mandi_name: MANDI_OPTIONS[0].name,
    lot_number: 'LOT-LSG-2026-0842',
    inspector_name: 'Gautam Kumar',
  });

  const [apiModeState, setApiModeState] = useState(getApiMode());
  const [backendOnline, setBackendOnline] = useState(false);

  const [rules, setRules] = useState(null);
  const [history, setHistory] = useState([]);
  const [activeInspection, setActiveInspection] = useState(null);
  const [selectedBulbId, setSelectedBulbId] = useState(null);

  const [reviewBulb, setReviewBulb] = useState(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [isOverriding, setIsOverriding] = useState(false);
  const [toast, setToast] = useState(null);

  const showToast = (message, tone = 'success') => {
    setToast({ message, tone });
    setTimeout(() => setToast(null), 3500);
  };

  useEffect(() => {
    let cancelled = false;
    const mode = getApiMode();
    Promise.all([
      fetchGradingRules(),
      fetchInspectionsHistory(),
      mode === 'live' ? checkBackendHealth() : Promise.resolve({ online: false }),
    ])
      .then(([loadedRules, loadedHistory, health]) => {
        if (cancelled) return;
        setRules(loadedRules);
        setHistory(loadedHistory);
        if (loadedHistory.length > 0) {
          setActiveInspection((prev) => prev || loadedHistory[0]);
        }
        setBackendOnline(health.online);
      })
      .catch((err) => {
        if (!cancelled) showToast(`Sync error: ${err.message}`, 'error');
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleToggleApiMode = async () => {
    const next = apiModeState === 'mock' ? 'live' : 'mock';
    setApiMode(next);
    setApiModeState(next);
    if (next === 'live') {
      const health = await checkBackendHealth();
      setBackendOnline(health.online);
      showToast(
        health.online
          ? 'Connected to FastAPI backend on port 8000'
          : 'Live mode enabled (FastAPI not detected on localhost:8000)',
        health.online ? 'success' : 'warning'
      );
    } else {
      showToast('Switched to SaaS Simulation Mode', 'success');
    }
  };

  const handleCheckHealth = async () => {
    const health = await checkBackendHealth();
    setBackendOnline(health.online);
    showToast(
      health.online ? 'FastAPI backend healthy' : 'FastAPI unreachable on localhost:8000',
      health.online ? 'success' : 'warning'
    );
  };

  const handleInspectFiles = async (files) => {
    setIsProcessing(true);
    try {
      const results = await inspectBatchUpload({ files, metadata });
      const latest = Array.isArray(results) ? results[0] : results;
      const updatedHistory = await fetchInspectionsHistory();
      setHistory(updatedHistory);
      setActiveInspection(latest);
      setSelectedBulbId(null);
      showToast(
        `Graded ${files.length} batch image${files.length > 1 ? 's' : ''} — Verdict: ${latest.lot_verdict}`
      );
    } catch (err) {
      showToast(`Inspection failed: ${err.message}`, 'error');
    } finally {
      setIsProcessing(false);
    }
  };

  const handleInspectSample = async (sample, mode = 'upload') => {
    setIsProcessing(true);
    try {
      let latest;
      if (mode === 'webcam') {
        latest = await inspectWebcamSnapshot({
          dataUrl: sample.dataUrl,
          metadata,
          presetDetections: {
            calibration: sample.calibration,
            bulbs: sample.bulbs,
          },
        });
      } else {
        const results = await inspectBatchUpload({
          files: [sample.dataUrl],
          metadata,
          presetDetections: {
            calibration: sample.calibration,
            bulbs: sample.bulbs,
          },
        });
        latest = Array.isArray(results) ? results[0] : results;
      }
      const updatedHistory = await fetchInspectionsHistory();
      setHistory(updatedHistory);
      setActiveInspection(latest);
      setSelectedBulbId(null);
      showToast(`Sample graded: ${latest.total_bulbs} bulbs • Lot ${latest.lot_verdict}`);
    } catch (err) {
      showToast(`Sample error: ${err.message}`, 'error');
    } finally {
      setIsProcessing(false);
    }
  };

  const handleInspectWebcamSnapshot = async (dataUrl) => {
    setIsProcessing(true);
    try {
      const latest = await inspectWebcamSnapshot({ dataUrl, metadata });
      const updatedHistory = await fetchInspectionsHistory();
      setHistory(updatedHistory);
      setActiveInspection(latest);
      setSelectedBulbId(null);
      showToast(`Webcam snapshot graded: ${latest.total_bulbs} bulbs • ${latest.lot_verdict}`);
    } catch (err) {
      showToast(`Webcam grading failed: ${err.message}`, 'error');
    } finally {
      setIsProcessing(false);
    }
  };

  const handleSubmitOverride = async (payload) => {
    setIsOverriding(true);
    try {
      const updated = await submitHumanOverride({
        ...payload,
        inspectorName: metadata.inspector_name || 'Gautam Kumar',
      });
      if (updated) {
        setActiveInspection(updated);
        const updatedHistory = await fetchInspectionsHistory();
        setHistory(updatedHistory);
        showToast(
          payload.confirmOnly
            ? `Confirmed AI prediction • Lot Verdict: ${updated.lot_verdict}`
            : `Override applied to ${payload.newCondition} • Lot re-graded: ${updated.lot_verdict}`
        );
      }
    } catch (err) {
      showToast(`Override failed: ${err.message}`, 'error');
    } finally {
      setIsOverriding(false);
    }
  };

  const handleDownloadPdf = async (inspection) => {
    try {
      await downloadInspectionReport(inspection);
      showToast(`Downloaded certificate for ${inspection.lot_number}`);
    } catch (err) {
      showToast(`PDF download failed: ${err.message}`, 'error');
    }
  };

  const handleSaveRules = async (nextRules) => {
    const saved = await updateGradingRules(nextRules);
    setRules(saved);
    const updatedHistory = await fetchInspectionsHistory();
    setHistory(updatedHistory);
    if (activeInspection) {
      const refreshedActive = updatedHistory.find((h) => h.id === activeInspection.id);
      if (refreshedActive) setActiveInspection(refreshedActive);
    }
    showToast('Regulatory grading rules updated & lots recalculated');
  };

  const pendingReviewCount = activeInspection?.pending_review_count || 0;

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <Sidebar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        pendingReviewCount={pendingReviewCount}
        historyCount={history.length}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopHeader
          metadata={metadata}
          onMetadataChange={setMetadata}
          apiMode={apiModeState}
          onToggleApiMode={handleToggleApiMode}
          backendOnline={backendOnline}
          onCheckHealth={handleCheckHealth}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
        />

        {/* Main Workspace Content */}
        <main className="flex-1 p-4 lg:p-6">
          {activeTab === 'inspect' && (
            <div className="mx-auto max-w-7xl space-y-5">
              {/* Top Studio Hero Strip */}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h1 className="text-lg font-bold tracking-tight text-slate-900 sm:text-xl">
                    Onion Quality Inspection Studio
                  </h1>
                  <p className="text-xs text-slate-500">
                    Dual-input batch upload & live WebRTC grading with automated metric calibration and human audit
                  </p>
                </div>

                {activeInspection && (
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setActiveTab('analytics')}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-2xs transition hover:bg-slate-50"
                    >
                      <BarChart3 className="h-3.5 w-3.5 text-indigo-600" />
                      Full Analytics & Charts
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDownloadPdf(activeInspection)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-slate-800"
                    >
                      <FileDown className="h-3.5 w-3.5 text-emerald-400" />
                      Download PDF Certificate
                    </button>
                  </div>
                )}
              </div>

              {/* Phase 9 Dual-Input Card */}
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs sm:p-5">
                <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                  <div className="inline-flex rounded-xl border border-slate-200 bg-slate-100/80 p-1">
                    <button
                      type="button"
                      onClick={() => setInputMode('upload')}
                      className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                        inputMode === 'upload'
                          ? 'bg-white text-slate-900 shadow-xs'
                          : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      <UploadCloud className="h-3.5 w-3.5 text-emerald-600" />
                      Mode 1: Batch File Upload
                    </button>
                    <button
                      type="button"
                      onClick={() => setInputMode('webcam')}
                      className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                        inputMode === 'webcam'
                          ? 'bg-white text-slate-900 shadow-xs'
                          : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      <Camera className="h-3.5 w-3.5 text-indigo-600" />
                      Mode 2: Live WebRTC Webcam
                    </button>
                  </div>

                  <span className="hidden items-center gap-1.5 text-[11px] font-medium text-slate-500 sm:inline-flex">
                    <Sparkles className="h-3.5 w-3.5 text-emerald-600" />
                    YOLOv8-Seg + ArUco/Coin Metric Calibration
                  </span>
                </div>

                {inputMode === 'upload' ? (
                  <ImageUploader
                    onInspectFiles={handleInspectFiles}
                    onInspectSample={(s) => handleInspectSample(s, 'upload')}
                    isProcessing={isProcessing}
                  />
                ) : (
                  <WebcamCapture
                    onInspectSnapshot={handleInspectWebcamSnapshot}
                    onInspectSample={(s) => handleInspectSample(s, 'webcam')}
                    isProcessing={isProcessing}
                  />
                )}
              </div>

              {/* Active Inspection Visual Overlay + Summary + Human Review */}
              {activeInspection && (
                <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
                  {/* Left: Interactive Segmentation Overlay */}
                  <div className="space-y-4 xl:col-span-7">
                    <DefectOverlay
                      inspection={activeInspection}
                      selectedBulbId={selectedBulbId}
                      onSelectBulb={setSelectedBulbId}
                      onOpenReviewForBulb={(b) => setReviewBulb(b)}
                    />
                  </div>

                  {/* Right: Live Lot Scorecard + Human-in-the-Loop Queue */}
                  <div className="space-y-4 xl:col-span-5">
                    {/* Compact Lot Scorecard */}
                    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs">
                      <div className="flex items-center justify-between gap-2">
                        <div>
                          <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                            Active Lot Verdict
                          </span>
                          <div className="mt-0.5 flex items-center gap-2">
                            {activeInspection.lot_verdict === 'ACCEPTED' ? (
                              <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                            ) : activeInspection.lot_verdict === 'CONDITIONAL' ? (
                              <AlertCircle className="h-5 w-5 text-amber-500" />
                            ) : (
                              <XCircle className="h-5 w-5 text-rose-600" />
                            )}
                            <span className="text-base font-extrabold tracking-tight text-slate-900">
                              {activeInspection.lot_verdict}
                            </span>
                          </div>
                        </div>

                        <div className="text-right">
                          <span className="font-mono text-xs font-bold text-slate-900">
                            {activeInspection.lot_number}
                          </span>
                          <p className="text-[11px] text-slate-500">
                            {activeInspection.total_bulbs} bulbs • Avg{' '}
                            {activeInspection.avg_diameter_mm} mm
                          </p>
                        </div>
                      </div>

                      <div className="mt-4 grid grid-cols-3 gap-2.5 text-center">
                        <div className="rounded-xl bg-emerald-50/70 p-2.5 ring-1 ring-emerald-100">
                          <p className="text-[10px] font-semibold uppercase text-emerald-700">
                            Grade A
                          </p>
                          <p className="mt-0.5 font-mono text-lg font-bold text-emerald-700">
                            {activeInspection.grade_a_percentage}%
                          </p>
                          <p className="text-[10px] text-emerald-600">
                            {activeInspection.grade_a_count} bulbs
                          </p>
                        </div>
                        <div className="rounded-xl bg-sky-50/70 p-2.5 ring-1 ring-sky-100">
                          <p className="text-[10px] font-semibold uppercase text-sky-700">
                            Grade B
                          </p>
                          <p className="mt-0.5 font-mono text-lg font-bold text-sky-700">
                            {activeInspection.grade_b_percentage}%
                          </p>
                          <p className="text-[10px] text-sky-600">
                            {activeInspection.grade_b_count} bulbs
                          </p>
                        </div>
                        <div className="rounded-xl bg-rose-50/70 p-2.5 ring-1 ring-rose-100">
                          <p className="text-[10px] font-semibold uppercase text-rose-700">
                            URS
                          </p>
                          <p className="mt-0.5 font-mono text-lg font-bold text-rose-700">
                            {activeInspection.urs_percentage}%
                          </p>
                          <p className="text-[10px] text-rose-600">
                            {activeInspection.urs_count} bulbs
                          </p>
                        </div>
                      </div>
                    </div>

                    {/* Human-in-the-Loop Review Queue */}
                    <HumanReviewQueue
                      inspection={activeInspection}
                      onOpenModalForBulb={(b) => setReviewBulb(b)}
                      onSelectBulb={setSelectedBulbId}
                    />
                  </div>
                </div>
              )}
            </div>
          )}

          {activeTab === 'analytics' && (
            <div className="mx-auto max-w-7xl space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h1 className="text-lg font-bold tracking-tight text-slate-900 sm:text-xl">
                    Real-Time Lot Analytics & Certificate Export
                  </h1>
                  <p className="text-xs text-slate-500">
                    Defect donut breakdown, diameter histogram with Grade A cutoff, and bulb-by-bulb ledger
                  </p>
                </div>
              </div>

              <AnalyticsDashboard
                inspection={activeInspection}
                rules={rules}
                onDownloadPdf={handleDownloadPdf}
                onOpenReviewForBulb={(b) => setReviewBulb(b)}
                onSelectBulb={setSelectedBulbId}
                selectedBulbId={selectedBulbId}
              />
            </div>
          )}

          {activeTab === 'history' && (
            <div className="mx-auto max-w-7xl">
              <HistoryView
                history={history}
                activeInspectionId={activeInspection?.id}
                onSelectInspection={(item) => {
                  setActiveInspection(item);
                  setSelectedBulbId(null);
                  setActiveTab('inspect');
                }}
                onDownloadPdf={handleDownloadPdf}
              />
            </div>
          )}

          {activeTab === 'settings' && (
            <SettingsView
              key={JSON.stringify(rules?.size_thresholds_mm || {})}
              rules={rules}
              onSaveRules={handleSaveRules}
              apiMode={apiModeState}
              onSetApiMode={(m) => {
                setApiMode(m);
                setApiModeState(m);
                if (m === 'live') handleCheckHealth();
              }}
            />
          )}
        </main>
      </div>

      {/* Phase 10 Human-in-the-Loop Override Modal */}
      <HumanReviewModal
        key={reviewBulb?.id || 'closed'}
        isOpen={Boolean(reviewBulb)}
        bulb={reviewBulb}
        inspection={activeInspection}
        onClose={() => setReviewBulb(null)}
        onSubmitOverride={handleSubmitOverride}
        isSubmitting={isOverriding}
      />

      {/* Toast Notification */}
      {toast && (
        <div className="fixed right-5 bottom-5 z-50 flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-900 px-4 py-2.5 text-xs font-semibold text-white shadow-xl">
          {toast.tone === 'error' ? (
            <XCircle className="h-4 w-4 text-rose-400" />
          ) : toast.tone === 'warning' ? (
            <AlertTriangle className="h-4 w-4 text-amber-400" />
          ) : (
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          )}
          <span>{toast.message}</span>
        </div>
      )}
    </div>
  );
}
