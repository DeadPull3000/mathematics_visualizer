"""
Routes Aggregator
=================
Consolidates all modular mathematical domain routers.
"""

from fastapi import APIRouter

from mde.routes.algebraic import router as algebraic_router
from mde.routes.batch import router as batch_router
from mde.routes.cache import router as cache_router
from mde.routes.circuits import router as circuits_router
from mde.routes.domains import router as domains_router
from mde.routes.frontiers import router as frontiers_router
from mde.routes.gnn import router as gnn_router
from mde.routes.health import router as health_router
from mde.routes.knots import router as knots_router
from mde.routes.manifolds import router as manifolds_router
from mde.routes.narrator import router as narrator_router
from mde.routes.oracle import router as oracle_router
from mde.routes.sessions import router as sessions_router
from mde.routes.tda import router as tda_router
from mde.routes.topology import router as topology_router
from mde.routes.wl import router as wl_router

api_router = APIRouter()

# Include health routes at root
api_router.include_router(health_router)

# Include domain routes
api_router.include_router(topology_router)
api_router.include_router(knots_router)
api_router.include_router(manifolds_router)
api_router.include_router(circuits_router)
api_router.include_router(algebraic_router)
api_router.include_router(batch_router)
api_router.include_router(tda_router)
api_router.include_router(wl_router)
api_router.include_router(oracle_router)
api_router.include_router(narrator_router)
api_router.include_router(gnn_router)
api_router.include_router(cache_router)
api_router.include_router(domains_router)
api_router.include_router(sessions_router)
api_router.include_router(frontiers_router)

__all__ = ["api_router"]
