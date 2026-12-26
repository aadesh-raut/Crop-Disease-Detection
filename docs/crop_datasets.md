# AgriField — Crop Disease Dataset & Licence Documentation

> **Important Status Distinction:**
> Dataset **availability** ≠ dataset **integration** ≠ model **training** ≠ model **evaluation** ≠ **real-world field validation**.
>
> **None of the datasets listed below are downloaded, merged, trained on, or evaluated inside this repository.** They are documented strictly as **reference sources** for future custom CNN/YOLO development and to anchor the honest crop/disease registry (`backend/config/crop_registry.json`).

---

## Summary of Currently Supported Six Crops

| Crop | Supported AgriField Disease Categories (incl. Healthy) | Reference Dataset(s) | Download / Training Status |
|---|---|---|---|
| **Tomato** (*Solanum lycopersicum*) | `Healthy`, `Early blight`, `Late blight` | Existing AgriField baseline (Phase 3–6) | Not downloaded / No custom model trained |
| **Soybean** (*Glycine max*) | `Healthy`, `Yellow mosaic disease`, `Soybean rust` | Existing AgriField baseline (Phase 3–6) | Not downloaded / No custom model trained |
| **Potato** (*Solanum tuberosum*) | `Healthy`, `Early blight`, `Late blight` | PlantVillage Potato subset | Reference only — not downloaded/trained |
| **Grape** (*Vitis vinifera*) | `Healthy`, `Black Rot`, `Esca`, `Leaf Blight` | GVLiD (Mendeley `94rvx8m8gn/1`) | Reference only — not downloaded/trained |
| **Maize** (*Zea mays*) | `Healthy`, `Common Rust`, `Gray Leaf Spot`, `Northern Leaf Blight` | PlantVillage Maize subset; ICAR AIKosh Rice & Maize | Reference only — not downloaded/trained |
| **Rice** (*Oryza sativa*) | `Healthy`, `Bacterial Leaf Blight`, `Brown Spot`, `Leaf Blast`, `Sheath Blight` | Mendeley `fwcj7stb8r/1`; ICAR AIKosh Rice & Maize | Reference only — not downloaded/trained |

---

## Detailed Dataset Records

### 1. Potato — PlantVillage Potato Subset
- **Source URL:** https://www.kaggle.com/datasets/emmarex/plantdisease
- **Classes:**
  - `Healthy` (*original label:* `Potato___healthy`)
  - `Early blight` — *Alternaria solani* (*original label:* `Potato___Early_blight`)
  - `Late blight` — *Phytophthora infestans* (*original label:* `Potato___Late_blight`)
- **Published Reference Counts:** Early Blight ≈ 1,000; Late Blight ≈ 1,000; Healthy ≈ 152 *(actual counts must be verified after download — repackaged mirrors vary)*.
- **Actual Downloaded Count:** **0** (not downloaded).
- **Image Type:** Predominantly **controlled / laboratory background** detached-leaf photographs (not natural Indian field scenes).
- **Resolution / Format / Annotation:** Image-level folder classification labels; verify exact resolution/format on download.
- **Licence:** Kaggle mirror (`emmarex/plantdisease`) lists licence as **Unknown** because the uploader omitted a licence tag. Original PlantVillage releases are shared for open research/educational use and variably tagged across mirrors (`CC0 1.0`, `CC BY 4.0`, or `CC BY-NC-SA 4.0`). **Verify exact licence terms before commercial redistribution.**
- **Attribution:** Cite original PlantVillage curators (Hughes & Salathé; Mohanty et al., 2016) if used.
- **Known Limitations:** Strong healthy-class imbalance (≈152 vs. ≈1,000); controlled lab backgrounds limit field generalisation.

---

### 2. Grape — GVLiD (GrapeVine Leaf Identification of Diseases)
- **Source URL:** https://data.mendeley.com/datasets/94rvx8m8gn/1
- **Origin:** **Maharashtra vineyards, India** (researchers affiliated with Annasaheb Dange College of Engineering and Technology, Sangli).
- **Classes (exact original labels preserved):**
  - `Healthy` — published reference count: **1,109**
  - `Black Rot` (*Guignardia bidwellii*) — published reference count: **808**
  - `Esca` (*disease complex — multiple trunk-disease fungi, NOT a single pathogen*) — published reference count: **888**
  - `Leaf Blight` (*causal organism NOT assigned without verification from original study*) — published reference count: **672**
- **Published Total:** **3,477 images**.
- **Actual Downloaded Count:** **0** (not downloaded).
- **Image Type:** **In-situ / field-acquired** grapevine (*Vitis vinifera*) leaf photographs with structured metadata (e.g., lighting/environmental context).
- **Resolution / Format:** 1080 × 1080 px, JPG format, 120 DPI *(per Mendeley listing; verify upon download)*.
- **Annotation Type:** Image-level disease classification labels.
- **Licence:** **Creative Commons Attribution 4.0 International (CC BY 4.0)**.
- **Attribution Requirements:** Credit the GVLiD dataset authors on Mendeley Data (`94rvx8m8gn/1`), link to the CC BY 4.0 licence, and indicate if any modifications were made.
- **Known Limitations:** `"Leaf Blight"` label does not specify a verified single causal pathogen — AgriField intentionally preserves it as `"Leaf Blight"` with `UNSUPPORTED` weather thresholds. `Esca` is a multi-fungus wood-degrading disease complex where weather alone cannot establish risk.

---

### 3. Maize — PlantVillage Maize Subset
- **Source URL:** https://www.kaggle.com/datasets/emmarex/plantdisease
- **Classes:**
  - `Healthy` (*original label:* `Corn_(maize)___healthy`) — published reference count: **1,162**
  - `Common Rust` — *Puccinia sorghi* (*original label:* `Corn_(maize)___Common_rust_`) — published reference count: **1,192**
  - `Gray Leaf Spot` — *Cercospora* spp. (*original label:* `Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot`) — published reference count: **513**
  - `Northern Leaf Blight` — *Exserohilum turcicum* (*original label:* `Corn_(maize)___Northern_Leaf_Blight`) — published reference count: **985**
- **Published Total:** **3,852 images** *(verify actual files upon download)*.
- **Actual Downloaded Count:** **0** (not downloaded).
- **Image Type:** Predominantly **controlled background** photographs.
- **Licence / Attribution:** Same as PlantVillage Potato subset above (`Unknown` on `emmarex/plantdisease` mirror; verify original licence before commercial use).
- **Known Limitations:** Controlled imagery may not generalize directly to Indian field canopies without augmentation or field-image supplementation.

---

### 4. Rice — Rice Leaf Disease Image Dataset (Mendeley)
- **Source URL:** https://data.mendeley.com/datasets/fwcj7stb8r/1 (DOI: `10.17632/fwcj7stb8r`)
- **AgriField Disease Scope (5 classes):**
  - `Healthy`
  - `Bacterial Leaf Blight` — *Xanthomonas oryzae* pv. *oryzae*
  - `Brown Spot` — *Bipolaris oryzae*
  - `Leaf Blast` — *Magnaporthe oryzae*
  - `Sheath Blight` — *Rhizoctonia solani*
- **Explicit Pest Exclusion:** **`Rice Hispa` (*Dicladispa armigera*) is an insect pest, NOT a plant disease.** It is excluded from the initial disease classification scope and should remain a separate pest category if introduced later.
- **Important Published Count Discrepancy (Verified 2026-12-26):**
  - The project brief references a 6,758-image, 10-category Rice Leaf Disease dataset.
  - However, Mendeley listing `10.17632/fwcj7stb8r` (*Sethy et al., 2020 — "Rice Leaf Disease Image Samples"*) publicly documents **5,932 images across 4 classes** (*Bacterial Blight*, *Blast*, *Brown Spot*, and *Tungro*).
  - **Action required before any future training:** Download and inspect the exact folder list, class names, image counts, and whether `Healthy` / `Sheath Blight` come from this archive or a complementary Indian source.
- **Actual Downloaded Count:** **0** (not downloaded).
- **Licence:** **Creative Commons Attribution 4.0 International (CC BY 4.0)** (for `10.17632/fwcj7stb8r`).
- **Attribution:** Sethy, P. K., Barpanda, N. K., Rath, A. K., & Behera, S. K. (2020). *Deep feature based rice leaf disease identification using support vector machine.* Computers and Electronics in Agriculture, 175, 105527.

---

### 5. Investigation: ICAR Crop Disease and Insect-Pest Image Dataset for Rice and Maize (AIKosh / IndiaAI)
- **Source URL:** https://aikosh.indiaai.gov.in/web/datasets/details/crop_disease_and_insect-pest_image_dataset_for_rice_and_maize.html
- **Publisher:** Department of Agricultural Research and Education (DARE) / Indian Council of Agricultural Research (ICAR), hosted on **AIKosh (IndiaAI)**.
- **Verified Metadata (2026-12-26):** Annotated image dataset targeting Indian **Rice and Maize** crop diseases and insect pests; listed download size ≈ **925.91 MB**.
- **Not Verified Yet:** Exact per-class counts, exact folder/annotation format (classification vs. bounding boxes), exact licence terms inside the archive, and resolution distribution could **not** be inspected without downloading/authenticating on AIKosh.
- **Actual Downloaded Count:** **0** (not downloaded).
- **Why It Matters:** Valuable candidate for **Indian field imagery** to complement PlantVillage's controlled backgrounds once formally inspected, licensed, and curated.

---

## Lifecycle Separation Policy

| Stage | Current Status in AgriField |
|---|---|
| Dataset availability / reference URLs | Documented above |
| Dataset download & local count verification | **Not done** |
| Dataset integration into ML pipeline | **Not done** |
| Custom CNN / YOLO model training | **Not done** |
| Model evaluation (precision/recall/F1/mAP) | **Not done** |
| Real-world Indian field validation | **Not done** |
