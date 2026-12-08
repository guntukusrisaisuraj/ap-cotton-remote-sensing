import React, { useState } from "react";

export type ReviewStatus = "VERIFIED" | "NEEDS_REVIEW" | "UNKNOWN";

export interface DraftBoundaryAnnotation {
  field_id: string;
  district: string;
  grid_cell_id: string;
  reference_source: string;
  reference_resolution_m: number;
  reference_date: string;
  reviewer_id: string;
  review_status: ReviewStatus;
  training_eligible: boolean;
}

/**
 * TASK 382 — Non-Destructive Field-Boundary Annotation & Human-Review Panel.
 * Enforces:
 * - Draft-only edit/delete (VERIFIED records are locked).
 * - Explicit human reviewer_id + reference imagery resolution metadata.
 * - Sentinel-2 10m warning (auxiliary context only, not sub-meter boundary evidence).
 * - training_eligible=true ONLY for QA-approved VERIFIED sub-meter/GPS geometries.
 */
export const FieldBoundaryAnnotationPanel: React.FC = () => {
  const [annotations, setAnnotations] = useState<DraftBoundaryAnnotation[]>([]);
  const [fieldId, setFieldId] = useState("");
  const [district, setDistrict] = useState("");
  const [gridCellId, setGridCellId] = useState("");
  const [refSource, setRefSource] = useState("VHR_SUBMETER_BASEMAP");
  const [refResM, setRefResM] = useState<number>(0.5);
  const [refDate, setRefDate] = useState("2025-01-15");
  const [reviewerId, setReviewerId] = useState("");
  const [status, setStatus] = useState<ReviewStatus>("NEEDS_REVIEW");

  const handleCreateDraft = () => {
    if (!fieldId.trim() || !reviewerId.trim()) return;
    setAnnotations((prev) => [
      ...prev,
      {
        field_id: fieldId.trim(),
        district: district.trim() || "UNSPECIFIED",
        grid_cell_id: gridCellId.trim() || "UNSPECIFIED",
        reference_source: refSource,
        reference_resolution_m: refResM,
        reference_date: refDate,
        reviewer_id: reviewerId.trim(),
        review_status: "NEEDS_REVIEW",
        training_eligible: false,
      },
    ]);
    setFieldId("");
  };

  const handleDeleteDraft = (id: string) => {
    setAnnotations((prev) => prev.filter((a) => !(a.field_id === id && a.review_status !== "VERIFIED")));
  };

  return (
    <div className="p-4 rounded-xl border border-slate-700 bg-slate-900 text-slate-100 space-y-4">
      <div>
        <h2 className="text-lg font-semibold">AP Field-Boundary Annotation &amp; Human Review (Task 382)</h2>
        <p className="text-xs text-amber-300 mt-1">
          Reference Guard: Sentinel-2 10 m imagery is auxiliary temporal context only and must NOT be used as sole authoritative sub-meter boundary evidence.
        </p>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-sm">
        <input className="px-2 py-1 rounded bg-slate-800 border border-slate-700" placeholder="Field ID" value={fieldId} onChange={(e) => setFieldId(e.target.value)} />
        <input className="px-2 py-1 rounded bg-slate-800 border border-slate-700" placeholder="District" value={district} onChange={(e) => setDistrict(e.target.value)} />
        <input className="px-2 py-1 rounded bg-slate-800 border border-slate-700" placeholder="Grid Cell ID" value={gridCellId} onChange={(e) => setGridCellId(e.target.value)} />
        <input className="px-2 py-1 rounded bg-slate-800 border border-slate-700" placeholder="Human Reviewer ID" value={reviewerId} onChange={(e) => setReviewerId(e.target.value)} />
        <input className="px-2 py-1 rounded bg-slate-800 border border-slate-700" placeholder="Reference Source" value={refSource} onChange={(e) => setRefSource(e.target.value)} />
        <input className="px-2 py-1 rounded bg-slate-800 border border-slate-700" type="number" step="0.1" value={refResM} onChange={(e) => setRefResM(Number(e.target.value))} />
        <input className="px-2 py-1 rounded bg-slate-800 border border-slate-700" type="date" value={refDate} onChange={(e) => setRefDate(e.target.value)} />
        <select className="px-2 py-1 rounded bg-slate-800 border border-slate-700" value={status} onChange={(e) => setStatus(e.target.value as ReviewStatus)}>
          <option value="NEEDS_REVIEW">NEEDS_REVIEW</option>
          <option value="UNKNOWN">UNKNOWN</option>
          <option value="VERIFIED">VERIFIED (Requires QA)</option>
        </select>
      </div>

      <button onClick={handleCreateDraft} className="px-3 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 text-sm font-medium">
        Save Unverified Draft Polygon
      </button>

      <div className="text-xs text-slate-300">
        Drafts in session: <strong>{annotations.length}</strong> (Human-verified ground truth requires independent Task 381 Spatial QA).
        {annotations.map((a) => (
          <div key={a.field_id} className="flex items-center justify-between py-1 border-b border-slate-800">
            <span>{a.field_id} · {a.district} · {a.reference_source} ({a.reference_resolution_m}m) · {a.review_status}</span>
            {a.review_status !== "VERIFIED" && (
              <button onClick={() => handleDeleteDraft(a.field_id)} className="text-rose-400 hover:underline">Delete Draft</button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};

export default FieldBoundaryAnnotationPanel;
