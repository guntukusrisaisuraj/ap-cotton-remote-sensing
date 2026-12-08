import React, { useEffect, useState } from 'react';
import {
  BarChart3,
  Download,
  FileCheck2,
  Layers,
  MapPin,
  ShieldAlert,
  Sprout,
  TrendingUp,
} from 'lucide-react';

interface NassPayload {
  system_title: string;
  bale_weight_kg: number;
  years: { year: string; status: string; note: string }[];
  state_summary: {
    official_des_reference_ha: number | null;
    official_des_reference_acres: number | null;
    official_des_reference_sq_km: number | null;
    stratification_plan_reference_ha?: number;
    stratification_plan_note?: string;
    satellite_cotton_ha: number | null;
    satellite_status: string;
    verified_ap_gt_pixels: number;
    candidate_polygons_unverified: number;
    statewide_grid_cells: number;
    districts_count: number;
  };
  districts_28: {
    district_code: string;
    district_name: string;
    historical_parent_13: string;
    agro_climatic_zone: string;
    priority: string;
    official_des_normal_cotton_ha: number | null;
    official_des_normal_cotton_acres: number | null;
    official_des_normal_cotton_sq_km: number | null;
    primary_competing_crops: string;
    boundary_status: string;
    satellite_cotton_status: string;
    satellite_cotton_ha: number | null;
  }[];
  crop_progress_2024_25: {
    window: string;
    cotton_growth_stages: string;
    valid_coverage_pct: number;
    ndvi_mean: number;
    evi_mean: number;
    ndmi_mean: number;
    vv_db_mean: number;
  }[];
  statistical_validation: {
    lubbock_2024_external_benchmark: {
      pred_cotton_ha: number;
      ref_cdl_cotton_ha: number;
      area_diff_ha: number;
      rel_diff_pct: number;
      untouched_test_roc_auc: number;
      untouched_test_balanced_acc: number;
      untouched_test_macro_f1: number;
    };
    ap_statewide_validation: { status: string; reason: string };
  };
  baseline_integrity: { total: number; matched: number; status: string };
}

type NassTab =
  | 'overview'
  | 'districts'
  | 'mandals'
  | 'datalayer'
  | 'progress'
  | 'production'
  | 'validation'
  | 'downloads';

const HUMAN_STATUS_LABELS: Record<string, string> = {
  DATA_UNAVAILABLE: 'Data not yet available',
  NOT_VALIDATED: 'Awaiting independent validation',
  NOT_AVAILABLE: 'Acreage estimate unavailable',
  MODEL_NOT_TRAINED: 'Model not yet trained',
  TRAINING_NOT_READY: 'Awaiting verified ground truth',
};

const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const cls =
    status.includes('VERIFIED') || status === 'PASS'
      ? 'bg-emerald-100 text-emerald-800 border-emerald-200'
      : status.includes('PROVISIONAL') || status.includes('PRELIMINARY')
      ? 'bg-blue-100 text-blue-800 border-blue-200'
      : status.includes('EXPLORATORY')
      ? 'bg-purple-100 text-purple-800 border-purple-200'
      : 'bg-amber-100 text-amber-800 border-amber-200';
  const label = HUMAN_STATUS_LABELS[status] ?? status.replace(/_/g, ' ');
  return (
    <span title={status} className={`px-2 py-0.5 text-[11px] font-semibold rounded border ${cls}`}>
      {label}
    </span>
  );
};

export const CottonStatisticsPage: React.FC = () => {
  const [data, setData] = useState<NassPayload | null>(null);
  const [selectedYear, setSelectedYear] = useState<string>('2024-25');
  const [tab, setTab] = useState<NassTab>('overview');
  const [districtFilter, setDistrictFilter] = useState('');

  useEffect(() => {
    fetch('/data/ap_cotton_statistics_nass.json')
      .then((r) => r.json())
      .then((d) => setData(d))
      .catch(() => {});
  }, []);

  if (!data) {
    return <div className="p-6 text-sm text-slate-500">Loading NASS-inspired AP Cotton Statistics...</div>;
  }

  const yearMeta = data.years.find((y) => y.year === selectedYear) || data.years[0];
  const isPrimaryYear = selectedYear === '2024-25';

  const downloadCsv = () => {
    const headers = [
      'district_code',
      'district_name',
      'historical_parent_13',
      'official_des_normal_cotton_ha',
      'official_des_normal_cotton_acres',
      'satellite_cotton_ha',
      'satellite_cotton_status',
    ];
    const rows = data.districts_28.map((d) =>
      [
        d.district_code,
        d.district_name,
        d.historical_parent_13,
        d.official_des_normal_cotton_ha ?? 'DATA_UNAVAILABLE',
        d.official_des_normal_cotton_acres ?? 'DATA_UNAVAILABLE',
        d.satellite_cotton_ha ?? 'NOT_VALIDATED',
        d.satellite_cotton_status,
      ].join(',')
    );
    const blob = new Blob([[headers.join(','), ...rows].join('\n')], { type: 'text/csv' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `ap_cotton_statistics_${selectedYear}.csv`;
    a.click();
  };

  const downloadJson = () => {
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `ap_cotton_statistics_${selectedYear}.json`;
    a.click();
  };

  const filteredDistricts = data.districts_28.filter(
    (d) =>
      d.district_name.toLowerCase().includes(districtFilter.toLowerCase()) ||
      d.district_code.toLowerCase().includes(districtFilter.toLowerCase())
  );

  return (
    <div className="p-5 space-y-5 bg-slate-50 min-h-screen">
      {/* Header & Agricultural Year Selector */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900">{data.system_title}</h1>
          <p className="text-xs text-slate-600 mt-1">
            USDA NASS-Inspired Statistical & Remote Sensing Framework | Not NASS-certified | Verified AP Pixel Labels: 0
          </p>
        </div>
        <div className="flex items-center gap-3">
          <label className="text-xs font-semibold text-slate-600">Agricultural Year:</label>
          <select
            value={selectedYear}
            onChange={(e) => setSelectedYear(e.target.value)}
            className="px-3 py-1.5 border rounded-lg text-sm font-medium bg-white"
          >
            {data.years.map((y) => (
              <option key={y.year} value={y.year}>
                {y.year} ({HUMAN_STATUS_LABELS[y.status] ?? y.status.replace(/_/g, ' ')})
              </option>
            ))}
          </select>
          <StatusBadge status={yearMeta.status} />
        </div>
      </div>

      {/* Warning Banner */}
      <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 text-xs text-amber-900 flex items-start gap-2">
        <ShieldAlert className="w-4 h-4 text-amber-700 mt-0.5 flex-shrink-0" />
        <span>
          <strong>Scientific Integrity Notice:</strong> Official DES district statistics are macro comparison references only. Verified AP pixel labels = <b>0</b>; unvalidated satellite acreage and yield show <b>Awaiting independent validation / Data not yet available</b> (never coerced to 0).
        </span>
      </div>

      {/* Sub-navigation */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: 'overview', label: 'Overview', icon: <BarChart3 className="w-4 h-4" /> },
          { id: 'districts', label: 'District Acreage (28)', icon: <MapPin className="w-4 h-4" /> },
          { id: 'mandals', label: 'Mandal & Fields', icon: <Layers className="w-4 h-4" /> },
          { id: 'datalayer', label: 'Data Layer & Segmentation', icon: <Layers className="w-4 h-4" /> },
          { id: 'progress', label: 'Crop Progress & Condition', icon: <Sprout className="w-4 h-4" /> },
          { id: 'production', label: 'Production & Yield', icon: <TrendingUp className="w-4 h-4" /> },
          { id: 'validation', label: 'Validation & Provenance', icon: <FileCheck2 className="w-4 h-4" /> },
          { id: 'downloads', label: 'Download Centre', icon: <Download className="w-4 h-4" /> },
        ].map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id as NassTab)}
            className={`flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold border transition ${
              tab === t.id
                ? 'bg-emerald-700 text-white border-emerald-700'
                : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-100'
            }`}
          >
            {t.icon}
            {t.label}
          </button>
        ))}
      </div>

      {/* TAB: OVERVIEW */}
      {tab === 'overview' && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-white p-4 rounded-xl border space-y-1">
            <div className="text-xs text-slate-500">Official DES Normal Kharif Cotton Publication</div>
            <div className="text-2xl font-bold text-slate-900">
              {isPrimaryYear && data.state_summary.official_des_reference_ha != null
                ? `${data.state_summary.official_des_reference_ha.toLocaleString()} ha`
                : 'Data not yet available'}
            </div>
            <div className="text-xs text-slate-500">
              {data.state_summary.stratification_plan_reference_ha != null
                ? `Sampling stratification context: ~${data.state_summary.stratification_plan_reference_ha.toLocaleString()} ha (primary signed DES pub not ingested)`
                : 'Primary DES 28-district publication not ingested'}
            </div>
            <StatusBadge status="DATA_UNAVAILABLE" />
          </div>

          <div className="bg-white p-4 rounded-xl border space-y-1">
            <div className="text-xs text-slate-500">AP Satellite Cotton Acreage</div>
            <div className="text-xl font-bold text-amber-700">Awaiting independent validation</div>
            <div className="text-xs text-slate-500">Verified AP Cotton Pixel Labels: {data.state_summary.verified_ap_gt_pixels}</div>
            <StatusBadge status="NOT_VALIDATED" />
          </div>

          <div className="bg-white p-4 rounded-xl border space-y-1">
            <div className="text-xs text-slate-500">AP Field Boundary Candidates (R075_C073)</div>
            <div className="text-2xl font-bold text-slate-900">{data.state_summary.candidate_polygons_unverified.toLocaleString()}</div>
            <div className="text-xs text-slate-500">Statewide Grid: {data.state_summary.statewide_grid_cells.toLocaleString()} cells (10 km)</div>
            <StatusBadge status="EXPLORATORY" />
          </div>

          <div className="bg-white p-4 rounded-xl border space-y-1">
            <div className="text-xs text-slate-500">Protected Baseline Integrity</div>
            <div className="text-2xl font-bold text-emerald-700">
              {data.baseline_integrity.matched} / {data.baseline_integrity.total}
            </div>
            <div className="text-xs text-slate-500">SHA-256 Hashes Verified</div>
            <StatusBadge status={data.baseline_integrity.status} />
          </div>
        </div>
      )}

      {/* TAB: DISTRICTS */}
      {tab === 'districts' && (
        <div className="bg-white rounded-xl border p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-bold text-slate-900">District-Wise Cotton Acreage Reference (28 Districts)</h2>
            <input
              value={districtFilter}
              onChange={(e) => setDistrictFilter(e.target.value)}
              placeholder="Filter district..."
              className="px-3 py-1.5 border rounded text-sm"
            />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="border-b bg-slate-50 text-slate-600">
                  <th className="p-2">Code</th>
                  <th className="p-2">District (28)</th>
                  <th className="p-2">Parent (13)</th>
                  <th className="p-2">Official DES Ref (ha)</th>
                  <th className="p-2">Official Ref (acres)</th>
                  <th className="p-2">Satellite Cotton (ha)</th>
                  <th className="p-2">Status</th>
                </tr>
              </thead>
              <tbody>
                {filteredDistricts.map((d) => (
                  <tr key={d.district_code} className="border-b hover:bg-slate-50">
                    <td className="p-2 font-mono">{d.district_code}</td>
                    <td className="p-2 font-semibold">{d.district_name}</td>
                    <td className="p-2">{d.historical_parent_13}</td>
                    <td className="p-2">{d.official_des_normal_cotton_ha?.toLocaleString() ?? 'Data not yet available'}</td>
                    <td className="p-2">{d.official_des_normal_cotton_acres?.toLocaleString() ?? 'Data not yet available'}</td>
                    <td className="p-2 text-amber-700 font-medium">{d.satellite_cotton_ha ?? 'Awaiting independent validation'}</td>
                    <td className="p-2"><StatusBadge status={d.satellite_cotton_status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB: MANDALS */}
      {tab === 'mandals' && (
        <div className="bg-white rounded-xl border p-5 space-y-2 text-sm">
          <h2 className="font-bold text-slate-900">Mandal-Wise & Individual Field Acreage ({selectedYear})</h2>
          {isPrimaryYear ? (
            <p className="text-slate-600">
              Mandal boundary geometries for all 28 districts: <StatusBadge status="DATA_UNAVAILABLE" />. Individual field candidates extracted in Primary Pilot <code className="bg-slate-100 px-1 rounded">AP_GRID_10K_R075_C073</code>: <b>2,144</b> unverified polygons (`0.25–25.0 ha`, EPSG:6933), awaiting human review in the <b>AP Field Review</b> module.
            </p>
          ) : (
            <div className="p-3 bg-amber-50 border border-amber-200 rounded text-xs text-amber-900">
              <StatusBadge status="DATA_UNAVAILABLE" /> — No mandal or field-candidate data processed for {selectedYear}. (2024–25 pilot data is not reused.)
            </div>
          )}
        </div>
      )}

      {/* TAB: DATA LAYER & SEGMENTATION */}
      {tab === 'datalayer' && (
        <div className="bg-white rounded-xl border p-5 space-y-3 text-sm">
          <h2 className="font-bold text-slate-900">AP Annual Cotton Data Layer & Field Segmentation ({selectedYear})</h2>
          {isPrimaryYear ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="p-4 border rounded-lg space-y-1">
                <div className="font-semibold">Module 1: AP_Cotton_Data_Layer_2024 (Pilot R075_C073)</div>
                <div className="text-xs text-slate-600">CRS: EPSG:6933 | Resolution: 10m | Class Schema: 0=Other Crop, 1=Cotton, 2=Non-Ag, 255=Unknown</div>
                <div><StatusBadge status="EXPLORATORY" /> <StatusBadge status="NOT_VALIDATED" /></div>
              </div>
              <div className="p-4 border rounded-lg space-y-1">
                <div className="font-semibold">Phase 4: Field-Boundary Segmentation (Task 133)</div>
                <div className="text-xs text-slate-600">Unsupervised Sobel spectral/SAR gradient + watershed segmentation on integrated 50-band cube (`polygonized_field_boundaries.gpkg`)</div>
                <div><StatusBadge status="EXPLORATORY" /></div>
              </div>
            </div>
          ) : (
            <div className="p-3 bg-amber-50 border border-amber-200 rounded text-xs text-amber-900">
              <StatusBadge status="NOT_PROCESSED" /> — No annual cotton data layer or segmentation raster exists for {selectedYear}.
            </div>
          )}
        </div>
      )}

      {/* TAB: CROP PROGRESS */}
      {tab === 'progress' && (
        <div className="bg-white rounded-xl border p-4 space-y-3">
          <h2 className="font-bold text-slate-900">Seasonal Crop Progress & Vegetation Condition (AP_GRID_10K_R075_C073, {selectedYear})</h2>
          {isPrimaryYear ? (
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="border-b bg-slate-50">
                  <th className="p-2">Window</th>
                  <th className="p-2">Kharif Growth Stages</th>
                  <th className="p-2">Valid Coverage %</th>
                  <th className="p-2">Mean NDVI</th>
                  <th className="p-2">Mean EVI</th>
                  <th className="p-2">Mean NDMI</th>
                  <th className="p-2">Mean SAR VV (dB)</th>
                </tr>
              </thead>
              <tbody>
                {data.crop_progress_2024_25.map((r) => (
                  <tr key={r.window} className="border-b">
                    <td className="p-2 font-mono">{r.window}</td>
                    <td className="p-2 font-semibold">{r.cotton_growth_stages}</td>
                    <td className="p-2">{r.valid_coverage_pct}%</td>
                    <td className="p-2">{r.ndvi_mean}</td>
                    <td className="p-2">{r.evi_mean}</td>
                    <td className="p-2">{r.ndmi_mean}</td>
                    <td className="p-2">{r.vv_db_mean}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="p-3 bg-amber-50 border border-amber-200 rounded text-xs text-amber-900">
              <StatusBadge status="DATA_UNAVAILABLE" /> — No seasonal Sentinel-1/Sentinel-2 composites processed for {selectedYear}.
            </div>
          )}
        </div>
      )}

      {/* TAB: PRODUCTION & YIELD */}
      {tab === 'production' && (
        <div className="bg-white rounded-xl border p-5 space-y-2 text-sm">
          <h2 className="font-bold text-slate-900">Cotton Production & Yield Statistics (Module 4)</h2>
          <p className="text-slate-600">
            Formula: <code>Production = Cotton Area × Yield</code> | Indian Bale Convention: <b>1 bale = {data.bale_weight_kg} kg lint</b>.
          </p>
          <div className="p-3 bg-slate-50 border rounded text-xs">
            Satellite Yield (kg/ha): <StatusBadge status="DATA_UNAVAILABLE" /> (requires Crop-Cutting Experiments). Satellite Production (tonnes / bales): <StatusBadge status="NOT_VALIDATED" />.
          </div>
        </div>
      )}

      {/* TAB: VALIDATION & PROVENANCE */}
      {tab === 'validation' && (
        <div className="bg-white rounded-xl border p-5 space-y-4 text-sm">
          <h2 className="font-bold text-slate-900">Statistical Validation & Provenance (Module 5 & 8)</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="p-4 border rounded-lg space-y-1">
              <div className="font-semibold">Methodological Benchmark: Lubbock, Texas 20×20km (2024)</div>
              <div className="text-xs text-slate-600">
                Predicted: {data.statistical_validation.lubbock_2024_external_benchmark.pred_cotton_ha.toLocaleString()} ha vs USDA CDL: {data.statistical_validation.lubbock_2024_external_benchmark.ref_cdl_cotton_ha.toLocaleString()} ha ({data.statistical_validation.lubbock_2024_external_benchmark.rel_diff_pct}% diff) | Test ROC-AUC: {data.statistical_validation.lubbock_2024_external_benchmark.untouched_test_roc_auc}
              </div>
              <StatusBadge status="EXTERNAL_BENCHMARK_NOT_AP" />
            </div>
            <div className="p-4 border rounded-lg space-y-1">
              <div className="font-semibold">Andhra Pradesh Validation Status</div>
              <div className="text-xs text-slate-600">{data.statistical_validation.ap_statewide_validation.reason}</div>
              <StatusBadge status={data.statistical_validation.ap_statewide_validation.status} />
            </div>
          </div>
        </div>
      )}

      {/* TAB: DOWNLOAD CENTRE */}
      {tab === 'downloads' && (
        <div className="bg-white rounded-xl border p-5 space-y-3">
          <h2 className="font-bold text-slate-900">Download Centre</h2>
          <div className="flex flex-wrap gap-3">
            <button onClick={downloadCsv} className="flex items-center gap-2 px-4 py-2 bg-emerald-700 text-white rounded-lg text-sm font-medium hover:bg-emerald-800">
              <Download className="w-4 h-4" /> Download 28-District Acreage CSV ({selectedYear})
            </button>
            <button onClick={downloadJson} className="flex items-center gap-2 px-4 py-2 bg-slate-800 text-white rounded-lg text-sm font-medium hover:bg-slate-900">
              <Download className="w-4 h-4" /> Download Full NASS Bundle JSON ({selectedYear})
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
