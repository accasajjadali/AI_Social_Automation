"""Compatibility expectations for the legacy account_name column."""
from app.database.models import SocialAccount


def test_social_account_keeps_legacy_account_name_column():
    assert "account_name" in SocialAccount.__table__.columns
    assert "display_name" in SocialAccount.__table__.columns


def test_social_account_keeps_legacy_connection_status_column():
    assert "connection_status" in SocialAccount.__table__.columns
    assert "status" in SocialAccount.__table__.columns
