# JalRakshak AI: Project Summary (for viva, resume and reviewers)

## What it is
A full-stack water-infrastructure complaint and monitoring platform for citizens and a water authority. It has role-scoped dashboards (citizen, field worker, admin), complaint tracking with image upload, GIS monitoring, a water-quality (BIS) checker, a virtual assistant (JalSaathi), an AI-inspection **review** workflow, and a governed dataset-management workflow. AI inference is deliberately **prediction-free** until a model is approved.

## Stack
React + TypeScript + Vite (Leaflet maps, Recharts, three.js avatar) · FastAPI · SQLAlchemy 2 · Alembic (9 migrations) · PostgreSQL/PostGIS · JWT auth with refresh-token rotation · Playwright end-to-end tests · PyTorch (MobileNetV3 classifier framework) · YOLOv8n detection experiment.

## Verified numbers (2026-11-28)
- 135 automated backend tests passing (1 PostGIS integration test needs a database); frontend typecheck and production build pass.
- Dependency audits clean after upgrades (backend `pip-audit`: none; frontend `npm audit --omit=dev`: 0).
- Detection experiment `det-sewer-001`: YOLOv8n, 22,120 sewer-CCTV images, 5,245 duplicate/augmentation families, leakage-safe split with zero cross-split leakage over 20,463 relationship checks. **Locked test split (3,336 images): mAP50 0.599, mAP50-95 0.335, mean precision 0.644, mean recall 0.574; best class Disconnect (AP50 0.806), weakest Deformation (AP50 0.456); 16 ms/image on an RTX 3050 laptop GPU; 6.5 MB model.**

## Honest resume bullets
- Built a role-based water-services platform (React/TypeScript, FastAPI, PostgreSQL/PostGIS) with GIS monitoring, complaint workflow, audit logging and 135 automated tests.
- Designed a fail-closed AI governance pipeline (dataset licensing audits, annotation QC, release manifests, model registry with hash approval) that keeps AI predictions disabled until a model is formally approved.
- Trained and evaluated a YOLOv8n sewer-defect detector with a duplicate- and augmentation-aware, leakage-checked split (mAP50 0.60 on a held-out test set), documenting limitations and licensing constraints.
- Hardened the API: dependency CVE remediation, security headers, production-only configuration validation, API docs disabled in production.

## Likely viva questions, short honest answers
- **Is the AI used in the app?** No. The app is prediction-free. The only trained model is an offline research baseline on a different domain (sewer CCTV), not drinking-water pipes.
- **Why is mAP only 0.60?** Small model, visually ambiguous classes (Deformation, Rupture, Obstacle), labels not independently reviewed, and a single dataset. Disconnect works well because it looks distinctive.
- **How did you avoid data leakage?** Related images (same filename family, identical hash or near-identical perceptual hash) were merged into groups and whole groups were assigned to one split; every relationship was re-checked. Groups are inferred, so scores can still be optimistic.
- **Why not publish the dataset or model?** The data is licensed for non-commercial use with unclear rights chain, used under an owner risk-acceptance; YOLOv8 is AGPL-3.0. Neither is cleared for publication or commercial use.
- **Is it production-ready?** No. See `PRODUCTION_READINESS_CHECKLIST.md`: deployment, TLS, backups, monitoring, privacy review and real data sources remain.

## Update (2026-11-29): water-supply AI track
The sewer-CCTV detector is a different domain from drinking-water supply, so a second track was added on real **water distribution network** data (KIOS Leakage Repairs, Cyprus, CC BY 4.0): predicting Medium/High leak repairs from district flow. Honest result: pooled test AUC 0.743, but within-area AUC only about 0.58 to 0.61, so flow gives a weak, inconsistent timing signal beyond area and report history. Viva line: *"The first experiment used the wrong domain, so I added a leak-risk model on a real water-network dataset, compared it with honest baselines, and found flow data helps only modestly; the app still shows no AI predictions."*

## Update (2026-11-29): benchmark result
A simulated benchmark (BattLeDIM) was also tried with Random Forest and XGBoost. Properly evaluated on a held-out year, it showed **no skill beyond chance**, and untrained rules did as well. A 2018-only diagnostic explained why (leaks near the noise floor, repairs confounding labels, a different regime in 2019). The real-data KIOS Cyprus result (within-area AUC about 0.59 to 0.63 for all three model families) remains the modest positive finding. Viva line: *"I treated the negative result as a result: I diagnosed it, did not tune on the test year, and did not claim detection capability."*
