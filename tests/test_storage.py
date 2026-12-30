import json
import uuid
from decimal import Decimal
from typing import Any

from botocore.exceptions import ClientError

from app.core.config import Settings
from app.services.s3_storage import S3StorageService


class _FakeS3Client:
    def __init__(self, *, healthy: bool = True) -> None:
        self.healthy = healthy
        self.objects: dict[str, dict[str, Any]] = {}
        self.presigned_calls: list[dict[str, Any]] = []

    def head_bucket(self, Bucket: str) -> None:  # noqa: N803
        if not self.healthy:
            raise ClientError(
                {"Error": {"Code": "403", "Message": "Forbidden"}},
                "HeadBucket",
            )

    def put_object(
        self,
        Bucket: str,  # noqa: N803
        Key: str,  # noqa: N803
        Body: bytes,  # noqa: N803
        ContentType: str,  # noqa: N803
    ) -> None:
        self.objects[Key] = {
            "bucket": Bucket,
            "body": Body,
            "content_type": ContentType,
        }

    def generate_presigned_url(
        self,
        client_method: str,
        Params: dict[str, Any],  # noqa: N803
        ExpiresIn: int,  # noqa: N803
    ) -> str:
        self.presigned_calls.append(
            {"method": client_method, "params": Params, "expires_in": ExpiresIn}
        )
        return f"https://s3.example.com/{Params['Bucket']}/{Params['Key']}?sig=fake"

    def delete_object(self, Bucket: str, Key: str) -> None:  # noqa: N803
        self.objects.pop(Key, None)


def test_upload_raw_pdf_sanitizes_filename(test_settings: Settings) -> None:
    fake_client = _FakeS3Client()
    storage = S3StorageService(test_settings, client=fake_client)
    inv_id = uuid.uuid4()

    key = storage.upload_raw_pdf(inv_id, "../../my invoice (final).pdf", b"%PDF-1.4")

    assert key == f"raw/{inv_id}/my_invoice__final_.pdf"
    assert fake_client.objects[key]["content_type"] == "application/pdf"
    assert fake_client.objects[key]["body"] == b"%PDF-1.4"


def test_upload_extracted_json_handles_decimals(test_settings: Settings) -> None:
    fake_client = _FakeS3Client()
    storage = S3StorageService(test_settings, client=fake_client)
    inv_id = uuid.uuid4()

    key = storage.upload_extracted_json(inv_id, {"total": Decimal("1728.00")})

    assert key == f"extracted/{inv_id}.json"
    saved = json.loads(fake_client.objects[key]["body"].decode("utf-8"))
    assert saved["total"] == "1728.00"


def test_presigned_url_and_health_check(test_settings: Settings) -> None:
    healthy_storage = S3StorageService(test_settings, client=_FakeS3Client(healthy=True))
    unhealthy_storage = S3StorageService(test_settings, client=_FakeS3Client(healthy=False))

    assert healthy_storage.check_health() is True
    assert unhealthy_storage.check_health() is False

    url = healthy_storage.generate_presigned_download_url("raw/abc/inv.pdf", expires_in=300)
    assert "raw/abc/inv.pdf" in url
