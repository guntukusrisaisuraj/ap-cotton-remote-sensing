import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  ExternalLink,
  Filter,
  Info,
  Layers,
  MapPin,
  RefreshCw,
  Satellite,
  Sliders,
  Sparkles,
} from 'lucide-react';
import { fetchStateBoundaries, fetchStatewideSummary, runFieldDetection } from '../api';
import {
  ActivePage,
  DistrictStatewideSummary,
  FieldFeature,
  StatewideDetectionSummaryResponse,
} from '../types';

interface StatewideDashboardProps {
  onNavigateExplore: (districtName: string) => void;
}

export const StatewideDashboard: React.FC<StatewideDashboardProps> = ({
  onNavigateExplore,
}) => {
  const [summaryData, setSummaryData] = useState<StatewideDetectionSummaryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filter state: 'ALL' | 'AUTHENTIC' | 'POSITIVE' | 'PENDING'
  const [filterMode, setFilterMode] = useState<'ALL' | 'AUTHENTIC' | 'POSITIVE' | 'PENDING'>('ALL');
  const [selectedDistrictName, setSelectedDistrictName] = useState<string>('ALL');
  const [opacity, setOpacity] = useState<number>(0.35); // Orange fill opacity slider (default 35%)

  // Leaflet Map state
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapInstanceRef = useRef<L.Map | null>(null);
  const districtsGeoJsonLayerRef = useRef<L.GeoJSON | null>(null);
  const orangePolygonsLayerRef = useRef<L.GeoJSON | null>(null);

  // Polygons data from /api/detect?district=All Districts
  const [experimentalFeatures, setExperimentalFeatures] = useState<FieldFeature[]>([]);
  const [loadingPolygons, setLoadingPolygons] = useState(false);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchStatewideSummary();
      setSummaryData(res);
    } catch (err: any) {
      setError(err.message || 'Failed to load statewide detection telemetry.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  // Initialize Map
  useEffect(() => {
    if (!mapContainerRef.current || mapInstanceRef.current) return;

    const map = L.map(mapContainerRef.current, {
      center: [15.9129, 79.74],
      zoom: 7,
      zoomControl: true,
    });

    L.tileLayer(
      'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
      {
        maxZoom: 19,
        attribution: 'Imagery &copy; Esri',
      }
    ).addTo(map);

    mapInstanceRef.current = map;

    // Load district boundary geometries
    fetchStateBoundaries()
      .then((res) => {
        if (!mapInstanceRef.current) return;
        const dLayer = L.geoJSON(res.districts_geojson, {
          style: (feature: any) => {
            const dname = feature?.properties?.district_name || '';
            const isAuth = dname === 'YSR' || dname === 'Sri Potti Sriramulu Nellore' || dname === 'Kakinada';
            return {
              color: isAuth ? '#FF8C00' : '#d99b26',
              weight: isAuth ? 2 : 1.2,
              opacity: isAuth ? 0.9 : 0.45,
              fillColor: isAuth ? '#FF8C00' : '#ffffff',
              fillOpacity: isAuth ? 0.08 : 0.02,
            };
          },
          onEachFeature: (feature: any, layer: L.Layer) => {
            const p = feature?.properties || {};
            layer.bindTooltip(
              `<div style="font-family: Inter, sans-serif; font-size: 11px;">
                <strong>${p.district_name || 'District'}</strong><br/>
                <span>Status: <b>${p.district_name === 'YSR' || p.district_name === 'Sri Potti Sriramulu Nellore' ? 'Authentic Imagery Detections' : (p.district_name === 'Kakinada' ? 'Authentic Imagery (Water-only)' : 'Satellite Data Pending')}</b></span>
              </div>`,
              { sticky: true }
            );
            layer.on('click', () => {
              setSelectedDistrictName(p.district_name);
            });
          },
        }).addTo(mapInstanceRef.current);
        districtsGeoJsonLayerRef.current = dLayer;
      })
      .catch(() => {});

    // Fetch all experimental orange model detection polygons
    setLoadingPolygons(true);
    runFieldDetection({
      state: 'Andhra Pradesh',
      district: 'All Districts',
      include_pilot_regions: false,
      include_experimental_pilot: false,
      include_model_outputs: true,
      min_score: 0,
    })
      .then((detRes) => {
        const exp = detRes.geojson.features.filter(
          (f) => f.properties.layer_type === 'experimental_model_output'
        );
        setExperimentalFeatures(exp);
      })
      .catch((err) => {
        console.error('Failed to load experimental polygons:', err);
      })
      .finally(() => {
        setLoadingPolygons(false);
      });

    return () => {
      map.remove();
      mapInstanceRef.current = null;
    };
  }, []);

  // Render orange detection polygons on map with user-adjustable opacity
  useEffect(() => {
    const map = mapInstanceRef.current;
    if (!map) return;

    if (orangePolygonsLayerRef.current) {
      map.removeLayer(orangePolygonsLayerRef.current);
      orangePolygonsLayerRef.current = null;
    }

    if (experimentalFeatures.length === 0) return;

    // Filter features if a specific district is selected
    const featuresToShow = selectedDistrictName === 'ALL'
      ? experimentalFeatures
      : experimentalFeatures.filter((f) => {
          const fd = f.properties.district.toLowerCase();
          const qd = selectedDistrictName.toLowerCase();
          const matchYsr = (qd.indexOf('ysr') !== -1 || qd.indexOf('kadapa') !== -1) && (fd.indexOf('ysr') !== -1 || fd.indexOf('kadapa') !== -1);
          const matchNellore = qd.indexOf('nellore') !== -1 && fd.indexOf('nellore') !== -1;
          return fd === qd || matchYsr || matchNellore;
        });

    if (featuresToShow.length === 0) return;

    const layer = L.geoJSON(
      {
        type: 'FeatureCollection',
        features: featuresToShow,
      } as any,
      {
        style: () => ({
          color: '#FF8C00', // Clear Orange #FF8C00
          weight: 2, // 2px border
          opacity: 0.95, // 95% border opacity
          fillColor: '#FF8C00',
          fillOpacity: opacity, // User-controlled fill opacity slider (default 35%)
        }),
        onEachFeature: (feature: any, l: L.Layer) => {
          const p = feature.properties;
          l.bindTooltip(
            `<div style="font-family: Inter, sans-serif; font-size: 11.5px; line-height: 1.4;">
              <strong style="color: #c2410c;">${p.name || p.field_id}</strong><br/>
              <span style="color:#b91c1c; font-weight:bold; font-size:10px;">⚠️ NOT VALIDATED FOR ANDHRA PRADESH</span><br/>
              <span>District: <b>${p.district}</b></span><br/>
              <span>Projected Area: <b>${p.area_ha} ha</b> (${p.area_m2} m² via ${p.area_crs || 'UTM'})</span><br/>
              <span>Scene: <b>${p.source_scene}</b></span>
            </div>`,
            { sticky: true }
          );
        },
      }
    ).addTo(map);

    orangePolygonsLayerRef.current = layer;
  }, [experimentalFeatures, opacity, selectedDistrictName]);

  const displayedDistricts = (summaryData?.districts || []).filter((d) => {
    if (filterMode === 'AUTHENTIC') {
      return d.imagery_status === 'AUTHENTIC_IMAGERY_AVAILABLE';
    }
    if (filterMode === 'POSITIVE') {
      return d.experimental_polygons_count > 0;
    }
    if (filterMode === 'PENDING') {
      return d.imagery_status === 'SATELLITE_DATA_PENDING';
    }
    return true;
  });

  return (
    <div className="min-h-screen bg-[#f7f7f2] px-4 sm:px-8 py-6 flex flex-col gap-6">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl sm:text-3xl font-extrabold text-stone-900 tracking-tight">
              Statewide Cotton Detection Dashboard
            </h1>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-orange-100 text-orange-800 border border-orange-300">
              All 26 AP Districts
            </span>
          </div>
          <p className="text-xs sm:text-sm text-stone-600 mt-1 max-w-3xl">
            Statewide detection audit covering all 26 official Andhra Pradesh districts. Inspect authentic Sentinel-2 Level-2A imagery availability, observation dates, valid land pixel counts, and experimental model outputs.
          </p>
        </div>

        <button
          onClick={loadData}
          disabled={loading}
          className="self-start sm:self-auto px-4 py-2 rounded-xl bg-white border border-stone-200 text-stone-700 hover:bg-stone-50 text-xs font-semibold flex items-center gap-2 shadow-sm transition"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-orange-600' : ''}`} />
          <span>Refresh Telemetry</span>
        </button>
      </div>

      {/* Mandatory Scientific Integrity & Model Validation Notice Banner */}
      <div className="bg-amber-50/95 border border-amber-300 rounded-2xl p-4 sm:p-5 flex items-start gap-3.5 shadow-sm">
        <AlertTriangle className="w-5 h-5 text-amber-700 shrink-0 mt-0.5" />
        <div className="text-xs sm:text-sm text-amber-950 space-y-1">
          <div className="font-extrabold text-amber-900 uppercase tracking-wide flex items-center gap-2">
            <span>MODEL INTEGRITY &amp; SCIENTIFIC TRANSPARENCY NOTICE</span>
            <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-amber-200 text-amber-900">
              MODEL_NOT_VALIDATED_FOR_AP
            </span>
          </div>
          <p className="leading-relaxed text-amber-900/90">
            The underlying Random Forest model was trained strictly on Central Asian (Xinjiang / Tarim Basin) multispectral samples and has <strong>NOT</strong> been independently validated against authentic Andhra Pradesh ground truth. All model predictions are labeled strictly as <strong>EXPERIMENTAL_MODEL_OUTPUT</strong> and must <strong>NEVER</strong> be represented as verified cotton acreage (verified AP cotton acreage is strictly <strong>0.00 ha</strong>). Authoritative area is computed from projected UTM geometry ($m^2 / 10,000$). The earlier 12.29 ha figure used an erroneous 10 m pixel assumption (0.01 ha/pixel) rather than the authentic 20 m Sentinel-2 pixel footprint.
          </p>
        </div>
      </div>

      {/* 4 Metric Summary Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white rounded-2xl p-4 sm:p-5 border border-stone-200/90 shadow-sm">
          <span className="text-[11px] font-bold uppercase tracking-wider text-stone-500 block mb-1">
            Total AP Districts
          </span>
          <div className="text-3xl font-extrabold text-stone-900">
            {summaryData?.total_districts ?? 26}
          </div>
          <div className="text-xs text-stone-500 mt-1 flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-stone-400" />
            <span>Excludes Yanam (Puducherry UT)</span>
          </div>
        </div>

        <div className="bg-white rounded-2xl p-4 sm:p-5 border border-stone-200/90 shadow-sm">
          <span className="text-[11px] font-bold uppercase tracking-wider text-stone-500 block mb-1">
            Authentic Imagery Available
          </span>
          <div className="text-3xl font-extrabold text-stone-900">
            {summaryData?.districts_with_authentic_imagery ?? 3}
            <span className="text-sm font-medium text-stone-400 ml-1.5">/ 26</span>
          </div>
          <div className="text-xs text-emerald-700 font-semibold mt-1 flex items-center gap-1.5">
            <CheckCircle2 className="w-3.5 h-3.5" />
            <span>Kadapa, Nellore &amp; Kakinada</span>
          </div>
        </div>

        <div className="bg-white rounded-2xl p-4 sm:p-5 border border-stone-200/90 shadow-sm">
          <span className="text-[11px] font-bold uppercase tracking-wider text-stone-500 block mb-1">
            Experimental Polygons
          </span>
          <div className="text-3xl font-extrabold text-orange-600">
            {summaryData?.total_statewide_experimental_polygons ?? 49}
          </div>
          <div className="text-xs text-orange-800 font-semibold mt-1 flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-[#FF8C00]" />
            <span>5 Kadapa + 44 Nellore</span>
          </div>
        </div>

        <div className="bg-white rounded-2xl p-4 sm:p-5 border border-stone-200/90 shadow-sm">
          <span className="text-[11px] font-bold uppercase tracking-wider text-stone-500 block mb-1">
            Experimental Detected Area
          </span>
          <div className="text-3xl font-extrabold text-orange-600">
            {summaryData?.total_statewide_experimental_area_ha ?? 49.1571} <span className="text-base font-bold">ha</span>
          </div>
          <div className="text-[11px] text-stone-500 mt-1">
            <span>Projected UTM ($m^2 / 10,000$) &middot; 0.00 ha verified</span>
          </div>
        </div>
      </div>

      {/* Main Grid: Interactive Map with Orange Polygons (Left) + District Telemetry Table (Right) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Statewide Interactive Map Card (7 cols on desktop) */}
        <div className="lg:col-span-7 bg-white rounded-2xl border border-stone-200/90 p-4 shadow-sm flex flex-col gap-3">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-extrabold text-stone-900 flex items-center gap-2">
                <Satellite className="w-4 h-4 text-orange-600" />
                <span>Statewide Satellite Basemap &amp; Experimental Polygons</span>
              </h2>
              <p className="text-xs text-stone-500">
                Displaying authentic Sentinel-2 Level-2A experimental polygons in orange (#FF8C00).
              </p>
            </div>

            {/* Opacity Control Slider (Requirement 3) */}
            <div className="bg-stone-50 border border-stone-200 rounded-xl px-3 py-1.5 flex items-center gap-2.5">
              <Sliders className="w-3.5 h-3.5 text-stone-500" />
              <span className="text-xs font-semibold text-stone-700 shrink-0">
                Opacity: {Math.round(opacity * 100)}%
              </span>
              <input
                type="range"
                min="0.05"
                max="1.0"
                step="0.05"
                value={opacity}
                onChange={(e) => setOpacity(parseFloat(e.target.value))}
                className="w-24 accent-[#FF8C00] h-1.5 bg-stone-200 rounded-lg cursor-pointer"
              />
            </div>
          </div>

          {/* Leaflet Map Canvas */}
          <div className="relative rounded-xl overflow-hidden border border-stone-200 min-h-[460px] bg-stone-900">
            <div ref={mapContainerRef} className="w-full h-full min-h-[460px] z-10" />

            {/* Map Legend (Bottom-Left) */}
            <div className="absolute bottom-3 left-3 z-[400] bg-white/95 backdrop-blur-sm rounded-xl px-3.5 py-2.5 shadow-md border border-stone-200 text-xs space-y-1.5 font-medium">
              <div className="font-bold text-stone-800 text-[11px] uppercase tracking-wider">
                Map Symbology
              </div>
              <div className="flex items-center gap-2">
                <span className="w-3 h-3 rounded bg-[#FF8C00] border-2 border-orange-600 inline-block" />
                <span>Experimental Model Detections (Orange #FF8C00, 2px border)</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-3 h-0.5 bg-[#e09f3e] inline-block" />
                <span>District Administrative Boundaries</span>
              </div>
            </div>
          </div>
        </div>

        {/* District-wise Telemetry Table & Inspection (5 cols on desktop) */}
        <div className="lg:col-span-5 bg-white rounded-2xl border border-stone-200/90 shadow-sm flex flex-col max-h-[600px] overflow-hidden">
          <div className="p-4 border-b border-stone-100 flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-extrabold text-stone-900">
                All 26 Andhra Pradesh Districts
              </h2>
              <span className="text-xs text-stone-500 font-medium">
                {displayedDistricts.length} shown
              </span>
            </div>

            {/* Quick Filter Pills */}
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                onClick={() => setFilterMode('ALL')}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition ${
                  filterMode === 'ALL'
                    ? 'bg-stone-900 text-white'
                    : 'bg-stone-100 text-stone-600 hover:bg-stone-200'
                }`}
              >
                All (26)
              </button>
              <button
                onClick={() => setFilterMode('AUTHENTIC')}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition ${
                  filterMode === 'AUTHENTIC'
                    ? 'bg-emerald-800 text-white'
                    : 'bg-emerald-50 text-emerald-800 hover:bg-emerald-100'
                }`}
              >
                Authentic Imagery (3)
              </button>
              <button
                onClick={() => setFilterMode('POSITIVE')}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition ${
                  filterMode === 'POSITIVE'
                    ? 'bg-orange-600 text-white'
                    : 'bg-orange-50 text-orange-800 hover:bg-orange-100'
                }`}
              >
                Positive Detections (2)
              </button>
              <button
                onClick={() => setFilterMode('PENDING')}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition ${
                  filterMode === 'PENDING'
                    ? 'bg-amber-600 text-white'
                    : 'bg-amber-50 text-amber-800 hover:bg-amber-100'
                }`}
              >
                Pending Imagery (23)
              </button>
            </div>
          </div>

          {/* Scrollable District List */}
          <div className="flex-1 overflow-y-auto divide-y divide-stone-100 p-2">
            {displayedDistricts.map((d) => {
              const isSelected = selectedDistrictName === d.district;
              const isPositive = d.experimental_polygons_count > 0;
              const isAuthentic = d.imagery_status === 'AUTHENTIC_IMAGERY_AVAILABLE';

              return (
                <div
                  key={d.district}
                  onClick={() => setSelectedDistrictName(d.district)}
                  className={`p-3 rounded-xl transition cursor-pointer ${
                    isSelected
                      ? 'bg-orange-50 border border-orange-200'
                      : 'hover:bg-stone-50'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-1.5">
                        <strong className="text-sm text-stone-900 font-bold">
                          {d.display_name}
                        </strong>
                        {isPositive && (
                          <span className="px-1.5 py-0.5 rounded text-[10px] font-extrabold bg-orange-100 text-orange-900 border border-orange-300">
                            {d.experimental_polygons_count} Polygons
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-stone-500 mt-0.5">
                        Grid: {d.processing_tiles_count} processing tiles planned &middot; Parent: {d.parent_historical_district}
                      </div>
                    </div>

                    <div className="text-right shrink-0">
                      {isPositive ? (
                        <div className="text-xs font-extrabold text-orange-700">
                          {d.experimental_detected_area_ha} ha
                        </div>
                      ) : isAuthentic ? (
                        <span className="text-[11px] font-bold text-sky-700 bg-sky-50 px-2 py-0.5 rounded">
                          Water Footprint
                        </span>
                      ) : (
                        <span className="text-[10px] font-bold text-amber-700 bg-amber-50 px-2 py-0.5 rounded border border-amber-200">
                          SATELLITE_DATA_PENDING
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Observation dates or missing reason */}
                  <div className="mt-2 text-xs text-stone-600 bg-white/70 rounded-lg p-2 border border-stone-200/60 space-y-1">
                    {d.observation_dates.length > 0 ? (
                      <div className="flex items-center gap-1.5 text-stone-700">
                        <Clock className="w-3.5 h-3.5 text-stone-400 shrink-0" />
                        <span>Dates: <b>{d.observation_dates.join(', ')}</b></span>
                      </div>
                    ) : (
                      <div className="text-stone-500">
                        <span>Reason: <b>{d.missing_reason}</b></span>
                      </div>
                    )}
                    {d.acquisition_plan && (
                      <div className="text-[11px] text-stone-500">
                        Plan: {d.acquisition_plan}
                      </div>
                    )}
                  </div>

                  {/* Action: Open in Explore Page */}
                  <div className="mt-2 flex items-center justify-end">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        onNavigateExplore(d.district);
                      }}
                      className="text-xs font-semibold text-emerald-800 hover:text-emerald-950 flex items-center gap-1"
                    >
                      <span>Inspect in Field Detection Map</span>
                      <ArrowRight className="w-3 h-3" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
};
