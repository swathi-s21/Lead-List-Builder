"""Lead List Builder API.

Run:  python -m uvicorn app:app --workers 1
The database is created and seeded with the demo dataset on first start.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import accessibility
import automation
import companies
import dataset
import db
import demo
import qualification
import radar
import settings


def create_app(db_url: str = settings.DEFAULT_DB_URL, seed: bool = True, scheduler: bool = True) -> FastAPI:
    engine = db.connect(db_url)
    if seed:
        dataset.seed_if_empty(engine)

    company_routes, discover = companies.router(engine)
    qualification_routes, enrich = qualification.router(engine)
    radar_routes, radar_discover = radar.router(engine)
    accessibility_routes, scan = accessibility.router(engine)
    jobs = automation.Automation(engine, discover, radar_discover, scan, companies.ICP, accessibility.ScanRequest)

    @asynccontextmanager
    async def lifespan(_app):
        if scheduler:
            jobs.start()
        try:
            yield
        finally:
            jobs.stop()

    app = FastAPI(title='Lead List Builder', version='1.0', lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=settings.FRONTEND_ORIGINS, allow_methods=['*'], allow_headers=['*'])
    for r in (company_routes, qualification_routes, demo.router(engine, enrich), radar_routes,
              accessibility_routes, jobs.router()):
        app.include_router(r)
    app.state.engine = engine
    return app


app = create_app()
