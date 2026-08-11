from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_runtime_and_platform_support_documents_are_present_and_linked():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/windows-setup.md" in readme
    assert "docs/platform-support.md" in readme
    assert (ROOT / "docs/windows-setup.md").is_file()
    assert (ROOT / "docs/platform-support.md").is_file()


def test_documents_state_the_fake_adapter_and_external_credential_boundaries():
    text = "\n".join(
        (ROOT / relative).read_text(encoding="utf-8")
        for relative in ("README.md", "docs/architecture.md", "docs/platform-support.md")
    ).casefold()
    assert "fake" in text
    assert "not available for real publishing" in text
    assert "must not appear" in text or "must remain outside" in text


def test_stage8_release_handoff_is_truthful_about_the_internal_build_boundary():
    text = (ROOT / "docs" / "release-manifest.md").read_text(encoding="utf-8").casefold()
    for required in (
        "unsigned internal windows desktop release candidate",
        "remote publishing is disabled",
        "interactive executable launch/restart: verified locally",
        "installer: not built",
        "automatic updates: not implemented",
        "signing: not performed",
        "windows credential manager",
    ):
        assert required in text
