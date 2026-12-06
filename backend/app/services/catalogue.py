"""Curated service catalogue query helpers."""

from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import PriceRecord, Provider, Region, Service
from app.db.seed import CATALOGUE_VERSION, PRICE_DISCLAIMER


def get_catalogue_overview(
    db: Session,
    provider_code: Optional[str] = None,
    role: Optional[str] = None,
    region_code: Optional[str] = None,
    terraform_only: Optional[bool] = None,
    search: Optional[str] = None,
) -> dict[str, Any]:
    """Return curated AWS/Azure/GCP services, regions, and synthetic price fixtures."""
    providers = list(db.scalars(select(Provider).order_by(Provider.code)).all())
    regions = list(db.scalars(select(Region).order_by(Region.provider_id, Region.code)).all())
    services = list(db.scalars(select(Service).order_by(Service.provider_id, Service.role, Service.name)).all())
    prices = list(db.scalars(select(PriceRecord)).all())

    provider_by_id = {p.provider_id: p for p in providers}
    region_by_id = {r.region_id: r for r in regions}
    prices_by_service: dict[str, list[dict[str, Any]]] = {}
    for pr in prices:
        reg = region_by_id.get(pr.region_id)
        prices_by_service.setdefault(pr.service_id, []).append(
            {
                "priceId": pr.price_id,
                "regionCode": reg.code if reg else pr.region_id,
                "skuMeter": pr.sku_meter,
                "unit": pr.unit,
                "quantityFormula": pr.quantity_formula,
                "unitPrice": pr.unit_price,
                "currency": pr.currency,
                "effectiveDate": pr.effective_date,
                "sourceUrl": pr.source_url,
                "adapterVersion": pr.adapter_version,
                "fixtureFlag": pr.fixture_flag,
            }
        )

    filtered_services: list[dict[str, Any]] = []
    search_lower = search.strip().lower() if search else None

    for svc in services:
        prov = provider_by_id.get(svc.provider_id)
        prov_code = prov.code if prov else "unknown"
        attrs = svc.attributes_json or {}
        supported_regions: list[str] = list(attrs.get("regions", []))

        if provider_code and prov_code != provider_code:
            continue
        if role and svc.role != role:
            continue
        if region_code and region_code not in supported_regions:
            continue
        if terraform_only is True and not svc.supported_for_terraform:
            continue
        if search_lower:
            haystack = f"{svc.name} {svc.role} {prov_code} {attrs.get('summary', '')}".lower()
            if search_lower not in haystack:
                continue

        filtered_services.append(
            {
                "serviceId": svc.service_id,
                "provider": prov_code,
                "providerName": prov.name if prov else prov_code,
                "role": svc.role,
                "name": svc.name,
                "supportedRegions": supported_regions,
                "supportedForTerraform": svc.supported_for_terraform,
                "catalogueVersion": svc.catalogue_version,
                "attributes": attrs,
                "limitations": svc.limitations_json or [],
                "priceFixtures": prices_by_service.get(svc.service_id, []),
            }
        )

    return {
        "catalogueVersion": CATALOGUE_VERSION,
        "fixtureOnly": True,
        "notice": (
            "Bounded curated catalogue covering six capability roles across AWS, Azure, and GCP. "
            "Intentionally illustrative — does not represent complete cloud service parity."
        ),
        "priceDisclaimer": PRICE_DISCLAIMER,
        "providers": [
            {
                "providerId": p.provider_id,
                "code": p.code,
                "name": p.name,
                "geography": p.geography,
            }
            for p in providers
        ],
        "regions": [
            {
                "regionId": r.region_id,
                "provider": provider_by_id[r.provider_id].code if r.provider_id in provider_by_id else "",
                "code": r.code,
                "displayName": r.display_name,
                "geography": r.geography,
                "isIndiaRegion": r.is_india_region,
            }
            for r in regions
        ],
        "services": filtered_services,
    }
