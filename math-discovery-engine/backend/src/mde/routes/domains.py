"""Domain manifests: what each domain computes, its input and result schemas, and its cost."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from mde.domains.contract import DomainManifest
from mde.domains.registry import domain_registry

router = APIRouter(tags=["Domains"])


@router.get(
    "/domains",
    response_model=list[DomainManifest],
    summary="List the registered domains",
)
def list_domains() -> list[DomainManifest]:
    """Every domain the engine serves, in sidebar order for those with a workspace."""
    return domain_registry.manifests()


@router.get(
    "/domains/{domain_id}",
    response_model=DomainManifest,
    summary="Get one domain's manifest",
    responses={404: {"description": "No domain has this id"}},
)
def get_domain(domain_id: str) -> DomainManifest:
    manifest = domain_registry.manifest(domain_id)
    if manifest is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Domain '{domain_id}' not found in registry.")
    return manifest
