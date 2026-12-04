import React from 'react';
import {
  MapPin,
  Hash,
  UserCheck,
  Menu,
  Wifi,
  Cpu,
  RefreshCw,
} from 'lucide-react';
import { MANDI_OPTIONS } from '../utils/gradingCalculator';

export default function TopHeader({
  metadata,
  onMetadataChange,
  apiMode,
  onToggleApiMode,
  backendOnline,
  onCheckHealth,
  onOpenMobileMenu,
}) {
  const handleChange = (field, value) => {
    onMetadataChange({ ...metadata, [field]: value });
  };

  return (
    <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur-md">
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 lg:px-6">
        {/* Left: Mobile Menu + Metadata Controls */}
        <div className="flex flex-1 flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 lg:hidden"
            aria-label="Open navigation"
          >
            <Menu className="h-4.5 w-4.5" />
          </button>

          {/* Mandi Selector */}
          <div className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50/70 px-2.5 py-1.5 focus-within:border-slate-400 focus-within:bg-white">
            <MapPin className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
            <label htmlFor="mandi-select" className="sr-only">
              Mandi Center
            </label>
            <select
              id="mandi-select"
              value={metadata.mandi_name}
              onChange={(e) => handleChange('mandi_name', e.target.value)}
              className="max-w-[210px] truncate bg-transparent text-xs font-medium text-slate-800 outline-none sm:max-w-[250px]"
            >
              {MANDI_OPTIONS.map((m) => (
                <option key={m.id} value={m.name}>
                  {m.name}
                </option>
              ))}
            </select>
          </div>

          {/* Lot ID Input */}
          <div className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50/70 px-2.5 py-1.5 focus-within:border-slate-400 focus-within:bg-white">
            <Hash className="h-3.5 w-3.5 shrink-0 text-slate-400" />
            <input
              type="text"
              value={metadata.lot_number}
              onChange={(e) => handleChange('lot_number', e.target.value)}
              placeholder="Lot ID"
              aria-label="Lot Number"
              className="w-36 bg-transparent font-mono text-xs font-semibold text-slate-800 outline-none placeholder:text-slate-400"
            />
          </div>

          {/* Inspector Name Input */}
          <div className="hidden items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50/70 px-2.5 py-1.5 focus-within:border-slate-400 focus-within:bg-white sm:flex">
            <UserCheck className="h-3.5 w-3.5 shrink-0 text-slate-400" />
            <input
              type="text"
              value={metadata.inspector_name}
              onChange={(e) => handleChange('inspector_name', e.target.value)}
              placeholder="Inspector Name"
              aria-label="Inspector Name"
              className="w-32 bg-transparent text-xs font-medium text-slate-800 outline-none placeholder:text-slate-400"
            />
          </div>
        </div>

        {/* Right: Live Status & API Mode Indicator */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onToggleApiMode}
            title="Switch between Standalone SaaS Demo Mode and Live FastAPI Backend"
            className={`inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-xs font-semibold transition ring-1 ${
              apiMode === 'live'
                ? backendOnline
                  ? 'bg-emerald-50 text-emerald-700 ring-emerald-200 hover:bg-emerald-100'
                  : 'bg-rose-50 text-rose-700 ring-rose-200 hover:bg-rose-100'
                : 'bg-indigo-50 text-indigo-700 ring-indigo-200 hover:bg-indigo-100'
            }`}
          >
            <span className="relative flex h-2 w-2">
              <span
                className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-75 ${
                  apiMode === 'live'
                    ? backendOnline
                      ? 'bg-emerald-500'
                      : 'bg-rose-500'
                    : 'bg-indigo-500'
                }`}
              />
              <span
                className={`relative inline-flex h-2 w-2 rounded-full ${
                  apiMode === 'live'
                    ? backendOnline
                      ? 'bg-emerald-600'
                      : 'bg-rose-600'
                    : 'bg-indigo-600'
                }`}
              />
            </span>
            {apiMode === 'live' ? (
              <>
                <Wifi className="h-3.5 w-3.5" />
                <span>{backendOnline ? 'FastAPI Live' : 'FastAPI Offline'}</span>
              </>
            ) : (
              <>
                <Cpu className="h-3.5 w-3.5" />
                <span>SaaS Simulation Mode</span>
              </>
            )}
          </button>

          {apiMode === 'live' && (
            <button
              type="button"
              onClick={onCheckHealth}
              title="Ping FastAPI backend"
              className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-600 transition hover:bg-slate-50 hover:text-slate-900"
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
