import React, { useState } from 'react';
import {
  Calendar,
  Compass,
  ExternalLink,
  Layers,
  MapPin,
  Search,
  Sprout,
  Trash2,
} from 'lucide-react';
import { SavedFarm } from '../types';

interface FarmsPageProps {
  farms: SavedFarm[];
  onOpenOnMap: (farm: SavedFarm) => void;
  onDeleteFarm: (farmId: string) => Promise<void>;
  onNavigateExplore: () => void;
}

export const FarmsPage: React.FC<FarmsPageProps> = ({
  farms,
  onOpenOnMap,
  onDeleteFarm,
  onNavigateExplore,
}) => {
  const [searchQuery, setSearchQuery] = useState('');
  const [viewMode, setViewMode] = useState<'cards' | 'table'>('cards');
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const filtered = farms.filter((f) => {
    const q = searchQuery.toLowerCase();
    return (
      f.name.toLowerCase().includes(q) ||
      f.farm_id.toLowerCase().includes(q) ||
      f.field_id.toLowerCase().includes(q) ||
      f.district.toLowerCase().includes(q)
    );
  });

  const totalAreaHa = filtered.reduce((acc, f) => acc + (f.area_ha || 0), 0).toFixed(2);

  const handleDelete = async (farmId: string) => {
    setDeletingId(farmId);
    try {
      await onDeleteFarm(farmId);
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="p-5 sm:p-8 max-w-7xl mx-auto space-y-6">
      {/* Header Banner */}
      <div className="bg-white rounded-2xl p-6 border border-slate-200/90 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-2 text-green-700 font-bold text-xs uppercase tracking-wider mb-1">
            <Sprout className="w-4 h-4" />
            <span>Persistent Farm Registry</span>
          </div>
          <h1 className="text-2xl font-extrabold text-slate-900">
            Saved Cotton Candidate Farms ({farms.length})
          </h1>
          <p className="text-xs sm:text-sm text-slate-600 mt-1">
            Manage bookmarked satellite candidate fields and user-delineated parcels across Andhra
            Pradesh. Total Saved Area: <strong className="text-green-700">{totalAreaHa} ha</strong>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search ID, name, district..."
              className="pl-9 pr-4 py-2 rounded-xl border border-slate-300 text-xs font-medium focus:border-green-600 outline-none"
            />
          </div>

          <div className="inline-flex rounded-xl bg-slate-100 p-1 border border-slate-200">
            <button
              onClick={() => setViewMode('cards')}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                viewMode === 'cards' ? 'bg-white text-green-800 shadow-sm' : 'text-slate-600'
              }`}
            >
              Cards
            </button>
            <button
              onClick={() => setViewMode('table')}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                viewMode === 'table' ? 'bg-white text-green-800 shadow-sm' : 'text-slate-600'
              }`}
            >
              Table
            </button>
          </div>

          <button
            onClick={onNavigateExplore}
            className="px-4 py-2.5 rounded-xl bg-green-700 hover:bg-green-800 text-white font-bold text-xs flex items-center gap-2 shadow-sm transition"
          >
            <Compass className="w-4 h-4" />
            <span>Explore &amp; Add Fields</span>
          </button>
        </div>
      </div>

      {/* Empty State */}
      {filtered.length === 0 ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center space-y-3">
          <div className="w-12 h-12 rounded-2xl bg-green-50 border border-green-200 text-green-700 flex items-center justify-center mx-auto">
            <Layers className="w-6 h-6" />
          </div>
          <h3 className="text-base font-extrabold text-slate-900">No Saved Farms Match</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto">
            Navigate to the Explore map to inspect Sentinel-2 candidate polygons or draw a custom
            field boundary and save it to your persistent registry.
          </p>
        </div>
      ) : viewMode === 'cards' ? (
        /* Cards Grid View */
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {filtered.map((farm) => (
            <div
              key={farm.farm_id}
              className="bg-white rounded-2xl border border-slate-200/90 shadow-sm hover:shadow-md transition flex flex-col justify-between overflow-hidden"
            >
              <div className="p-5 space-y-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <span className="text-[10px] font-mono font-bold uppercase px-2 py-0.5 rounded bg-slate-100 text-slate-600">
                      {farm.farm_id}
                    </span>
                    <h3 className="text-base font-extrabold text-slate-900 mt-1.5">{farm.name}</h3>
                    <p className="text-xs text-slate-500 flex items-center gap-1 mt-0.5">
                      <MapPin className="w-3.5 h-3.5 text-green-600 shrink-0" />
                      <span>
                        {farm.district}, {farm.state}
                      </span>
                    </p>
                  </div>
                  <span
                    className={`px-2.5 py-1 rounded-full text-xs font-bold shrink-0 ${
                      farm.priority_level === 'High'
                        ? 'bg-green-100 text-green-800 border border-green-200'
                        : farm.priority_level === 'Medium'
                        ? 'bg-amber-100 text-amber-800 border border-amber-200'
                        : 'bg-blue-100 text-blue-800 border border-blue-200'
                    }`}
                  >
                    {farm.priority_level} ({(farm.candidate_score * 100).toFixed(0)}%)
                  </span>
                </div>

                {/* Key Metrics */}
                <div className="grid grid-cols-3 gap-2 bg-slate-50 p-3 rounded-xl border border-slate-100 text-center">
                  <div>
                    <span className="text-[10px] font-bold text-slate-400 uppercase block">
                      Area
                    </span>
                    <span className="text-sm font-extrabold text-slate-900">
                      {farm.area_ha} ha
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] font-bold text-slate-400 uppercase block">
                      Mean NDVI
                    </span>
                    <span className="text-sm font-extrabold text-green-700">
                      {farm.ndvi.toFixed(3)}
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] font-bold text-slate-400 uppercase block">
                      Mean EVI
                    </span>
                    <span className="text-sm font-extrabold text-emerald-700">
                      {farm.evi.toFixed(3)}
                    </span>
                  </div>
                </div>

                {/* Coordinates & Metadata */}
                <div className="space-y-1 text-xs text-slate-600">
                  <div className="flex justify-between">
                    <span className="text-slate-400">Coordinates:</span>
                    <span className="font-mono font-semibold text-slate-800">
                      {farm.latitude.toFixed(5)}, {farm.longitude.toFixed(5)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Source Scene:</span>
                    <span className="font-mono text-[11px] text-slate-700 truncate max-w-[180px]">
                      {farm.source_scene}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Date Added:</span>
                    <span className="font-medium text-slate-700 flex items-center gap-1">
                      <Calendar className="w-3 h-3 text-slate-400" />
                      {farm.added_at.slice(0, 10)}
                    </span>
                  </div>
                </div>
              </div>

              {/* Card Footer Buttons */}
              <div className="px-5 py-3.5 bg-slate-50 border-t border-slate-100 flex items-center justify-between gap-2">
                <button
                  onClick={() => onOpenOnMap(farm)}
                  className="flex-1 py-2 px-3 rounded-xl bg-green-700 hover:bg-green-800 text-white font-bold text-xs flex items-center justify-center gap-1.5 transition"
                >
                  <ExternalLink className="w-3.5 h-3.5" />
                  <span>Open on Satellite Map</span>
                </button>
                <button
                  onClick={() => handleDelete(farm.farm_id)}
                  disabled={deletingId === farm.farm_id}
                  className="p-2 rounded-xl bg-white hover:bg-red-50 text-slate-500 hover:text-red-600 border border-slate-200 transition"
                  title="Remove from Saved Farms"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      ) : (
        /* Table View */
        <div className="bg-white rounded-2xl border border-slate-200/90 shadow-sm overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  <th className="py-3.5 px-5">Farm ID &amp; Name</th>
                  <th className="py-3.5 px-4">State &amp; District</th>
                  <th className="py-3.5 px-4 text-right">Area (ha)</th>
                  <th className="py-3.5 px-4">Coordinates</th>
                  <th className="py-3.5 px-4">Score &amp; NDVI</th>
                  <th className="py-3.5 px-4">Date Added</th>
                  <th className="py-3.5 px-5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs sm:text-sm">
                {filtered.map((farm) => (
                  <tr key={farm.farm_id} className="hover:bg-slate-50/80 transition">
                    <td className="py-3.5 px-5">
                      <span className="font-mono text-[11px] text-slate-500 block">
                        {farm.farm_id}
                      </span>
                      <span className="font-bold text-slate-900">{farm.name}</span>
                    </td>
                    <td className="py-3.5 px-4 font-semibold text-slate-700">
                      {farm.district}, {farm.state}
                    </td>
                    <td className="py-3.5 px-4 text-right font-extrabold text-slate-900">
                      {farm.area_ha} ha
                    </td>
                    <td className="py-3.5 px-4 font-mono text-xs text-slate-600">
                      {farm.latitude.toFixed(5)}, {farm.longitude.toFixed(5)}
                    </td>
                    <td className="py-3.5 px-4">
                      <span className="font-bold text-green-700">
                        {(farm.candidate_score * 100).toFixed(0)}%
                      </span>{' '}
                      <span className="text-xs text-slate-500">
                        (NDVI: {farm.ndvi.toFixed(3)})
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-xs text-slate-500">
                      {farm.added_at.slice(0, 10)}
                    </td>
                    <td className="py-3.5 px-5 text-right space-x-2">
                      <button
                        onClick={() => onOpenOnMap(farm)}
                        className="px-3 py-1.5 rounded-lg bg-green-50 hover:bg-green-700 text-green-800 hover:text-white font-bold text-xs transition"
                      >
                        Open Map
                      </button>
                      <button
                        onClick={() => handleDelete(farm.farm_id)}
                        disabled={deletingId === farm.farm_id}
                        className="px-2.5 py-1.5 rounded-lg bg-red-50 hover:bg-red-600 text-red-700 hover:text-white font-bold text-xs transition"
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
