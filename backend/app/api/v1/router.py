from fastapi import APIRouter

from app.api.v1 import admin, auth, complaints, dataset_governance, datasets, gis, jurisdictions, operations, quality, vision

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(complaints.router)
api_router.include_router(quality.router)
api_router.include_router(operations.router)
api_router.include_router(vision.router)
api_router.include_router(datasets.router)
api_router.include_router(dataset_governance.router)
api_router.include_router(gis.router)
api_router.include_router(jurisdictions.router)
api_router.include_router(admin.router)
