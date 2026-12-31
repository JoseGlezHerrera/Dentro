"""Where videos and scenes live. Any S3-compatible store works; browsers and the worker talk to it directly."""

from collections.abc import Iterator
from datetime import datetime
from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from .settings import Settings, get_settings

GONE = {"404", "NoSuchKey", "NoSuchUpload", "NotFound"}


def is_gone(error: ClientError) -> bool:
    return error.response["Error"]["Code"] in GONE


class Storage:
    def __init__(self, settings: Settings) -> None:
        self.bucket = settings.s3_bucket
        self._s3: Any = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_key.get_secret_value(),
            aws_secret_access_key=settings.s3_secret.get_secret_value(),
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                connect_timeout=5,
                read_timeout=20,
                retries={"mode": "standard", "max_attempts": 3},
                # Checksums newer than what other stores understand.
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        )

    def _sign(self, action: str, seconds: int, **params: object) -> str:
        url: str = self._s3.generate_presigned_url(action, Params={"Bucket": self.bucket, **params}, ExpiresIn=seconds)
        return url

    # A long video goes up in parts, so a cut only costs the part it was on.

    def start_upload(self, key: str) -> str:
        answer = self._s3.create_multipart_upload(Bucket=self.bucket, Key=key, ContentType="application/octet-stream")
        return str(answer["UploadId"])

    def part_url(self, key: str, upload: str, number: int, size: int, seconds: int) -> str:
        """The size is signed too: nobody can send more than they said."""
        return self._sign("upload_part", seconds, Key=key, UploadId=upload, PartNumber=number, ContentLength=size)

    def parts(self, key: str, upload: str) -> dict[int, tuple[str, int]]:
        """Tag and size of every part that arrived."""
        found: dict[int, tuple[str, int]] = {}
        for page in self._s3.get_paginator("list_parts").paginate(Bucket=self.bucket, Key=key, UploadId=upload):
            for part in page.get("Parts", []):
                found[part["PartNumber"]] = (part["ETag"], part["Size"])
        return found

    def finish_upload(self, key: str, upload: str, parts: dict[int, tuple[str, int]]) -> None:
        listed = [{"PartNumber": number, "ETag": tag} for number, (tag, _) in sorted(parts.items())]
        self._s3.complete_multipart_upload(
            Bucket=self.bucket, Key=key, UploadId=upload, MultipartUpload={"Parts": listed}
        )

    def cancel_upload(self, key: str, upload: str) -> None:
        try:
            self._s3.abort_multipart_upload(Bucket=self.bucket, Key=key, UploadId=upload)
        except ClientError as error:
            if not is_gone(error):
                raise

    def put_url(self, key: str, size: int, seconds: int) -> str:
        return self._sign("put_object", seconds, Key=key, ContentLength=size, ContentType="application/octet-stream")

    def get_url(self, key: str, seconds: int) -> str:
        return self._sign("get_object", seconds, Key=key)

    def size(self, key: str) -> int | None:
        try:
            return int(self._s3.head_object(Bucket=self.bucket, Key=key)["ContentLength"])
        except ClientError as error:
            if is_gone(error):
                return None
            raise

    def start_of(self, key: str, count: int) -> bytes:
        answer = self._s3.get_object(Bucket=self.bucket, Key=key, Range=f"bytes=0-{count - 1}")
        return bytes(answer["Body"].read(count))

    def read(self, key: str, most: int = 10_000) -> bytes | None:
        try:
            return bytes(self._s3.get_object(Bucket=self.bucket, Key=key)["Body"].read(most))
        except ClientError as error:
            if is_gone(error):
                return None
            raise

    def write(self, key: str, data: bytes) -> None:
        self._s3.put_object(Bucket=self.bucket, Key=key, Body=data)

    def delete(self, key: str) -> None:
        self._s3.delete_object(Bucket=self.bucket, Key=key)

    def listing(self, prefix: str) -> Iterator[tuple[str, datetime]]:
        for page in self._s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefix):
            for item in page.get("Contents", []):
                yield item["Key"], item["LastModified"]

    def uploads(self, prefix: str) -> Iterator[tuple[str, str, datetime]]:
        """Uploads that never finished. They take room and no listing shows them."""
        for page in self._s3.get_paginator("list_multipart_uploads").paginate(Bucket=self.bucket, Prefix=prefix):
            for item in page.get("Uploads", []):
                yield item["Key"], item["UploadId"], item["Initiated"]

    def prepare(self, origins: list[str]) -> None:
        """Create the bucket if needed, and let the pages on `origins` read and write with a signed address."""
        try:
            self._s3.head_bucket(Bucket=self.bucket)
        except ClientError as error:
            if not is_gone(error):
                raise
            self._s3.create_bucket(Bucket=self.bucket)
        rule = {
            "AllowedOrigins": origins,
            "AllowedMethods": ["GET", "PUT"],
            "AllowedHeaders": ["content-type"],
            "MaxAgeSeconds": 3600,
        }
        self._s3.put_bucket_cors(Bucket=self.bucket, CORSConfiguration={"CORSRules": [rule]})


@lru_cache
def get_storage() -> Storage:
    return Storage(get_settings())
