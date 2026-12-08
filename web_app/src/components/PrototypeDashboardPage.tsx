import React, { useCallback, useEffect, useState } from "react";
import FieldBoundaryAnnotationPanel from "./FieldBoundaryAnnotationPanel";

const API_BASE = "http://127.0.0.1:8000/api/prototype";
const DRAFT_STORAGE_KEY = "ap_cotton_mobile_gt_drafts_v1";
const ISOLATED_TEST_DB = "D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/data/task390_cotton_noncotton_gt/ap_cotton_gt_ui_acceptance_test.sqlite";

interface OfflineDraft {
  client_draft_id: string;
  annotation_id: string;
  field_id: string;
  district: string;
  crop_label: string;
  reviewer_id: string;
  status: "UNSYNCHRONIZED_DRAFT" | "SUBMITTED";
  created_at: string;
}

export const PrototypeDashboardPage: React.FC = () => {
  const [health, setHealth] = useState<any>(null);
  const [canary, setCanary] = useState<any>(null);
  const [clsStatus, setClsStatus] = useState<any>(null);
  const [acreage, setAcreage] = useState<any>(null);
  const [valStatus, setValStatus] = useState<any>(null);
  const [pipeline, setPipeline] = useState<any>(null);
  const [districts, setDistricts] = useState<any[]>([]);
  const [selectedDistrict, setSelectedDistrict] = useState<string>("Guntur");
  const [modules, setModules] = useState<any[]>([]);
  const [gtRecords, setGtRecords] = useState<any[]>([]);
  const [auditHistory, setAuditHistory] = useState<any[]>([]);
  const [useIsolatedDb, setUseIsolatedDb] = useState<boolean>(true);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string>("");
  const [actionMsg, setActionMsg] = useState<string>("");
  const [isOnline, setIsOnline] = useState<boolean>(typeof navigator !== "undefined" ? navigator.onLine : true);
  const [inFlightDraftIds, setInFlightDraftIds] = useState<Record<string, boolean>>({});

  useEffect(() => {
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  // Annotation form state
  const [fieldId, setFieldId] = useState<string>("TEST_FIELD_GNT_001");
  const [cropLabel, setCropLabel] = useState<string>("COTTON");
  const [reviewerId, setReviewerId] = useState<string>("TEST_REVIEWER_A");
  const [secondReviewerId, setSecondReviewerId] = useState<string>("TEST_REVIEWER_B");
  const [uploadSummary, setUploadSummary] = useState<any>(null);

  // Offline-safe drafts persisted in localStorage
  const [drafts, setDrafts] = useState<OfflineDraft[]>(() => {
    try {
      const raw = localStorage.getItem(DRAFT_STORAGE_KEY);
      return raw ? JSON.parse(raw) : [];
    } catch {
      return [];
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem(DRAFT_STORAGE_KEY, JSON.stringify(drafts));
    } catch {
      // ignore storage quota errors
    }
  }, [drafts]);

  const dbQuery = useIsolatedDb ? `?db_path=${encodeURIComponent(ISOLATED_TEST_DB)}` : "";

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [h, c, cl, ac, val, dist, mod, gtr] = await Promise.all([
        fetch(`${API_BASE}/health`).then((r) => r.json()),
        fetch(`${API_BASE}/imagery/canary`).then((r) => r.json()),
        fetch(`${API_BASE}/classification/status`).then((r) => r.json()),
        fetch(`${API_BASE}/acreage/status`).then((r) => r.json()),
        fetch(`${API_BASE}/validation/status`).then((r) => r.json()),
        fetch(`${API_BASE}/districts`).then((r) => r.json()),
        fetch(`${API_BASE}/modules/status`).then((r) => r.json()),
        fetch(`${API_BASE}/gt/records${dbQuery}`).then((r) => r.json()),
      ]);
      setPipeline(cl ? {
        status: cl.training_gate?.training_enabled ? "TRAINING_READY" : "TRAINING_NOT_READY",
        operating_state: cl.operating_state ?? "MODEL_NOT_TRAINED",
        prediction_raster: null,
        scenes: { complete_validated: h?.live_acquisition_queue_counts?.COMPLETE_VALIDATED ?? null },
        eligible_verified_records: (cl.training_gate?.verified_cotton ?? 0) + (cl.training_gate?.verified_non_cotton ?? 0) + (cl.training_gate?.verified_fallow ?? 0),
        excluded_records: 0,
        missing_reference_data: {
          verified_COTTON_needed: Math.max(0, 30 - (cl.training_gate?.verified_cotton ?? 0)),
          verified_NON_COTTON_needed: Math.max(0, 30 - (cl.training_gate?.verified_non_cotton ?? 0)),
          spatial_blocks_needed: 4,
        },
      } : null);
      setHealth(h);
      setCanary(c);
      setClsStatus(cl);
      setAcreage(ac);
      setValStatus(val);
      setDistricts(dist?.districts ?? []);
      setModules(mod?.modules ?? []);
      setGtRecords(gtr?.records ?? []);
      setAuditHistory(gtr?.audit_history ?? []);
    } catch (e) {
      setError(`Backend unavailable at ${API_BASE}: ${String(e)}`);
    } finally {
      setLoading(false);
    }
  }, [dbQuery]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleSaveOfflineDraft = () => {
    const annId = `ANN_${fieldId}_${Date.now()}`;
    const newDraft: OfflineDraft = {
      client_draft_id: `DRAFT_${Date.now()}`,
      annotation_id: annId,
      field_id: fieldId,
      district: selectedDistrict,
      crop_label: cropLabel,
      reviewer_id: reviewerId,
      status: "UNSYNCHRONIZED_DRAFT",
      created_at: new Date().toISOString(),
    };
    setDrafts((prev) => [newDraft, ...prev]);
    setActionMsg(`Saved offline-safe draft ${annId} (UNSYNCHRONIZED_DRAFT).`);
  };

  const handleSubmitAnnotation = async (draft?: OfflineDraft) => {
    if (draft && (draft.status === "SUBMITTED" || inFlightDraftIds[draft.client_draft_id])) {
      setActionMsg(`Duplicate submission prevented for ${draft.annotation_id}.`);
      return;
    }
    if (draft) {
      setInFlightDraftIds((prev) => ({ ...prev, [draft.client_draft_id]: true }));
    }
    setActionMsg("");
    const annId = draft?.annotation_id ?? `ANN_${fieldId}_${Date.now()}`;
    const payload: Record<string, any> = {
      annotation_id: annId,
      field_id: draft?.field_id ?? fieldId,
      district: draft?.district ?? selectedDistrict,
      spatial_block_id: "AP_GRID_10K_CELL_0966",
      geometry_reference: "EPSG:6933:TEST_GEOM_REF",
      crop_label: draft?.crop_label ?? cropLabel,
      crop_season: "Kharif",
      crop_year: 2024,
      observation_date: "2024-11-15",
      reference_source: "ISOLATED_UI_ACCEPTANCE_TEST",
      provenance: "TEST_ONLY_NON_PRODUCTION",
      reviewer_id: draft?.reviewer_id ?? reviewerId,
    };
    if (useIsolatedDb) payload.db_path = ISOLATED_TEST_DB;

    try {
      const resp = await fetch(`${API_BASE}/gt/records`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) {
        setActionMsg(`Submit error: ${data.error ?? resp.statusText}`);
        return;
      }
      if (draft) {
        setDrafts((prev) =>
          prev.map((d) => (d.client_draft_id === draft.client_draft_id ? { ...d, status: "SUBMITTED" } : d))
        );
      }
      setActionMsg(`Submitted record ${annId} (${useIsolatedDb ? "ISOLATED TEST DB" : "PRODUCTION DB"}).`);
      await loadAll();
    } catch (e) {
      setActionMsg(`Network error (saved locally if drafted): ${String(e)}`);
    } finally {
      if (draft) {
        setInFlightDraftIds((prev) => {
          const next = { ...prev };
          delete next[draft.client_draft_id];
          return next;
        });
      }
    }
  };

  const handleRetryUnsyncedDrafts = async () => {
    const pending = drafts.filter((d) => d.status === "UNSYNCHRONIZED_DRAFT");
    if (pending.length === 0) {
      setActionMsg("No unsynchronized drafts to retry.");
      return;
    }
    for (const d of pending) {
      await handleSubmitAnnotation(d);
    }
  };

  const handleIndependentReview = async (annotationId: string, confirmedLabel: string) => {
    setActionMsg("");
    const payload: Record<string, any> = {
      annotation_id: annotationId,
      independent_reviewer_id: secondReviewerId,
      confirmed_label: confirmedLabel,
      confidence: "HIGH",
    };
    if (useIsolatedDb) payload.db_path = ISOLATED_TEST_DB;
    try {
      const resp = await fetch(`${API_BASE}/gt/review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) {
        setActionMsg(`Review error: ${data.error ?? resp.statusText}`);
        return;
      }
      setActionMsg(`Independent review recorded for ${annotationId} by ${secondReviewerId}.`);
      await loadAll();
    } catch (e) {
      setActionMsg(`Review network error: ${String(e)}`);
    }
  };

  const handleBoundaryFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const geojson = JSON.parse(text);
      const resp = await fetch(`${API_BASE}/m06/upload`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ geojson, source: file.name, collection_date: new Date().toISOString().slice(0, 10) }),
      });
      const data = await resp.json();
      setUploadSummary(data);
      setActionMsg(`Boundary upload validated: ${data.accepted_count ?? 0} accepted (UNVERIFIED), ${data.rejected_count ?? 0} rejected, ${data.overlap_count ?? 0} overlaps.`);
    } catch (err) {
      setActionMsg(`Boundary upload error: ${String(err)}`);
    }
  };

  const handleExportReport = () => {
    const report = {
      exported_at: new Date().toISOString(),
      operating_state: clsStatus?.operating_state ?? "MODEL_NOT_TRAINED",
      health,
      canary,
      clsStatus,
      acreage,
      districts_count: districts.length,
      modules,
      gt_records_count: gtRecords.length,
    };
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "ap_cotton_prototype_status_report.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  const activeDistrictInfo = districts.find((d) => d.district === selectedDistrict);

  return (
    <div className="p-4 sm:p-6 space-y-6 bg-slate-950 text-slate-100 min-h-screen">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold">AP Cotton Remote Sensing — Integrated Prototype</h1>
          <p className="text-xs sm:text-sm text-amber-300 mt-1">
            Model Status: <strong>{clsStatus?.operating_state === "MODEL_TRAINED_AND_VALIDATED" ? "Model trained and validated" : "Model not yet trained"}</strong> — Cotton classification &amp; real acreage remain unavailable until genuine verified ground truth exists.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className={`px-2.5 py-1 rounded-full text-[11px] font-semibold ${isOnline ? "bg-emerald-950 text-emerald-300 border border-emerald-700" : "bg-amber-950 text-amber-300 border border-amber-700"}`}>
            {isOnline ? "Browser: Online" : "Browser: Offline"}
          </span>
          <span className={`px-2.5 py-1 rounded-full text-[11px] font-semibold ${error ? "bg-rose-950 text-rose-300 border border-rose-700" : "bg-sky-950 text-sky-300 border border-sky-700"}`}>
            {error ? "Backend API: Offline" : "Backend API: Reachable"}
          </span>
          <button onClick={loadAll} className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs sm:text-sm font-medium">
            Refresh Data
          </button>
          <button onClick={handleExportReport} className="px-3 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs sm:text-sm font-semibold">
            Download JSON Status Report
          </button>
        </div>
      </div>

      {loading && <div className="p-3 rounded bg-slate-900 border border-slate-800 text-slate-300 text-xs">Loading live API status...</div>}
      {error && (
        <div className="p-3 rounded-lg bg-rose-950/90 border border-rose-700 text-rose-200 text-sm flex flex-wrap items-center justify-between gap-2">
          <span>{error}</span>
          <button onClick={loadAll} className="px-3 py-1 rounded bg-rose-800 hover:bg-rose-700 text-xs font-semibold text-white">
            Retry Connection
          </button>
        </div>
      )}
      {actionMsg && <div className="p-3 rounded bg-emerald-950 border border-emerald-700 text-emerald-200 text-xs">{actionMsg}</div>}

      {/* Top KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="p-4 rounded-xl bg-slate-900 border border-slate-800">
          <h3 className="font-semibold text-sm text-slate-300">Statewide Acquisition Queue</h3>
          {health?.live_acquisition_queue_counts && Object.keys(health.live_acquisition_queue_counts).length > 0 ? (
            <div className="grid grid-cols-2 gap-1.5 mt-2 text-xs">
              {Object.entries(health.live_acquisition_queue_counts).map(([k, v]) => (
                <div key={k} className="p-1.5 rounded bg-slate-950 border border-slate-800 flex justify-between">
                  <span className="text-slate-400 truncate">{k}</span>
                  <strong className="text-emerald-300">{String(v)}</strong>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-400 mt-2">Acquisition queue data unavailable while backend API is offline.</p>
          )}
        </div>

        <div className="p-4 rounded-xl bg-slate-900 border border-slate-800">
          <h3 className="font-semibold text-sm text-slate-300">Genuine Canary (CELL_0966 / W4)</h3>
          {canary?.metadata ? (
            <>
              <p className="text-xs text-slate-400 mt-1">Valid pixels: {canary.metadata.valid_pct}% · CRS: {canary.metadata.crs}</p>
              <p className="text-xs text-sky-300 mt-2">
                NDVI: {canary.w4_spectral_indicators?.W4_NDVI} · NDMI: {canary.w4_spectral_indicators?.W4_NDMI} · EVI: {canary.w4_spectral_indicators?.W4_EVI}
              </p>
              <p className="text-[11px] text-amber-300 mt-2">{canary.scientific_notice}</p>
            </>
          ) : (
            <p className="text-xs text-slate-400 mt-2">Canary imagery indicators unavailable while backend API is offline. No values substituted.</p>
          )}
        </div>

        <div className="p-4 rounded-xl bg-slate-900 border border-slate-800">
          <h3 className="font-semibold text-sm text-slate-300">Verified Cotton Acreage (M10)</h3>
          <p className="text-lg font-bold text-amber-400 mt-2">
            {acreage?.actual_cotton_acreage && acreage.actual_cotton_acreage !== "NOT_AVAILABLE"
              ? acreage.actual_cotton_acreage
              : "Acreage estimate unavailable"}
          </p>
          <p className="text-xs text-slate-400 mt-1">{acreage?.reason ?? "Requires independently verified field boundaries and trained cotton classification."}</p>
        </div>
      </div>

      {/* End-to-end classification pipeline status */}
      <div className="p-4 rounded-xl bg-slate-900 border border-slate-800">
        <h2 className="font-semibold text-sm text-slate-200">End-to-End Classification Pipeline</h2>
        {pipeline ? (
          <div className="text-xs mt-2 space-y-1">
            <p>Status: <strong className="text-amber-300">{pipeline.status}</strong> · Model: <strong>{pipeline.operating_state}</strong> · Prediction raster: <strong>{pipeline.prediction_raster ?? "NOT_AVAILABLE"}</strong></p>
            <p className="text-slate-400">Validated S2 scenes: {pipeline.scenes?.complete_validated ?? "—"} · Eligible verified labels: {pipeline.eligible_verified_records} · Excluded: {pipeline.excluded_records}</p>
            {pipeline.missing_reference_data && (
              <p className="text-slate-400">Missing: {pipeline.missing_reference_data.verified_COTTON_needed} COTTON, {pipeline.missing_reference_data.verified_NON_COTTON_needed} NON_COTTON, {pipeline.missing_reference_data.spatial_blocks_needed} spatial blocks</p>
            )}
          </div>
        ) : (
          <p className="text-xs text-slate-400 mt-2">Pipeline status unavailable (endpoint not reachable). No values substituted.</p>
        )}
      </div>

      {/* M11 Scientific Validation Readiness Card */}
      <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h2 className="font-semibold text-sm text-slate-200">M11 Scientific Validation Status</h2>
          <p className="text-xs text-amber-300 mt-1">
            Validation Status: <strong>{valStatus?.SCIENTIFICALLY_VALIDATED ? "Independently validated" : "Awaiting independent validation"}</strong> · Protocol: {valStatus?.config?.protocol_version ?? "TASK406_M11_V1"} (10 km blocks + 5 km buffer)
          </p>
          <p className="text-[11px] text-slate-400 mt-1">{valStatus?.provenance_requirement ?? "Requires independently verified M06 boundaries and M08 crop labels."}</p>
        </div>
        <button
          onClick={() => {
            const csv = ["district,cotton_acreage,classification_status", ...districts.map((d) => `${d.district},${d.cotton_acreage},${d.classification_status}`)].join("\n");
            const blob = new Blob([csv], { type: "text/csv" });
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = "ap_cotton_district_acreage_status.csv";
            a.click();
            URL.revokeObjectURL(url);
          }}
          className="px-3 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold shrink-0"
        >
          Download District CSV
        </button>
      </div>

      {/* Statewide 28-District Navigator */}
      <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <h2 className="font-semibold text-sm text-slate-200">Statewide AP District Navigation ({districts.length} Districts)</h2>
          <select
            aria-label="Select AP District"
            value={selectedDistrict}
            onChange={(e) => setSelectedDistrict(e.target.value)}
            className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-slate-100"
          >
            {districts.length === 0 && <option value="Guntur">Guntur</option>}
            {districts.map((d) => (
              <option key={d.district} value={d.district}>
                {d.district} ({d.agro_climatic_zone ?? "AP"})
              </option>
            ))}
          </select>
        </div>
        {activeDistrictInfo ? (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="p-2.5 rounded bg-slate-950 border border-slate-800">
              <span className="text-slate-400 block">District</span>
              <strong>{activeDistrictInfo.district}</strong>
            </div>
            <div className="p-2.5 rounded bg-slate-950 border border-slate-800">
              <span className="text-slate-400 block">Target Fields</span>
              <strong>{activeDistrictInfo.target_fields ?? "—"}</strong>
            </div>
            <div className="p-2.5 rounded bg-slate-950 border border-slate-800">
              <span className="text-slate-400 block">Cotton Acreage</span>
              <strong className="text-amber-400">{activeDistrictInfo.cotton_acreage}</strong>
            </div>
            <div className="p-2.5 rounded bg-slate-950 border border-slate-800">
              <span className="text-slate-400 block">Classification</span>
              <strong className="text-amber-300">{activeDistrictInfo.classification_status}</strong>
            </div>
          </div>
        ) : (
          <p className="text-xs text-slate-400">No district metadata loaded.</p>
        )}
      </div>

      {/* M08 Ground-Truth Annotation, Independent Review & Mobile Offline Draft Queue */}
      <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            <h2 className="font-semibold text-sm text-slate-200">M08 Ground-Truth Collection, Independent Review &amp; Offline Drafts</h2>
            <p className="text-xs text-slate-400">Requires 2 distinct reviewers. Isolated Test DB is enabled by default to protect production ground truth.</p>
          </div>
          <label className="flex items-center gap-2 text-xs text-emerald-300">
            <input type="checkbox" checked={useIsolatedDb} onChange={(e) => setUseIsolatedDb(e.target.checked)} />
            Use Isolated Test DB
          </label>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-4 gap-2 text-xs">
          <input value={fieldId} onChange={(e) => setFieldId(e.target.value)} placeholder="Field ID" className="bg-slate-950 border border-slate-700 rounded px-2.5 py-2" />
          <select value={cropLabel} onChange={(e) => setCropLabel(e.target.value)} className="bg-slate-950 border border-slate-700 rounded px-2.5 py-2">
            <option value="COTTON">COTTON</option>
            <option value="NON_COTTON">NON_COTTON</option>
            <option value="FALLOW">FALLOW</option>
          </select>
          <input value={reviewerId} onChange={(e) => setReviewerId(e.target.value)} placeholder="Primary Reviewer ID" className="bg-slate-950 border border-slate-700 rounded px-2.5 py-2" />
          <input value={secondReviewerId} onChange={(e) => setSecondReviewerId(e.target.value)} placeholder="2nd Reviewer ID" className="bg-slate-950 border border-slate-700 rounded px-2.5 py-2" />
        </div>

        <div className="flex flex-wrap gap-2">
          <button onClick={() => handleSubmitAnnotation()} className="px-3 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 text-xs font-semibold">
            Submit Ground-Truth Record
          </button>
          <button onClick={handleSaveOfflineDraft} className="px-3 py-1.5 rounded bg-amber-600 hover:bg-amber-500 text-xs font-semibold">
            Save Offline Draft
          </button>
          <button onClick={handleRetryUnsyncedDrafts} className="px-3 py-1.5 rounded bg-sky-700 hover:bg-sky-600 text-xs font-semibold">
            Retry Unsynchronized Drafts
          </button>
          <label className="px-3 py-1.5 rounded bg-violet-700 hover:bg-violet-600 text-xs font-semibold cursor-pointer">
            Upload GeoJSON Boundaries (M06)
            <input type="file" accept=".geojson,.json" onChange={handleBoundaryFileUpload} className="hidden" />
          </label>
        </div>
        {uploadSummary && (
          <div className="p-2.5 rounded bg-slate-950 border border-slate-800 text-xs text-slate-300">
            M06 Upload QA: <strong>{uploadSummary.accepted_count}</strong> accepted (UNVERIFIED) · <strong>{uploadSummary.rejected_count}</strong> rejected · <strong>{uploadSummary.overlap_count}</strong> overlaps
          </div>
        )}

        {/* Offline Drafts List */}
        {drafts.length > 0 && (
          <div className="space-y-1.5">
            <h3 className="text-xs font-semibold text-amber-300">Local Mobile/Offline Draft Queue ({drafts.length})</h3>
            {drafts.slice(0, 5).map((d) => (
              <div key={d.client_draft_id} className="flex flex-wrap items-center justify-between gap-2 p-2 rounded bg-slate-950 border border-slate-800 text-xs">
                <span>{d.annotation_id} · {d.district} · {d.crop_label}</span>
                <div className="flex items-center gap-2">
                  <span className={d.status === "SUBMITTED" ? "text-emerald-400" : "text-amber-400"}>{d.status}</span>
                  {d.status === "UNSYNCHRONIZED_DRAFT" && (
                    <button onClick={() => handleSubmitAnnotation(d)} className="px-2 py-1 rounded bg-sky-600 hover:bg-sky-500 text-[11px]">
                      Sync to API
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Submitted Records & 2nd Reviewer Verification */}
        <div className="space-y-1.5">
          <h3 className="text-xs font-semibold text-slate-300">Persisted Records ({gtRecords.length}) · Audit Events ({auditHistory.length})</h3>
          {gtRecords.length === 0 ? (
            <p className="text-xs text-slate-500">No records in selected database yet.</p>
          ) : (
            gtRecords.slice(0, 5).map((r) => (
              <div key={r.annotation_id} className="flex flex-wrap items-center justify-between gap-2 p-2 rounded bg-slate-950 border border-slate-800 text-xs">
                <span>
                  <strong>{r.annotation_id}</strong> ({r.district}) · {r.crop_label} · Status: <strong>{r.review_status}</strong>
                </span>
                {r.review_status !== "VERIFIED" && (
                  <button
                    onClick={() => handleIndependentReview(r.annotation_id, r.crop_label)}
                    className="px-2.5 py-1 rounded bg-indigo-600 hover:bg-indigo-500 text-[11px] font-semibold"
                  >
                    Verify as {secondReviewerId}
                  </button>
                )}
              </div>
            ))
          )}
        </div>
      </div>

      {/* Integrated M01-M13 Module Status Matrix */}
      <div className="p-4 rounded-xl bg-slate-900 border border-slate-800">
        <h2 className="font-semibold text-sm text-slate-200 mb-3">Integrated M01–M13 Module Status</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 text-xs">
          {modules.map((m) => (
            <div key={m.id} className="p-2.5 rounded bg-slate-950 border border-slate-800 flex items-center justify-between gap-2">
              <span className="truncate"><strong>{m.id}</strong> {m.name}</span>
              <span className={m.data_available ? "text-emerald-400 shrink-0" : "text-amber-300 shrink-0"}>{m.status}</span>
            </div>
          ))}
        </div>
      </div>

      <FieldBoundaryAnnotationPanel />
    </div>
  );
};

export default PrototypeDashboardPage;
