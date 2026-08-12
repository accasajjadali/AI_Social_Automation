"""Deterministic offline Folder-to-Publish release acceptance fixture."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from app.application.dispatch_observability import (
    DispatchIdentity,
    DispatchObservabilityService,
    DispatchState,
    JsonDispatchJournal,
)
from app.application.folder_routing import (
    DerivedFolderOutput,
    FolderAccountMapping,
    MappingSourceFile,
    SourceFolder,
)
from app.domain.publishing import PublishingPlatform


@dataclass(frozen=True)
class OfflineAcceptanceReport:
    mappings: int
    sources: int
    outputs: int
    queued_attempts: int
    duplicate_attempts_blocked: int
    source_files_unchanged: bool
    mapping_isolation_verified: bool
    network_requests: int = 0

    @property
    def passed(self) -> bool:
        return (
            self.mappings == 2
            and self.sources == 2
            and self.outputs == 2
            and self.queued_attempts == 2
            and self.duplicate_attempts_blocked == 2
            and self.source_files_unchanged
            and self.mapping_isolation_verified
            and self.network_requests == 0
        )


class OfflineAcceptanceRunner:
    """Exercise routing and duplicate recovery without invoking any transport."""

    def run(self, root: Path) -> OfflineAcceptanceReport:
        root = Path(root)
        source_root = root / "sources"
        output_root = root / "outputs"
        source_root.mkdir(parents=True, exist_ok=True)
        output_root.mkdir(parents=True, exist_ok=True)

        folders = (
            SourceFolder("folder-a", "workspace-test", str(source_root / "a"), "Folder A"),
            SourceFolder("folder-b", "workspace-test", str(source_root / "b"), "Folder B"),
        )
        mappings = (
            FolderAccountMapping(
                "mapping-a",
                "workspace-test",
                folders[0].id,
                "account-a",
                PublishingPlatform.YOUTUBE,
                "channel-a",
            ),
            FolderAccountMapping(
                "mapping-b",
                "workspace-test",
                folders[1].id,
                "account-b",
                PublishingPlatform.TIKTOK,
                "creator-b",
            ),
        )

        source_files: list[MappingSourceFile] = []
        outputs: list[DerivedFolderOutput] = []
        original_hashes: dict[str, str] = {}
        for index, mapping in enumerate(mappings, start=1):
            folder = Path(folders[index - 1].canonical_path)
            folder.mkdir(parents=True, exist_ok=True)
            source_path = folder / f"video-{index}.fixture"
            source_path.write_bytes(f"licensed-offline-fixture-{index}".encode())
            fingerprint = _hash(source_path)
            original_hashes[str(source_path)] = fingerprint
            source = MappingSourceFile(
                f"source-{index}",
                "workspace-test",
                mapping.id,
                fingerprint,
                str(source_path),
            )
            output_path = output_root / mapping.id / f"derived-{index}.fixture"
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(source_path.read_bytes() + b"-derived")
            output = DerivedFolderOutput(
                f"output-{index}",
                "workspace-test",
                mapping.id,
                source.id,
                str(output_path),
                _hash(output_path),
                "completed",
            )
            source_files.append(source)
            outputs.append(output)

        observability = DispatchObservabilityService(
            JsonDispatchJournal(root / "dispatch" / "journal.json")
        )
        duplicates = 0
        queued = 0
        for mapping, source, output in zip(mappings, source_files, outputs, strict=True):
            identity = DispatchIdentity(
                source.source_fingerprint,
                mapping.id,
                output.output_hash,
                mapping.account_id,
                mapping.destination_identity,
                mapping.platform,
                f"offline-attempt-{mapping.id}",
            )
            if observability.begin(identity).state is DispatchState.QUEUED:
                queued += 1
            duplicate = observability.begin(
                DispatchIdentity(
                    source.source_fingerprint,
                    mapping.id,
                    output.output_hash,
                    mapping.account_id,
                    mapping.destination_identity,
                    mapping.platform,
                    f"duplicate-{mapping.id}",
                )
            )
            if duplicate.state is DispatchState.DUPLICATE_BLOCKED:
                duplicates += 1

        unchanged = all(_hash(Path(path)) == digest for path, digest in original_hashes.items())
        isolated = all(
            source.mapping_id == output.mapping_id == mapping.id
            and output.source_file_id == source.id
            for mapping, source, output in zip(mappings, source_files, outputs, strict=True)
        )
        return OfflineAcceptanceReport(
            len(mappings),
            len(source_files),
            len(outputs),
            queued,
            duplicates,
            unchanged,
            isolated,
        )


def _hash(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()
