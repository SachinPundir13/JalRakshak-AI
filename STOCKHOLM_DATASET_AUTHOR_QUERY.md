# Draft: Stockholm dataset chronology and evaluation questions

**Status: Draft only. Not sent.**

To: Diego Perdigao Sousa, corresponding author (`diegoperdigao@gtel.ufc.br`)
Subject: Clarification request for SVOA.mat observation ordering and evaluation protocol

Dear Dr. Sousa,

I am conducting a small, independent research study using the Stockholm water-distribution leakage dataset released on Zenodo as record [10.5281/zenodo.18500418](https://zenodo.org/records/18500418). I have read your paper, "Leakage detection in water distribution networks using machine-learning strategies" ([DOI 10.2166/ws.2023.054](https://doi.org/10.2166/ws.2023.054)), and am trying to preserve a valid chronological holdout without inferring dates that are not present in the public MAT file.

The MAT file has 448 daily columns and no date or timestamp field. The paper's annual table reports 358 retained observations in 2018 (324 normal and 34 leakage) and 90 in 2019 (70 normal and 20 leakage), after seven 2018 days with excessive missingness were excluded. The first 358 labels in the released file match the 2018 totals, and the remaining 90 match the 2019 totals. Could you please clarify the following, to the extent the data-sharing agreement permits?

1. Does each MAT array preserve acquisition order by day, with columns 1-358 representing 2018 and columns 359-448 representing January-March 2019?
2. Is the ordering chronological within each of those two periods? Were any retained days reordered, grouped by class, or otherwise transformed before publication?
3. Are the exact calendar dates corresponding to the 448 columns available? If so, could you share a date/index mapping, including which seven 2018 days were removed? A date-only mapping would be sufficient; no network or station-identifying details are needed.
4. Are leakage incident dates, maintenance event IDs, or event intervals available in a form that can be shared? If not, could you clarify whether contiguous positive-label days should be interpreted as parts of the same maintenance event or whether event boundaries cannot be recovered?
5. For the reported maximum 93.98% LGRLVQ classification rate, which dataset variant in Table 2 produced that result? Was 93.98% a maximum across the 100 runs, and what were the mean and variability? Were the 80/20 partitions random or stratified, and were they formed by day without chronological or event grouping? Was the reported maximum obtained on the original 448-day variant or on one of the modified sampling/class-balance variants?
6. Could you clarify how the modified variants increased leakage observations (3x, 5x, and 15x), whether repeated/generated samples came from the same source days, and whether any split was constrained to keep related copies together?
7. Are split indices, random seeds, preprocessing code, or supplementary protocol notes available for reproducing the published results?

I will not train or report a chronological test result unless the ordering can be established. I will not attempt to identify the anonymized stations or DMA. Any details you can provide will be cited and used only to describe the evaluation limitations accurately.

Thank you for your time and for making the dataset available.

Best regards,

[Your name]
[Project or institution, if applicable]

## Contact and evidence notes

- The corresponding author and email above are printed in the article front matter: [publisher article PDF hosted by Uppsala University](https://www.diva-portal.org/smash/get/diva2%3A1790218/FULLTEXT01.pdf).
- The Zenodo record lists one downloadable file, `SVOA.mat`; no separate README is listed in its file inventory.
- The article describes the acquisition period, daily sampling, annual counts, and removal of seven high-missingness days. No supplementary material or per-column calendar-date mapping was identified in the record or article inspected for this draft.
- The paper's data-availability statement directs readers to contact the corresponding author; the later Zenodo record is the public data release.
