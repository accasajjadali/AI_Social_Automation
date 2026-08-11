from datetime import UTC, datetime, timedelta

import pytest

from app.application.folder_dispatch_governance import (
    FolderDispatchGovernance,
    FolderDispatchIntent,
)
from app.application.folder_routing import (
    DerivedFolderOutput,
    FolderAccountMapping,
    MappingSourceFile,
)


class _Routing:
    def __init__(self, mapping, source, output):
        self.mapping, self.source, self.output = mapping, source, output

    def get_mapping(self, workspace_id, mapping_id):
        if self.mapping.workspace_id == workspace_id and self.mapping.id == mapping_id:
            return self.mapping
        return None

    def list_source_files(self, workspace_id, mapping_id):
        return (self.source,) if self.source.workspace_id == workspace_id and self.source.mapping_id == mapping_id else ()

    def list_outputs(self, workspace_id, mapping_id):
        return (self.output,) if self.output.workspace_id == workspace_id and self.output.mapping_id == mapping_id else ()


class _Activation:
    def __init__(self):
        self.active = False
        self.calls = []

    def activate_youtube_pilot(self, **values):
        self.calls.append(values)
        self.active = True
        return values

    def can_dispatch(self, **values):
        return self.active and values == {
            "workspace_id": "workspace",
            "platform": "youtube",
            "account_id": "account-a",
            "channel_id": "channel-a",
        }


def _subject(tmp_path, *, confirmed=True, platform="youtube", account_ready=True, credential_ready=True, transport_ready=True):
    rendered = tmp_path / "derived.mp4"
    rendered.write_bytes(b"approved-output")
    mapping = FolderAccountMapping("mapping-a", "workspace", "folder-a", "account-a", platform, "channel-a")
    source = MappingSourceFile("source-a", "workspace", "mapping-a", "source-hash", str(tmp_path / "source.mp4"))
    output = DerivedFolderOutput(
        "output-a", "workspace", "mapping-a", "source-a", str(rendered), "derived-hash", "completed"
    )
    activation = _Activation()
    governance = FolderDispatchGovernance(
        routing=_Routing(mapping, source, output),
        activation=activation,
        account_approved=lambda _mapping: account_ready,
        credential_ready=lambda reference, _mapping: credential_ready and reference == "windows-credential:account-a",
        transport_ready=lambda selected_platform, _mapping: transport_ready and selected_platform.value == platform,
    )
    intent = FolderDispatchIntent(
        "workspace",
        "mapping-a",
        "source-a",
        "output-a",
        "derived-hash",
        "account-a",
        "channel-a",
        platform,
        "windows-credential:account-a",
        confirmed,
    )
    return governance, activation, intent, mapping, source, output


def test_activation_requires_exact_confirmed_mapping_output_and_revalidates_before_dispatch(tmp_path):
    governance, activation, intent, _mapping, _source, _output = _subject(tmp_path)

    assert [issue.code for issue in governance.can_dispatch(intent).issues] == ["activation_required"]
    expires = datetime.now(UTC) + timedelta(minutes=5)
    governance.activate(intent, expires_at=expires)

    assert activation.calls[0]["account_id"] == "account-a"
    assert activation.calls[0]["channel_id"] == "channel-a"
    assert governance.can_dispatch(intent).is_ready


@pytest.mark.parametrize(
    ("changes", "issue"),
    [
        ({"account_id": "account-b"}, "mapping_identity_mismatch"),
        ({"destination_identity": "channel-b"}, "mapping_identity_mismatch"),
        ({"derived_output_hash": "different"}, "output_ineligible"),
        ({"source_file_id": "source-b"}, "source_unavailable"),
        ({"user_confirmed": False}, "confirmation_required"),
    ],
)
def test_identity_output_and_confirmation_mismatches_fail_closed(tmp_path, changes, issue):
    governance, _activation, intent, _mapping, _source, _output = _subject(tmp_path)
    values = dict(intent.__dict__)
    values.update(changes)
    changed = FolderDispatchIntent(**values)
    assert issue in {item.code for item in governance.evaluate_readiness(changed).issues}


@pytest.mark.parametrize(
    ("account_ready", "credential_ready", "transport_ready", "issue"),
    [
        (False, True, True, "account_unapproved"),
        (True, False, True, "credential_unavailable"),
        (True, True, False, "transport_unavailable"),
    ],
)
def test_each_external_readiness_boundary_is_independent(tmp_path, account_ready, credential_ready, transport_ready, issue):
    governance, _activation, intent, _mapping, _source, _output = _subject(
        tmp_path,
        account_ready=account_ready,
        credential_ready=credential_ready,
        transport_ready=transport_ready,
    )
    assert issue in {item.code for item in governance.evaluate_readiness(intent).issues}


def test_startup_reconnect_and_restore_never_activate_implicitly(tmp_path):
    governance, activation, intent, _mapping, _source, _output = _subject(tmp_path)

    for _ in range(3):
        assert [item.code for item in governance.can_dispatch(intent).issues] == ["activation_required"]

    assert activation.calls == []
    assert activation.active is False


def test_unsupported_platform_remains_unconfigured_even_when_local_checks_pass(tmp_path):
    governance, activation, intent, _mapping, _source, _output = _subject(tmp_path, platform="instagram")
    with pytest.raises(ValueError, match="approved activation"):
        governance.activate(intent, expires_at=datetime.now(UTC) + timedelta(minutes=5))
    assert activation.calls == []


@pytest.mark.parametrize(
    "reference",
    [
        "Bearer actual-material",
        "access_token=value",
        "refresh_token=value",
        "password=value",
        "secret=value",
    ],
)
def test_credential_material_is_rejected_from_intent(reference):
    with pytest.raises(ValueError, match="material"):
        FolderDispatchIntent(
            "workspace", "mapping", "source", "output", "hash", "account", "channel",
            "youtube", reference, True,
        )
