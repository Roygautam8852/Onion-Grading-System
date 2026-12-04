import React, { useRef, useState } from 'react';
import {
  UploadCloud,
  Image as ImageIcon,
  X,
  Sparkles,
  Play,
  Loader2,
  Trash2,
  CheckCircle2,
} from 'lucide-react';
import { generateSampleInspectionAsset } from '../utils/sampleGenerator';

export default function ImageUploader({ onInspectFiles, onInspectSample, isProcessing }) {
  const inputRef = useRef(null);
  const [isDragging, setIsDragging] = useState(false);
  const [queuedFiles, setQueuedFiles] = useState([]);
  const [error, setError] = useState(null);

  const addFiles = (fileList) => {
    setError(null);
    const validTypes = ['image/jpeg', 'image/jpg', 'image/png'];
    const incoming = Array.from(fileList || []);
    const accepted = [];

    for (const file of incoming) {
      if (!validTypes.includes(file.type)) {
        setError('Only .jpg, .jpeg, and .png onion lot images are supported.');
        continue;
      }
      const previewUrl = URL.createObjectURL(file);
      accepted.push({
        id: `${file.name}-${file.size}-${Math.random().toString(36).slice(2, 7)}`,
        file,
        name: file.name,
        sizeKb: (file.size / 1024).toFixed(1),
        previewUrl,
      });
    }

    if (accepted.length > 0) {
      setQueuedFiles((prev) => [...prev, ...accepted]);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    addFiles(e.dataTransfer.files);
  };

  const removeFile = (id) => {
    setQueuedFiles((prev) => {
      const target = prev.find((f) => f.id === id);
      if (target) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((f) => f.id !== id);
    });
  };

  const clearAll = () => {
    queuedFiles.forEach((f) => URL.revokeObjectURL(f.previewUrl));
    setQueuedFiles([]);
  };

  const handleRunInspection = async () => {
    if (queuedFiles.length === 0 || isProcessing) return;
    await onInspectFiles(queuedFiles.map((q) => q.file));
  };

  const handleLoadSample = async (presetIndex) => {
    if (isProcessing) return;
    const sample = generateSampleInspectionAsset(presetIndex);
    await onInspectSample(sample);
  };

  return (
    <div className="space-y-4">
      {/* Dropzone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
        className={`group relative cursor-pointer rounded-2xl border-2 border-dashed p-6 text-center transition-all ${
          isDragging
            ? 'border-emerald-500 bg-emerald-50/70'
            : 'border-slate-200 bg-slate-50/50 hover:border-slate-400 hover:bg-slate-50'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".jpg,.jpeg,.png,image/jpeg,image/png"
          onChange={(e) => {
            addFiles(e.target.files);
            e.target.value = '';
          }}
          className="hidden"
        />

        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-white shadow-xs ring-1 ring-slate-200 transition group-hover:scale-105">
          <UploadCloud
            className={`h-6 w-6 ${
              isDragging ? 'text-emerald-600' : 'text-slate-600'
            }`}
          />
        </div>
        <h3 className="mt-3 text-sm font-semibold text-slate-900">
          Drop onion batch images here, or <span className="text-emerald-600">browse files</span>
        </h3>
        <p className="mt-1 text-xs text-slate-500">
          Supports single or multi-frame batches (.JPG, .JPEG, .PNG) with ArUco 40mm or ₹5/₹10 coin
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700">
          {error}
        </div>
      )}

      {/* Thumbnail Previews */}
      {queuedFiles.length > 0 && (
        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              <span className="text-xs font-semibold text-slate-800">
                {queuedFiles.length} image{queuedFiles.length > 1 ? 's' : ''} staged for inspection
              </span>
            </div>
            <button
              type="button"
              onClick={clearAll}
              className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-rose-600"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear all
            </button>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
            {queuedFiles.map((item) => (
              <div
                key={item.id}
                className="group relative overflow-hidden rounded-xl border border-slate-200 bg-slate-50"
              >
                <img
                  src={item.previewUrl}
                  alt={item.name}
                  className="h-24 w-full object-cover"
                />
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    removeFile(item.id);
                  }}
                  aria-label={`Remove ${item.name}`}
                  className="absolute top-1.5 right-1.5 flex h-6 w-6 items-center justify-center rounded-full bg-slate-900/75 text-white opacity-0 transition group-hover:opacity-100 hover:bg-rose-600"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
                <div className="truncate px-2 py-1.5 text-[11px]">
                  <p className="truncate font-medium text-slate-800">{item.name}</p>
                  <p className="text-[10px] text-slate-500">{item.sizeKb} KB</p>
                </div>
              </div>
            ))}
          </div>

          <div className="mt-4 flex justify-end">
            <button
              type="button"
              disabled={isProcessing}
              onClick={handleRunInspection}
              className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-slate-800 disabled:opacity-60"
            >
              {isProcessing ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Running YOLO-Seg & Calibration...
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5 fill-current" />
                  Inspect {queuedFiles.length} Image{queuedFiles.length > 1 ? 's' : ''}
                </>
              )}
            </button>
          </div>
        </div>
      )}

      {/* Quick Demo Sample Lots */}
      <div className="rounded-2xl border border-slate-200/80 bg-slate-50/80 p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-indigo-600" />
            <span className="text-xs font-semibold text-slate-800">
              Quick Demo Presets (No photos handy?)
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={isProcessing}
              onClick={() => handleLoadSample(0)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 shadow-2xs transition hover:border-slate-300 hover:bg-slate-50 disabled:opacity-50"
            >
              <ImageIcon className="h-3.5 w-3.5 text-emerald-600" />
              Lasalgaon Lot (ArUco 40mm)
            </button>
            <button
              type="button"
              disabled={isProcessing}
              onClick={() => handleLoadSample(1)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 shadow-2xs transition hover:border-slate-300 hover:bg-slate-50 disabled:opacity-50"
            >
              <ImageIcon className="h-3.5 w-3.5 text-amber-600" />
              Mahuva Mixed Lot (₹5 Coin)
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
