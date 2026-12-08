export interface UserProfile {
  id: string;
  name: string;
  email: string;
  role: string;
  organization: string;
  region: string;
  last_login: string;
}

export interface DistrictMeta {
  name: string;
  district_id?: string;
  parent_historical_district?: string;
  is_inherited_boundary?: boolean;
  state: string;
  country: string;
  bbox: [number, number, number, number];
  center: [number, number];
  shapeISO?: string;
  shapeID?: string;
  processing_tiles_count?: number;
  coverage_status?: string;
  satellite_imagery_availability?: string;
  candidate_count: number;
  pilot_region_count: number;
  total_features: number;
  has_satellite_detections: boolean;
}

export interface StateMeta {
  name: string;
  code: string;
  bbox: [number, number, number, number];
  center: [number, number];
  district_count: number;
  districts: DistrictMeta[];
}

export interface CountryMeta {
  name: string;
  code: string;
  states: StateMeta[];
}

export interface FieldProperties {
  field_id: string;
  candidate_id: string;
  name?: string;
  layer_type: 'gpkg_field_candidate' | 'pilot_spectral_region' | 'user_drawn_field' | 'experimental_test_fixture' | 'experimental_model_output';
  provenance?: string;
  model_validation?: string;
  warning?: string;
  crop_label: string;
  classification: string;
  priority_level: 'High' | 'Medium' | 'Low' | 'Experimental';
  candidate_score: number;
  confidence_score?: number;
  normalized_score?: number;
  ranking?: number;
  ranking_category?: string;
  area_ha: number;
  area_m2: number;
  pixel_count?: number;
  positive_pixel_count?: number;
  polygon_positive_pixel_count?: number;
  scene_positive_pixel_count?: number;
  scene_positive_area_ha?: number;
  area_crs?: string;
  perimeter_m: number;
  compactness?: number;
  latitude: number;
  longitude: number;
  country: string;
  state: string;
  district: string;
  study_area_status: string;
  source_scene: string;
  acquisition_date: string;
  review_status: string;
  verification_status: string;
  ndvi: number;
  ndvi_min?: number;
  ndvi_max?: number;
  evi: number;
  savi: number;
  ndre: number;
  ndwi: number;
  ndbi: number;
  persistence_fraction?: number;
  data_source_mode?: string;
  bbox?: [number, number, number, number];
}

export interface FieldFeature {
  type: 'Feature';
  id: string;
  geometry: {
    type: string;
    coordinates: any;
    geometries?: any[];
  };
  properties: FieldProperties;
}

export interface DetectionSummary {
  candidate_polygons_count: number;
  candidate_polygons_area_ha: number;
  pilot_spectral_regions_count: number;
  pilot_spectral_regions_area_ha: number;
  experimental_model_output_count: number;
  experimental_model_output_area_ha: number;
  verified_cotton_area_ha: number;
  experimental_pilot_count?: number;
  area_calculation_method?: string;
  high_priority_count: number;
  medium_priority_count: number;
  low_priority_count: number;
  source_scenes: string[];
  acquisition_dates: string[];
  scientific_notice: string;
  coverage_status?: string;
}

export interface DetectionResponse {
  status: string;
  country: string;
  state: string;
  district: string;
  coverage_status?: string;
  processing_tiles_count?: number;
  timestamp: string;
  district_bbox: [number, number, number, number];
  fields_bbox: [number, number, number, number];
  summary: DetectionSummary;
  geojson: {
    type: 'FeatureCollection';
    features: FieldFeature[];
  };
}

export interface SavedFarm {
  farm_id: string;
  field_id: string;
  name: string;
  crop_type: string;
  country: string;
  state: string;
  district: string;
  area_ha: number;
  latitude: number;
  longitude: number;
  candidate_score: number;
  priority_level: 'High' | 'Medium' | 'Low' | 'Experimental';
  classification: string;
  ndvi: number;
  evi: number;
  savi: number;
  ndre: number;
  ndwi: number;
  source_scene: string;
  acquisition_date: string;
  added_at: string;
  notes: string;
  geometry: any;
}

export interface ActivityItem {
  id: string;
  action: string;
  target: string;
  details: string;
  timestamp: string;
  status: string;
}

export interface DashboardSummaryResponse {
  metrics: {
    total_detected_fields: number;
    in_state_candidate_polygons: number;
    pilot_spectral_regions: number;
    total_source_registry_candidates: number;
    excluded_out_of_state_candidates: number;
    total_detected_area_ha: number;
    in_state_candidates_area_ha: number;
    pilot_spectral_area_ha: number;
    saved_farms_count: number;
    verified_ap_districts: number;
    high_priority_count: number;
    medium_priority_count: number;
    low_priority_count: number;
    rf_model_cotton_pixels_in_pilot: number;
  };
  district_summary: {
    district: string;
    candidate_count: number;
    pilot_region_count: number;
    total_area_ha: number;
    high_priority: number;
    medium_priority: number;
    low_priority: number;
    status: string;
  }[];
  recent_activity: ActivityItem[];
  saved_farms_preview: SavedFarm[];
}

export interface DistrictStatewideSummary {
  district: string;
  display_name: string;
  district_id?: string;
  parent_historical_district?: string;
  processing_tiles_count: number;
  imagery_status: string;
  detection_status: string;
  source_scenes: string[];
  observation_dates: string[];
  cloud_cover_pct: number | null;
  valid_land_pixels: number;
  experimental_polygons_count: number;
  experimental_detected_area_ha: number;
  model_confidence_summary: string;
  missing_reason: string | null;
  acquisition_plan: string | null;
  model_validation: string;
  provenance: string;
}

export interface StatewideDetectionSummaryResponse {
  status: string;
  state: string;
  total_districts: number;
  districts_with_authentic_imagery: number;
  districts_successfully_processed: number;
  districts_with_experimental_detections: number;
  districts_pending_imagery: number;
  total_statewide_experimental_polygons: number;
  total_statewide_experimental_area_ha: number;
  model_validation_warning: string;
  districts: DistrictStatewideSummary[];
}

export type ActivePage = 'home' | 'statewide' | 'explore' | 'farms' | 'profile' | 'research' | 'field-review' | 'nass-stats' | 'prototype';
