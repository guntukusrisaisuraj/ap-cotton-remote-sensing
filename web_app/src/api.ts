import {
  CountryMeta,
  DashboardSummaryResponse,
  DetectionResponse,
  FieldFeature,
  SavedFarm,
  StatewideDetectionSummaryResponse,
  UserProfile,
} from './types';

// Dynamically resolve API URL: supports Android (Capacitor), Cloud Run production, and local Vite dev proxy
const rawBase = import.meta.env.VITE_API_BASE_URL;
const API_BASE = rawBase ? `${rawBase.replace(/\/+$/, '')}/api` : '/api';

export function getAuthToken(): string | null {
  try {
    const raw = localStorage.getItem('agrisense_ap_cotton_session_v1');
    if (raw) {
      const parsed = JSON.parse(raw);
      return parsed.token || null;
    }
  } catch {}
  return null;
}

function authHeaders(): Record<string, string> {
  const token = getAuthToken();
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  return headers;
}

export async function loginUser(email: string, password: string): Promise<{ token: string; user: UserProfile }> {
  const res = await fetch(`${API_BASE}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: 'Authentication failed' }));
    throw new Error(err.error || 'Authentication failed');
  }
  return res.json();
}

export async function fetchDashboardSummary(): Promise<DashboardSummaryResponse> {
  const res = await fetch(`${API_BASE}/dashboard/summary`);
  if (!res.ok) throw new Error('Failed to load dashboard summary');
  return res.json();
}

export async function fetchStatewideSummary(): Promise<StatewideDetectionSummaryResponse> {
  const res = await fetch(`${API_BASE}/statewide/summary`);
  if (!res.ok) throw new Error('Failed to load statewide detection telemetry');
  return res.json();
}

export async function fetchLocations(): Promise<{ countries: CountryMeta[] }> {
  const res = await fetch(`${API_BASE}/locations`);
  if (!res.ok) throw new Error('Failed to load administrative locations');
  return res.json();
}

export async function fetchStateBoundaries(): Promise<{
  state: string;
  country: string;
  bbox: [number, number, number, number];
  geojson: any;
  districts_geojson: any;
}> {
  const res = await fetch(`${API_BASE}/boundaries/state`);
  if (!res.ok) throw new Error('Failed to load state boundaries');
  return res.json();
}

export async function fetchDistrictBoundary(district: string): Promise<{
  district: string;
  state: string;
  bbox: [number, number, number, number];
  center: [number, number];
  geojson: any;
}> {
  const res = await fetch(`${API_BASE}/boundaries/district?district=${encodeURIComponent(district)}`);
  if (!res.ok) throw new Error(`Failed to load boundary for ${district}`);
  return res.json();
}

export async function runFieldDetection(params: {
  state: string;
  district: string;
  include_pilot_regions?: boolean;
  include_experimental_pilot?: boolean;
  include_model_outputs?: boolean;
  min_score?: number;
}): Promise<DetectionResponse> {
  const res = await fetch(`${API_BASE}/detect`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error('Field detection request failed');
  return res.json();
}

export async function analyzeCustomPolygon(
  coordinates: [number, number][],
  name?: string
): Promise<{ status: string; feature: FieldFeature }> {
  const res = await fetch(`${API_BASE}/analyze-polygon`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ coordinates, name }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: 'Polygon analysis failed' }));
    throw new Error(err.error || 'Polygon analysis failed');
  }
  return res.json();
}

export async function fetchSavedFarms(): Promise<{
  count: number;
  total_area_ha: number;
  farms: SavedFarm[];
}> {
  const res = await fetch(`${API_BASE}/farms`);
  if (!res.ok) throw new Error('Failed to load saved farms');
  return res.json();
}

export async function saveFieldToFarms(payload: Partial<SavedFarm> & { field_id: string }): Promise<{
  status: string;
  farm: SavedFarm;
  farms: SavedFarm[];
}> {
  const res = await fetch(`${API_BASE}/farms`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error('Failed to save field to Farms');
  return res.json();
}

export async function deleteSavedFarm(farmId: string): Promise<{
  status: string;
  deleted_id: string;
  farms: SavedFarm[];
}> {
  const res = await fetch(`${API_BASE}/farms/${encodeURIComponent(farmId)}`, {
    method: 'DELETE',
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error('Failed to delete saved farm');
  return res.json();
}

export async function fetchModelInfo(): Promise<any> {
  const res = await fetch(`${API_BASE}/model/info`, { headers: authHeaders() });
  if (!res.ok) throw new Error('Failed to load ML model metadata');
  return res.json();
}

export async function runModelInference(params: { coordinates: [number, number][] }): Promise<any> {
  const res = await fetch(`${API_BASE}/model/predict`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify(params),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: 'Inference request failed' }));
    throw new Error(err.error || 'Inference request failed');
  }
  return res.json();
}
