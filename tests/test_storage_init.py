from unittest.mock import Mock, patch

import pytest
from minio.error import S3Error

from backend import storage


@pytest.mark.parametrize(
    ("code", "visible", "success"),
    [
        ("BucketAlreadyOwnedByYou", True, True),
        ("BucketAlreadyOwnedByYou", False, False),
        ("BucketAlreadyExists", True, False),
        ("AccessDenied", True, False),
    ],
)
def test_concurrent_bucket_creation(monkeypatch, code, visible, success):
    monkeypatch.setenv("MINIO_ACCESS_KEY", "fixture")
    monkeypatch.setenv("MINIO_SECRET_KEY", "fixture")
    api = Mock()
    api.bucket_exists.side_effect = [False, visible]
    api.make_bucket.side_effect = S3Error(None, code, "fixture", None, None, None)
    with patch("minio.Minio", return_value=api):
        if success:
            assert storage.client.__wrapped__() is api
        else:
            with pytest.raises(S3Error, match=code):
                storage.client.__wrapped__()
