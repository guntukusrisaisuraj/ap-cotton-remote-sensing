# AP Field Photography Guide — 4-Direction + Canopy Close-Up Protocol (Task 6)

- **Workspace:** [`ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/)
- **Associated Form Columns:** `photo_north_filename`, `photo_east_filename`, `photo_south_filename`, `photo_west_filename`, `photo_canopy_closeup_filename` in [`AP_FIELD_COLLECTION_FORM.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/AP_FIELD_COLLECTION_FORM.csv)
- **Date:** `2026-11-15`

---

## 1. Purpose & Mandatory Requirement

Every verified ground-truth record (`verification_status = VERIFIED`) in the AP Cotton dataset **must** be accompanied by **five (5) geo-tagged digital photographs** captured at the exact observation point and date. Any record missing one or more required photograph filenames (`photo_north_filename`, `photo_east_filename`, `photo_south_filename`, `photo_west_filename`, `photo_canopy_closeup_filename`) is automatically flagged and rejected from the verified dataset by the Task 6 QC gate (**QC Failure Case 3**).

The 5-photo protocol enables independent office agronomists to:
1. Confirm the true crop species (`Cotton` vs. `Chilli`, `Redgram`, `Groundnut`, `Maize`, `Paddy`, `Other_Crop`, `Fallow_NonCrop`).
2. Confirm phenological growth stage (`VEGETATIVE_SQUARING`, `FLOWERING`, `BOLL_DEVELOPMENT`, `BOLL_OPENING_PICKING`, etc.) and canopy closure (`canopy_cover_pct`).
3. Confirm that the `10 m × 10 m` Sentinel-2 pixel and its surrounding neighborhood (`>= 20 m` in all four cardinal directions) represent a homogeneous parcel free of trees, buildings, or adjacent crop boundaries.

---

## 2. The 5 Mandatory Photographs Per Sample Point

Stand at the recorded GNSS coordinate (`>= 20 m` inside the field bund whenever entry consent is granted) and capture the five photographs in the exact sequence below:

| Photo Slot | CSV Column Name | Camera Orientation & Pitch | Required Visual Content |
| :---: | :--- | :--- | :--- |
| **Photo 1** | `photo_north_filename` | **Compass North (`0° ± 15°`)**, camera held at eye level (`~1.5 m`), tilted `10°–15°` downward toward the horizon | Wide field view showing row continuity, soil background, and distance to the northern parcel boundary (`>= 20 m` clear fetch). |
| **Photo 2** | `photo_east_filename` | **Compass East (`90° ± 15°`)**, eye level (`~1.5 m`), tilted `10°–15°` downward | Wide field view showing eastern parcel continuity, row spacing, and canopy uniformity. |
| **Photo 3** | `photo_south_filename` | **Compass South (`180° ± 15°`)**, eye level (`~1.5 m`), tilted `10°–15°` downward | Wide field view showing southern parcel continuity and absence of tree/structure shadows. |
| **Photo 4** | `photo_west_filename` | **Compass West (`270° ± 15°`)**, eye level (`~1.5 m`), tilted `10°–15°` downward | Wide field view showing western parcel continuity and irrigation/furrow structure. |
| **Photo 5** | `photo_canopy_closeup_filename` | **Vertical / Oblique Close-Up (`0.5–1.0 m` distance)** pointing directly at representative plant(s) | Sharp close-up clearly showing diagnostic botanical organs: leaf shape (palmate lobes for Cotton), flowers/squares, green or open cotton bolls, or competing crop pods/panicles. |

---

## 3. Standardized File Naming Convention

All five photographs must follow a deterministic filename template tied to the sample's `sample_id`:

$$\texttt{<SAMPLE\_ID>\_<DIRECTION>.jpg}$$

Where `<DIRECTION>` is one of `N`, `E`, `S`, `W`, or `CLOSEUP`.

### Example for Sample `AP_GT_2025_KADP_JMD_000001`:
- `photo_north_filename`: `AP_GT_2025_KADP_JMD_000001_N.jpg`
- `photo_east_filename`: `AP_GT_2025_KADP_JMD_000001_E.jpg`
- `photo_south_filename`: `AP_GT_2025_KADP_JMD_000001_S.jpg`
- `photo_west_filename`: `AP_GT_2025_KADP_JMD_000001_W.jpg`
- `photo_canopy_closeup_filename`: `AP_GT_2025_KADP_JMD_000001_CLOSEUP.jpg`

### Directory Storage Structure During Campaign:
Store raw field photos organized by district and mandal inside:
`ground_truth/ap_cotton_gt_v1/field_photos/<crop_year>/<district_id>/<mandal_name>/<SAMPLE_ID>_<DIRECTION>.jpg`

---

## 4. Camera & EXIF Metadata Requirements

1. **EXIF Geotagging Enabled (`GPSLatitude`, `GPSLongitude`, `GPSAltitude`, `GPSImgDirection`):**
   - Ensure the mobile camera app or QField/ODK camera integration embeds standard EXIF GPS tags and UTC/IST capture timestamps (`DateTimeOriginal`).
   - During post-survey ingestion, EXIF coordinates are cross-checked against the CSV `(latitude, longitude)` to verify that photos were taken within `<= 25 m` of the recorded point and on the recorded `observation_date`.
2. **Minimum Image Resolution & Quality:**
   - Capture in native `4:3` aspect ratio at **`>= 8 Megapixels` (`>= 3264 × 2448 px`)** in JPEG format (`.jpg`).
   - Do **not** use digital zoom (`1.0x` primary wide lens only) and do **not** apply beauty filters, HDR tone-mapping distortions, or WhatsApp compression (which strips EXIF metadata and degrades leaf detail).
3. **Lighting & Glare Control:**
   - Capture between **`08:00 IST` and `16:30 IST`** under natural daylight.
   - Avoid casting the photographer's own shadow across the `CLOSEUP` plant frame.

---

## 5. Mandatory Privacy & Safety Rules for Field Photography

> [!CAUTION]
> **Strict Privacy Compliance in Field Photographs:**
> 1. **No Human Faces:** Never photograph farmers, field workers, bystanders, or enumerators. Only crop canopy, soil, and background landscape may appear in the frame.
> 2. **No Identity Documents or Passbooks:** Never photograph Aadhaar cards, Pattadar passbooks, e-Panta receipts, or handwritten notebooks containing farmer names or phone numbers.
> 3. **No Vehicle License Plates:** Ensure team vehicles or motorcycles parked near the road are excluded from the frame or positioned behind the photographer.
> 4. **Physical Safety:** Watch for irrigation pipes, open wells, thorny scrub, and snakes when stepping `20 m` into dense Kharif cotton or redgram canopies; wear ankle-high field boots at all times.
