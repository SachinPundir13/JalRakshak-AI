# Stockholm Water Distribution Leakage Dataset Audit

**Acquisition decision: GO — the official archive is present locally and checksum-verified.**  
**New experiment: conditional GO for a separate, leakage-safe study; NO-GO for using the paper's 93.98% as an expected or directly comparable result.** No model was trained.

Audit date: 2026-11-30.

## 1. Source, license, and archive verification

- Official data record: [Zenodo, “Multi-Sensor Time-Series Dataset for Leakage Detection in Stockholm's Water Distribution Network,” v1.0.0, DOI 10.5281/zenodo.18500418](https://zenodo.org/records/18500418). It identifies authors Diego Perdigão Sousa, Rong Du, José Mairton Barros da Silva Júnior, Charles Cavalcante, and Carlo Fischione, with affiliations including KTH, Uppsala University, and Federal University of Ceará.
- Associated article: Sousa et al., [“Leakage detection in water distribution networks using machine-learning strategies,” *Water Supply* 23(3), 1115–1126 (2023)](https://doi.org/10.2166/ws.2023.054). The [Uppsala DiVA full-text copy](https://uu.diva-portal.org/smash/get/diva2%3A1790218/FULLTEXT01.pdf) was used to inspect the method. The paper acknowledges Stockholm Vatten och Avfall (SVOA) for supplying data and says station identities/network details are anonymized.
- Zenodo lists `SVOA.mat`, **29.8 MB**, MD5 `a1aad7ba20a27b33b75f0937985c2716`, and declares **CC BY 4.0** for the dataset. The associated article itself is separately licensed CC BY-NC-ND 4.0; that article license is not the dataset license. The Zenodo record requests citation of the article. Attribute the data and cite the paper if using it; do not identify or infer the anonymized stations/network.
- The paper’s 2023 Data Availability Statement said the data could not then be publicly made available and directed readers to contact the authors. The later Zenodo release is the accessible official dataset source; its explicit record license and checksum govern this acquired copy.

The file was already at the requested path during preflight, so it was **not downloaded again or overwritten**. The official checksum verifies the existing local copy:

| File | Size | Official MD5 | Local SHA-256 | Verification |
|---|---:|---|---|---|
| `dataset/private_staging/stockholm_water_utility/SVOA.mat` | 29,822,041 bytes | `a1aad7ba20a27b33b75f0937985c2716` | `8241510c0bd16f251aa2f5f882bda9ee2c921a1074234a660dc39be49581b435` | MD5 matches Zenodo |

The path is covered by the existing `.gitignore` rule `dataset/private_staging/`. The original MAT file was read only and left unchanged.

## 2. MATLAB file structure and variable inventory

The file is a MATLAB 5.0 MAT file. The top-level inventory contains one variable:

| Variable | MATLAB type | Contents |
|---|---|---|
| `SVOA` | 1×1 struct | `feature`, `client_flow`, `client_pressure`, `label` |

`feature` is the string:

`Flow_A|Flow_H|Flow_K|Flow_S||Pressure_A|Pressure_H|Pressure_K|Pressure_S`

Each of `client_flow` and `client_pressure` contains four station matrices in **A, H, K, S** order. Each matrix is **1,440 × 448**: 1,440 one-minute samples per daily observation, with the 448 retained days in columns. `label` contains four length-448 `uint8` vectors, one per station; all four vectors are exactly identical. Use one shared day-level label, not four independent examples per day.

The article describes pressure data in metres of water column and uses pressure only for its published model. The MAT file also includes `client_flow` arrays and names them as flow, but the file and accessible paper do not establish the flow measurement units or sensor-specific calibration. Do not assume a unit from the magnitude. The model in this audit treats flow as available data requiring separate metadata confirmation, not as a validated reproduction feature.

## 3. Measurements, labels, dates, and event boundaries

The four station measurements are:

| Station alias | Flow array | Pressure array | Pressure observed range in file |
|---|---|---|---:|
| A | `client_flow[0]` | `client_pressure[0]` | 0–72.047 m H₂O (paper's stated pressure unit) |
| H | `client_flow[1]` | `client_pressure[1]` | 0–78.212 m H₂O |
| K | `client_flow[2]` | `client_pressure[2]` | 0–74.304 m H₂O |
| S | `client_flow[3]` | `client_pressure[3]` | 0–84.701 m H₂O |

Labels are binary: `0` normal and `1` leakage. The four stored label arrays match exactly and contain:

| Class | Daily observations | Share |
|---|---:|---:|
| Normal (`0`) | 394 | 87.95% |
| Leakage (`1`) | 54 | 12.05% |
| **Total** | **448** | **100%** |

These counts match the paper's year table: 2018 has 324 normal and 34 leakage days (358 retained days); 2019 has 70 normal and 20 leakage days (90 days). The first 358 stored label entries and last 90 entries reproduce these counts exactly, supporting chronological ordering and the year boundary at stored index 358/359. The article reports that seven days with excessive missingness were removed from the 15-month Jan 2018–Mar 2019 period.

There is **no date/time variable**, maintenance-report reference, event identifier, or event-boundary field in `SVOA.mat`. The label vector allows us to recover **20 contiguous positive runs by 1-based stored day index**, but these runs are not confirmed to be 20 distinct physical leaks. Exact calendar dates and maintenance incident boundaries cannot be reconstructed from this file. The 20 label runs are:

`28–29, 35–36, 42–46, 55–56, 59–60, 79–80, 112–114, 124–125, 198–199, 212–213, 256–257, 296–299, 325–326, 329–330, 375–376, 390–391, 403–409, 415–416, 422–424, 437–440`.

The first 358 observations align with the paper's 2018 totals and the last 90 with 2019 totals, but the seven omitted 2018 dates are not identified. Therefore, an index-to-calendar-date mapping is not exact even if chronological ordering is used.

## 4. Integrity, missingness, duplicates, and leakage risks

### Missingness and unusual values

- All eight measurement matrices are numeric and finite: **no NaN or infinity values** were found. This does not mean there are no missing/flat measurements. The seven days removed by the authors are absent altogether; the file has no date field to locate them.
- Pressure has two zero samples per station. One zero occurs simultaneously at all four pressure stations at the same minute of the same stored day; the other zeros are isolated. These may be missing/invalid readings, but the source does not define zero as a missing-value code. Preserve and flag rather than silently impute.
- Flow has zeros in all stations. Counts are: A 801, H 113,328, K 9, S 131,612 across 645,120 values per station. These may include real zero-flow operating periods; the source gives no missing-value semantics.
- `Flow_H` has **83 constant full-day profiles**: 50 all-zero days and 33 flat nonzero days. Its 448 columns contain 374 unique daily profiles; repeated profiles are all constant-valued. This could be legitimate idle/unchanged measurement or a stale/missing channel, and requires source clarification before treating it as normal hydraulic flow.
- Each flow station has one value of 1,890 at the same minute of stored day 43. It is the maximum in each flow matrix. The source does not identify this as a sentinel or specify flow units; treat it as a shared extreme/outlier pending clarification.
- `Pressure_H` has one pair of identical full-day profiles (stored days 335 and 336); the four-station pressure+flow profile has no exact duplicate day columns. No other station-level pressure profiles repeat exactly.

### Leakage and evaluation leakage risks

- Every day’s four station pressure series, four flow series, and label belong to one observation and must stay together in a split. Never treat station/day combinations as independent samples.
- Adjacent days and days inside the same positive label run are temporally related. A random split of daily observations can put neighboring days from the same leakage episode in both train and test. The paper's random 80/20 repeated splits therefore do not establish event-independent or future-period generalization.
- Canonical discriminant analysis (CDA) is label-aware. Fit its within/between-class matrices on the training partition only and project validation/test using that fitted transform. The paper's described per-run procedure does this; it also uses all samples to make a separate class-separation illustration, which must not be reused as model preprocessing.
- The article's augmented class-balance setups multiply leakage observations by 3× or 5× (and one setup multiplies normal by 3× and leakage by 15×). Any copies of an original day must remain in the same fold. The Zenodo MAT file contains the original 448 days, not those augmented variants.
- The all-normal accuracy baseline on the original class distribution is **394/448 = 87.95%**. Accuracy alone obscures the low leak prevalence; future experiments should report balanced accuracy, leak recall/precision/F1, PR-AUC, confusion matrices, and event/run-level recall and false alarms.

## 5. Published GRLVQ/LGRLVQ protocol and the 93.98% result

The article's experiment can be reconstructed at a high level:

1. Each daily sample begins as four 1,440-value pressure signals, one for each pumping station. The paper's published classifier uses **pressure**, not flow.
2. For each station, calculate within-class and between-class scatter matrices on the training data and use the leading eigenvector of `W⁻¹B` as a canonical discriminant direction. Project each station's daily vector to one scalar; concatenate the four station values into a four-dimensional daily feature vector.
3. Repeat an **80% train / 20% validation** split for 100 runs. In each run fit CDA on training only and project the held-out validation partition. The paper does not state a chronological or event-grouped split, nor does it publish split indices/seeds.
4. For each class, run K-means 10 times for candidate prototype counts 2 through 10, choose the run with lowest quantization error, use cluster-validity metrics (Davies–Bouldin, Dunn, Silhouette, Calinski–Harabasz) to propose counts, and majority-vote an optimal count. Train LVQ1, LVQ2.1, LVQ3, RLVQ, GLVQ, GRLVQ, and LGRLVQ; report accuracy across the 100 random runs.
5. The paper considers four setups: original (1,440 points/day; 448 days, 394 normal/54 leakage), 3× leakage (480 points/day; 394/162), 5× leakage (288 points/day; 394/270), and 3× normal + 15× leakage (96 points/day; 1,182/810). These alter both temporal resolution and class balance; they are not interchangeable with the original data.

The paper reports **up to 93.98% classification rate for LGRLVQ**, a maximum across the reported experiments, not a locked chronological test result. It separately reports GRLVQ reaching **up to 91.73% on the original dataset**. The article text does not clearly tie 93.98% to the original 448-day setup versus a resampled/rebalanced variant, so treat the headline maximum as **not directly comparable** to a new original-data result. The original majority baseline is already 87.95%. The 100 random splits reuse the same 448-day pool and do not show event-independent performance.

The published method is reproducible only in broad outline from the article and released arrays; exact random splits, seeds, missing-day dates, leakage-event dates, flow units, and the exact variant/run yielding 93.98% are not supplied here. Do not state that we reproduced 93.98% without independently training and reproducing the authors' split and preprocessing.

## 6. Recommendation for a new experiment

**GO for a new, separate experiment**, because the official file is available, checksum-verified, contains real utility pressure measurements, and has 448 labelled daily observations aligned across four stations. It is a stronger real-world source than lab/synthetic-only data for an independent research question.

Scope it as a **small, chronological, pressure-first study**, distinct from BattLeDIM and synthetic experiments. Preserve the original 448-day sequence. A possible protocol is: development on chronological 2018 observations, with a forward validation period within 2018 and an untouched 2019 test period (stored rows 359–448), provided the release's chronological ordering is retained. Fit CDA and all preprocessing within each training fold. Keep all four station signals for a day together. Since 2018 contains only 34 leakage days and 2019 only 20, report uncertainty and event/run-level limits; the exact maintenance event dates are unavailable, so this cannot be represented as confirmed event-independent validation.

Do not include flow in the first reproduced model until its units and `Flow_H` flatline semantics are confirmed. A later flow-enhanced experiment can be separate and preregistered. Do not copy/oversample days across split boundaries, and do not select a threshold or model on the 2019 test period.

## 7. Changes and verification

- Created this audit report.
- Verified the existing official `SVOA.mat` copy against Zenodo MD5 and computed SHA-256.
- Inspected the MATLAB variable structure, all station arrays, label alignment/counts, year counts, zero/flatline values, and exact daily profile duplicates using the existing SciPy environment.
- No file was overwritten or modified. No training, V4/V5/V6 changes, application/database changes, or dependency installation occurred.

