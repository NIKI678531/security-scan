"""Raw artifact storage. Keys are content-addressed and written once (immutable evidence)."""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Protocol

from sscc.config import Settings


class BlobStore(Protocol):
    def put(self, key: str, data: bytes) -> str: ...

    def get(self, key: str) -> bytes: ...

    def exists(self, key: str) -> bool: ...


def artifact_key(github_repo_id: int, github_run_id: int, github_artifact_id: int, sha256: str) -> str:
    return f"artifacts/{github_repo_id}/{github_run_id}/{github_artifact_id}/{sha256}.zip"


class LocalBlobStore:
    def __init__(self, root: str):
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("blob key escapes the storage root")
        return path

    def put(self, key: str, data: bytes) -> str:
        path = self._path(key)
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_bytes(data)
            tmp.replace(path)
        return f"local://{key}"

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def exists(self, key: str) -> bool:
        return self._path(key).exists()


class AzureBlobStore:
    """Private container, Managed Identity auth, no overwrite (versioning + soft delete on the account)."""

    def __init__(self, account_url: str, container: str):
        from azure.identity import DefaultAzureCredential
        from azure.storage.blob import BlobServiceClient

        self._container = BlobServiceClient(
            account_url, credential=DefaultAzureCredential()
        ).get_container_client(container)

    def put(self, key: str, data: bytes) -> str:
        from azure.core.exceptions import ResourceExistsError

        blob = self._container.get_blob_client(key)
        # Content-addressed key: an existing blob already holds these exact bytes.
        with contextlib.suppress(ResourceExistsError):
            blob.upload_blob(data, overwrite=False)
        return blob.url

    def get(self, key: str) -> bytes:
        return self._container.get_blob_client(key).download_blob().readall()

    def exists(self, key: str) -> bool:
        return self._container.get_blob_client(key).exists()


def key_from_uri(uri: str) -> str:
    if uri.startswith("local://"):
        return uri[len("local://") :]
    marker = "/artifacts/"
    idx = uri.find(marker)
    if idx < 0:
        raise ValueError(f"unrecognised blob uri {uri!r}")
    return uri[idx + 1 :]


def get_blob_store(settings: Settings) -> BlobStore:
    if settings.blob_backend == "azure":
        return AzureBlobStore(settings.blob_account_url, settings.blob_container)
    return LocalBlobStore(settings.blob_local_dir)
