# V1.0 COLLEGE PROJECT DEMONSTRATION GUIDE
## AP Cotton Field Detection System — Master Presentation Walkthrough

**Audience:** College Project Guide / Project Review Committee  
**Presenter:** Project Team Member (Computer Science / AI/ML / GIS)  
**System URL:** `http://localhost:8531`  
**Execution Command:** `.\launch_dashboard.ps1`

---

## Preparation Before the Demonstration

1. Open PowerShell and start the dashboard:
   ```powershell
   Set-Location 'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system'
   .\launch_dashboard.ps1
   ```
2. Open your browser at **`http://localhost:8531`**.
3. Keep the browser in full screen (`F11`) for optimal geospatial map presentation.

---

## 5-Step Demonstration Walkthrough

```mermaid
flowchart LR
    Step1["1. Overview & Problem"] --> Step2["2. Satellite & Indices"]
    Step2 --> Step3["3. AP Candidate Map"]
    Step3 --> Step4["4. Pilot Regions & RF"]
    Step4 --> Step5["5. Exports & Future Work"]
```

---

### STEP 1: Project Overview & Problem Statement

- **Tab to Open:** **`Prototype overview`** (or main header overview)
- **What to Show on Screen:**
  - The top metric cards: 2 Pilot Windows, 3 Temporal Stacks, 386 Candidate Objects, 14 District Polygons.
  - The System Scope table showing data lineage.
- **What to Explain:**
  - Cotton is a vital commercial crop in Andhra Pradesh, but manual agricultural acreage monitoring is labour-intensive and slow.
  - Satellite remote sensing using ESA Sentinel-2 provides 10-20 m resolution multispectral imagery, enabling automated crop monitoring.
  - In V1.0, our primary objective is to build a reliable, scientifically honest end-to-end prototype that processes Sentinel-2 multispectral imagery, calculates spectral indices, extracts spatial candidate regions, and visualizes them on an interactive GIS map.
- **What to Say (Script):**
  > *"Good morning, Sir/Madam. Today we present our V1.0 prototype for the Andhra Pradesh Cotton Field Detection System. Automated crop detection using satellites is challenging due to spectral similarities between crops, cloud cover, and small field sizes. Our prototype integrates European Space Agency Sentinel-2 multispectral imagery, 7 specialized vegetation indices, spatial connected-component extraction, and a GIS visualization dashboard. Everything you see today runs on verified local data and has passed our complete automated test suite of 66 unit tests."*

---

### STEP 2: Sentinel-2 Satellite Imagery & Spectral Indices

- **Tabs to Open:** **`Pilot imagery`** followed by **`Indices & temporal`**
- **What to Show on Screen:**
  - Under `Pilot imagery`: Select scene `S2A_T43PHS_20240616T051417_L2A`.
  - Toggle between **True colour (B4/B3/B2)** and **False colour vegetation (B8/B4/B3)**.
  - Show the **SCL Quality Mask** with green (vegetation/soil), purple (shadow), and red (cloud).
  - Move to `Indices & temporal`: Show the **Seven-Index Comparative Summary** table and bar chart (NDVI, EVI, SAVI, Gao NDWI, McFeeters NDWI, NDRE, NDBI).
- **What to Explain:**
  - **Band Combinations:** True colour represents human vision, whereas False Colour Infrared (B8/B4/B3) displays photosynthetically active vegetation as vibrant red because chlorophyll reflects strongly in the Near-Infrared (NIR) spectrum.
  - **SCL Masking:** Sentinel-2 Level-2A includes a Scene Classification Layer. We enforce a strict cloud-masking policy retaining only clear classes [4, 5, 6] to prevent cloud contamination.
  - **Index Suite:** We compute 7 vegetation indices. For example, NDVI measures canopy greenness, SAVI adjusts for soil brightness in early growth stages, and NDRE measures chlorophyll using the red-edge band.
- **What to Say (Script):**
  > *"Here in the Satellite Explorer, we can inspect actual Sentinel-2 multispectral observations. Notice how switching to False Colour Infrared makes crop canopies stand out in bright red due to high NIR reflectance. We also implement Scene Classification Layer (SCL) quality filtering to mask out cloud and shadow pixels. In the Indices tab, our pipeline computes 7 distinct spectral indices, including NDVI, EVI, and soil-adjusted SAVI, allowing us to evaluate the crop canopy from multiple physiological angles."*

---

### STEP 3: Andhra Pradesh Candidate Map

- **Tab to Open:** **`Candidate map`**
- **What to Show on Screen:**
  - The PyDeck map showing the Andhra Pradesh state outline and district boundaries.
  - The **128 in-state candidate points** plotted as scatterplot markers.
  - Select "Statewide candidate context" extent to view the statewide distribution.
  - Click on any candidate point or select one from the dropdown to display its metadata JSON (coordinates, score, review status).
  - Use the district filter dropdown (e.g., filter by Kadapa or Sri Potti Sriramulu Nellore).
- **What to Explain:**
  - The project maintains an audit trail of 386 candidate records.
  - Geometry analysis revealed that **128 candidate points fall within the Andhra Pradesh boundary**, while **258 points fall outside**.
  - To preserve scientific integrity, our system strictly filters out the 258 outside points so they are never presented as Andhra Pradesh detections.
  - The candidate points are raster-derived centroids, not verified field parcels.
- **What to Say (Script):**
  > *"Moving to the Candidate Map, this interactive GIS interface shows our preliminary statewide candidate detections. Out of 386 total candidate records, exactly 128 centroids fall within the official Andhra Pradesh state boundary. The other 258 points outside the boundary are explicitly excluded from this AP layer to ensure geographic correctness. Users can filter by district or review status, and clicking any point inspects its coordinates and relative ranking."*

---

### STEP 4: Pilot Candidate Regions & Machine Learning Analysis

- **Tabs to Open:** **`Candidate map`** (switch to "Pilot region detail") followed by **`RF inference`**
- **What to Show on Screen:**
  - On the map: Select **"Pilot region detail"** extent.
  - Show the **26 green connected spectral candidate regions** extracted from the pilot raster.
  - Adjust the **Minimum candidate-region area slider** (e.g., from 0.04 ha to 1.0 ha) to demonstrate real-time filtering of smaller components.
  - Download the displayed candidate regions as GeoJSON or CSV using the download buttons.
  - Switch to **`RF inference`**: Click **"Load model metadata"** to show model details (300-tree Random Forest, features B2/B3/B4/B8).
  - Show the RF pixel-level class summary showing **0 cotton-class pixels** out of 4,096 valid pixels.
- **What to Explain:**
  - **Connected-Component Extraction:** From the relative spectral screening raster (top 20% score), our 8-neighbor connectivity algorithm extracted 26 distinct spatial components totaling ~32.76 ha.
  - **Unverified Status:** These 26 regions are unverified spectral candidates, not verified cotton fields.
  - **Machine Learning Rigor:** The existing Random Forest was trained on Central Asian cotton data. When evaluated on the Andhra Pradesh pilot tile, it classified all 4,096 pixels as background/non-cotton (maximum probability observed was ~0.299, below the 0.5 threshold).
  - We honestly present zero cotton detections rather than artificially lowering thresholds to fabricate positive results.
- **What to Say (Script):**
  > *"When zooming into the pilot region detail, our pipeline transforms raw pixel clusters into vector polygon geometries using 8-connectivity. This yields 26 candidate regions covering 32.76 hectares of spectral screening candidates. We can filter these dynamically by minimum area. In the Machine Learning tab, we load the preserved 300-tree Random Forest baseline. An important finding we document is that this model was trained on Central Asian data; on our Andhra Pradesh pilot tile, it detected zero cotton-class pixels at the standard 0.5 threshold. Rather than artificially lowering the cutoff to manufacture false positives, our system transparently reports this baseline limitation, demonstrating the necessity of AP-specific ground-truth training."*

---

### STEP 5: Exports, Data Quality & Future Roadmap

- **Tabs to Open:** **`Exports`** and **`Ground truth V2`**
- **What to Show on Screen:**
  - Show the Export Center with working download buttons for `PROTOTYPE_V1_CANDIDATES.csv`, ranked review tables, and GeoPackages.
  - Show the Ground Truth V2 status displaying 0 verified AP reference records.
  - Conclude with the system summary.
- **What to Explain:**
  - All data products are exportable in industry-standard GIS formats (GeoJSON, GeoPackage, CSV).
  - The project code enforces data protection: original imagery, databases, and model weights are cryptographically verified and unchanged.
  - Future work (V2.0): Acquiring authorized local AP ground-truth polygons, training an AP-specific Random Forest/XGBoost model using our Phase 3 research framework, and expanding to the full 26-district geometry.
- **What to Say (Script):**
  > *"Finally, all generated spatial and tabular products can be exported directly via our Export Center in GeoJSON, CSV, and GeoPackage formats. In Ground Truth V2, we honestly record that zero authorized AP reference records are currently imported, which correctly blocks supervised AP training until field surveys are conducted. In summary, V1.0 successfully establishes the full multispectral ingestion, index extraction, spatial screening, and GIS visualization pipeline. For V2.0, our Phase 3 research architecture is ready to ingest local ground truth and train an AP-specific classifier. Thank you, and we welcome your questions."*

---

## Guide Questions & Model Answers

**Q1: Why did the Random Forest model predict zero cotton pixels?**  
*Answer:* "The baseline Random Forest was trained on satellite data from Central Asia, where agricultural conditions, soil reflectance, and crop phenology differ substantially from Andhra Pradesh. Without local ground-truth calibration, the model's highest predicted probability in the pilot tile was ~0.299, below the 0.5 classification threshold. We report this honestly as a foundational finding rather than tuning the threshold artificially."

**Q2: What is the difference between the 128 candidate points and the 26 pilot regions?**  
*Answer:* "They represent two distinct spatial datasets: The 128 points are centroid locations of statewide candidates across Andhra Pradesh derived from stored polygon geometries. The 26 regions are vector polygons extracted from our 64×64 Sentinel-2 pilot imagery window using an 8-neighbor connected component algorithm on relative spectral screening scores. They occupy separate geographic areas."

**Q3: How are cloud and shadow pixels handled?**  
*Answer:* "We utilize Sentinel-2's Scene Classification Layer (SCL) at 20 m resolution. We apply a strict mask retaining only classes 4 (vegetation), 5 (bare soil), and 6 (water), while filtering out classes 3 (cloud shadow), 8, 9, 10 (cloud and cirrus). This ensures our vegetation indices are never distorted by cloud contamination."

