import React, { useState } from 'react';
import {
  Activity,
  CheckCircle2,
  Database,
  FileCheck,
  GitBranch,
  Globe,
  Layers,
  Map as MapIcon,
  Satellite,
  ShieldAlert,
} from 'lucide-react';
import { DISTRICTS_28 } from '../data/districts28';

type ResearchTab =
  | 'overview'
  | 'gis'
  | 'satellite'
  | 'multitemporal'
  | 'boundaries'
  | 'groundtruth'
  | 'readiness'
  | 'explorer'
  | 'qa'
  | 'timeline';

const TABS: { id: ResearchTab; label: string; icon: React.ReactNode }[] = [
  { id: 'overview', label: 'Dashboard Overview', icon: <Activity className="w-4 h-4" /> },
  { id: 'gis', label: 'Andhra Pradesh GIS Map', icon: <MapIcon className="w-4 h-4" /> },
  { id: 'satellite', label: 'Satellite Imagery', icon: <Satellite className="w-4 h-4" /> },
  { id: 'multitemporal', label: 'Multi-Temporal Analysis', icon: <Layers className="w-4 h-4" /> },
  { id: 'boundaries', label: 'Field Boundary Detection', icon: <Globe className="w-4 h-4" /> },
  { id: 'groundtruth', label: 'Ground Truth Management', icon: <Database className="w-4 h-4" /> },
  { id: 'readiness', label: 'Model Readiness', icon: <ShieldAlert className="w-4 h-4" /> },
  { id: 'explorer', label: 'Dataset Explorer', icon: <Database className="w-4 h-4" /> },
  { id: 'qa', label: 'Quality Assurance', icon: <FileCheck className="w-4 h-4" /> },
  { id: 'timeline', label: 'Project Timeline', icon: <GitBranch className="w-4 h-4" /> },
];

export const ResearchPlatform: React.FC = () => {
  const [tab, setTab] = useState<ResearchTab>('overview');
  const [search, setSearch] = useState('');
  const [selectedDistrictId, setSelectedDistrictId] = useState<string>('AP_D01');
  const selectedDistrict = DISTRICTS_28.find((d) => d.id === selectedDistrictId) || DISTRICTS_28[0];

  const datasets = [
    { name: 'AP_GRID_10K_R075_C073_74band_feature_stack.tif', scope: 'Primary Pilot (Task 20)', size: '293.89 MB', status: 'VERIFIED' },
    { name: 'AP_GRID_10K_R075_C073_S1_20band_SAR_stack_EPSG6933_10m.tif', scope: 'Primary Pilot (Task 36)', size: '20 bands', status: 'VERIFIED' },
    { name: 'AP_GRID_10K_R075_C073_S1_S2_94band_fused_stack_EPSG6933_10m.tif', scope: 'Primary Pilot (Task 36/37)', size: '94 bands', status: 'VERIFIED' },
    { name: 'sentinel2_availability_manifest.csv & sentinel1_availability_manifest.csv', scope: 'Secondary Pilot AP_GRID_10K_R041_C038 (Task 42)', size: '24 S2 / 20 S1 scenes', status: 'AWAITING_APPROVAL' },
    { name: 'ap_549_grid_intersection.gpkg', scope: 'Statewide 549 Historical Polygons (Task 18)', size: '549 polygons / 109 cells', status: 'UNREVIEWED' },
    { name: 'statewide_tile_grid_v2.gpkg', scope: 'Statewide EPSG:6933 Grid (Task 11)', size: '1,872 cells', status: 'VERIFIED' },
  ].filter((d) => d.name.toLowerCase().includes(search.toLowerCase()) || d.scope.toLowerCase().includes(search.toLowerCase()));

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col lg:flex-row">
      {/* Dark Navy Sidebar */}
      <aside className="w-full lg:w-64 bg-slate-900 text-slate-100 flex-shrink-0 p-4 space-y-4">
        <div>
          <h1 className="text-lg font-bold tracking-wide text-white">AP COTTON INTELLIGENCE</h1>
          <p className="text-xs text-slate-400 mt-1">Multi-Temporal Remote Sensing and Cotton Acreage Research Platform</p>
        </div>
        <nav className="space-y-1">
          {TABS.map((t) => (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition ${
                tab === t.id ? 'bg-emerald-600 text-white' : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              {t.icon}
              <span>{t.label}</span>
            </button>
          ))}
        </nav>
      </aside>

      {/* Main White Content Area */}
      <main className="flex-1 p-6 space-y-6 overflow-y-auto">
        {tab === 'overview' && (
          <div className="space-y-6">
            <h2 className="text-xl font-bold text-slate-900">Dashboard Overview</h2>
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
              {[
                { label: 'Admin Districts', value: '28', color: 'border-emerald-500' },
                { label: 'Statewide Grid (EPSG:6933)', value: '1,872', color: 'border-blue-500' },
                { label: 'Sentinel-2 Features', value: '74', color: 'border-blue-500' },
                { label: 'Sentinel-1 Features', value: '20', color: 'border-blue-500' },
                { label: 'Fused Architecture', value: '94-band', color: 'border-emerald-500' },
                { label: 'Verified AP Ground Truth', value: '0', color: 'border-red-500' },
              ].map((kpi) => (
                <div key={kpi.label} className={`bg-white p-4 rounded-xl shadow-sm border-l-4 ${kpi.color}`}>
                  <div className="text-xs text-slate-500">{kpi.label}</div>
                  <div className="text-2xl font-bold mt-1">{kpi.value}</div>
                </div>
              ))}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200 space-y-2">
                <span className="inline-block px-2 py-0.5 text-xs font-semibold rounded bg-emerald-100 text-emerald-800">PRIMARY PILOT</span>
                <h3 className="font-bold text-slate-900">AP_GRID_10K_R075_C073</h3>
                <ul className="text-sm text-slate-600 space-y-1">
                  <li>• Sentinel-2 74-band stack: Completed (Task 20)</li>
                  <li>• Sentinel-1 20-band SAR stack: Completed (Task 36)</li>
                  <li>• 94-band fusion & validation: PASS (Task 37)</li>
                  <li className="text-amber-700 font-medium">• 15 reference polygons: Awaiting human review</li>
                </ul>
              </div>

              <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200 space-y-2">
                <span className="inline-block px-2 py-0.5 text-xs font-semibold rounded bg-amber-100 text-amber-800">SECONDARY PILOT</span>
                <h3 className="font-bold text-slate-900">AP_GRID_10K_R041_C038</h3>
                <ul className="text-sm text-slate-600 space-y-1">
                  <li>• AOI geometry validation: PASS (Task 42)</li>
                  <li>• Sentinel-2 availability: 24 scenes (W1–W4)</li>
                  <li>• Sentinel-1 availability: 20 scenes (IW VV+VH)</li>
                  <li className="text-amber-700 font-medium">• Awaiting explicit acquisition approval; 10 polygons unreviewed</li>
                </ul>
              </div>
            </div>
          </div>
        )}

        {tab === 'gis' && (
          <div className="bg-white p-6 rounded-xl shadow-sm border border-slate-200 space-y-4">
            <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
              <div>
                <h2 className="text-xl font-bold">Andhra Pradesh GIS Map (28 Districts)</h2>
                <p className="text-xs text-slate-500">
                  28 administrative records • 13 historical parent-district polygons • 0 authoritative 28-district polygons • 1,872 EPSG:6933 grid cells
                </p>
              </div>
              <select
                value={selectedDistrictId}
                onChange={(e) => setSelectedDistrictId(e.target.value)}
                className="px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
              >
                {DISTRICTS_28.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.id} — {d.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="p-4 bg-slate-50 rounded-lg border border-slate-200 grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
              <div><span className="text-xs text-slate-500 block">District ID</span><b>{selectedDistrict.id}</b></div>
              <div><span className="text-xs text-slate-500 block">Official Name</span><b>{selectedDistrict.name}</b></div>
              <div><span className="text-xs text-slate-500 block">Geometry Status</span><b className="text-amber-700">{selectedDistrict.geometryStatus}</b></div>
              <div><span className="text-xs text-slate-500 block">Ground Truth</span><b className="text-red-700">{selectedDistrict.gtStatus}</b></div>
            </div>

            <div className="overflow-x-auto max-h-80 overflow-y-auto border border-slate-200 rounded-lg">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-100 text-slate-700 sticky top-0">
                  <tr>
                    <th className="p-2">ID</th>
                    <th className="p-2">District Name</th>
                    <th className="p-2">Parent (13)</th>
                    <th className="p-2">Geometry</th>
                    <th className="p-2">S2 / S1</th>
                    <th className="p-2">Ground Truth</th>
                  </tr>
                </thead>
                <tbody>
                  {DISTRICTS_28.map((d) => (
                    <tr key={d.id} className="border-t border-slate-200 hover:bg-slate-50">
                      <td className="p-2 font-mono">{d.id}</td>
                      <td className="p-2 font-medium">{d.name}</td>
                      <td className="p-2">{d.parent13}</td>
                      <td className="p-2 text-amber-700">{d.geometryStatus}</td>
                      <td className="p-2">{d.s2Status}</td>
                      <td className="p-2 text-red-700">{d.gtStatus}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === 'satellite' && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200 space-y-2">
              <h3 className="font-bold text-blue-700">Sentinel-2 (`COPERNICUS/S2_SR_HARMONIZED`)</h3>
              <p className="text-sm text-slate-600">Windows: W1 (Jun–Jul), W2 (Aug–Sep), W3 (Oct–Nov), W4 (Dec–Jan).</p>
              <p className="text-sm">Primary Pilot: <b>Acquired (74-band stack)</b></p>
              <p className="text-sm">Secondary Pilot: <b>24 scenes available, acquisition pending</b></p>
            </div>
            <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200 space-y-2">
              <h3 className="font-bold text-blue-700">Sentinel-1 (`COPERNICUS/S1_GRD`, IW, VV+VH)</h3>
              <p className="text-sm text-slate-600">Windows: W1–W4 2024–2025.</p>
              <p className="text-sm">Primary Pilot: <b>Acquired (20-band stack)</b></p>
              <p className="text-sm">Secondary Pilot: <b>20 scenes available, acquisition pending</b></p>
            </div>
          </div>
        )}

        {tab === 'multitemporal' && (
          <div className="bg-white p-6 rounded-xl shadow-sm border border-slate-200 space-y-2">
            <h2 className="text-xl font-bold">Multi-Temporal Analysis (W1–W4)</h2>
            <p className="text-sm text-slate-600">Indices: NDVI, EVI, NDWI, NDRE, SAVI + Sentinel-1 VV/VH (dB). Float32, EPSG:6933, 10 m, NoData = `-9999.0`.</p>
          </div>
        )}

        {tab === 'boundaries' && (
          <div className="bg-white p-6 rounded-xl shadow-sm border border-slate-200 space-y-2">
            <h2 className="text-xl font-bold">Field Boundary Detection</h2>
            <p className="text-sm text-slate-600">10,013 India polygons • 549 AP polygons • 109 grid cells • 15 Primary + 10 Secondary pilot polygons.</p>
            <p className="text-sm font-medium text-amber-700">Accepted: 0 | Rejected: 0 | Uncertain: 0 | Unreviewed: 25</p>
          </div>
        )}

        {tab === 'groundtruth' && (
          <div className="bg-white p-6 rounded-xl shadow-sm border border-slate-200 space-y-3">
            <h2 className="text-xl font-bold">Ground Truth Management (9-Class Schema)</h2>
            <div className="grid grid-cols-3 gap-2 text-sm">
              {['0. Unknown/unverified', '1. Cotton', '2. Paddy', '3. Maize', '4. Chilli', '5. Groundnut', '6. Redgram', '7. Other crop', '8. Fallow'].map((c) => (
                <div key={c} className="p-2 bg-slate-50 rounded border border-slate-200">{c}</div>
              ))}
            </div>
            <p className="text-sm text-red-700 font-medium">Verified AP cotton records: 0 | Verified AP non-cotton records: 0</p>
          </div>
        )}

        {tab === 'readiness' && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="bg-white p-5 rounded-xl shadow-sm border-l-4 border-red-500 space-y-2">
              <h3 className="font-bold">Field-Boundary Segmentation</h3>
              <p className="text-xs font-semibold text-red-700">BLOCKED_INSUFFICIENT_REFERENCE_DATA</p>
              <p className="text-sm text-slate-600">Proposed: Boundary-Aware U-Net / PRUE-Net. Reason: Zero manually accepted field-boundary polygons.</p>
            </div>
            <div className="bg-white p-5 rounded-xl shadow-sm border-l-4 border-red-500 space-y-2">
              <h3 className="font-bold">Cotton Classification</h3>
              <p className="text-xs font-semibold text-red-700">BLOCKED_INSUFFICIENT_AP_GROUND_TRUTH</p>
              <p className="text-sm text-slate-600">Reason: Zero verified AP cotton and non-cotton samples.</p>
            </div>
          </div>
        )}

        {tab === 'explorer' && (
          <div className="bg-white p-6 rounded-xl shadow-sm border border-slate-200 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-xl font-bold">Dataset Explorer</h2>
              <input
                type="text"
                placeholder="Search datasets..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="px-3 py-1.5 border border-slate-300 rounded-lg text-sm"
              />
            </div>
            <div className="space-y-2">
              {datasets.map((d) => (
                <div key={d.name} className="p-3 bg-slate-50 rounded-lg border border-slate-200 flex justify-between items-center text-sm">
                  <div>
                    <div className="font-semibold">{d.name}</div>
                    <div className="text-xs text-slate-500">{d.scope} • {d.size}</div>
                  </div>
                  <span className="px-2 py-0.5 text-xs rounded bg-slate-200 font-medium">{d.status}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === 'qa' && (
          <div className="bg-white p-6 rounded-xl shadow-sm border border-slate-200 space-y-2">
            <h2 className="text-xl font-bold">Quality Assurance</h2>
            <ul className="text-sm space-y-1.5">
              <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-emerald-600" /> Protected Baseline: 113 files (PASS)</li>
              <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-emerald-600" /> Task 37 94-Band Fusion Validation: PASS</li>
              <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-emerald-600" /> Task 42 Secondary Planning QA: PASS</li>
              <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-emerald-600" /> Task 28 High-Res Pipeline Tests: 8/8 PASS</li>
              <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-emerald-600" /> Task 34 & Task 35 Sentinel-1 Tests: 5/5 PASS each</li>
              <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-emerald-600" /> Task 36 Sentinel-1 Acquisition QA: Completed</li>
            </ul>
          </div>
        )}

        {tab === 'timeline' && (
          <div className="bg-white p-6 rounded-xl shadow-sm border border-slate-200 space-y-2">
            <h2 className="text-xl font-bold">Project Timeline (Tasks 1–42)</h2>
            <p className="text-sm text-slate-600">Tasks 1–42 completed and audited across Statewide Grid (Task 11–12), Reference Dataset Audit (Task 13–19), Primary Pilot S2+S1 Acquisition & Fusion (Task 20, 34–37), Manual Review Prep (Task 21–23, 29–31, 39–41), and Secondary Pilot Planning (Task 25–26, 42).</p>
          </div>
        )}
      </main>
    </div>
  );
};
