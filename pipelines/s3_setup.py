"""Create the pipeline bucket if it is missing, waiting for the S3 server to come up first.

Used by `docker compose --profile s3` (one-shot s3-init service) against MinIO. Safe to run any number of
times. On real AWS create the bucket once yourself (with a budget alert first, see the assignment's cost
safety rules); this script then only confirms it exists.

    S3_BUCKET=costlens-data S3_ENDPOINT_URL=http://localhost:9000 python -m pipelines.s3_setup
"""

import os
import sys
import time

from pipelines.log import get_logger, setup_logging

log = get_logger("s3_setup")


def ensure_bucket(client, bucket: str, attempts: int = 30, wait_seconds: float = 2.0) -> bool:
    """True if the bucket was created now, False if it was already there."""
    from botocore.exceptions import ClientError, EndpointConnectionError

    for attempt in range(1, attempts + 1):
        try:
            names = [b["Name"] for b in client.list_buckets().get("Buckets", [])]
            if bucket in names:
                return False
            client.create_bucket(Bucket=bucket)
            return True
        except (EndpointConnectionError, ClientError) as exc:
            if attempt == attempts:
                raise
            log.info(f"S3 not ready yet ({type(exc).__name__}), retry {attempt}/{attempts}")
            time.sleep(wait_seconds)
    return False


def main() -> int:
    setup_logging()
    import boto3

    bucket = os.getenv("S3_BUCKET", "")
    if not bucket:
        log.error("S3_BUCKET is not set")
        return 1
    client = boto3.client("s3", endpoint_url=os.getenv("S3_ENDPOINT_URL") or None)
    created = ensure_bucket(client, bucket)
    log.info(f"bucket {bucket} {'created' if created else 'already exists'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
