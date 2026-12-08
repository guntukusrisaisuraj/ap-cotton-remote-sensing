import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import {
  Bookmark,
  CheckCircle2,
  Info,
  Loader2,
  MapPin,
  Scan,
  Sparkles,
  X,
} from 'lucide-react';
import {
  analyzeCustomPolygon,
  fetchDistrictBoundary,
  fetchLocations,
  fetchStateBoundaries,
  runFieldDetection,
} from '../api';
import {
  ActivePage,
  DetectionResponse,
  DistrictMeta,
  FieldFeature,
  SavedFarm,
} from '../types';

interface ExplorePageProps {
  initialDistrict?: string;
  initialFocusFarm?: SavedFarm | null;
  savedFarms: SavedFarm[];
  onSaveFarm: (feature: FieldFeature) => Promise<void>;
  onClearFocusFarm?: () => void;
  onNavigate?: (page: ActivePage) => void;
}

export const ExplorePage: React.FC<ExplorePageProps> = ({
  initialDistrict,
  initialFocusFarm,
  savedFarms,
  onSaveFarm,
  onClearFocusFarm,
  onNavigate,
}) => {
  // Location Filter State
  const [country] = useState('India');
  const [stateName, setStateName] = useState('Andhra Pradesh');
  const [districts, setDistricts] = useState<DistrictMeta[]>([]);
  const [selectedDistrict, setSelectedDistrict] = useState<string>(
    initialDistrict || 'YSR'
  );

  // Detection & Layer Controls
  const [includePilotRegions, setIncludePilotRegions] = useState(true);
  const [includeExperimentalPilot, setIncludeExperimentalPilot] = useState(false);
  const [includeModelOutputs, setIncludeModelOutputs] = useState(true);
  const [modelOutputOpacity, setModelOutputOpacity] = useState<number>(0.35); // User-adjustable orange fill opacity (0.05 to 1.0)
  const [detecting, setDetecting] = useState(false);
  const [detectionData, setDetectionData] = useState<DetectionResponse | null>(null);
  const [selectedFeature, setSelectedFeature] = useState<FieldFeature | null>(null);
  const [savingField, setSavingField] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Missing Field Selection ("Can't find your field?") Custom Polygon Drawing Mode
  const [drawMode, setDrawMode] = useState(false);
  const [drawnVertices, setDrawnVertices] = useState<[number, number][]>([]); // [lon, lat]
  const [customFieldName, setCustomFieldName] = useState('');
  const [analyzingCustom, setAnalyzingCustom] = useState(false);
  const [customFeatures, setCustomFeatures] = useState<FieldFeature[]>([]);

  // Leaflet Map Refs
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapInstanceRef = useRef<L.Map | null>(null);
  const stateBoundaryLayerRef = useRef<L.GeoJSON | null>(null);
  const districtBoundaryLayerRef = useRef<L.GeoJSON | null>(null);
  const polygonsLayerRef = useRef<L.GeoJSON | null>(null);
  const drawLayerGroupRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (initialDistrict) {
      setSelectedDistrict(initialDistrict);
    }
  }, [initialDistrict]);

  // Initialize Leaflet Map once
  useEffect(() => {
    if (!mapContainerRef.current || mapInstanceRef.current) return;

    const map = L.map(mapContainerRef.current, {
      center: [15.9129, 79.74],
      zoom: 7,
      zoomControl: true,
    });

    // Clean Esri World Imagery Satellite Layer matching Screenshots 2, 3, 4 & 5
    L.tileLayer(
      'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
      {
        maxZoom: 19,
        attribution: 'Imagery &copy; Esri',
      }
    ).addTo(map);

    drawLayerGroupRef.current = L.layerGroup().addTo(map);
    mapInstanceRef.current = map;

    // Load AP State Boundary subtle outline
    fetchStateBoundaries()
      .then((res) => {
        if (!mapInstanceRef.current) return;
        const stLayer = L.geoJSON(res.geojson, {
          style: {
            color: '#d99b26',
            weight: 1.2,
            opacity: 0.45,
            fillOpacity: 0.0,
          },
        }).addTo(mapInstanceRef.current);
        stateBoundaryLayerRef.current = stLayer;
      })
      .catch(() => {});

    // Load 13 Verified AP Districts
    fetchLocations()
      .then((res) => {
        const ap = res.countries?.[0]?.states?.[0];
        if (ap && ap.districts) {
          setDistricts(ap.districts);
        }
      })
      .catch(() => {});

    return () => {
      map.remove();
      mapInstanceRef.current = null;
    };
  }, []);

  // Handle Map Clicks for Custom Polygon Drawing ("Can't find your field?")
  useEffect(() => {
    const map = mapInstanceRef.current;
    if (!map) return;

    const handleMapClick = (e: L.LeafletMouseEvent) => {
      if (!drawMode) return;
      const lon = Number(e.latlng.lng.toFixed(6));
      const lat = Number(e.latlng.lat.toFixed(6));
      setDrawnVertices((prev) => [...prev, [lon, lat]]);
    };

    map.on('click', handleMapClick);
    return () => {
      map.off('click', handleMapClick);
    };
  }, [drawMode]);

  // Render live user-drawn vertices & polygon on map
  useEffect(() => {
    const grp = drawLayerGroupRef.current;
    if (!grp) return;
    grp.clearLayers();

    if (drawnVertices.length === 0) return;
    const latlngs = drawnVertices.map(([lon, lat]) => [lat, lon] as [number, number]);

    latlngs.forEach((pt, idx) => {
      L.circleMarker(pt, {
        radius: 5,
        color: '#ffffff',
        weight: 2,
        fillColor: idx === 0 ? '#3b7a3e' : '#d99b26',
        fillOpacity: 1,
      })
        .bindTooltip(`Vertex ${idx + 1}: ${pt[0].toFixed(5)}, ${pt[1].toFixed(5)}`)
        .addTo(grp);
    });

    if (latlngs.length === 2) {
      L.polyline(latlngs, {
        color: '#d99b26',
        weight: 2.5,
        dashArray: '5, 5',
      }).addTo(grp);
    } else if (latlngs.length >= 3) {
      L.polygon(latlngs, {
        color: '#d99b26',
        weight: 2.5,
        fillColor: '#3b7a3e',
        fillOpacity: 0.35,
      }).addTo(grp);
    }
  }, [drawnVertices]);

  // Load District Boundary when district dropdown changes (matching Screenshot 4 & 5 golden boundary)
  useEffect(() => {
    if (!selectedDistrict) return;
    loadDistrictAndDetect(selectedDistrict, true);
  }, [selectedDistrict]);

  // Re-render polygons when detectionData, filters, opacity, or customFeatures change
  useEffect(() => {
    renderDetectedPolygons();
  }, [detectionData, includePilotRegions, includeExperimentalPilot, includeModelOutputs, modelOutputOpacity, customFeatures, selectedFeature]);

  // Focus on a specific saved farm if user clicked "Open on Map"
  useEffect(() => {
    if (!initialFocusFarm || !mapInstanceRef.current) return;
    const map = mapInstanceRef.current;
    if (initialFocusFarm.district && initialFocusFarm.district !== selectedDistrict) {
      setSelectedDistrict(initialFocusFarm.district);
    }
    map.flyTo([initialFocusFarm.latitude, initialFocusFarm.longitude], 15, {
      duration: 1.1,
    });

    const feat: FieldFeature = {
      type: 'Feature',
      id: initialFocusFarm.field_id,
      geometry: initialFocusFarm.geometry || {
        type: 'Point',
        coordinates: [initialFocusFarm.longitude, initialFocusFarm.latitude],
      },
      properties: {
        field_id: initialFocusFarm.field_id,
        candidate_id: initialFocusFarm.field_id,
        name: initialFocusFarm.name,
        layer_type: 'gpkg_field_candidate',
        crop_label: initialFocusFarm.crop_type,
        classification: initialFocusFarm.classification,
        priority_level: initialFocusFarm.priority_level,
        candidate_score: initialFocusFarm.candidate_score,
        area_ha: initialFocusFarm.area_ha,
        area_m2: initialFocusFarm.area_ha * 10000,
        perimeter_m: 240,
        latitude: initialFocusFarm.latitude,
        longitude: initialFocusFarm.longitude,
        country: initialFocusFarm.country,
        state: initialFocusFarm.state,
        district: initialFocusFarm.district,
        study_area_status: 'inside_state',
        source_scene: initialFocusFarm.source_scene,
        acquisition_date: initialFocusFarm.acquisition_date,
        review_status: 'Saved in Farms Registry',
        verification_status: 'bookmarked',
        ndvi: initialFocusFarm.ndvi,
        evi: initialFocusFarm.evi,
        savi: initialFocusFarm.savi,
        ndre: initialFocusFarm.ndre,
        ndwi: initialFocusFarm.ndwi,
        ndbi: -initialFocusFarm.ndwi,
      },
    };
    setSelectedFeature(feat);
    if (onClearFocusFarm) onClearFocusFarm();
  }, [initialFocusFarm]);

  const loadDistrictAndDetect = async (districtName: string, zoomToDistrictBoundary: boolean) => {
    setErrorMsg(null);
    setDetecting(true);

    try {
      // 1. Load & render golden-amber selected district boundary matching Screenshots 4 & 5
      const distRes = await fetchDistrictBoundary(districtName);
      const map = mapInstanceRef.current;
      if (map) {
        if (districtBoundaryLayerRef.current) {
          map.removeLayer(districtBoundaryLayerRef.current);
        }
        const dLayer = L.geoJSON(distRes.geojson, {
          style: {
            color: '#e09f3e', // Warm golden-orange outline exactly like Screenshots 4 & 5
            weight: 2.5,
            opacity: 0.95,
            fillColor: '#e09f3e',
            fillOpacity: 0.03,
          },
        }).addTo(map);
        districtBoundaryLayerRef.current = dLayer;

        // First fit to district boundary so user sees the entire administrative boundary clearly
        if (zoomToDistrictBoundary && distRes.bbox && distRes.bbox.length === 4) {
          const b = L.latLngBounds(
            [distRes.bbox[1], distRes.bbox[0]],
            [distRes.bbox[3], distRes.bbox[2]]
          );
          map.fitBounds(b.pad(0.08));
        }
      }

      // 2. Run Sentinel-2 field detection for selected district
      const detRes = await runFieldDetection({
        state: stateName,
        district: districtName,
        include_pilot_regions: true,
        include_experimental_pilot: includeExperimentalPilot,
        include_model_outputs: includeModelOutputs,
        min_score: 0,
      });

      setDetectionData(detRes);
      if (detRes.geojson.features.length > 0) {
        setSelectedFeature(detRes.geojson.features[0]);
      } else {
        setSelectedFeature(null);
      }
    } catch (err: any) {
      setErrorMsg(err.message || 'Detection failed.');
    } finally {
      setDetecting(false);
    }
  };

  const handleZoomToFieldsCluster = () => {
    const map = mapInstanceRef.current;
    if (!map || !polygonsLayerRef.current) return;
    const b = polygonsLayerRef.current.getBounds();
    if (b.isValid()) {
      map.fitBounds(b.pad(0.18), { maxZoom: 15 });
    }
  };

  const handleZoomToDistrictOutline = () => {
    const map = mapInstanceRef.current;
    if (!map || !districtBoundaryLayerRef.current) return;
    const b = districtBoundaryLayerRef.current.getBounds();
    if (b.isValid()) {
      map.fitBounds(b.pad(0.08));
    }
  };

  const getFilteredFeatures = (): FieldFeature[] => {
    const base = detectionData?.geojson.features || [];
    const filtered = base.filter((f) => {
      if (!includePilotRegions && f.properties.layer_type === 'pilot_spectral_region') {
        return false;
      }
      if (!includeExperimentalPilot && f.properties.layer_type === 'experimental_test_fixture') {
        return false;
      }
      if (!includeModelOutputs && f.properties.layer_type === 'experimental_model_output') {
        return false;
      }
      return true;
    });
    return [...customFeatures, ...filtered];
  };

  // Match Spectral Candidate Score colors from Screenshots 2, 4 & 5:
  // High Candidate >= 0.75 (Green #3b7a3e), Medium Candidate 0.50-0.74 (Ochre/Amber #c89d3c), Low Candidate < 0.50 (Terracotta Red #b85d4b)
  // Experimental model output uses distinct Orange #FF8C00 with 95% border opacity, 2px stroke, and user-adjustable fill opacity (default 35%)
  const getPolygonColors = (feat: FieldFeature, isSelected: boolean) => {
    if (feat.properties.layer_type === 'experimental_model_output') {
      return {
        color: isSelected ? '#ffffff' : '#FF8C00', // Clear Orange #FF8C00 against satellite basemap
        fillColor: '#FF8C00',
        weight: isSelected ? 3 : 2,
        opacity: 0.95, // 95% border opacity
        fillOpacity: isSelected ? Math.min(1.0, modelOutputOpacity + 0.3) : modelOutputOpacity, // 35% default fill opacity
      };
    }
    if (feat.properties.layer_type === 'experimental_test_fixture') {
      return {
        color: isSelected ? '#ffffff' : '#8b5cf6',
        fillColor: '#a78bfa',
        weight: isSelected ? 3 : 2,
        fillOpacity: isSelected ? 0.75 : 0.45,
        dashArray: '4, 4',
      };
    }
    const s = feat.properties.candidate_score;
    if (s >= 0.75) {
      return {
        color: isSelected ? '#ffffff' : '#2d6a30',
        fillColor: '#3b7a3e',
        weight: isSelected ? 3 : 2,
        fillOpacity: isSelected ? 0.75 : 0.55,
      };
    }
    if (s >= 0.5) {
      return {
        color: isSelected ? '#ffffff' : '#b5892e',
        fillColor: '#c89d3c',
        weight: isSelected ? 3 : 2,
        fillOpacity: isSelected ? 0.75 : 0.55,
      };
    }
    return {
      color: isSelected ? '#ffffff' : '#a14836',
      fillColor: '#b85d4b',
      weight: isSelected ? 3 : 2,
      fillOpacity: isSelected ? 0.75 : 0.55,
    };
  };

  const renderDetectedPolygons = () => {
    const map = mapInstanceRef.current;
    if (!map) return;

    if (polygonsLayerRef.current) {
      map.removeLayer(polygonsLayerRef.current);
      polygonsLayerRef.current = null;
    }

    const features = getFilteredFeatures();
    if (features.length === 0) return;

    const geojsonLayer = L.geoJSON(
      {
        type: 'FeatureCollection',
        features,
      } as any,
      {
        style: (feature: any) => {
          const isSel =
            selectedFeature?.properties.field_id === feature?.properties?.field_id;
          return getPolygonColors(feature as FieldFeature, isSel);
        },
        onEachFeature: (feature: any, layer: L.Layer) => {
          const p: FieldFeature['properties'] = feature.properties;
          const warningBadge = p.warning ? `<span style="color:#b91c1c; font-weight:bold; font-size:10px;">⚠️ ${p.warning}</span><br/>` : '';
          const areaDetails = p.layer_type === 'experimental_model_output'
            ? `<span>Projected Area: <b>${p.area_ha} ha</b> (${p.area_m2} m² via ${p.bbox ? 'UTM' : 'Projected CRS'})</span>`
            : `<span>Area: <b>${p.area_ha} ha</b></span>`;
          layer.bindTooltip(
            `<div style="font-family: Inter, sans-serif; font-size: 12px; line-height: 1.4;">
              <strong style="color:#2f4b2e;">${p.name || p.field_id}</strong><br/>
              ${warningBadge}
              <span>Type: <b>${p.layer_type === 'experimental_model_output' ? 'Real Raster Model Output' : p.crop_label}</b></span><br/>
              <span>Score: <b>${p.candidate_score.toFixed(2)}</b> (${p.priority_level})</span><br/>
              ${areaDetails}
            </div>`,
            { sticky: true }
          );
          layer.on('click', (e) => {
            L.DomEvent.stopPropagation(e);
            setSelectedFeature(feature as FieldFeature);
          });
        },
      }
    ).addTo(map);

    polygonsLayerRef.current = geojsonLayer;
  };

  const computeLiveDrawnAreaHa = (): { areaHa: number; lat: number; lon: number } => {
    if (drawnVertices.length < 3) {
      const lat = drawnVertices[0]?.[1] ?? 14.86;
      const lon = drawnVertices[0]?.[0] ?? 78.3;
      return { areaHa: 0, lat, lon };
    }
    const ring = [...drawnVertices, drawnVertices[0]];
    const meanLatRad =
      ((ring.slice(0, -1).reduce((acc, p) => acc + p[1], 0) / drawnVertices.length) *
        Math.PI) /
      180;
    const mLat = 111132.92 - 559.82 * Math.cos(2 * meanLatRad);
    const mLon = 111412.84 * Math.cos(meanLatRad);
    let areaM2 = 0;
    for (let i = 0; i < ring.length - 1; i++) {
      const x1 = ring[i][0] * mLon;
      const y1 = ring[i][1] * mLat;
      const x2 = ring[i + 1][0] * mLon;
      const y2 = ring[i + 1][1] * mLat;
      areaM2 += x1 * y2 - x2 * y1;
    }
    const areaHa = Number(((Math.abs(areaM2) * 0.5) / 10000).toFixed(4));
    const cLon = Number(
      (drawnVertices.reduce((a, p) => a + p[0], 0) / drawnVertices.length).toFixed(6)
    );
    const cLat = Number(
      (drawnVertices.reduce((a, p) => a + p[1], 0) / drawnVertices.length).toFixed(6)
    );
    return { areaHa, lat: cLat, lon: cLon };
  };

  const handleAnalyzeCustomField = async () => {
    if (drawnVertices.length < 3) {
      setErrorMsg('Draw at least 3 vertices on the map to form a field boundary.');
      return;
    }
    setErrorMsg(null);
    setAnalyzingCustom(true);
    try {
      const res = await analyzeCustomPolygon(
        drawnVertices,
        customFieldName.trim() || undefined
      );
      setCustomFeatures((prev) => [res.feature, ...prev]);
      setSelectedFeature(res.feature);
      setDrawMode(false);
      setDrawnVertices([]);
      setCustomFieldName('');
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to analyze custom polygon.');
    } finally {
      setAnalyzingCustom(false);
    }
  };

  const handleSaveSelectedField = async () => {
    if (!selectedFeature) return;
    setSavingField(true);
    setSaveMessage(null);
    try {
      await onSaveFarm(selectedFeature);
      setSaveMessage(`Saved ${selectedFeature.properties.field_id} to Farms!`);
      setTimeout(() => setSaveMessage(null), 3500);
    } catch (err: any) {
      setErrorMsg(err.message || 'Could not save field.');
    } finally {
      setSavingField(false);
    }
  };

  const filteredFeatures = getFilteredFeatures();
  const legacyCandidates = filteredFeatures.filter((f) => f.properties.layer_type === 'gpkg_field_candidate');
  const pilotRegions = filteredFeatures.filter((f) => f.properties.layer_type === 'pilot_spectral_region');
  const expOutputs = filteredFeatures.filter((f) => f.properties.layer_type === 'experimental_model_output');

  const legacyAreaHa = legacyCandidates.reduce((acc, f) => acc + (f.properties.area_ha || 0), 0).toFixed(2);
  const pilotAreaHa = pilotRegions.reduce((acc, f) => acc + (f.properties.area_ha || 0), 0).toFixed(2);
  const expAreaHa = expOutputs.reduce((acc, f) => acc + (f.properties.area_ha || 0), 0).toFixed(4);

  const highCount = filteredFeatures.filter((f) => f.properties.candidate_score >= 0.75).length;
  const medCount = filteredFeatures.filter(
    (f) => f.properties.candidate_score >= 0.5 && f.properties.candidate_score < 0.75
  ).length;
  const lowCount = filteredFeatures.filter((f) => f.properties.candidate_score < 0.5).length;

  const isSelectedSaved = selectedFeature
    ? savedFarms.some((sf) => sf.field_id === selectedFeature.properties.field_id)
    : false;

  const liveDrawStats = computeLiveDrawnAreaHa();

  return (
    <div className="min-h-screen bg-[#f7f7f2] px-5 sm:px-8 py-5 flex flex-col gap-4">
      {/* Top Page Title & Right "View Saved Farms" Link matching Screenshots 2, 3 & 5 */}
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-[26px] font-extrabold text-stone-900 tracking-tight leading-tight">
            Cotton Field Detection
          </h1>
          <p className="text-[13.5px] text-stone-500 mt-0.5">
            Identify potential cotton cultivation fields from real Sentinel-2 satellite data using
            formula-based spectral analysis.
          </p>
        </div>

        <button
          onClick={() => onNavigate && onNavigate('farms')}
          className="text-[13px] font-semibold text-indigo-900 hover:text-[#4a6b49] underline underline-offset-4 shrink-0 mt-1.5"
        >
          View Saved Farms {savedFarms.length > 0 ? `(${savedFarms.length})` : ''}
        </button>
      </div>

      {/* Horizontal Filter Card matching Screenshots 2, 3 & 5 */}
      <div className="bg-white rounded-xl border border-stone-200/90 px-4 py-3.5 shadow-[0_1px_3px_rgba(0,0,0,0.03)]">
        <div className="grid grid-cols-1 sm:grid-cols-12 items-end gap-3.5">
          {/* Country Input */}
          <div className="sm:col-span-3">
            <label className="block text-[11.5px] font-medium text-stone-600 mb-1.5">
              Country
            </label>
            <input
              type="text"
              value={country}
              readOnly
              className="w-full px-3.5 py-2 rounded-lg border border-stone-200 bg-white text-[13px] text-stone-800 outline-none"
            />
          </div>

          {/* State Dropdown */}
          <div className="sm:col-span-4">
            <label className="block text-[11.5px] font-medium text-stone-600 mb-1.5">
              State
            </label>
            <select
              value={stateName}
              onChange={(e) => setStateName(e.target.value)}
              className="w-full px-3.5 py-2 rounded-lg border border-stone-200 bg-white text-[13px] text-stone-800 outline-none focus:border-[#4a6b49]"
            >
              <option value="Andhra Pradesh">Andhra Pradesh</option>
            </select>
          </div>

          {/* District Dropdown */}
          <div className="sm:col-span-3">
            <label className="block text-[11.5px] font-medium text-stone-600 mb-1.5">
              District ({districts.length} AP Districts)
            </label>
            <select
              value={selectedDistrict}
              onChange={(e) => setSelectedDistrict(e.target.value)}
              className="w-full px-3.5 py-2 rounded-lg border border-stone-200 bg-white text-[13px] text-stone-800 outline-none focus:border-[#4a6b49]"
            >
              <option value="All Districts">All 26 AP Districts (Composite)</option>
              {districts.map((d) => (
                <option key={d.name} value={d.name}>
                  {d.name} [{d.processing_tiles_count ? `${d.processing_tiles_count} tiles` : 'Tiles'}] - {d.coverage_status === 'SYNTHETIC_DATA_ONLY' ? 'Synthetic Fixture' : d.coverage_status === 'INFERENCE_NOT_RUN' ? 'Fixture (Inference Pending)' : 'Data Pending'}
                </option>
              ))}
            </select>
          </div>

          {/* Right Action Button: "Detect Cotton Fields" in Deep Olive Green */}
          <div className="sm:col-span-2">
            <button
              onClick={() => loadDistrictAndDetect(selectedDistrict, false)}
              disabled={detecting}
              className="w-full py-2.5 px-4 rounded-lg bg-[#436443] hover:bg-[#365336] disabled: opacity-70 text-white font-semibold text-[13px] flex items-center justify-center gap-2 transition shadow-sm"
            >
              {detecting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Detecting...</span>
                </>
              ) : (
                <>
                  <Scan className="w-4 h-4" />
                  <span>Detect Cotton Fields</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Main Content Area: Large Rounded Satellite Map (Left) + White Info Card (Right) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 flex-1 min-h-[560px]">
        {/* Left Interactive Satellite Map Card (9 cols on desktop) */}
        <div className="lg:col-span-9 relative rounded-xl overflow-hidden border border-stone-200/90 shadow-sm bg-stone-900 min-h-[520px]">
          <div ref={mapContainerRef} className="w-full h-full min-h-[540px] z-10" />

          {/* Top-Right Quick Map View Pills (District Extent vs Zoom to Detected Polygons) */}
          <div className="absolute top-3.5 right-3.5 z-[400] flex flex-col gap-1.5">
            <button
              onClick={handleZoomToDistrictOutline}
              className="px-3 py-1.5 rounded-lg bg-white/95 hover:bg-white text-stone-800 shadow-md border border-stone-200 text-xs font-semibold flex items-center gap-1.5 transition"
            >
              <span className="w-2 h-2 rounded-full bg-[#e09f3e]" />
              <span>District Boundary</span>
            </button>
            {filteredFeatures.length > 0 && (
              <button
                onClick={handleZoomToFieldsCluster}
                className="px-3 py-1.5 rounded-lg bg-white/95 hover:bg-white text-stone-800 shadow-md border border-stone-200 text-xs font-semibold flex items-center gap-1.5 transition"
              >
                <span className="w-2 h-2 rounded-full bg-[#3b7a3e]" />
                <span>Zoom to {filteredFeatures.length} Polygons</span>
              </button>
            )}
          </div>

          {/* Bottom-Left Floating Card: "Spectral Candidate Score" matching Screenshots 2, 4 & 5 */}
          <div className="absolute bottom-4 left-4 z-[400] bg-white rounded-xl px-4 py-3 shadow-lg border border-stone-200/80 min-w-[205px]">
            <div className="text-[12px] font-bold text-stone-800 mb-2">
              Spectral Candidate Score
            </div>
            <div className="space-y-1.5 text-[11.5px] text-stone-600 font-medium">
              <div className="flex items-center gap-2.5">
                <span className="w-2.5 h-2.5 rounded-full bg-[#3b7a3e] inline-block shrink-0" />
                <span>High Candidate &ge; 0.75</span>
              </div>
              <div className="flex items-center gap-2.5">
                <span className="w-2.5 h-2.5 rounded-full bg-[#c89d3c] inline-block shrink-0" />
                <span>Medium Candidate 0.50–0.74</span>
              </div>
              <div className="flex items-center gap-2.5">
                <span className="w-2.5 h-2.5 rounded-full bg-[#b85d4b] inline-block shrink-0" />
                <span>Low Candidate &lt; 0.50</span>
              </div>
              <div className="flex items-center gap-2.5 pt-1 border-t border-stone-100">
                <span className="w-2.5 h-2.5 rounded-full bg-[#FF8C00] inline-block shrink-0 border border-orange-700" />
                <span className="text-orange-900 font-semibold">Model Output (Experimental)</span>
              </div>
            </div>
          </div>

          {/* Bottom-Right Floating Pill: "Sentinel-2 Imagery · Real Administrative Boundary & Detected Field Polygons" */}
          <div className="absolute bottom-4 right-4 z-[400] bg-white/95 backdrop-blur-sm rounded-lg px-3.5 py-1.5 shadow-md border border-stone-200/80 text-[11.5px] font-medium text-stone-700">
            Sentinel-2 Imagery &middot; Real Administrative Boundary &amp; Detected Field Polygons
          </div>
        </div>

        {/* Right Info Card (3 cols on desktop) matching Screenshots 2, 3 & 5 */}
        <div className="lg:col-span-3 bg-white rounded-xl border border-stone-200/90 p-5 shadow-[0_1px_3px_rgba(0,0,0,0.03)] flex flex-col justify-between space-y-5 overflow-y-auto max-h-[calc(100vh-170px)]">
          <div className="space-y-4">
            {/* Top District Heading */}
            <div>
              <h2 className="text-[18px] font-bold text-stone-900 leading-snug">
                {selectedDistrict === 'All Districts'
                  ? 'Andhra Pradesh (Statewide)'
                  : `${selectedDistrict}, ${stateName}`}
              </h2>
              <div className="mt-1.5 flex items-start gap-1.5 text-[12px] text-stone-500">
                <Info className="w-3.5 h-3.5 text-stone-400 shrink-0 mt-0.5" />
                <span>
                  {detecting
                    ? 'Scanning Sentinel-2 L2A spectral indices...'
                    : filteredFeatures.length > 0
                    ? `${legacyCandidates.length} candidate polygons, ${pilotRegions.length} spectral regions, ${expOutputs.length} experimental outputs.`
                    : 'Verified district boundary loaded. No pilot scenes in this district.'}
                </span>
              </div>
            </div>

            {/* Action Buttons: Zoom to Polygons / Retry Detection */}
            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={() => loadDistrictAndDetect(selectedDistrict, true)}
                className="px-3 py-1.5 rounded-lg bg-stone-100 hover:bg-stone-200 text-stone-800 text-[12px] font-semibold transition"
              >
                Retry detection
              </button>
              {filteredFeatures.length > 0 && (
                <button
                  onClick={handleZoomToFieldsCluster}
                  className="px-3 py-1.5 rounded-lg bg-[#e9efe7] hover:bg-[#dce6d9] text-[#2f4b2e] text-[12px] font-semibold transition"
                >
                  Zoom to Polygons ({filteredFeatures.length})
                </button>
              )}
            </div>

            {/* Formula-Based Candidate Detection Explanation Block matching Screenshot 5 */}
            <div className="pt-1">
              <h3 className="text-[14px] font-bold text-stone-900 mb-1">
                Formula-Based Candidate Detection
              </h3>
              <p className="text-[12.5px] text-stone-600 leading-relaxed">
                Uses Sentinel-2 satellite observations and spectral index formulas. Candidate
                mask applies NDVI &ge; 0.25 and multi-date persistence filtering. Score is a
                deterministic spectral indicator, not a machine-learning probability.
              </p>
            </div>

            {/* Zero-Data / Satellite Pending Banner */}
            {selectedDistrict !== 'All Districts' &&
              filteredFeatures.length === 0 &&
              !detecting && (
                <div className="bg-amber-50/90 rounded-xl p-3.5 border border-amber-200/90 space-y-2">
                  <div className="flex items-start gap-2 text-amber-900">
                    <Info className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                    <div>
                      <strong className="text-[12.5px] font-bold block text-amber-900">
                        SATELLITE DATA PENDING
                      </strong>
                      <p className="text-[11.5px] text-amber-800 leading-relaxed mt-1">
                        No authentic satellite imagery or verified ground-truth records are currently
                        available for this district. Cotton detection is pending data acquisition.
                      </p>
                    </div>
                  </div>
                  {districts.find((d) => d.name === selectedDistrict)?.processing_tiles_count && (
                    <div className="text-[11px] font-medium text-amber-700 bg-amber-100/60 rounded px-2 py-1">
                      Target Spatial Grid: {districts.find((d) => d.name === selectedDistrict)?.processing_tiles_count} processing tiles planned.
                    </div>
                  )}
                </div>
              )}

            {/* Experimental Model Output Layer Toggle (Authentic Sentinel-2 Rasters) */}
            {(selectedDistrict === 'YSR' ||
              selectedDistrict === 'Kadapa(YSR)' ||
              selectedDistrict === 'Sri Potti Sriramulu Nellore' ||
              selectedDistrict === 'All Districts') && (
              <div className="bg-orange-50/80 rounded-xl p-3.5 border border-orange-200/90 space-y-2.5">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full bg-[#FF8C00] inline-block border border-orange-700" />
                    <span className="text-[11px] font-bold uppercase tracking-wider text-orange-950">
                      EXPERIMENTAL MODEL OUTPUT
                    </span>
                  </div>
                  <span className="text-[9.5px] font-extrabold uppercase px-1.5 py-0.5 rounded bg-amber-200 text-amber-950">
                    NOT VALIDATED FOR AP
                  </span>
                </div>
                <label className="flex items-center gap-2 text-[12px] text-orange-950 font-medium cursor-pointer">
                  <input
                    type="checkbox"
                    checked={includeModelOutputs}
                    onChange={(e) => setIncludeModelOutputs(e.target.checked)}
                    className="rounded border-orange-300 text-orange-600 focus:ring-orange-500"
                  />
                  <span>Show Real Raster Model Predictions</span>
                </label>

                {/* Frontend Opacity Slider for Orange #FF8C00 Polygons */}
                {includeModelOutputs && (
                  <div className="bg-white/80 rounded-lg p-2 border border-orange-200/70 space-y-1">
                    <div className="flex items-center justify-between text-[11px] font-semibold text-stone-700">
                      <span>Layer Fill Opacity</span>
                      <span className="text-orange-900 font-bold">{Math.round(modelOutputOpacity * 100)}%</span>
                    </div>
                    <input
                      type="range"
                      min="0.05"
                      max="1.0"
                      step="0.05"
                      value={modelOutputOpacity}
                      onChange={(e) => setModelOutputOpacity(parseFloat(e.target.value))}
                      className="w-full accent-[#FF8C00] h-1.5 bg-stone-200 rounded-lg cursor-pointer"
                    />
                    <div className="flex justify-between text-[9.5px] text-stone-400">
                      <span>5%</span>
                      <span>35% (Default)</span>
                      <span>100%</span>
                    </div>
                  </div>
                )}

                <div className="text-[10.5px] text-orange-900 space-y-0.5 leading-snug">
                  <div>• Kadapa (2024-06-16): 70 positive pixels &middot; <b>2.7971 ha</b> (5 polygons, EPSG:32643)</div>
                  <div>• Nellore (2024-11-05): 1,159 positive pixels &middot; <b>46.3600 ha</b> (44 polygons, EPSG:32644)</div>
                  <div className="text-[10px] text-stone-500 pt-0.5">Note: Calculated from projected UTM geometry ($m^2 / 10,000$). The earlier 12.29 ha figure used an unverified 10 m pixel assumption (0.01 ha/px) rather than the authentic 20 m Sentinel-2 footprint.</div>
                  <div className="text-amber-800 font-semibold pt-0.5">⚠️ Model trained on Central Asian baseline. Not verified AP cotton acreage.</div>
                </div>
              </div>
            )}

            {/* Experimental V2 Kurnool Toggle (OFF by default, strictly marked SYNTHETIC) */}
            {(selectedDistrict === 'Kurnool' || selectedDistrict === 'All Districts') && (
              <div className="bg-purple-50/70 rounded-xl p-3 border border-purple-200/80 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-purple-900">
                    Experimental V2 Layer
                  </span>
                  <span className="text-[9.5px] font-extrabold uppercase px-1.5 py-0.5 rounded bg-purple-200 text-purple-900">
                    SYNTHETIC ONLY
                  </span>
                </div>
                <label className="flex items-center gap-2 text-[12px] text-purple-950 font-medium cursor-pointer">
                  <input
                    type="checkbox"
                    checked={includeExperimentalPilot}
                    onChange={(e) => setIncludeExperimentalPilot(e.target.checked)}
                    className="rounded border-purple-300 text-purple-600 focus:ring-purple-500"
                  />
                  <span>Show Kurnool Pilot Polygons (125 fixtures)</span>
                </label>
                <p className="text-[10.5px] text-purple-800 leading-snug">
                  Synthetic test fixture from Phase 1E (AP_TILE_R0036_C0019). Not verified ground truth.
                </p>
              </div>
            )}

            {/* Detection Summary Counts separated by evidence layers */}
            {filteredFeatures.length > 0 && (
              <div className="bg-[#f7f7f2] rounded-xl p-3.5 border border-stone-200/80 space-y-2">
                <div className="text-[11px] font-bold uppercase tracking-wider text-stone-600 border-b border-stone-200/60 pb-1.5 flex items-center justify-between">
                  <span>Separate Evidence Layers</span>
                  <span className="text-[10px] text-emerald-800 font-semibold">Verified AP Cotton: 0.00 ha</span>
                </div>

                {/* Layer 1: Legacy Candidates */}
                <div className="flex items-center justify-between text-xs">
                  <div className="flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-[#3b7a3e]" />
                    <span className="text-stone-600 font-medium">Legacy Candidates:</span>
                  </div>
                  <span className="font-bold text-stone-900">
                    {legacyCandidates.length} ({legacyAreaHa} ha)
                  </span>
                </div>

                {/* Layer 2: Pilot Spectral Regions */}
                {includePilotRegions && pilotRegions.length > 0 && (
                  <div className="flex items-center justify-between text-xs">
                    <div className="flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full bg-[#c89d3c]" />
                      <span className="text-stone-600 font-medium">Pilot Spectral Regions:</span>
                    </div>
                    <span className="font-bold text-stone-900">
                      {pilotRegions.length} ({pilotAreaHa} ha)
                    </span>
                  </div>
                )}

                {/* Layer 3: Experimental Model Outputs */}
                {includeModelOutputs && expOutputs.length > 0 && (
                  <div className="flex items-center justify-between text-xs bg-orange-100/70 p-1.5 rounded-lg border border-orange-200/80">
                    <div className="flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full bg-[#FF8C00] border border-orange-700" />
                      <span className="text-orange-950 font-semibold">Experimental Model Outputs:</span>
                    </div>
                    <span className="font-extrabold text-orange-900">
                      {expOutputs.length} ({expAreaHa} ha)
                    </span>
                  </div>
                )}

                <div className="grid grid-cols-3 gap-1.5 pt-1 text-center">
                  <div className="bg-white rounded-lg py-1.5 px-1 border border-stone-200/70">
                    <span className="text-xs font-bold text-[#3b7a3e] block">{highCount}</span>
                    <span className="text-[10px] text-stone-500">High &ge;0.75</span>
                  </div>
                  <div className="bg-white rounded-lg py-1.5 px-1 border border-stone-200/70">
                    <span className="text-xs font-bold text-[#b5892e] block">{medCount}</span>
                    <span className="text-[10px] text-stone-500">Med 0.50–0.74</span>
                  </div>
                  <div className="bg-white rounded-lg py-1.5 px-1 border border-stone-200/70">
                    <span className="text-xs font-bold text-[#a14836] block">{lowCount}</span>
                    <span className="text-[10px] text-stone-500">Low &lt;0.50</span>
                  </div>
                </div>

                <label className="flex items-center gap-2 pt-1 text-[11.5px] text-stone-600 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={includePilotRegions}
                    onChange={(e) => setIncludePilotRegions(e.target.checked)}
                    className="rounded border-stone-300 text-[#436443] focus:ring-[#436443]"
                  />
                  <span>Include 26 Pilot Spectral Regions</span>
                </label>
              </div>
            )}

            {/* Selected Field Polygon Details Card */}
            {selectedFeature && (
              <div className="bg-white rounded-xl p-3.5 border border-stone-200 space-y-2.5 shadow-sm">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <span className="text-[10px] font-bold uppercase tracking-wider text-[#436443] block">
                      Selected Field Polygon
                    </span>
                    <h4 className="text-[14px] font-bold text-stone-900">
                      {selectedFeature.properties.name || selectedFeature.properties.field_id}
                    </h4>
                  </div>
                  <span className="px-2 py-0.5 rounded-md bg-[#e9efe7] text-[#2f4b2e] font-bold text-xs">
                    Score: {selectedFeature.properties.candidate_score.toFixed(2)}
                  </span>
                </div>

                {selectedFeature.properties.warning && (
                  <div className="p-2 rounded-lg bg-red-50 border border-red-200 text-red-800 text-[11px] font-semibold">
                    ⚠️ {selectedFeature.properties.warning}
                    <div className="text-[10px] text-red-700 font-normal mt-0.5">
                      Provenance: {selectedFeature.properties.provenance || 'EXPERIMENTAL_MODEL_OUTPUT'}
                    </div>
                  </div>
                )}

                <div className="grid grid-cols-2 gap-y-1.5 gap-x-2 text-[11.5px] text-stone-600 border-t border-stone-100 pt-2">
                  <div>
                    <span className="text-stone-400 block text-[10px]">Area</span>
                    <strong className="text-stone-800">
                      {selectedFeature.properties.area_ha} ha ({selectedFeature.properties.area_m2} m²)
                    </strong>
                  </div>
                  <div>
                    <span className="text-stone-400 block text-[10px]">
                      {selectedFeature.properties.layer_type === 'experimental_model_output'
                        ? 'Polygon / Scene Pixels'
                        : 'Acquisition Date'}
                    </span>
                    <strong className="text-stone-800">
                      {selectedFeature.properties.layer_type === 'experimental_model_output'
                        ? `${selectedFeature.properties.positive_pixel_count || selectedFeature.properties.polygon_positive_pixel_count} px (${selectedFeature.properties.scene_positive_pixel_count || 'N/A'} in scene)`
                        : selectedFeature.properties.acquisition_date}
                    </strong>
                  </div>
                  <div>
                    <span className="text-stone-400 block text-[10px]">Mean NDVI / EVI</span>
                    <strong className="text-stone-800">
                      {selectedFeature.properties.ndvi.toFixed(3)} /{' '}
                      {selectedFeature.properties.evi.toFixed(3)}
                    </strong>
                  </div>
                  <div>
                    <span className="text-stone-400 block text-[10px]">SAVI / NDWI</span>
                    <strong className="text-stone-800">
                      {selectedFeature.properties.savi.toFixed(3)} /{' '}
                      {selectedFeature.properties.ndwi.toFixed(3)}
                    </strong>
                  </div>
                  <div className="col-span-2">
                    <span className="text-stone-400 block text-[10px]">Centroid (Lat, Lon)</span>
                    <strong className="text-stone-800 font-mono text-[11px]">
                      {selectedFeature.properties.latitude.toFixed(5)},{' '}
                      {selectedFeature.properties.longitude.toFixed(5)}
                    </strong>
                  </div>
                </div>

                {saveMessage && (
                  <div className="p-2 rounded-lg bg-[#e9efe7] text-[#2f4b2e] text-[11.5px] font-semibold flex items-center gap-1.5">
                    <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                    <span>{saveMessage}</span>
                  </div>
                )}

                <button
                  onClick={handleSaveSelectedField}
                  disabled={savingField || isSelectedSaved}
                  className={`w-full py-2 px-3 rounded-lg font-semibold text-[12px] flex items-center justify-center gap-1.5 transition ${
                    isSelectedSaved
                      ? 'bg-stone-100 text-stone-500 border border-stone-200'
                      : 'bg-[#436443] hover:bg-[#365336] text-white'
                  }`}
                >
                  <Bookmark className="w-3.5 h-3.5" />
                  <span>
                    {isSelectedSaved
                      ? 'Saved in Farms'
                      : savingField
                      ? 'Saving...'
                      : 'Save Field to Farms'}
                  </span>
                </button>
              </div>
            )}

            {/* Divider */}
            <hr className="border-stone-200/80" />

            {/* "Can't find your field?" Section matching Screenshots 2, 3 & 5 */}
            <div className="space-y-2.5">
              <h3 className="text-[13.5px] font-bold text-stone-900">
                Can&apos;t find your field?
              </h3>
              <p className="text-[12px] text-stone-500 leading-relaxed">
                Draw the field boundary directly on the map. Coordinates and geometry are derived
                automatically.
              </p>

              {!drawMode ? (
                <button
                  onClick={() => {
                    setDrawMode(true);
                    setDrawnVertices([]);
                  }}
                  className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-white hover:bg-stone-50 text-stone-800 border border-stone-300 text-[12.5px] font-semibold shadow-sm transition"
                >
                  <MapPin className="w-3.5 h-3.5 text-stone-700" />
                  <span>Select Area on Map</span>
                </button>
              ) : (
                <div className="p-3 rounded-xl bg-[#f7f7f2] border border-stone-300 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-[11.5px] font-bold text-[#2f4b2e]">
                      Drawing Active ({drawnVertices.length} pts)
                    </span>
                    <button
                      onClick={() => {
                        setDrawMode(false);
                        setDrawnVertices([]);
                      }}
                      className="text-stone-400 hover:text-stone-700"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </div>

                  {drawnVertices.length >= 3 && (
                    <div className="text-[11.5px] text-stone-700 bg-white p-2 rounded-lg border border-stone-200">
                      Area: <strong>{liveDrawStats.areaHa} ha</strong> &bull; Centroid:{' '}
                      {liveDrawStats.lat.toFixed(4)}, {liveDrawStats.lon.toFixed(4)}
                    </div>
                  )}

                  <input
                    type="text"
                    value={customFieldName}
                    onChange={(e) => setCustomFieldName(e.target.value)}
                    placeholder="Optional field name..."
                    className="w-full px-2.5 py-1.5 rounded-lg border border-stone-300 bg-white text-xs outline-none"
                  />

                  <div className="flex items-center gap-1.5">
                    <button
                      onClick={() => setDrawnVertices([])}
                      className="px-2.5 py-1.5 rounded-lg bg-white border border-stone-300 text-xs font-medium text-stone-600 hover:bg-stone-100"
                    >
                      Clear
                    </button>
                    <button
                      onClick={handleAnalyzeCustomField}
                      disabled={drawnVertices.length < 3 || analyzingCustom}
                      className="flex-1 py-1.5 px-3 rounded-lg bg-[#436443] hover:bg-[#365336] disabled:opacity-50 text-white text-xs font-semibold flex items-center justify-center gap-1.5"
                    >
                      <Sparkles className="w-3.5 h-3.5" />
                      <span>{analyzingCustom ? 'Analyzing...' : 'Analyze Field'}</span>
                    </button>
                  </div>
                </div>
              )}

              {errorMsg && (
                <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs">
                  {errorMsg}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
