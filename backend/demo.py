"""Demo workspace: prepare/reset the dataset and bulk evidence search."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import dataset
from search import require_search


class Batch(BaseModel):
    domains: list[str] = Field(max_length=10)


def router(engine, enrich) -> APIRouter:
    api = APIRouter()

    @api.post('/demo/setup')
    def setup():
        result = dataset.prepare(engine)
        return {**result, 'note': 'Unverified starter candidates; no qualification decisions created.'}

    @api.post('/demo/reset')
    def reset():
        result = dataset.reset(engine)
        return {**result, 'note': 'All data cleared and the demo dataset reloaded.'}

    @api.post('/demo/bulk-evidence')
    def bulk(v: Batch):
        require_search()
        out = {}
        for d in dict.fromkeys(v.domains):
            try:
                out[d] = {'sources': enrich(d)}
            except HTTPException as e:
                out[d] = {'error': e.detail}
        return out

    return api
