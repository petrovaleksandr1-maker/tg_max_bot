from __future__ import annotations

from contextlib import asynccontextmanager

import aioboto3
from botocore.config import Config
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from core.logger import get_logger
from core.settings import get_settings

log = get_logger(__name__)
settings = get_settings()


def _client_config() -> Config:
    return Config(s3={"addressing_style": "path"})


class S3Service:
    def __init__(self) -> None:
        self.session = aioboto3.Session()
        self.endpoint_url = settings.s3_endpoint_url
        self.access_key = settings.s3_access_key_id.get_secret_value()
        self.secret_key = settings.s3_secret_access_key.get_secret_value()
        self.master_bucket = settings.s3_master_bucket
        self.temp_bucket = settings.s3_temp_bucket

    @asynccontextmanager
    async def client(self):
        async with self.session.client(
            "s3",
            endpoint_url=self.endpoint_url,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            config=_client_config(),
        ) as client:
            yield client

    async def upload_master(self, key: str, data: bytes, content_type: str = "image/jpeg") -> str:
        return await self._upload(bucket=self.master_bucket, key=key, data=data, content_type=content_type)

    async def upload_temp(self, key: str, data: bytes, content_type: str = "image/jpeg") -> str:
        return await self._upload(bucket=self.temp_bucket, key=key, data=data, content_type=content_type)

    async def delete_temp(self, key: str) -> None:
        await self._delete(bucket=self.temp_bucket, key=key)

    async def delete_master(self, key: str) -> None:
        await self._delete(bucket=self.master_bucket, key=key)

    async def list_temp_objects(self) -> list[tuple[str, "datetime"]]:
        objects: list[tuple[str, "datetime"]] = []
        continuation_token: str | None = None
        async with self.client() as client:
            while True:
                kwargs = {"Bucket": self.temp_bucket}
                if continuation_token:
                    kwargs["ContinuationToken"] = continuation_token
                resp = await client.list_objects_v2(**kwargs)
                contents = resp.get("Contents", [])
                for obj in contents:
                    key = obj.get("Key")
                    lm = obj.get("LastModified")
                    if key and lm:
                        objects.append((key, lm))
                if resp.get("IsTruncated"):
                    continuation_token = resp.get("NextContinuationToken")
                else:
                    break
        return objects

    async def _upload(self, bucket: str, key: str, data: bytes, content_type: str) -> str:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1.5, min=1.5),
            retry=retry_if_exception_type(Exception),
            reraise=True,
        ):
            with attempt:
                try:
                    async with self.client() as client:
                        await client.put_object(Bucket=bucket, Key=key, Body=data, ContentType=content_type)
                        url = f"{self.endpoint_url}/{bucket}/{key}"
                        log.info("s3_upload_success", bucket=bucket, key=key)
                        return url
                except Exception as exc:  # noqa: PERF203
                    log.warning(
                        "s3_upload_retry",
                        bucket=bucket,
                        key=key,
                        attempt=attempt.retry_state.attempt_number,
                        wait=attempt.retry_state.next_action.sleep if attempt.retry_state.next_action else None,
                        exc_info=exc,
                    )
                    raise
        raise RuntimeError("Unreachable")

    async def get_object(self, bucket: str, key: str) -> bytes:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1.5, min=1.5),
            retry=retry_if_exception_type(Exception),
            reraise=True,
        ):
            with attempt:
                try:
                    async with self.client() as client:
                        resp = await client.get_object(Bucket=bucket, Key=key)
                        body = await resp["Body"].read()
                        log.info("s3_get_success", bucket=bucket, key=key)
                        return body
                except Exception as exc:
                    log.warning(
                        "s3_get_retry",
                        bucket=bucket,
                        key=key,
                        attempt=attempt.retry_state.attempt_number,
                        wait=attempt.retry_state.next_action.sleep if attempt.retry_state.next_action else None,
                        exc_info=exc,
                    )
                    raise
        raise RuntimeError("Unreachable")

    async def _delete(self, bucket: str, key: str) -> None:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1.5, min=1.5),
            retry=retry_if_exception_type(Exception),
            reraise=True,
        ):
            with attempt:
                try:
                    async with self.client() as client:
                        await client.delete_object(Bucket=bucket, Key=key)
                        log.info("s3_delete_success", bucket=bucket, key=key)
                        return
                except Exception as exc:  # noqa: PERF203
                    log.warning(
                        "s3_delete_retry",
                        bucket=bucket,
                        key=key,
                        attempt=attempt.retry_state.attempt_number,
                        wait=attempt.retry_state.next_action.sleep if attempt.retry_state.next_action else None,
                        exc_info=exc,
                    )
                    raise
        raise RuntimeError("Unreachable")
