import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BookmarkCheck,
  CheckCircle2,
  Compass,
  Layers,
  MapPin,
  RefreshCw,
  Satellite,
  Sprout,
  TrendingUp,
} from 'lucide-react';
import { fetchDashboardSummary } from '../api';
import { ActivePage, DashboardSummaryResponse, SavedFarm, UserProfile } from '../types';

interface HomeDashboardProps {
  user: UserProfile;
  onNavigate: (page: ActivePage, initialDistrict?: string) => void;
  onOpenFarmOnMap: (farm: SavedFarm) => void;
}

export const HomeDashboard: React.FC<HomeDashboardProps> = ({
  user,
  onNavigate,
  onOpenFarmOnMap,
}) => {
  const [data, setData] = useState<DashboardSummaryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadSummary = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchDashboardSummary();
      setData(res);
    } catch (err: any) {
      setError(err.message || 'Failed to load dashboard telemetry.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSummary();
  }, []);

  if (loading && !data) {
    return (
      <div className="p-8 flex items-center justify-center min-h-[60vh]">
        <div className="flex items-center gap-3 text-slate-600 font-semibold">
          <RefreshCw className="w-5 h-5 animate-spin text-green-700" />
          <span>Loading Andhra Pradesh Satellite Detection Telemetry...</span>
        </div>
      </div>
    );
  }

  const m = data?.metrics;

  return (
    <div className="p-5 sm:p-8 max-w-7xl mx-auto space-y-6">
      {/* Hero Welcome Banner */}
      <div className="bg-gradient-to-r from-green-900 via-green-800 to-emerald-800 rounded-2xl p-6 sm:p-8 text-white shadow-lg border border-green-700/40 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
        <div className="space-y-2 max-w-2xl">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-green-700/70 border border-green-500/40 text-green-100 text-xs font-semibold">
            <Satellite className="w-3.5 h-3.5 text-green-300" />
            <span>Sentinel-2 L2A Multispectral Crop Intelligence</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">
            Welcome back, {user.name}
          </h1>
          <p className="text-green-100/90 text-sm sm:text-base leading-relaxed">
            Monitor cotton field candidate polygons across 13 verified Andhra Pradesh districts,
            inspect multi-date spectral indices, or draw custom farm boundaries for instant remote
            sensing evaluation.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0">
          <button
            onClick={() => onNavigate('explore')}
            className="px-5 py-3.5 rounded-xl bg-white text-green-900 hover:bg-green-50 font-bold text-sm shadow-md flex items-center gap-2 transition"
          >
            <Compass className="w-4 h-4 text-green-700" />
            <span>Start Exploring</span>
            <ArrowRight className="w-4 h-4" />
          </button>
          <button
            onClick={() => onNavigate('farms')}
            className="px-4 py-3.5 rounded-xl bg-green-950/60 hover:bg-green-950 text-white border border-green-600/50 font-semibold text-sm flex items-center gap-2 transition"
          >
            <Sprout className="w-4 h-4 text-green-400" />
            <span>Saved Farms ({m?.saved_farms_count ?? 0})</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm font-medium flex items-center justify-between">
          <span>{error}</span>
          <button
            onClick={loadSummary}
            className="px-3 py-1.5 rounded-lg bg-red-100 hover:bg-red-200 text-red-800 text-xs font-bold"
          >
            Retry
          </button>
        </div>
      )}

      {/* Primary KPI Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white rounded-2xl p-5 border border-slate-200/90 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Total Detected Fields
            </span>
            <div className="w-9 h-9 rounded-xl bg-green-50 border border-green-200 flex items-center justify-center text-green-700">
              <Layers className="w-5 h-5" />
            </div>
          </div>
          <div className="text-3xl font-extrabold text-slate-900">
            {m?.total_detected_fields ?? 154}
          </div>
          <p className="text-xs text-slate-600 mt-1.5">
            <strong className="text-green-700">{m?.in_state_candidate_polygons ?? 128}</strong> GPKG
            field candidates +{' '}
            <strong className="text-emerald-700">{m?.pilot_spectral_regions ?? 26}</strong> pilot
            spectral regions
          </p>
        </div>

        <div className="bg-white rounded-2xl p-5 border border-slate-200/90 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Total Detected Area
            </span>
            <div className="w-9 h-9 rounded-xl bg-emerald-50 border border-emerald-200 flex items-center justify-center text-emerald-700">
              <TrendingUp className="w-5 h-5" />
            </div>
          </div>
          <div className="text-3xl font-extrabold text-slate-900">
            {m?.total_detected_area_ha?.toFixed(2) ?? '103.44'}{' '}
            <span className="text-base font-bold text-slate-500">ha</span>
          </div>
          <p className="text-xs text-slate-600 mt-1.5">
            {m?.in_state_candidates_area_ha?.toFixed(2) ?? '70.68'} ha candidates +{' '}
            {m?.pilot_spectral_area_ha?.toFixed(2) ?? '32.76'} ha pilot screening
          </p>
        </div>

        <div className="bg-white rounded-2xl p-5 border border-slate-200/90 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Candidate Priority Breakdown
            </span>
            <div className="w-9 h-9 rounded-xl bg-amber-50 border border-amber-200 flex items-center justify-center text-amber-700">
              <CheckCircle2 className="w-5 h-5" />
            </div>
          </div>
          <div className="flex items-baseline gap-3">
            <div>
              <span className="text-2xl font-extrabold text-green-700">
                {m?.high_priority_count ?? 38}
              </span>
              <span className="text-xs font-semibold text-slate-500 ml-1">High</span>
            </div>
            <div>
              <span className="text-2xl font-extrabold text-amber-600">
                {m?.medium_priority_count ?? 62}
              </span>
              <span className="text-xs font-semibold text-slate-500 ml-1">Med</span>
            </div>
            <div>
              <span className="text-2xl font-extrabold text-blue-600">
                {m?.low_priority_count ?? 28}
              </span>
              <span className="text-xs font-semibold text-slate-500 ml-1">Low</span>
            </div>
          </div>
          <p className="text-xs text-slate-600 mt-1.5">
            Across 128 in-state AP field-like candidates
          </p>
        </div>

        <div className="bg-white rounded-2xl p-5 border border-slate-200/90 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Saved Farms Registry
            </span>
            <div className="w-9 h-9 rounded-xl bg-green-50 border border-green-200 flex items-center justify-center text-green-700">
              <BookmarkCheck className="w-5 h-5" />
            </div>
          </div>
          <div className="text-3xl font-extrabold text-slate-900">
            {m?.saved_farms_count ?? 0}
          </div>
          <p className="text-xs text-slate-600 mt-1.5">
            Bookmarked parcels across{' '}
            <strong className="text-slate-800">{m?.verified_ap_districts ?? 13}</strong> verified AP
            districts
          </p>
        </div>
      </div>

      {/* Scientific Integrity & Data Audit Banner */}
      <div className="bg-amber-50/90 border border-amber-200 rounded-2xl p-4 sm:p-5 flex items-start gap-3.5">
        <AlertTriangle className="w-5 h-5 text-amber-700 shrink-0 mt-0.5" />
        <div className="text-xs sm:text-sm text-amber-950 leading-relaxed">
          <span className="font-bold">Scientific Transparency &amp; Data Integrity Notice:</span>{' '}
          The <strong>128 in-state field polygons</strong> (76 in Kadapa(YSR), 52 in Sri Potti
          Sriramulu Nellore) and <strong>26 connected pilot spectral regions</strong> represent
          unverified multi-date Sentinel-2 spectral persistence candidates. Out of 386 source
          registry polygons, 258 coastal features outside the 2021 Andhra Pradesh boundary and the
          Yanam (Puducherry UT) enclave are excluded from the AP state map. The out-of-domain
          Central Asian Random Forest baseline produced <strong>0 cotton pixels</strong> in the
          pilot.
        </div>
      </div>

      {/* Main Grid: District Detection Coverage + Recent Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* District Breakdown Table (2 columns wide) */}
        <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200/90 shadow-sm overflow-hidden flex flex-col">
          <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
            <div>
              <h2 className="text-base font-extrabold text-slate-900">
                Andhra Pradesh District Detection Coverage (13 Verified Districts)
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Click any district to open its boundary and inspect detected field polygons on the
                satellite map.
              </p>
            </div>
            <button
              onClick={() => onNavigate('explore')}
              className="text-xs font-bold text-green-700 hover:text-green-800 flex items-center gap-1"
            >
              <span>Open Map</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50/80 border-b border-slate-200 text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  <th className="py-3 px-5">District</th>
                  <th className="py-3 px-4 text-right">Field Polygons</th>
                  <th className="py-3 px-4 text-right">Pilot Regions</th>
                  <th className="py-3 px-4 text-right">Area (ha)</th>
                  <th className="py-3 px-4">Coverage Status</th>
                  <th className="py-3 px-5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs sm:text-sm">
                {data?.district_summary.map((row) => {
                  const hasData = row.candidate_count > 0 || row.pilot_region_count > 0;
                  return (
                    <tr
                      key={row.district}
                      className={`hover:bg-slate-50/90 transition ${
                        hasData ? 'bg-green-50/20' : ''
                      }`}
                    >
                      <td className="py-3 px-5 font-bold text-slate-900 flex items-center gap-2">
                        <MapPin
                          className={`w-4 h-4 shrink-0 ${
                            hasData ? 'text-green-600' : 'text-slate-400'
                          }`}
                        />
                        <span>{row.district}</span>
                      </td>
                      <td className="py-3 px-4 text-right font-bold text-slate-800">
                        {row.candidate_count}
                      </td>
                      <td className="py-3 px-4 text-right font-semibold text-emerald-700">
                        {row.pilot_region_count}
                      </td>
                      <td className="py-3 px-4 text-right font-semibold text-slate-700">
                        {row.total_area_ha.toFixed(2)}
                      </td>
                      <td className="py-3 px-4">
                        {hasData ? (
                          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-bold bg-green-100 text-green-800 border border-green-200">
                            <span className="w-1.5 h-1.5 rounded-full bg-green-600" />
                            Active Sentinel-2 Detections
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-600">
                            Boundary Verified (0 Pilot Scenes)
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-5 text-right">
                        <button
                          onClick={() => onNavigate('explore', row.district)}
                          className="px-3 py-1.5 rounded-lg bg-green-50 hover:bg-green-700 text-green-800 hover:text-white border border-green-200 font-bold text-xs transition"
                        >
                          Inspect
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        {/* Right Column: Recent Detection Activity & Saved Farms Preview */}
        <div className="space-y-6">
          {/* Saved Farms Quick Access */}
          <div className="bg-white rounded-2xl border border-slate-200/90 shadow-sm p-5">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <Sprout className="w-5 h-5 text-green-700" />
                <h3 className="text-sm font-extrabold text-slate-900">Saved Farms Quick View</h3>
              </div>
              <button
                onClick={() => onNavigate('farms')}
                className="text-xs font-bold text-green-700 hover:text-green-800"
              >
                View All
              </button>
            </div>

            {data?.saved_farms_preview && data.saved_farms_preview.length > 0 ? (
              <div className="space-y-3">
                {data.saved_farms_preview.map((farm) => (
                  <div
                    key={farm.farm_id}
                    className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 hover:border-green-300 transition flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <p className="text-xs font-bold text-slate-900 truncate">{farm.name}</p>
                      <p className="text-[11px] text-slate-500 mt-0.5">
                        {farm.district} &bull; <strong>{farm.area_ha} ha</strong> &bull; Score:{' '}
                        <strong className="text-green-700">
                          {(farm.candidate_score * 100).toFixed(0)}%
                        </strong>
                      </p>
                    </div>
                    <button
                      onClick={() => onOpenFarmOnMap(farm)}
                      className="px-2.5 py-1.5 rounded-lg bg-white hover:bg-green-700 text-green-700 hover:text-white border border-slate-200 text-xs font-bold shrink-0 transition"
                    >
                      Map
                    </button>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-center py-6 text-xs text-slate-500">
                No farms saved yet. Select any detected polygon in Explore to bookmark it.
              </div>
            )}
          </div>

          {/* Recent Detection Activity */}
          <div className="bg-white rounded-2xl border border-slate-200/90 shadow-sm p-5">
            <div className="flex items-center gap-2 mb-4">
              <Activity className="w-5 h-5 text-green-700" />
              <h3 className="text-sm font-extrabold text-slate-900">Recent Platform Activity</h3>
            </div>
            <div className="space-y-3.5">
              {data?.recent_activity.slice(0, 6).map((act) => (
                <div
                  key={act.id}
                  className="border-l-2 border-green-600 pl-3 py-0.5 space-y-0.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-slate-900">{act.action}</span>
                    <span className="text-[10px] text-slate-400 shrink-0">
                      {act.timestamp.replace('T', ' ').slice(0, 16)}
                    </span>
                  </div>
                  <p className="text-green-800 font-semibold text-[11px]">{act.target}</p>
                  <p className="text-slate-500 text-[11px] leading-snug">{act.details}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
