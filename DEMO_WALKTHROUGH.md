# JalRakshak AI Demonstration Walkthrough

**Duration:** 10–15 minutes. Use only the isolated local demo environment and synthetic identities/data described in [DEMO_SETUP_GUIDE.md](DEMO_SETUP_GUIDE.md). Do not use real citizen information or imply that synthetic data is live municipal information.

## 0:00–1:00 — Introduce the platform

Explain the goal: connect citizen reports, jurisdiction-scoped government workflows, infrastructure maps, recorded quality values, and human-reviewed inspection support. Clarify this is a GovTech prototype and not a live authority deployment.

## 1:00–3:00 — Citizen report

Sign in with the local synthetic Citizen. Open complaint submission; enter a plainly labeled synthetic scenario. Explain that location is optional: the citizen can explicitly request browser location or choose/adjust a point manually. Attach a synthetic test image. Submit, then show the generated complaint reference and tracking page. Show status and permitted information only for that account.

If no demo account has been provisioned, stop here and provision one using the setup guide. Do not use a shared demo login.

## 3:00–5:00 — Field work and assignment

Switch to the demo Department Administrator, open the same report in the authorized scope, and assign the pre-created local Field Worker. Sign in as that worker, open the assignment, and advance only through allowed transitions. Use meaningful synthetic inspection/resolution notes. Show that the reporter receives status changes. Do not claim an automatic worker recommendation.

## 5:00–7:00 — Jurisdiction dashboard and GIS

Return to the Department Administrator. Show the dashboard’s API-backed counts for the demo database and name the demo scope. Open GIS and explain the markers, filters and viewport behavior. If the map contains zero records, show the empty state; if the optional synthetic GIS seeder was used, point out its synthetic marker labels. The basemap depends on OpenStreetMap network availability. No district/ward boundary or density data is bundled.

## 7:00–8:30 — Water quality

Show stored records and measurement timestamps/provenance labels. Do not imply sensor or laboratory verification based on the free-text source. Open the BIS reference check and explain that it compares manually entered values with selected IS 10500:2012 limits only (based on the [BIS standard, Second Revision](https://www.bis.gov.in/other/DrinWatIS10500.pdf)); it is not a potability decision or laboratory certificate. Values beyond the checked parameters, missing measurements, test methods, contaminants and sampling quality matter. Do not interpret absent parameters as zero.

## 8:30–10:30 — Inspection and human review

Open AI inspection. Explain that OpenCV image readability signals (blur, brightness, contrast, dimensions) are separate from damage classification. In the current default configuration, there is no trained, approved model and no damage category/confidence prediction is produced. Show the explicit model-unavailable/demo result. If a stored synthetic inspection fixture is not present, show the empty state; do not create a fabricated prediction. Explain that human review does not automatically resolve a complaint or assign a worker.

## 10:30–12:00 — Dataset governance

Open the admin dataset workspace. In an empty demo database, explain rights pending/annotation/release steps without manufacturing legal evidence. Dataset images require purpose-specific consent for citizen-source material, separately verified rights, independent annotation review and a distinct release approval. No release is automatically used for training. Prefer showing the empty or pending state over importing fictional permission records.

## 12:00–13:30 — JalSaathi assistant

Open JalSaathi. Ask one English and one Hindi FAQ, such as how to report a leak and how to track a complaint. Show the supplied Blender avatar, Idle/Nod/Talk animations and the speech controls. Browser speech/Hindi voice availability varies by OS/browser. Explain this is curated guidance, not live AI chat, and Talk has no lip synchronization.

## 13:30–15:00 — Limitations and next steps

Summarize: PostgreSQL/PostGIS runtime is unverified in the audited environment; this SQLite demo does not validate spatial extensions. There is no real authorized training dataset or trained model. No computer-vision performance claims are available. A credible later model workflow requires department-approved data, documented rights/consent, independent expert annotation, leakage/duplicate controls, held-out evaluation across regions/devices, governance approval and ongoing human review.

## Presenter guardrails

- State whether each displayed record is synthetic, a test fixture, or real-authority data; this local demo has no authorized live feed.
- Never quote illustrative dashboard numbers as actual municipal operations.
- Never describe readability as leakage detection or photo appearance as water contamination/potability.
- Never use citizen images for model training or export without verified purpose-specific rights and consent.
- Do not present an empty/loading/error state as evidence of zero records in an unavailable database.

