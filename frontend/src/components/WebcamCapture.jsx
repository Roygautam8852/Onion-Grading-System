import React, { useEffect, useRef, useState } from 'react';
import {
  Camera,
  CameraOff,
  Aperture,
  Loader2,
  RefreshCw,
  CheckCircle2,
  Grid,
  Sparkles,
} from 'lucide-react';
import { generateSampleInspectionAsset } from '../utils/sampleGenerator';

export default function WebcamCapture({ onInspectSnapshot, onInspectSample, isProcessing }) {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const streamRef = useRef(null);

  const [isStreaming, setIsStreaming] = useState(false);
  const [devices, setDevices] = useState([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState('');
  const [showGuide, setShowGuide] = useState(true);
  const [cameraError, setCameraError] = useState(null);
  const [capturedFrames, setCapturedFrames] = useState([]);
  const [selectedSnapshot, setSelectedSnapshot] = useState(null);

  const stopStream = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setIsStreaming(false);
  };

  useEffect(() => {
    return () => stopStream();
  }, []);

  const startCamera = async (deviceIdOverride = selectedDeviceId) => {
    setCameraError(null);
    stopStream();

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCameraError(
        'WebRTC getUserMedia is unavailable in this browser context. Try localhost or HTTPS, or use the simulated webcam feed below.'
      );
      return;
    }

    try {
      const constraints = {
        video: deviceIdOverride
          ? { deviceId: { exact: deviceIdOverride }, width: { ideal: 1280 }, height: { ideal: 720 } }
          : { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      };

      const stream = await navigator.mediaDevices.getUserMedia(constraints);
      streamRef.current = stream;

      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setIsStreaming(true);

      // Enumerate available cameras
      const allDevices = await navigator.mediaDevices.enumerateDevices();
      const videoInputs = allDevices.filter((d) => d.kind === 'videoinput');
      setDevices(videoInputs);
      if (!deviceIdOverride && videoInputs.length > 0) {
        setSelectedDeviceId(videoInputs[0].deviceId);
      }
    } catch (err) {
      setCameraError(
        err?.name === 'NotAllowedError'
          ? 'Camera permission denied. Please allow camera access in browser settings or test using the simulated feed.'
          : `Unable to start webcam (${err?.message || 'no camera detected'}). You can still test with a simulated live snapshot.`
      );
    }
  };

  const captureSnapshot = () => {
    if (!videoRef.current || !canvasRef.current) return;
    const video = videoRef.current;
    const canvas = canvasRef.current;

    const width = video.videoWidth || 1280;
    const height = video.videoHeight || 720;
    canvas.width = width;
    canvas.height = height;

    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, width, height);
    const dataUrl = canvas.toDataURL('image/jpeg', 0.92);

    const frame = {
      id: `snap-${Date.now()}`,
      dataUrl,
      timestamp: new Date().toLocaleTimeString(),
    };
    setCapturedFrames((prev) => [frame, ...prev.slice(0, 5)]);
    setSelectedSnapshot(frame);
  };

  const handleSimulatedWebcam = async () => {
    const sample = generateSampleInspectionAsset(Math.floor(Math.random() * 2));
    const frame = {
      id: `sim-snap-${Date.now()}`,
      dataUrl: sample.dataUrl,
      timestamp: new Date().toLocaleTimeString(),
      presetSample: sample,
    };
    setCapturedFrames((prev) => [frame, ...prev.slice(0, 5)]);
    setSelectedSnapshot(frame);
  };

  const handleInspectSelected = async () => {
    if (!selectedSnapshot || isProcessing) return;
    if (selectedSnapshot.presetSample) {
      await onInspectSample(selectedSnapshot.presetSample, 'webcam');
    } else {
      await onInspectSnapshot(selectedSnapshot.dataUrl);
    }
  };

  return (
    <div className="space-y-4">
      {/* Webcam Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50/80 px-3.5 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          {!isStreaming ? (
            <button
              type="button"
              onClick={() => startCamera()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white shadow-xs transition hover:bg-emerald-700"
            >
              <Camera className="h-3.5 w-3.5" />
              Start Live Webcam
            </button>
          ) : (
            <button
              type="button"
              onClick={stopStream}
              className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white shadow-xs transition hover:bg-rose-700"
            >
              <CameraOff className="h-3.5 w-3.5" />
              Stop Camera
            </button>
          )}

          {devices.length > 1 && (
            <select
              value={selectedDeviceId}
              onChange={(e) => {
                setSelectedDeviceId(e.target.value);
                if (isStreaming) startCamera(e.target.value);
              }}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 outline-none"
            >
              {devices.map((d, i) => (
                <option key={d.deviceId} value={d.deviceId}>
                  {d.label || `Camera ${i + 1}`}
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            onClick={() => setShowGuide((s) => !s)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
              showGuide
                ? 'border-indigo-200 bg-indigo-50 text-indigo-700'
                : 'border-slate-200 bg-white text-slate-600'
            }`}
          >
            <Grid className="h-3.5 w-3.5" />
            Calibration Guide
          </button>
        </div>

        <button
          type="button"
          onClick={handleSimulatedWebcam}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
        >
          <Sparkles className="h-3.5 w-3.5 text-indigo-600" />
          Simulate Frame Capture
        </button>
      </div>

      {cameraError && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-800">
          {cameraError}
        </div>
      )}

      {/* Live Video Viewport */}
      <div className="relative overflow-hidden rounded-2xl border border-slate-200 bg-slate-950">
        <div className="relative aspect-16/9 w-full">
          <video
            ref={videoRef}
            playsInline
            muted
            className={`h-full w-full object-cover ${isStreaming ? 'block' : 'hidden'}`}
          />

          {!isStreaming && (
            <div className="flex h-full w-full flex-col items-center justify-center p-6 text-center">
              <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-900 ring-1 ring-slate-800">
                <Camera className="h-7 w-7 text-slate-400" />
              </div>
              <h4 className="mt-3 text-sm font-semibold text-slate-200">
                WebRTC Live Inspection Feed
              </h4>
              <p className="mt-1 max-w-md text-xs text-slate-400">
                Position your laptop or overhead webcam at 90° top-down above the onion sorting
                tray with an ArUco 40mm marker or ₹5 coin beside the bulbs.
              </p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                <button
                  type="button"
                  onClick={() => startCamera()}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400"
                >
                  <Camera className="h-4 w-4" />
                  Connect Camera
                </button>
                <button
                  type="button"
                  onClick={handleSimulatedWebcam}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-4 py-2 text-xs font-semibold text-slate-200 transition hover:bg-slate-800"
                >
                  <Sparkles className="h-4 w-4 text-indigo-400" />
                  Capture Simulated Frame
                </button>
              </div>
            </div>
          )}

          {/* Calibration Alignment Reticle */}
          {isStreaming && showGuide && (
            <div className="pointer-events-none absolute inset-0">
              <div className="absolute top-3 left-3 flex items-center gap-2 rounded-lg border border-emerald-400/60 bg-slate-950/60 px-2.5 py-1.5 backdrop-blur-xs">
                <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-400" />
                <span className="font-mono text-[11px] font-semibold text-emerald-300">
                  Place ArUco / ₹5 Coin Here
                </span>
              </div>
              <div className="absolute inset-8 rounded-xl border border-dashed border-white/35" />
              <div className="absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full bg-slate-950/65 px-3 py-1 text-[11px] text-slate-200 backdrop-blur-xs">
                Keep lens parallel (90° ± 5°) • 30–60 cm distance
              </div>
            </div>
          )}
        </div>

        {/* Capture Controls Bar */}
        {isStreaming && (
          <div className="flex items-center justify-between border-t border-slate-800 bg-slate-900/95 px-4 py-3">
            <span className="flex items-center gap-2 text-xs font-medium text-emerald-400">
              <span className="h-2 w-2 rounded-full bg-emerald-400" />
              WebRTC Stream Active
            </span>
            <button
              type="button"
              onClick={captureSnapshot}
              className="inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2 text-xs font-bold text-slate-900 shadow-sm transition hover:bg-emerald-50"
            >
              <Aperture className="h-4 w-4 text-emerald-600" />
              Capture Snapshot
            </button>
          </div>
        )}
      </div>

      {/* Hidden Canvas for frame capture */}
      <canvas ref={canvasRef} className="hidden" />

      {/* Captured Snapshot Review & Dispatch */}
      {selectedSnapshot && (
        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              <span className="text-xs font-semibold text-slate-800">
                Captured Snapshot ({selectedSnapshot.timestamp})
              </span>
            </div>
            <div className="flex items-center gap-2">
              {isStreaming && (
                <button
                  type="button"
                  onClick={captureSnapshot}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Retake
                </button>
              )}
              <button
                type="button"
                disabled={isProcessing}
                onClick={handleInspectSelected}
                className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white transition hover:bg-slate-800 disabled:opacity-60"
              >
                {isProcessing ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Grading Snapshot...
                  </>
                ) : (
                  <>
                    <Aperture className="h-3.5 w-3.5" />
                    Analyze & Grade Snapshot
                  </>
                )}
              </button>
            </div>
          </div>

          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="overflow-hidden rounded-xl border border-slate-200 sm:col-span-2">
              <img
                src={selectedSnapshot.dataUrl}
                alt="Captured snapshot"
                className="max-h-52 w-full object-cover"
              />
            </div>
            <div className="flex flex-col gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                Recent Captures
              </span>
              <div className="grid grid-cols-3 gap-1.5 sm:grid-cols-2">
                {capturedFrames.map((f) => (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => setSelectedSnapshot(f)}
                    className={`overflow-hidden rounded-lg border-2 transition ${
                      selectedSnapshot?.id === f.id
                        ? 'border-emerald-500'
                        : 'border-transparent opacity-75 hover:opacity-100'
                    }`}
                  >
                    <img src={f.dataUrl} alt="Snapshot thumb" className="h-14 w-full object-cover" />
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
