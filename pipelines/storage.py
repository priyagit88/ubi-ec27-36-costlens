"""Storage adapter: one small interface the pipeline uses for every file read/write (assignment 6.8).

Keys look like S3 object keys, relative to a root: "bronze/provider=aws/period=2026-09-01_2026-11-29/x.csv".
Two adapters, chosen by environment variables, with the same behaviour:

    PIPELINE_STORAGE=local   folders under DATA_ROOT (default "data")
    PIPELINE_STORAGE=s3      objects in S3_BUCKET, under an optional S3_PREFIX. S3_ENDPOINT_URL points at
                             an S3-compatible server such as MinIO (docker compose --profile s3); leave it
                             empty for real AWS. Credentials come from the usual AWS variables or an IAM
                             role (Lambda), never from code.

A prefix always means a folder: "landing/aws" matches "landing/aws/x.csv" but never "landing/aws2/x.csv",
in both adapters, so local runs and S3 runs list and delete exactly the same keys.
"""

import os
from abc import ABC, abstractmethod
from pathlib import Path, PurePosixPath


def check_key(key: str) -> str:
    """Refuse keys that try to escape the root, e.g. "../../etc/passwd"."""
    parts = PurePosixPath(key).parts
    if not key or PurePosixPath(key).is_absolute() or ".." in parts:
        raise ValueError(f"invalid storage key: {key!r}")
    return key


class StorageAdapter(ABC):
    @abstractmethod
    def read_bytes(self, key: str) -> bytes: ...

    @abstractmethod
    def write_bytes(self, key: str, data: bytes) -> None: ...

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def list(self, prefix: str) -> list[str]:
        """All keys under the folder `prefix` (recursive), sorted."""

    @abstractmethod
    def delete_key(self, key: str) -> None:
        """Delete one key; a key that does not exist is not an error."""

    def delete_prefix(self, prefix: str) -> int:
        """Delete every key under the folder `prefix`; returns how many were deleted."""
        keys = self.list(prefix)
        for key in keys:
            self.delete_key(key)
        return len(keys)


class LocalStorage(StorageAdapter):
    def __init__(self, root: Path | str):
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        return self.root.joinpath(*PurePosixPath(check_key(key)).parts)

    def read_bytes(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def write_bytes(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)          # write-then-rename, so a crash never leaves a half-written file

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def list(self, prefix: str) -> list[str]:
        base = self._path(prefix)
        if not base.is_dir():
            return []
        return sorted(p.relative_to(self.root).as_posix() for p in base.rglob("*") if p.is_file())

    def delete_key(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


class S3Storage(StorageAdapter):
    """The same interface over an S3 bucket (AWS or MinIO). Each object write is atomic in S3 itself."""

    def __init__(self, bucket: str, prefix: str = "", client=None):
        if not bucket:
            raise ValueError("S3_BUCKET is not set")
        if client is None:
            import boto3  # only needed for S3 runs, so local runs work without it

            client = boto3.client("s3", endpoint_url=os.getenv("S3_ENDPOINT_URL") or None,
                                  region_name=os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION"))
        self.client = client
        self.bucket = bucket
        self.prefix = prefix.strip("/")

    def _key(self, key: str) -> str:
        check_key(key)
        return f"{self.prefix}/{key}" if self.prefix else key

    def _strip(self, full: str) -> str:
        return full[len(self.prefix) + 1:] if self.prefix else full

    def read_bytes(self, key: str) -> bytes:
        try:
            return self.client.get_object(Bucket=self.bucket, Key=self._key(key))["Body"].read()
        except self.client.exceptions.NoSuchKey as exc:
            raise FileNotFoundError(f"s3://{self.bucket}/{self._key(key)}") from exc

    def write_bytes(self, key: str, data: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=self._key(key), Body=data)

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self.client.head_object(Bucket=self.bucket, Key=self._key(key))
            return True
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return False
            raise

    def list(self, prefix: str) -> list[str]:
        folder = self._key(prefix.rstrip("/")) + "/"
        keys = []
        for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=folder):
            keys += [self._strip(obj["Key"]) for obj in page.get("Contents", [])]
        return sorted(keys)

    def delete_key(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self._key(key))

    def delete_prefix(self, prefix: str) -> int:
        keys = self.list(prefix)
        for i in range(0, len(keys), 1000):          # S3 deletes at most 1000 keys per request
            batch = [{"Key": self._key(k)} for k in keys[i:i + 1000]]
            self.client.delete_objects(Bucket=self.bucket, Delete={"Objects": batch, "Quiet": True})
        return len(keys)


def get_storage() -> StorageAdapter:
    """Storage chosen by environment variables (12-factor): see the module docstring."""
    kind = os.getenv("PIPELINE_STORAGE", "local")
    if kind == "local":
        return LocalStorage(os.getenv("DATA_ROOT", "data"))
    if kind == "s3":
        return S3Storage(os.getenv("S3_BUCKET", ""), os.getenv("S3_PREFIX", ""))
    raise ValueError(f"unsupported PIPELINE_STORAGE={kind!r} (use 'local' or 's3')")
