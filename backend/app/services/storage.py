"""Private S3-compatible objects. Pass tenant and session from authenticated server context."""

import os
import re
import secrets
from dataclasses import dataclass


@dataclass(frozen=True)
class PrivateStorage:
    client: object
    bucket: str

    @classmethod
    def configured(cls):
        import boto3
        from botocore.config import Config

        endpoint = os.environ["VESTIS_STORAGE_ENDPOINT"]
        if not endpoint.startswith("https://"):
            raise ValueError("Storage must use HTTPS")
        client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name=os.getenv("AWS_DEFAULT_REGION", "auto"),
            config=Config(signature_version="s3v4"),
        )
        return cls(client, os.environ["VESTIS_STORAGE_BUCKET"])

    def key(self, tenant, session, object_id):
        if any(
            not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", part)
            for part in (tenant, session, object_id)
        ):
            raise ValueError("Invalid object scope")
        return f"private/{tenant}/{session}/{object_id}"

    def put(self, tenant, session, validated_jpeg):
        if not 0 < len(validated_jpeg) <= 8388608:
            raise ValueError("Unsupported size")
        object_id = secrets.token_hex(24)
        self.client.put_object(
            Bucket=self.bucket,
            Key=self.key(tenant, session, object_id),
            Body=validated_jpeg,
            ContentType="image/jpeg",
            CacheControl="private,no-store",
        )
        return object_id

    def preview(self, tenant, session, object_id):
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": self.key(tenant, session, object_id)},
            ExpiresIn=120,
        )

    def delete(self, tenant, session, object_id):
        self.client.delete_object(
            Bucket=self.bucket, Key=self.key(tenant, session, object_id)
        )


def expire(c, now):
    rows = c.execute(
        "SELECT tenant,session_id,oid FROM private_objects WHERE expires<=? ORDER BY expires LIMIT 100",
        (now,),
    ).fetchall()
    if not rows:
        return 0
    client = PrivateStorage.configured()
    count = 0
    for row in rows:
        try:
            client.delete(row[0], row[1], row[2])
        except Exception:
            import logging

            logging.getLogger("vestis").error("private_delete_failed")
            continue
        c.execute("DELETE FROM private_objects WHERE oid=?", (row[2],))
        count += 1
    return count
