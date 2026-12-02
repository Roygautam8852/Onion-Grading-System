import React from 'react';
import {
  LayoutDashboard,
  History,
  SlidersHorizontal,
  ShieldCheck,
  ScanEye,
  AlertTriangle,
  Sparkles,
} from 'lucide-react';

export default function Sidebar({
  activeTab,
  onTabChange,
  pendingReviewCount = 0,
  historyCount = 0,
  mobileOpen = false,
  onCloseMobile,
}) {
  const navItems = [
    {
      id: 'inspect',
      label: 'Inspection Studio',
      subtitle: 'Dual-input & Live Grading',
      icon: ScanEye,
      badge: pendingReviewCount > 0 ? `${pendingReviewCount} review` : null,
      badgeTone: 'amber',
    },
    {
      id: 'analytics',
      label: 'Analytics & Report',
      subtitle: 'Charts, Bulbs & PDF',
      icon: LayoutDashboard,
    },
    {
      id: 'history',
      label: 'Lot History',
      subtitle: 'Audit Trail & Past Lots',
      icon: History,
      badge: historyCount > 0 ? String(historyCount) : null,
      badgeTone: 'slate',
    },
    {
      id: 'settings',
      label: 'Grading Rules',
      subtitle: 'ICAR-DOGR Thresholds',
      icon: SlidersHorizontal,
    },
  ];

  const handleSelect = (id) => {
    onTabChange(id);
    if (onCloseMobile) onCloseMobile();
  };

  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/40 backdrop-blur-xs lg:hidden"
          onClick={onCloseMobile}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-68 flex-col border-r border-slate-200 bg-white transition-transform duration-200 lg:static lg:translate-x-0 ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {/* Brand Header */}
        <div className="flex items-center gap-3 border-b border-slate-100 px-5 py-4.5">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-900 shadow-sm">
            <img src="/onion.svg" alt="OnionGrade AI" className="h-7 w-7" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <span className="truncate text-base font-bold tracking-tight text-slate-900">
                OnionGrade AI
              </span>
              <span className="rounded-md bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700 ring-1 ring-emerald-200">
                v2.0
              </span>
            </div>
            <p className="truncate text-[11px] font-medium text-slate-500">
              SIH 26031 • APMC Quality Suite
            </p>
          </div>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 space-y-1.5 overflow-y-auto px-3 py-4">
          <div className="px-2.5 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Workspace
          </div>
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleSelect(item.id)}
                className={`group flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left transition-all ${
                  active
                    ? 'bg-slate-900 text-white shadow-sm'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`}
              >
                <Icon
                  className={`h-4.5 w-4.5 shrink-0 ${
                    active ? 'text-emerald-400' : 'text-slate-400 group-hover:text-slate-700'
                  }`}
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm font-semibold">{item.label}</span>
                    {item.badge && (
                      <span
                        className={`inline-flex shrink-0 items-center rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          item.badgeTone === 'amber'
                            ? active
                              ? 'bg-amber-400/20 text-amber-300'
                              : 'bg-amber-100 text-amber-800'
                            : active
                              ? 'bg-slate-700 text-slate-200'
                              : 'bg-slate-100 text-slate-600'
                        }`}
                      >
                        {item.badge}
                      </span>
                    )}
                  </div>
                  <p
                    className={`truncate text-[11px] ${
                      active ? 'text-slate-300' : 'text-slate-400'
                    }`}
                  >
                    {item.subtitle}
                  </p>
                </div>
              </button>
            );
          })}

          {/* Quick Spec Card */}
          <div className="mt-6 rounded-xl border border-slate-200/80 bg-slate-50/80 p-3.5">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-800">
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              <span>ICAR-DOGR Standard</span>
            </div>
            <div className="mt-2.5 space-y-1.5 text-[11px] text-slate-600">
              <div className="flex justify-between">
                <span>Grade A Min Size</span>
                <span className="font-mono font-semibold text-slate-800">≥ 45.0 mm</span>
              </div>
              <div className="flex justify-between">
                <span>Grade B Range</span>
                <span className="font-mono font-semibold text-slate-800">35–45 mm</span>
              </div>
              <div className="flex justify-between">
                <span>Lot Accept Limit</span>
                <span className="font-mono font-semibold text-emerald-700">URS ≤ 10%</span>
              </div>
              <div className="flex justify-between">
                <span>Review Flag</span>
                <span className="font-mono font-semibold text-amber-700">Conf &lt; 70%</span>
              </div>
            </div>
          </div>

          {pendingReviewCount > 0 && (
            <button
              type="button"
              onClick={() => handleSelect('inspect')}
              className="mt-2 flex w-full items-center gap-2.5 rounded-xl border border-amber-200 bg-amber-50 p-3 text-left transition hover:bg-amber-100/70"
            >
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
              <div className="min-w-0">
                <p className="text-xs font-semibold text-amber-900">
                  {pendingReviewCount} {pendingReviewCount === 1 ? 'bulb needs' : 'bulbs need'} review
                </p>
                <p className="text-[11px] text-amber-700">Confidence below 70% threshold</p>
              </div>
            </button>
          )}
        </nav>

        {/* Footer */}
        <div className="border-t border-slate-100 p-4">
          <div className="flex items-center gap-2.5 rounded-xl bg-slate-50 px-3 py-2.5 ring-1 ring-slate-200/70">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-emerald-500 to-teal-600 text-xs font-bold text-white">
              GK
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-semibold text-slate-900">Gautam Kumar</p>
              <p className="flex items-center gap-1 truncate text-[10px] text-slate-500">
                <Sparkles className="h-3 w-3 text-emerald-600" />
                Frontend Lead • Phases 9 & 10
              </p>
            </div>
          </div>
        </div>
      </aside>
    </>
  );
}
