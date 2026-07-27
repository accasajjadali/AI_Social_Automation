"""Validation verifies an asset without changing its folder lifecycle state."""
from app.domain.models import ContentAsset


def validate_asset(asset: ContentAsset) -> ContentAsset:
    if not asset.sha256 or not asset.ready_path or not asset.niche:
        raise ValueError("Asset is incomplete.")
    return asset
