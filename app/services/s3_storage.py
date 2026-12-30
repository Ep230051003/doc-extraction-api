import json
import re
import uuid
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings


class StorageError(RuntimeError):
    """Raised when an object storage operation fails."""


def _sanitize_filename(filename: str) -> str:
    base = Path(filename).name or "document.pdf"
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", base)
    return cleaned[:180]


class S3StorageService:
    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        self.bucket_name = settings.s3_bucket_name
        self.presigned_url_expiry = settings.s3_presigned_url_expiry
        self._client = client or boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key_id,
            aws_secret_access_key=settings.s3_secret_access_key,
            config=Config(
                signature_version="s3v4",
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        )

    def check_health(self) -> bool:
        try:
            self._client.head_bucket(Bucket=self.bucket_name)
            return True
        except (ClientError, BotoCoreError):
            return False

    def upload_raw_pdf(self, invoice_id: uuid.UUID, filename: str, content: bytes) -> str:
        safe_name = _sanitize_filename(filename)
        key = f"raw/{invoice_id}/{safe_name}"
        try:
            self._client.put_object(
                Bucket=self.bucket_name,
                Key=key,
                Body=content,
                ContentType="application/pdf",
            )
            return key
        except (ClientError, BotoCoreError) as exc:
            raise StorageError(f"Failed to upload raw PDF to '{key}': {exc}") from exc

    def upload_extracted_json(self, invoice_id: uuid.UUID, payload: dict[str, Any]) -> str:
        key = f"extracted/{invoice_id}.json"
        body = json.dumps(payload, indent=2, default=str).encode("utf-8")
        try:
            self._client.put_object(
                Bucket=self.bucket_name,
                Key=key,
                Body=body,
                ContentType="application/json",
            )
            return key
        except (ClientError, BotoCoreError) as exc:
            raise StorageError(f"Failed to upload extracted JSON to '{key}': {exc}") from exc

    def generate_presigned_download_url(
        self,
        key: str,
        expires_in: int | None = None,
    ) -> str:
        expiry = expires_in or self.presigned_url_expiry
        try:
            return self._client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket_name, "Key": key},
                ExpiresIn=expiry,
            )
        except (ClientError, BotoCoreError) as exc:
            raise StorageError(f"Failed to generate presigned URL for '{key}': {exc}") from exc

    def delete_object(self, key: str) -> None:
        try:
            self._client.delete_object(Bucket=self.bucket_name, Key=key)
        except (ClientError, BotoCoreError) as exc:
            raise StorageError(f"Failed to delete object '{key}': {exc}") from exc
