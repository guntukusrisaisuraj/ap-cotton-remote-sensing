import React, { useEffect, useMemo, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { Download, ChevronLeft, ChevronRight, AlertTriangle } from 'lucide-react';

interface CandidateProps {
  candidate_id: string;
  area_ha: number;
  perimeter_m: number;
  compactness: number;
  w2_ndvi_mean: number;
  ndvi_amp_mean: number;
  w2_vv_db_mean: number;
  worldcereal_crop_pct: number;
  review_priority: 'HIGH_BOUNDARY_REVIEW_PRIORITY' | 'MEDIUM_BOUNDARY_REVIEW_PRIORITY' | 'LOW_BOUNDARY_REVIEW_PRIORITY';
  review_priority_score: number;
}

interface ReviewRevision {
  boundary_status: string;
  land_use_status?: string;
  crop_identity: string;
  reviewer: string;
  decision_action_source?: string;
  notes: string;
  updated_at: string;
}

interface ReviewRecord {
  candidate_id: string;
  boundary_status: 'NOT_REVIEWED' | 'BOUNDARY_ACCEPTED' | 'BOUNDARY_NEEDS_CORRECTION' | 'BOUNDARY_UNCERTAIN' | 'REJECT_BOUNDARY';
  land_use_status?: 'UNCERTAIN' | 'AGRICULTURAL' | 'NON_AGRICULTURAL';
  crop_identity: 'UNKNOWN_UNVERIFIED' | 'COTTON_PENDING_EVIDENCE' | 'NON_COTTON_PENDING_EVIDENCE';
  evidence_description: string;
  evidence_source: string;
  reviewer: string;
  review_date: string;
  confidence: string;
  notes: string;
  decision_action_source?: string;
  needs_second_reviewer?: boolean;
  second_reviewer_decision?: 'PENDING_SECOND_REVIEW' | 'SECOND_REVIEW_CONFIRMED' | 'SECOND_REVIEW_ESCALATED_OR_REVISED' | 'NOT_REQUIRED';
  second_reviewer_id?: string;
  revision_history?: ReviewRevision[];
  training_eligible: boolean;
  updated_at: string;
}

const STORAGE_KEY = 'ap_field_candidate_reviews_v1';
const SYNTHETIC_SANDBOX_KEY = 'ap_field_candidate_reviews_synthetic_sandbox_v1';
const SYNTHETIC_FIXTURE_FEATURES = [1, 2, 3, 4, 5, 6].map((n) => ({
  type: 'Feature',
  properties: {
    candidate_id: `SYNTHETIC_TEST_CANDIDATE_00${n}`,
    grid_id: 'SYNTHETIC_GRID_CELL',
    area_ha: 0.4 + n * 0.1,
    compactness: 0.65,
    review_priority: 'HIGH_BOUNDARY_REVIEW_PRIORITY',
    review_priority_score: 0.9,
  },
  geometry: { type: 'Polygon', coordinates: [[[80.0 + n * 0.002, 16.0], [80.001 + n * 0.002, 16.0], [80.001 + n * 0.002, 16.001], [80.0 + n * 0.002, 16.001], [80.0 + n * 0.002, 16.0]]] },
}));
const BATCH01_IDS = new Set([
  'AP_R075_C073_C0011', 'AP_R075_C073_C0050', 'AP_R075_C073_C0059', 'AP_R075_C073_C0105', 'AP_R075_C073_C0164',
  'AP_R075_C073_C0206', 'AP_R075_C073_C0239', 'AP_R075_C073_C0260', 'AP_R075_C073_C0297', 'AP_R075_C073_C0306',
]);
const BATCH02_IDS = new Set([
  'AP_R075_C073_C0663', 'AP_R075_C073_C0689', 'AP_R075_C073_C0698', 'AP_R075_C073_C0751', 'AP_R075_C073_C0845',
  'AP_R075_C073_C0967', 'AP_R075_C073_C1018', 'AP_R075_C073_C1073', 'AP_R075_C073_C1225', 'AP_R075_C073_C1266',
]);

export const FieldCandidateReviewPage: React.FC = () => {
  const [features, setFeatures] = useState<any[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [priorityFilter, setPriorityFilter] = useState<string>('ALL');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [batchFilter, setBatchFilter] = useState<'ALL' | 'BATCH_01' | 'BATCH_02'>('ALL');
  const [saveError, setSaveError] = useState<string>('');
  const [msProfiles, setMsProfiles] = useState<Record<string, any[]>>({});
  const [chipError, setChipError] = useState<boolean>(false);
  const [aiPriority, setAiPriority] = useState<Record<string, { b: string; c: string; q: string }>>({});
  const [queueFilter, setQueueFilter] = useState<string>('ALL');
  const [datasetMode, setDatasetMode] = useState<'PRIMARY_2144' | 'STATEWIDE_380'>('PRIMARY_2144');
  const [cellFilter, setCellFilter] = useState<string>('ALL');
  const [completenessFilter, setCompletenessFilter] = useState<string>('ALL');
  const [pilot20Only, setPilot20Only] = useState<boolean>(false);
  const [pilot20Ids, setPilot20Ids] = useState<Set<string>>(new Set());
  const [t225Comp, setT225Comp] = useState<Record<string, { status: string; valid_pct: number; panels: number }>>({});
  const [t230AiMap, setT230AiMap] = useState<Record<string, any>>({});
  const [t230AiFilter, setT230AiFilter] = useState<string>('ALL');
  const [t234PrioFilter, setT234PrioFilter] = useState<string>('ALL');
  const [t239GovFilter, setT239GovFilter] = useState<string>('ALL');
  const [showAnnotatedChip, setShowAnnotatedChip] = useState<boolean>(false);
  const [showEnhancedChip, setShowEnhancedChip] = useState<boolean>(false);
  const [sideBySideChips, setSideBySideChips] = useState<boolean>(true);
  const [autoAdvanceOnSave, setAutoAdvanceOnSave] = useState<boolean>(true);
  const [lastAutoBackupAt, setLastAutoBackupAt] = useState<string>('');

  useEffect(() => {
    fetch('/data/task160_priority_summary.json').then((r) => r.json()).then(setAiPriority).catch(() => {});
    fetch('/data/task225_completeness_map.json').then((r) => r.json()).then(setT225Comp).catch(() => {});
    fetch('/data/task227_pilot_20_ids.json').then((r) => r.json()).then((arr) => { if (Array.isArray(arr)) setPilot20Ids(new Set(arr)); }).catch(() => {});
    fetch('/data/task233_ai_full_380_analysis.json').then((r) => r.json()).then(setT230AiMap).catch(() => {});
  }, []);

  useEffect(() => {
    setChipError(false);
  }, [selectedId]);

  useEffect(() => {
    fetch('/data/multisensor_profiles.json').then((r) => r.json()).then(setMsProfiles).catch(() => {});
  }, []);
  const isSandbox = useMemo(() => new URLSearchParams(window.location.search).get('sandbox') === '1', []);
  const activeStorageKey = isSandbox ? SYNTHETIC_SANDBOX_KEY : STORAGE_KEY;
  const [reviews, setReviews] = useState<Record<string, ReviewRecord>>(() => {
    try {
      const key = new URLSearchParams(window.location.search).get('sandbox') === '1' ? SYNTHETIC_SANDBOX_KEY : STORAGE_KEY;
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : {};
    } catch {
      return {};
    }
  });
  const [draft, setDraft] = useState<ReviewRecord | null>(null);
  const [t236PilotIds, setT236PilotIds] = useState<Set<string>>(new Set());
  const [t236PilotOnly, setT236PilotOnly] = useState<boolean>(false);

  useEffect(() => {
    fetch('/data/task236_pilot_20_ids.json').then((r) => r.json()).then((arr) => { if (Array.isArray(arr)) setT236PilotIds(new Set(arr)); }).catch(() => {});
  }, []);

  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === activeStorageKey && e.newValue) {
        try {
          setReviews(JSON.parse(e.newValue));
        } catch {}
      }
    };
    window.addEventListener('storage', onStorage);
    return () => window.removeEventListener('storage', onStorage);
  }, [activeStorageKey]);

  const mapRef = useRef<L.Map | null>(null);
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const layerRef = useRef<L.GeoJSON | null>(null);

  useEffect(() => {
    if (isSandbox) {
      setFeatures(SYNTHETIC_FIXTURE_FEATURES);
      setSelectedId('SYNTHETIC_TEST_CANDIDATE_001');
      return;
    }
    const url = datasetMode === 'STATEWIDE_380' ? '/data/task225_stratified_380_candidates.geojson' : '/data/ap_field_candidates.geojson';
    fetch(url)
      .then((r) => r.json())
      .then((gj) => {
        const feats = gj.features || [];
        setFeatures(feats);
        setCellFilter('ALL');
        setCompletenessFilter('ALL');
        if (feats.length > 0) {
          setSelectedId(feats[0].properties.candidate_id);
        }
      })
      .catch(() => {});
  }, [datasetMode]);

  const availableCells = useMemo(() => {
    return Array.from(new Set(features.map((f) => f.properties.grid_id).filter(Boolean))).sort();
  }, [features]);

  const filtered = useMemo(() => {
    return features.filter((f) => {
      const p: any = f.properties;
      if (datasetMode === 'PRIMARY_2144') {
        if (batchFilter === 'BATCH_01' && !BATCH01_IDS.has(p.candidate_id)) return false;
        if (batchFilter === 'BATCH_02' && !BATCH02_IDS.has(p.candidate_id)) return false;
        if (queueFilter !== 'ALL' && aiPriority[p.candidate_id]?.q !== queueFilter) return false;
      } else {
        if (pilot20Only && pilot20Ids.size > 0 && !pilot20Ids.has(p.candidate_id)) return false;
        if (t236PilotOnly && t236PilotIds.size > 0 && !t236PilotIds.has(p.candidate_id)) return false;
        if (cellFilter !== 'ALL' && p.grid_id !== cellFilter) return false;
        if (completenessFilter !== 'ALL' && t225Comp[p.candidate_id]?.status !== completenessFilter) return false;
        if (t230AiFilter !== 'ALL') {
          const aiRec = t230AiMap[p.candidate_id];
          if (!aiRec) return false;
          if (t230AiFilter === 'HIGH_PRIORITY_HUMAN_REVIEW' && !aiRec.is_high_priority_human_review) return false;
          if (t230AiFilter === 'POSSIBLE_BOUNDARY_ERRORS' && !aiRec.is_possible_boundary_error) return false;
          if (t230AiFilter === 'POSSIBLE_AGRICULTURAL' && !aiRec.is_possible_agricultural) return false;
          if (t230AiFilter === 'POSSIBLE_COTTON' && !aiRec.is_possible_cotton) return false;
          if (t230AiFilter === 'INSUFFICIENT_EVIDENCE' && !aiRec.is_insufficient_evidence) return false;
        }
        if (t234PrioFilter !== 'ALL') {
          const aiRec = t230AiMap[p.candidate_id];
          if (!aiRec || aiRec.review_priority_tier !== t234PrioFilter) return false;
        }
        if (t239GovFilter !== 'ALL') {
          const aiRec = t230AiMap[p.candidate_id];
          if (!aiRec) return false;
          if (t239GovFilter === 'TIER_A_MANDATORY' && aiRec.refined_second_review_tier !== 'TIER_A_MANDATORY_SECOND_REVIEWER') return false;
          if (t239GovFilter === 'TIER_B_ADVISORY' && aiRec.refined_second_review_tier !== 'TIER_B_ADVISORY_SECOND_REVIEW_SPOT_CHECK') return false;
          if (t239GovFilter === 'QA_SPOT_CHECK_14' && !aiRec.qa_spot_check_selected) return false;
          if (t239GovFilter === 'SINGLE_REVIEWER_163' && aiRec.refined_second_review_tier !== 'SINGLE_REVIEWER_SUFFICIENT') return false;
        }
      }
      if (search && !p.candidate_id.toLowerCase().includes(search.toLowerCase())) return false;
      if (priorityFilter !== 'ALL' && p.review_priority !== priorityFilter) return false;
      const revStatus = reviews[p.candidate_id]?.boundary_status || 'NOT_REVIEWED';
      if (statusFilter !== 'ALL' && revStatus !== statusFilter) return false;
      return true;
    });
  }, [features, datasetMode, pilot20Only, pilot20Ids, t236PilotOnly, t236PilotIds, cellFilter, completenessFilter, t225Comp, t230AiFilter, t234PrioFilter, t239GovFilter, t230AiMap, search, priorityFilter, statusFilter, batchFilter, queueFilter, aiPriority, reviews]);

  useEffect(() => {
    if (filtered.length > 0 && !filtered.some((f) => f.properties.candidate_id === selectedId)) {
      setSelectedId(filtered[0].properties.candidate_id);
    }
  }, [filtered, selectedId]);

  const selectedFeature = useMemo(
    () => features.find((f) => f.properties.candidate_id === selectedId) || null,
    [features, selectedId]
  );

  useEffect(() => {
    if (!selectedFeature) return;
    const cid = selectedFeature.properties.candidate_id;
    setDraft(
      reviews[cid] || {
        candidate_id: cid,
        boundary_status: 'NOT_REVIEWED',
        crop_identity: 'UNKNOWN_UNVERIFIED',
        evidence_description: '',
        evidence_source: '',
        reviewer: '',
        review_date: new Date().toISOString().slice(0, 10),
        confidence: 'MEDIUM',
        notes: '',
        training_eligible: false,
        updated_at: '',
      }
    );
  }, [selectedFeature, reviews]);

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;
    const map = L.map(mapContainerRef.current).setView([18.703, 84.312], 13);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap',
    }).addTo(map);
    mapRef.current = map;
  }, []);

  useEffect(() => {
    if (!mapRef.current || features.length === 0) return;
    if (layerRef.current) {
      layerRef.current.remove();
    }
    const gjLayer = L.geoJSON(
      { type: 'FeatureCollection', features: filtered } as any,
      {
        style: (feat: any) => {
          const cid = feat?.properties?.candidate_id;
          const prio = feat?.properties?.review_priority;
          const isSel = cid === selectedId;
          const color =
            isSel ? '#2563eb'
            : prio === 'HIGH_BOUNDARY_REVIEW_PRIORITY' ? '#dc2626'
            : prio === 'MEDIUM_BOUNDARY_REVIEW_PRIORITY' ? '#d97706'
            : '#64748b';
          return { color, weight: isSel ? 3 : 1, fillOpacity: isSel ? 0.35 : 0.12 };
        },
        onEachFeature: (feat, layer) => {
          layer.on('click', () => setSelectedId(feat.properties.candidate_id));
        },
      }
    ).addTo(mapRef.current);
    layerRef.current = gjLayer;
  }, [filtered, selectedId, features.length]);

  const saveReview = () => {
    if (!draft) return;
    setSaveError('');
    if (draft.boundary_status === 'NOT_REVIEWED') {
      setSaveError('Select an explicit Boundary Assessment (or click a Human Confirmation action button) before saving.');
      return;
    }
    if (!draft.reviewer.trim()) {
      setSaveError('Reviewer initials/ID are required before saving.');
      return;
    }
    if (draft.crop_identity !== 'UNKNOWN_UNVERIFIED' && !draft.evidence_source.trim()) {
      setSaveError('Independent ground-truth Evidence Source is required when Crop is not UNKNOWN_UNVERIFIED.');
      return;
    }
    const aiRec = t230AiMap[draft.candidate_id];
    const hasConflict = aiRec && draft.boundary_status !== aiRec.ui_confirm_mapped_boundary;
    const isUncertainOrCorrection =
      draft.boundary_status === 'BOUNDARY_UNCERTAIN' ||
      draft.boundary_status === 'BOUNDARY_NEEDS_CORRECTION' ||
      draft.boundary_status === 'REJECT_BOUNDARY' ||
      (draft.land_use_status || 'UNCERTAIN') === 'UNCERTAIN';
    if ((isUncertainOrCorrection || hasConflict) && !draft.notes.trim()) {
      setSaveError('Reviewer notes are required for uncertain, rejected, needs-correction, or AI-conflicting decisions.');
      return;
    }
    let latestDisk: Record<string, ReviewRecord> = {};
    try {
      const raw = localStorage.getItem(activeStorageKey);
      latestDisk = raw ? JSON.parse(raw) : {};
    } catch {
      latestDisk = {};
    }
    const existing = latestDisk[draft.candidate_id] || reviews[draft.candidate_id];
    const dupNotice = existing && existing.boundary_status !== 'NOT_REVIEWED'
      ? `\nWARNING: Existing decision by "${existing.reviewer || 'unknown'}" (${existing.boundary_status} @ ${existing.updated_at}) will be archived to revision history.`
      : '';
    const conflictNotice = hasConflict
      ? `\nCONFLICT NOTICE: Your Boundary decision (${draft.boundary_status}) differs from the AI Draft (${aiRec.task237_draft_boundary_recommendation} -> ${aiRec.ui_confirm_mapped_boundary}).`
      : '';
    if (!window.confirm(`Save review for ${draft.candidate_id}?\nBoundary: ${draft.boundary_status}\nLand-Use: ${draft.land_use_status || 'UNCERTAIN'}\nCrop: ${draft.crop_identity}${dupNotice}${conflictNotice}`)) {
      return;
    }
    const nowIso = new Date().toISOString();
    const prevHistory: ReviewRevision[] = existing?.revision_history ? [...existing.revision_history] : [];
    if (existing && existing.boundary_status !== 'NOT_REVIEWED') {
      prevHistory.push({
        boundary_status: existing.boundary_status,
        land_use_status: existing.land_use_status || 'UNCERTAIN',
        crop_identity: existing.crop_identity,
        reviewer: existing.reviewer,
        decision_action_source: existing.decision_action_source || 'MANUAL_FORM_EDIT',
        notes: existing.notes,
        updated_at: existing.updated_at,
      });
    }
    const primaryEscalatesToMandatory2nd =
      draft.boundary_status === 'BOUNDARY_UNCERTAIN' ||
      draft.boundary_status === 'BOUNDARY_NEEDS_CORRECTION' ||
      draft.boundary_status === 'REJECT_BOUNDARY' ||
      hasConflict;
    const needs2nd = Boolean(primaryEscalatesToMandatory2nd || aiRec?.second_review_required);
    const savedRec: ReviewRecord = {
      ...draft,
      decision_action_source: draft.decision_action_source || 'MANUAL_FORM_EDIT',
      needs_second_reviewer: needs2nd,
      second_reviewer_decision: draft.second_reviewer_decision || (needs2nd ? 'PENDING_SECOND_REVIEW' : 'NOT_REQUIRED'),
      revision_history: prevHistory,
      training_eligible: false,
      updated_at: nowIso,
    };
    const updated = {
      ...latestDisk,
      ...reviews,
      [draft.candidate_id]: savedRec,
    };
    setReviews(updated);
    localStorage.setItem(activeStorageKey, JSON.stringify(updated));

    const newReviewedCnt = Object.values(updated).filter((r) => r.boundary_status !== 'NOT_REVIEWED').length;
    if (newReviewedCnt > 0 && newReviewedCnt % 5 === 0) {
      const backupKey = `${activeStorageKey}_autobackup`;
      const backupPayload = { schema: 'ap_field_candidate_reviews_autobackup', version: 1, count: newReviewedCnt, backed_up_at: nowIso, reviews: Object.values(updated) };
      localStorage.setItem(backupKey, JSON.stringify(backupPayload));
      setLastAutoBackupAt(`${newReviewedCnt} decisions @ ${nowIso.slice(11, 19)} UTC`);
    }

    if (autoAdvanceOnSave) {
      const idx = filtered.findIndex((f) => f.properties.candidate_id === selectedId);
      const rest = [...filtered.slice(idx + 1), ...filtered.slice(0, idx + 1)];
      const nxt = rest.find((f) => (updated[f.properties.candidate_id]?.boundary_status || 'NOT_REVIEWED') === 'NOT_REVIEWED');
      if (nxt) setSelectedId(nxt.properties.candidate_id);
    }
  };

  const exportCsv = () => {
    const header = ['candidate_id', 'boundary_status', 'land_use_status', 'crop_identity', 'evidence_source', 'reviewer', 'review_date', 'confidence', 'notes', 'training_eligible', 'updated_at'];
    const rows = features.map((f) => {
      const cid = f.properties.candidate_id;
      const r = reviews[cid];
      return [
        cid,
        r?.boundary_status || 'NOT_REVIEWED',
        r?.land_use_status || 'UNCERTAIN',
        r?.crop_identity || 'UNKNOWN_UNVERIFIED',
        `"${(r?.evidence_source || '').replace(/"/g, '""')}"`,
        `"${(r?.reviewer || '').replace(/"/g, '""')}"`,
        r?.review_date || '',
        r?.confidence || '',
        `"${(r?.notes || '').replace(/"/g, '""')}"`,
        'FALSE',
        r?.updated_at || '',
      ].join(',');
    });
    const blob = new Blob([[header.join(','), ...rows].join('\n')], { type: 'text/csv' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'ap_field_candidate_reviews_export.csv';
    a.click();
  };

  const reviewedCount = Object.values(reviews).filter((r) => r.boundary_status !== 'NOT_REVIEWED').length;

  const isDirty = useMemo(() => {
    if (!draft) return false;
    const saved = reviews[draft.candidate_id];
    const strip = (r: any) => JSON.stringify({ ...r, updated_at: '', review_date: '' });
    if (!saved) {
      return draft.boundary_status !== 'NOT_REVIEWED' || draft.crop_identity !== 'UNKNOWN_UNVERIFIED' ||
        !!draft.evidence_source || !!draft.reviewer || !!draft.notes || !!draft.evidence_description;
    }
    return strip(saved) !== strip(draft);
  }, [draft, reviews]);

  useEffect(() => {
    const handler = (e: BeforeUnloadEvent) => {
      if (isDirty) { e.preventDefault(); e.returnValue = ''; }
    };
    window.addEventListener('beforeunload', handler);
    return () => window.removeEventListener('beforeunload', handler);
  }, [isDirty]);

  const exportJson = () => {
    const payload = { schema: 'ap_field_candidate_reviews', version: 1, exported_at: new Date().toISOString(), reviews: Object.values(reviews) };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `ap_field_candidate_reviews_v1_${Date.now()}.json`;
    a.click();
  };

  const BOUNDARY = ['NOT_REVIEWED', 'BOUNDARY_ACCEPTED', 'REJECT_BOUNDARY', 'BOUNDARY_NEEDS_CORRECTION', 'BOUNDARY_UNCERTAIN'];
  const CROP = ['UNKNOWN_UNVERIFIED', 'COTTON_PENDING_EVIDENCE', 'NON_COTTON_PENDING_EVIDENCE'];
  const [importMsg, setImportMsg] = useState<string>('');

  const importJson = async (file: File) => {
    try {
      const data = JSON.parse(await file.text());
      if (data?.schema !== 'ap_field_candidate_reviews' || data?.version !== 1 || !Array.isArray(data.reviews)) throw new Error('Unsupported schema/version');
      const known = new Set(features.map((f) => f.properties.candidate_id));
      const seen = new Set<string>();
      const next: Record<string, ReviewRecord> = {};
      for (const r of data.reviews) {
        if (!r || typeof r.candidate_id !== 'string') throw new Error('Record missing candidate_id');
        if (!known.has(r.candidate_id)) throw new Error(`Unknown candidate_id ${r.candidate_id}`);
        if (seen.has(r.candidate_id)) throw new Error(`Duplicate candidate_id ${r.candidate_id}`);
        if (!BOUNDARY.includes(r.boundary_status)) throw new Error(`Invalid boundary_status for ${r.candidate_id}`);
        if (!CROP.includes(r.crop_identity)) throw new Error(`Invalid crop_identity for ${r.candidate_id}`);
        seen.add(r.candidate_id);
        next[r.candidate_id] = { ...r, training_eligible: false };
      }
      setReviews(next);
      localStorage.setItem(activeStorageKey, JSON.stringify(next));
      setImportMsg(`Imported ${seen.size} reviews (matched by candidate_id).`);
    } catch (e: any) {
      setImportMsg(`Import rejected: ${e?.message || 'malformed file'}`);
    }
  };

  const goNextPending = () => {
    const idx = filtered.findIndex((f) => f.properties.candidate_id === selectedId);
    const rest = [...filtered.slice(idx + 1), ...filtered.slice(0, idx + 1)];
    const nxt = rest.find((f) => (reviews[f.properties.candidate_id]?.boundary_status || 'NOT_REVIEWED') === 'NOT_REVIEWED');
    if (nxt) setSelectedId(nxt.properties.candidate_id);
  };

  return (
    <div className="p-4 space-y-4 bg-slate-50 min-h-screen">
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white p-4 rounded-xl border border-slate-200">
        <div>
          <h1 className="text-xl font-bold text-slate-900">AP FIELD CANDIDATE REVIEW</h1>
          <p className="text-xs text-slate-600 flex items-center gap-1 mt-1">
            <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
            Sentinel-2 10m imagery provides seasonal context only. It cannot independently confirm individual field boundaries or cotton identity. Use UNCERTAIN and UNKNOWN_UNVERIFIED whenever sufficient evidence is unavailable.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button onClick={exportCsv} className="flex items-center gap-2 px-3 py-2 bg-emerald-700 text-white rounded-lg text-sm font-medium hover:bg-emerald-800">
            <Download className="w-4 h-4" /> Export Review CSV
          </button>
          <button onClick={exportJson} className="px-3 py-2 bg-slate-700 text-white rounded-lg text-sm font-medium hover:bg-slate-800">Backup JSON</button>
          <label className="px-3 py-2 border border-slate-300 rounded-lg text-sm font-medium cursor-pointer hover:bg-slate-100">
            Restore JSON
            <input type="file" accept="application/json" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) importJson(f); e.target.value = ''; }} />
          </label>
          <button onClick={goNextPending} className="px-3 py-2 border border-slate-300 rounded-lg text-sm font-medium hover:bg-slate-100">Next Pending</button>
        </div>
        {importMsg && <div className="w-full text-xs text-slate-700">{importMsg}</div>}
        <div className="w-full text-[11px] text-slate-500">Persistence: browser-local only (localStorage key ap_field_candidate_reviews_v1). Not synced to the server.{isDirty ? ' • Unsaved changes' : ''}</div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="bg-white p-3 rounded-lg border"><div className="text-xs text-slate-500">Total Candidates</div><div className="text-lg font-bold">{features.length.toLocaleString()}</div></div>
        <div className="bg-white p-3 rounded-lg border"><div className="text-xs text-slate-500">Reviewed</div><div className="text-lg font-bold text-emerald-700">{reviewedCount}</div></div>
        <div className="bg-white p-3 rounded-lg border"><div className="text-xs text-slate-500">Pending</div><div className="text-lg font-bold text-amber-700">{(features.length - reviewedCount).toLocaleString()}</div></div>
        <div className="bg-white p-3 rounded-lg border"><div className="text-xs text-slate-500">Training Eligible</div><div className="text-lg font-bold text-slate-700">0</div></div>
      </div>

      <div className="flex flex-wrap gap-2 bg-white p-3 rounded-lg border">
        <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search Candidate ID..." className="px-3 py-1.5 border rounded text-sm" />
        <select value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value)} className="px-3 py-1.5 border rounded text-sm">
          <option value="ALL">All Priorities</option>
          <option value="HIGH_BOUNDARY_REVIEW_PRIORITY">High Priority</option>
          <option value="MEDIUM_BOUNDARY_REVIEW_PRIORITY">Medium Priority</option>
          <option value="LOW_BOUNDARY_REVIEW_PRIORITY">Low Priority</option>
        </select>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="px-3 py-1.5 border rounded text-sm">
          <option value="ALL">All Statuses</option>
          <option value="NOT_REVIEWED">Not Reviewed</option>
          <option value="BOUNDARY_ACCEPTED">Boundary Accepted</option>
          <option value="REJECT_BOUNDARY">Reject Boundary</option>
          <option value="BOUNDARY_NEEDS_CORRECTION">Needs Correction</option>
          <option value="BOUNDARY_UNCERTAIN">Uncertain</option>
        </select>
        <select value={batchFilter} onChange={(e) => setBatchFilter(e.target.value as any)} className="px-3 py-1.5 border rounded text-sm bg-slate-50 font-medium">
          <option value="ALL">All Batches (2,144)</option>
          <option value="BATCH_01">Batch 01 (10)</option>
          <option value="BATCH_02">Batch 02 (10)</option>
        </select>
        <select value={queueFilter} onChange={(e) => setQueueFilter(e.target.value)} className="px-3 py-1.5 border rounded text-sm bg-slate-50">
          <option value="ALL">All AI Queues</option>
          <option value="READY_FOR_HUMAN_REVIEW">Ready for Human Review (489)</option>
          <option value="LOW_QUALITY_OR_UNRESOLVED">Low Quality / Unresolved (1,655)</option>
        </select>
        <select value={datasetMode} onChange={(e) => setDatasetMode(e.target.value as any)} className="px-3 py-1.5 border rounded text-sm bg-blue-50 font-semibold text-blue-900">
          <option value="PRIMARY_2144">Primary Pilot (2,144)</option>
          <option value="STATEWIDE_380">Statewide 19-Cell Stratified (380)</option>
        </select>
        {datasetMode === 'STATEWIDE_380' && (
          <>
            <select value={cellFilter} onChange={(e) => setCellFilter(e.target.value)} className="px-3 py-1.5 border rounded text-sm bg-slate-50">
              <option value="ALL">All 19 Cells (380)</option>
              {availableCells.map((c) => <option key={c} value={c}>{c} (20)</option>)}
            </select>
            <select value={completenessFilter} onChange={(e) => setCompletenessFilter(e.target.value)} className="px-3 py-1.5 border rounded text-sm bg-slate-50">
              <option value="ALL">All Evidence (380)</option>
              <option value="COMPLETE_EVIDENCE">Complete Evidence (329)</option>
              <option value="PARTIAL_EVIDENCE">Partial Evidence (51)</option>
            </select>
            <select value={t234PrioFilter} onChange={(e) => setT234PrioFilter(e.target.value)} className="px-3 py-1.5 border rounded text-sm bg-amber-50 font-semibold text-amber-950">
              <option value="ALL">All Statewide Review Priorities (380)</option>
              <option value="PRIORITY_1_ADDITIONAL_EVIDENCE_OR_BOUNDARY_INSPECTION">Priority 1: Additional Evidence / Boundary (63)</option>
              <option value="PRIORITY_2_POSSIBLE_FIELD_BOUNDARY_ISSUES">Priority 2: Possible Boundary Issues (90)</option>
              <option value="PRIORITY_3_LAND_USE_UNCERTAINTY">Priority 3: Land-Use Uncertainty (30)</option>
              <option value="PRIORITY_4_ROUTINE_VERIFICATION">Priority 4: Routine Verification (197)</option>
            </select>
            <select value={t239GovFilter} onChange={(e) => setT239GovFilter(e.target.value)} className="px-3 py-1.5 border rounded text-sm bg-rose-50 font-semibold text-rose-950">
              <option value="ALL">All 2nd-Review Governance Tiers (380)</option>
              <option value="TIER_A_MANDATORY">Tier A: Mandatory Second Review (143)</option>
              <option value="TIER_B_ADVISORY">Tier B: Advisory QA Spot-Check Pool (74)</option>
              <option value="QA_SPOT_CHECK_14">Tier B Selected QA Spot-Check Sample (14)</option>
              <option value="SINGLE_REVIEWER_163">No Additional 2nd-Review Requirement (163)</option>
            </select>
            <select value={t230AiFilter} onChange={(e) => setT230AiFilter(e.target.value)} className="px-3 py-1.5 border rounded text-sm bg-purple-50 font-medium text-purple-900">
              <option value="ALL">All AI Advisory Filters ({pilot20Only ? '20' : '380'})</option>
              <option value="HIGH_PRIORITY_HUMAN_REVIEW">AI: High-Priority Review / Capped ({pilot20Only ? '8' : '152'})</option>
              <option value="POSSIBLE_BOUNDARY_ERRORS">AI: Possible Boundary Errors ({pilot20Only ? '5' : '142'})</option>
              <option value="POSSIBLE_AGRICULTURAL">AI: Possible Agricultural ({pilot20Only ? '16' : '324'})</option>
              <option value="POSSIBLE_COTTON">AI: Possible Cotton (0 — All Crop = UNKNOWN)</option>
              <option value="INSUFFICIENT_EVIDENCE">AI: Insufficient Evidence ({pilot20Only ? '1' : '51'})</option>
            </select>
          </>
        )}
        <button
          type="button"
          onClick={() => { setDatasetMode('PRIMARY_2144'); setPilot20Only(false); setT236PilotOnly(false); setT230AiFilter('ALL'); setT234PrioFilter('ALL'); setQueueFilter('READY_FOR_HUMAN_REVIEW'); setBatchFilter('ALL'); setStatusFilter('NOT_REVIEWED'); }}
          className="px-3 py-1.5 rounded text-sm font-medium bg-emerald-600 text-white hover:bg-emerald-700"
        >
          Ready Queue Session (489)
        </button>
        <button
          type="button"
          onClick={() => { setDatasetMode('STATEWIDE_380'); setPilot20Only((v) => !v); setT236PilotOnly(false); setT230AiFilter('ALL'); setT234PrioFilter('ALL'); setCellFilter('ALL'); setCompletenessFilter('ALL'); }}
          className={`px-3 py-1.5 rounded text-sm font-medium ${datasetMode === 'STATEWIDE_380' && pilot20Only ? 'bg-indigo-700 text-white' : 'bg-indigo-100 text-indigo-800 hover:bg-indigo-200'}`}
        >
          Pilot 20 (19 Cells)
        </button>
        <button
          type="button"
          onClick={() => { setDatasetMode('STATEWIDE_380'); setT236PilotOnly((v) => !v); setPilot20Only(false); setT230AiFilter('ALL'); setT234PrioFilter('ALL'); setCellFilter('ALL'); setCompletenessFilter('ALL'); }}
          className={`px-3 py-1.5 rounded text-sm font-medium ${datasetMode === 'STATEWIDE_380' && t236PilotOnly ? 'bg-teal-700 text-white' : 'bg-teal-100 text-teal-900 hover:bg-teal-200'}`}
        >
          Task 236 Stratified Pilot (20)
        </button>
        <span className="text-xs text-slate-500 self-center ml-auto">Showing {filtered.length} candidates</span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-white rounded-xl border overflow-hidden h-[540px]">
          <div ref={mapContainerRef} className="w-full h-full" />
        </div>

        <div className="bg-white rounded-xl border p-4 space-y-3 overflow-y-auto max-h-[540px]">
          {selectedFeature && draft ? (
            <>
              <div className="flex items-center justify-between">
                <h2 className="font-bold text-slate-900">{selectedFeature.properties.candidate_id}</h2>
                <div className="flex gap-1">
                  <button
                    onClick={() => {
                      const idx = filtered.findIndex((f) => f.properties.candidate_id === selectedId);
                      if (idx > 0) setSelectedId(filtered[idx - 1].properties.candidate_id);
                    }}
                    className="p-1 border rounded hover:bg-slate-100"
                  ><ChevronLeft className="w-4 h-4" /></button>
                  <button
                    onClick={() => {
                      const idx = filtered.findIndex((f) => f.properties.candidate_id === selectedId);
                      if (idx >= 0 && idx < filtered.length - 1) setSelectedId(filtered[idx + 1].properties.candidate_id);
                    }}
                    className="p-1 border rounded hover:bg-slate-100"
                  ><ChevronRight className="w-4 h-4" /></button>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs bg-slate-50 p-2 rounded">
                <div>Area: <b>{Number(selectedFeature.properties.area_ha || 0).toFixed(2)} ha</b></div>
                <div>Compactness: <b>{Number(selectedFeature.properties.compactness || 0).toFixed(2)}</b></div>
                {datasetMode === 'STATEWIDE_380' ? (
                  <>
                    <div>Cell: <b>{selectedFeature.properties.grid_id}</b></div>
                    <div>Evidence: <b>{t225Comp[selectedFeature.properties.candidate_id]?.status || 'COMPLETE_EVIDENCE'}</b></div>
                  </>
                ) : (
                  <>
                    <div>W2 NDVI: <b>{Number(selectedFeature.properties.w2_ndvi_mean || 0).toFixed(3)}</b></div>
                    <div>WorldCereal: <b>{Number(selectedFeature.properties.worldcereal_crop_pct || 0).toFixed(1)}%</b></div>
                  </>
                )}
              </div>

              <div className="border rounded p-2 bg-slate-50 space-y-1.5">
                <div className="text-[11px] font-semibold text-slate-700">Multi-Sensor Seasonal Evidence (10m EPSG:6933)</div>
                {datasetMode === 'STATEWIDE_380' && t225Comp[selectedFeature.properties.candidate_id]?.status === 'PARTIAL_EVIDENCE' && (
                  <div className="text-[10px] text-orange-800 bg-orange-50 border border-orange-300 rounded p-1.5 font-medium">
                    PARTIAL_EVIDENCE ({t225Comp[selectedFeature.properties.candidate_id]?.valid_pct}% valid pixels across {t225Comp[selectedFeature.properties.candidate_id]?.panels}/8 panels): Some seasonal panels contain edge or cloud NoData. You may mark UNCERTAIN if boundary/crop is ambiguous.
                  </div>
                )}
                <div className="text-[10px] text-amber-800 bg-amber-50 border border-amber-200 rounded p-1.5">
                  Satellite-derived spectral and SAR features provide contextual crop evidence. They do not independently establish verified crop identity or field boundaries. 10 m pixels may not resolve narrow bunds or small plots.
                </div>
                {datasetMode === 'STATEWIDE_380' && showEnhancedChip && (
                  <div className="text-[10px] text-teal-900 bg-teal-50 border border-teal-300 rounded p-1.5 font-medium">
                    SUPPLEMENTARY EVIDENCE NOTICE: Top Row shows Multi-Index False-Colour (R=BSI, G=NDVI, B=NDMI) — NOT natural-colour RGB. Bottom Row shows Uncalibrated Sentinel-1 GRD Digital Numbers (VV_DN/VH_DN) — NOT calibrated sigma0 dB.
                  </div>
                )}
                {chipError ? (
                  <div className="p-2 bg-red-50 border border-red-200 rounded text-[11px] text-red-700 font-medium">
                    MISSING_EVIDENCE: {datasetMode === 'STATEWIDE_380' ? `/data/task225_chips/${selectedFeature.properties.candidate_id}.png` : `/data/multisensor_chips/${selectedFeature.properties.candidate_id}.png`} unavailable.
                  </div>
                ) : (
                  <div className="space-y-1">
                    {datasetMode === 'STATEWIDE_380' && (
                      <div className="flex flex-wrap justify-between gap-1">
                        <button
                          type="button"
                          onClick={() => setSideBySideChips((v) => !v)}
                          className={`text-[10px] px-2 py-0.5 rounded border font-medium ${sideBySideChips ? 'bg-indigo-700 text-white border-indigo-800' : 'bg-indigo-50 text-indigo-900 border-indigo-300 hover:bg-indigo-100'}`}
                        >
                          {sideBySideChips ? 'Side-by-Side Original + Enhanced: ON' : 'Side-by-Side Original + Enhanced: OFF'}
                        </button>
                        <button
                          type="button"
                          onClick={() => { setShowEnhancedChip((v) => !v); setShowAnnotatedChip(false); setSideBySideChips(false); }}
                          className={`text-[10px] px-2 py-0.5 rounded border font-medium ${showEnhancedChip ? 'bg-teal-700 text-white border-teal-800' : 'bg-teal-50 text-teal-900 border-teal-300 hover:bg-teal-100'}`}
                        >
                          {showEnhancedChip ? 'Viewing Task 235 Enhanced FCC+SAR (8-Panel)' : 'View Task 235 Enhanced FCC+SAR (8-Panel)'}
                        </button>
                        {t230AiMap[selectedFeature.properties.candidate_id]?.annotated_chip_url?.includes('task232') && (
                          <button
                            type="button"
                            onClick={() => { setShowAnnotatedChip((v) => !v); setShowEnhancedChip(false); setSideBySideChips(false); }}
                            className="text-[10px] px-2 py-0.5 rounded border bg-purple-50 text-purple-800 border-purple-200 font-medium hover:bg-purple-100"
                          >
                            {showAnnotatedChip ? 'View Original 8-Panel Chip' : 'View AI Annotated Chip'}
                          </button>
                        )}
                      </div>
                    )}
                    {datasetMode === 'STATEWIDE_380' && sideBySideChips ? (
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-1.5">
                        <div className="space-y-0.5">
                          <div className="text-[9px] font-semibold text-slate-600">Original Task 225 8-Panel (W1-W4 NDVI, NDMI, W2 VV)</div>
                          <img
                            src={`/data/task225_chips/${selectedFeature.properties.candidate_id}.png`}
                            alt="Multi-sensor evidence chip"
                            className="w-full rounded border"
                            onError={() => setChipError(true)}
                          />
                        </div>
                        <div className="space-y-0.5">
                          <div className="text-[9px] font-semibold text-teal-800">Enhanced Task 235 8-Panel (W1-W4 FCC + Uncalibrated SAR)</div>
                          <img
                            src={t230AiMap[selectedFeature.properties.candidate_id]?.enhanced_chip_url || `/data/task235_enhanced_chips/${selectedFeature.properties.candidate_id}_enhanced.png`}
                            alt="Enhanced FCC+SAR evidence chip"
                            className="w-full rounded border"
                            onError={() => setChipError(true)}
                          />
                        </div>
                      </div>
                    ) : (
                      <img
                        src={
                          datasetMode === 'STATEWIDE_380'
                            ? (showEnhancedChip
                                ? (t230AiMap[selectedFeature.properties.candidate_id]?.enhanced_chip_url || `/data/task235_enhanced_chips/${selectedFeature.properties.candidate_id}_enhanced.png`)
                                : (showAnnotatedChip && t230AiMap[selectedFeature.properties.candidate_id]
                                    ? t230AiMap[selectedFeature.properties.candidate_id].annotated_chip_url
                                    : `/data/task225_chips/${selectedFeature.properties.candidate_id}.png`))
                            : `/data/multisensor_chips/${selectedFeature.properties.candidate_id}.png`
                        }
                        alt="Multi-sensor evidence chip"
                        className="w-full rounded border"
                        onError={() => setChipError(true)}
                      />
                    )}
                  </div>
                )}
                {msProfiles[selectedFeature.properties.candidate_id] && (
                  <table className="w-full text-[10px] text-left border-collapse mt-1">
                    <thead><tr className="border-b text-slate-500"><th className="py-0.5">Win</th><th>NDVI</th><th>EVI</th><th>NDMI</th><th>VV(dB)</th></tr></thead>
                    <tbody>
                      {msProfiles[selectedFeature.properties.candidate_id].map((p: any) => (
                        <tr key={p.window} className="border-b">
                          <td className="py-0.5 font-mono">{p.window.slice(0, 2)}</td>
                          <td>{p.ndvi}</td><td>{p.evi}</td><td>{p.ndmi}</td><td>{p.vv_db}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>

              {t230AiMap[selectedFeature.properties.candidate_id] && (
                <div className="bg-purple-50 border border-purple-300 rounded p-2.5 text-[11px] text-slate-800 space-y-1.5">
                  <div className="flex items-center justify-between border-b border-purple-200 pb-1">
                    <span className="font-bold text-purple-950">AI Advisory Analysis (Task 232/233 Corrected)</span>
                    <span className="px-1.5 py-0.5 rounded bg-purple-200 text-purple-900 font-semibold text-[10px]">
                      Rank #{pilot20Only ? t230AiMap[selectedFeature.properties.candidate_id].priority_rank : (t230AiMap[selectedFeature.properties.candidate_id].priority_rank_380 || t230AiMap[selectedFeature.properties.candidate_id].priority_rank)}/{pilot20Only ? '20' : '380'} • Conf: {t230AiMap[selectedFeature.properties.candidate_id].ai_confidence_level}
                    </span>
                  </div>
                  <div className="grid grid-cols-1 gap-1 text-[10px] bg-white p-1.5 rounded border border-purple-100">
                    <div className="flex justify-between"><span className="text-slate-500">Review Priority Tier:</span><b className="text-amber-900 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].review_priority_tier} (#{t230AiMap[selectedFeature.properties.candidate_id].global_queue_order}/380)</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">Active Priority Flags:</span><b className="text-amber-800 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].active_priority_flags}</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">Task 237 Feature-Based Boundary (Method C):</span><b className="text-purple-950 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].task237_draft_boundary_recommendation}</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">Task 237 Feature-Based Land-Use (Method C):</span><b className="text-purple-950 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].task237_draft_land_use_recommendation}</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">{t230AiMap[selectedFeature.properties.candidate_id].in_task236_pilot_20 ? 'Task 241 Original Direct Vision (Method A):' : 'Task 241 Original Unmasked CV (Preserved):'}</span><b className="text-teal-900 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].task241_visual_boundary_assessment} / {t230AiMap[selectedFeature.properties.candidate_id].task241_visual_land_use_assessment}</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">Task 242 Independent Audit Finding:</span><b className="text-blue-900 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].task242_audit_status || 'AUDITED'}</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">Task 243 Fixed-4px 2D CV (Preserved):</span><b className="text-emerald-900 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].task243_corrected_boundary || 'PENDING'} / {t230AiMap[selectedFeature.properties.candidate_id].task243_corrected_land_use || 'PENDING'}</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">Task 244 Separated-Ring + 10m LOSO CV (Method M3):</span><b className="text-emerald-950 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].task244_boundary_assessment || 'PENDING'} / {t230AiMap[selectedFeature.properties.candidate_id].task244_land_use_assessment || 'PENDING'}</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">Task 244 LOSO Edge Support (10m / 20m • 1-Side Share):</span><b className="text-slate-900 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].task244_loso_10m ?? '-'} / {t230AiMap[selectedFeature.properties.candidate_id].task244_loso_20m ?? '-'} • {t230AiMap[selectedFeature.properties.candidate_id].task244_single_side_energy_share_10m !== undefined ? `${(Number(t230AiMap[selectedFeature.properties.candidate_id].task244_single_side_energy_share_10m) * 100).toFixed(1)}%` : '-'}</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">Polygon-Interior Coverage (10m Valid Px):</span><b className="text-slate-900 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].task243_min_native_valid_opt_px ?? '-'} / {t230AiMap[selectedFeature.properties.candidate_id].task243_native_10m_poly_px ?? '-'} px ({t230AiMap[selectedFeature.properties.candidate_id].task243_poly_valid_opt_pct_min ?? 100}% valid)</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">Task 243 Attention &amp; Confidence Tier:</span><b className="text-amber-900 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].task243_attention_priority || 'MANDATORY_HUMAN_ATTENTION'} ({t230AiMap[selectedFeature.properties.candidate_id].task243_confidence_tier || 'CAPPED'})</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">Human Review Status (Separate):</span><b className="text-slate-900 font-mono">{draft.boundary_status} (UNVERIFIED)</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">AI Crop (Mandatory):</span><b className="text-purple-900 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].ai_crop_recommendation}</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">Seasonal Phenology:</span><b className="text-indigo-900 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].seasonal_phenology_profile}</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">Evidence Completeness:</span><b className="text-slate-900 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].evidence_status} ({t230AiMap[selectedFeature.properties.candidate_id].valid_pixel_pct}%)</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">Peak Window Contrast:</span><b className="text-slate-900 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].peak_window_selected} ({t230AiMap[selectedFeature.properties.candidate_id].peak_window_edge_contrast})</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">W2 SAR VV (Uncalibrated DN):</span><b className="text-slate-700 font-mono">{t230AiMap[selectedFeature.properties.candidate_id].w2_vv_uncalibrated_grd_dn} (Not sigma0 dB)</b></div>
                    <div className="flex justify-between"><span className="text-slate-500">Original Task 237 2nd-Review Flag:</span><b className="text-slate-700 font-mono">{String(t230AiMap[selectedFeature.properties.candidate_id].original_task237_second_review_flag)} (Preserved)</b></div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">Task 239 Governance Indicator:</span>
                      <b className="text-rose-900 font-mono">
                        {(draft.boundary_status === 'BOUNDARY_UNCERTAIN' || draft.boundary_status === 'BOUNDARY_NEEDS_CORRECTION' || draft.boundary_status === 'REJECT_BOUNDARY')
                          ? 'MANDATORY_SECOND_REVIEW (ESCALATED_BY_PRIMARY)'
                          : t230AiMap[selectedFeature.properties.candidate_id].refined_second_review_tier === 'TIER_A_MANDATORY_SECOND_REVIEWER'
                          ? 'MANDATORY_SECOND_REVIEW (TIER_A)'
                          : t230AiMap[selectedFeature.properties.candidate_id].refined_second_review_tier === 'TIER_B_ADVISORY_SECOND_REVIEW_SPOT_CHECK'
                          ? (t230AiMap[selectedFeature.properties.candidate_id].qa_spot_check_selected ? 'ADVISORY_QA_SPOT_CHECK (SELECTED_14_OF_74)' : 'ADVISORY_QA_SPOT_CHECK (TIER_B_POOL)')
                          : 'NO_ADDITIONAL_SECOND_REVIEW_REQUIREMENT'}
                      </b>
                    </div>
                  </div>
                  <div className="text-[10px] space-y-1">
                    <div className="bg-rose-100/80 p-1 rounded text-rose-950">
                      <strong>Second-Review Governance Reason:</strong>{' '}
                      {(draft.boundary_status === 'BOUNDARY_UNCERTAIN' || draft.boundary_status === 'BOUNDARY_NEEDS_CORRECTION' || draft.boundary_status === 'REJECT_BOUNDARY')
                        ? `Escalated to MANDATORY SECOND REVIEW because primary reviewer selected ${draft.boundary_status}. (Base: ${t230AiMap[selectedFeature.properties.candidate_id].second_review_reason})`
                        : t230AiMap[selectedFeature.properties.candidate_id].second_review_reason}
                    </div>
                    <div className="bg-amber-100/80 p-1 rounded text-amber-950"><strong>Reason for Prioritisation:</strong> {t230AiMap[selectedFeature.properties.candidate_id].prioritisation_reason}</div>
                    {t230AiMap[selectedFeature.properties.candidate_id].visual_supporting_observations && (
                      <div className="bg-teal-100/80 p-1 rounded text-teal-950">
                        <strong>
                          {t230AiMap[selectedFeature.properties.candidate_id].in_task236_pilot_20
                            ? 'Task 241 Direct Multimodal Visual Inspection (Method A — Pilot 20):'
                            : 'Task 241 Original Unmasked 2D Assessment (Preserved):'}
                        </strong>{' '}
                        {t230AiMap[selectedFeature.properties.candidate_id].visual_supporting_observations}
                      </div>
                    )}
                    {t230AiMap[selectedFeature.properties.candidate_id].task243_changed_from_task241 && (
                      <div className="bg-orange-100 border border-orange-300 p-1 rounded text-orange-950">
                        <strong>CLASSIFICATION CHANGED AFTER TASK 243 POLYGON-MASK &amp; NODATA CORRECTION:</strong>{' '}
                        {t230AiMap[selectedFeature.properties.candidate_id].task243_reason_for_change}
                      </div>
                    )}
                    {(Number(t230AiMap[selectedFeature.properties.candidate_id].task243_max_opt_nodata_pct || 0) > 0 || Number(t230AiMap[selectedFeature.properties.candidate_id].task243_min_native_valid_opt_px || 99) < 30) && (
                      <div className="bg-red-100/80 border border-red-300 p-1 rounded text-red-950">
                        <strong>COVERAGE / NODATA WARNING:</strong>{' '}
                        Max panel RGB(25,25,25) NoData = {t230AiMap[selectedFeature.properties.candidate_id].task243_max_opt_nodata_pct ?? 0}% • Min valid 10m interior pixels = {t230AiMap[selectedFeature.properties.candidate_id].task243_min_native_valid_opt_px ?? '-'} px.
                      </div>
                    )}
                    {String(t230AiMap[selectedFeature.properties.candidate_id].task243_ui_visible_warnings || '').includes('UNRESOLVED_CROSS_METHOD_DISAGREEMENT') && (
                      <div className="bg-rose-100 border border-rose-300 p-1 rounded text-rose-950">
                        <strong>UNRESOLVED CROSS-METHOD DISAGREEMENT:</strong> Task 237 (Method C), Task 241, or Task 243 (Corrected Method B) assessments differ — requires explicit human verification.
                      </div>
                    )}
                    {t230AiMap[selectedFeature.properties.candidate_id].task244_changed_from_task243 && (
                      <div className="bg-indigo-100 border border-indigo-300 p-1 rounded text-indigo-950">
                        <strong>TASK 244 SLIVER / PERIPHERAL-SPLIT AUDIT CHANGE:</strong>{' '}
                        {t230AiMap[selectedFeature.properties.candidate_id].task244_reason_for_change}
                      </div>
                    )}
                    <div className="bg-slate-100 border border-slate-300 p-1 rounded text-slate-700">
                      <strong>Method M3 Limitation Notice:</strong> Separated boundary-ring + conservative immediate-10m Leave-One-Side-Out (LOSO) edge support prevents isolated 1-pixel slivers and 4-px erosion loss, but cannot resolve sub-10m earthen bunds or verify crop identity (<code>UNKNOWN_UNVERIFIED</code>).
                    </div>
                    <div className="bg-slate-200/80 p-1 rounded text-slate-800">
                      <strong>SAR SUPPORTING EVIDENCE NOTICE:</strong> W2 VV={t230AiMap[selectedFeature.properties.candidate_id].task243_w2_sar_vv_dn_mean ?? '-'} / VH={t230AiMap[selectedFeature.properties.candidate_id].task243_w2_sar_vh_dn_mean ?? '-'} (<code>UNCALIBRATED_SOURCE_GRD_DN_NOT_SIGMA0_DB</code> — never used as calibrated backscatter or crop gate).
                    </div>
                    <div><strong className="text-purple-950">Reason for Uncertainty:</strong> {t230AiMap[selectedFeature.properties.candidate_id].reason_for_uncertainty}</div>
                    <div><strong className="text-purple-950">Confidence Cap Status:</strong> {t230AiMap[selectedFeature.properties.candidate_id].confidence_cap_status}</div>
                    <div><strong className="text-purple-950">Supporting Evidence:</strong> {t230AiMap[selectedFeature.properties.candidate_id].supporting_evidence}</div>
                    <div><strong className="text-amber-800">Warnings / Contradictions:</strong> {t230AiMap[selectedFeature.properties.candidate_id].contradictory_evidence}</div>
                    <div><strong className="text-red-800">Missing Evidence &amp; SAR Notice:</strong> {t230AiMap[selectedFeature.properties.candidate_id].missing_evidence}</div>
                    <div className="bg-purple-100/70 p-1 rounded text-purple-950"><strong>Recommended Action:</strong> {t230AiMap[selectedFeature.properties.candidate_id].recommended_human_action}</div>
                  </div>
                  <div className="border-t border-purple-200 pt-1.5 space-y-1">
                    <div className="text-[10px] font-bold text-purple-950">Explicit Reviewer Draft Actions (Loads Draft Only — Still Requires Save Button):</div>
                    <div className="grid grid-cols-2 gap-1">
                      <button
                        type="button"
                        onClick={() => {
                          const ai = t230AiMap[selectedFeature.properties.candidate_id];
                          setDraft({
                            ...draft,
                            boundary_status: ai.ui_confirm_mapped_boundary || 'BOUNDARY_UNCERTAIN',
                            land_use_status: ai.ui_confirm_mapped_land_use || 'UNCERTAIN',
                            crop_identity: 'UNKNOWN_UNVERIFIED',
                            decision_action_source: 'HUMAN_CONFIRMED_AI_RECOMMENDATION',
                            notes: draft.notes || `Human-confirmed Task 237 draft (${ai.task237_draft_boundary_recommendation} / ${ai.task237_draft_land_use_recommendation}).`,
                          });
                        }}
                        className="px-2 py-1 rounded text-[10px] font-semibold bg-emerald-700 text-white hover:bg-emerald-800"
                      >
                        1. Confirm Recommendation
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setDraft({
                            ...draft,
                            decision_action_source: 'HUMAN_OVERRIDDEN_AI_RECOMMENDATION',
                            notes: draft.notes || 'Reviewer overriding AI draft recommendation after visual chip inspection: ',
                          });
                        }}
                        className="px-2 py-1 rounded text-[10px] font-semibold bg-blue-700 text-white hover:bg-blue-800"
                      >
                        2. Change Recommendation
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setDraft({
                            ...draft,
                            boundary_status: 'BOUNDARY_UNCERTAIN',
                            land_use_status: 'UNCERTAIN',
                            crop_identity: 'UNKNOWN_UNVERIFIED',
                            decision_action_source: 'HUMAN_MARKED_UNCERTAIN',
                            notes: draft.notes || 'Marked UNCERTAIN due to 10m resolution ambiguity or partial window coverage.',
                          });
                        }}
                        className="px-2 py-1 rounded text-[10px] font-semibold bg-amber-600 text-white hover:bg-amber-700"
                      >
                        3. Mark Uncertain
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setDraft({
                            ...draft,
                            boundary_status: 'BOUNDARY_UNCERTAIN',
                            crop_identity: 'UNKNOWN_UNVERIFIED',
                            decision_action_source: 'HUMAN_REQUESTED_ADDITIONAL_EVIDENCE',
                            notes: `[ADDITIONAL_EVIDENCE_REQUESTED] ${draft.notes || 'Requires field/cadastral or higher-resolution verification.'}`,
                          });
                        }}
                        className="px-2 py-1 rounded text-[10px] font-semibold bg-rose-700 text-white hover:bg-rose-800"
                      >
                        4. Request Additional Evidence
                      </button>
                    </div>
                  </div>
                </div>
              )}

              <div className="bg-slate-50 border border-slate-200 rounded p-2 text-[11px] text-slate-700 space-y-1">
                <div className="font-semibold text-slate-800">Reviewer Guidance (Boundary ≠ Crop Identity)</div>
                <div>• <strong>Boundary:</strong> Judge polygon edge alignment on W2 RGB/FCC/NDVI (10m pixels may blur narrow bunds).</div>
                <div>• <strong>Crop Identity:</strong> Keep <code>UNKNOWN_UNVERIFIED</code> unless independent evidence confirms cotton; NDVI, SAR &amp; WorldCereal are not cotton-specific.</div>
                <div>• <strong>AI Priority:</strong> Queue/confidence is review priority only, not a crop label or probability.</div>
              </div>

              <div className="space-y-2 text-sm">
                <label className="block text-xs font-semibold">Boundary Assessment</label>
                <select value={draft.boundary_status} onChange={(e) => setDraft({ ...draft, boundary_status: e.target.value as any })} className="w-full p-2 border rounded">
                  <option value="NOT_REVIEWED">NOT_REVIEWED</option>
                  <option value="BOUNDARY_ACCEPTED">ACCEPT_BOUNDARY (BOUNDARY_ACCEPTED)</option>
                  <option value="REJECT_BOUNDARY">REJECT_BOUNDARY</option>
                  <option value="BOUNDARY_NEEDS_CORRECTION">NEEDS_CORRECTION</option>
                  <option value="BOUNDARY_UNCERTAIN">UNCERTAIN (BOUNDARY_UNCERTAIN)</option>
                </select>

                <label className="block text-xs font-semibold">Land-Use Assessment</label>
                <select value={draft.land_use_status || 'UNCERTAIN'} onChange={(e) => setDraft({ ...draft, land_use_status: e.target.value as any })} className="w-full p-2 border rounded">
                  <option value="UNCERTAIN">UNCERTAIN</option>
                  <option value="AGRICULTURAL">AGRICULTURAL</option>
                  <option value="NON_AGRICULTURAL">NON_AGRICULTURAL</option>
                </select>

                <label className="block text-xs font-semibold">Crop Assessment (Provisional)</label>
                <select value={draft.crop_identity} onChange={(e) => setDraft({ ...draft, crop_identity: e.target.value as any })} className="w-full p-2 border rounded">
                  <option value="UNKNOWN_UNVERIFIED">UNKNOWN_UNVERIFIED</option>
                  <option value="COTTON_PENDING_EVIDENCE">COTTON_PENDING_EVIDENCE</option>
                  <option value="NON_COTTON_PENDING_EVIDENCE">NON_COTTON_PENDING_EVIDENCE</option>
                </select>

                <label className="block text-xs font-semibold">Second-Reviewer Verification Status (Separate from Primary Decision)</label>
                <select
                  value={draft.second_reviewer_decision || 'PENDING_SECOND_REVIEW'}
                  onChange={(e) => setDraft({ ...draft, second_reviewer_decision: e.target.value as any })}
                  className="w-full p-2 border rounded bg-slate-50 text-xs"
                >
                  <option value="PENDING_SECOND_REVIEW">PENDING_SECOND_REVIEW</option>
                  <option value="NOT_REQUIRED">NOT_REQUIRED (Single Review Sufficient)</option>
                  <option value="SECOND_REVIEW_CONFIRMED">SECOND_REVIEW_CONFIRMED</option>
                  <option value="SECOND_REVIEW_ESCALATED_OR_REVISED">SECOND_REVIEW_ESCALATED_OR_REVISED</option>
                </select>

                <input value={draft.evidence_source} onChange={(e) => setDraft({ ...draft, evidence_source: e.target.value })} placeholder="Evidence source (e.g., e-Panta, Field Survey)" className="w-full p-2 border rounded" />
                <input value={draft.reviewer} onChange={(e) => setDraft({ ...draft, reviewer: e.target.value })} placeholder="Reviewer initials" className="w-full p-2 border rounded" />
                <textarea value={draft.notes} onChange={(e) => setDraft({ ...draft, notes: e.target.value })} placeholder="Notes (required for uncertain, needs-correction, rejected, or AI-conflicting decisions)..." rows={2} className="w-full p-2 border rounded" />

                <div className="flex items-center justify-between text-[11px] text-slate-600">
                  <label className="flex items-center gap-1 cursor-pointer">
                    <input type="checkbox" checked={autoAdvanceOnSave} onChange={(e) => setAutoAdvanceOnSave(e.target.checked)} />
                    Auto-advance to next unreviewed after Save
                  </label>
                  {draft.decision_action_source && <span className="font-mono text-[10px] text-purple-800">Source: {draft.decision_action_source}</span>}
                </div>
                {lastAutoBackupAt && (
                  <div className="text-[10px] text-emerald-800 bg-emerald-50 border border-emerald-200 rounded p-1">
                    Auto-Backup Snapshot Saved: {lastAutoBackupAt}
                  </div>
                )}
                {reviews[draft.candidate_id]?.revision_history && reviews[draft.candidate_id].revision_history!.length > 0 && (
                  <div className="text-[10px] bg-slate-100 border rounded p-1.5 space-y-0.5">
                    <div className="font-semibold text-slate-700">Audit Revision History ({reviews[draft.candidate_id].revision_history!.length} previous):</div>
                    {reviews[draft.candidate_id].revision_history!.map((h, i) => (
                      <div key={i} className="text-slate-600 font-mono">
                        v{i + 1}: {h.boundary_status} / {h.land_use_status} by {h.reviewer} ({h.updated_at.slice(0, 19)})
                      </div>
                    ))}
                  </div>
                )}

                {saveError && <div className="text-xs text-red-600 font-medium">{saveError}</div>}
                <button onClick={saveReview} className="w-full py-2 bg-blue-600 text-white rounded-lg font-medium hover:bg-blue-700">
                  Save Review Decision
                </button>
              </div>
            </>
          ) : (
            <div className="text-sm text-slate-500">Select a candidate polygon on the map.</div>
          )}
        </div>
      </div>
    </div>
  );
};
