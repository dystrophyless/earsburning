"""Minimal AWS Secrets Manager client (GetSecretValue, PutSecretValue) with SigV4 and no dependencies.

Credentials come from the standard environment variables or, on ECS, from the task role
credentials endpoint. Secret values are never logged.
"""
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from urllib.request import Request, urlopen

ECS_CREDENTIALS = "http://169.254.170.2"
SERVICE = "secretsmanager"


class SecretError(Exception):
    """A secret could not be read or written. The message never contains the value."""


def _sign(key, text):
    return hmac.new(key, text.encode(), hashlib.sha256).digest()


class Client:
    def __init__(self, region=None, environ=None, opener=urlopen, clock=None):
        self.environ = os.environ if environ is None else environ
        self.region = region or self.environ.get("AWS_REGION") or self.environ.get("AWS_DEFAULT_REGION")
        if not self.region:
            raise SecretError("Set AWS_REGION to read secrets")
        self.opener = opener
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._cached = None

    def credentials(self):
        env = self.environ
        if env.get("AWS_ACCESS_KEY_ID") and env.get("AWS_SECRET_ACCESS_KEY"):
            return env["AWS_ACCESS_KEY_ID"], env["AWS_SECRET_ACCESS_KEY"], env.get("AWS_SESSION_TOKEN")
        relative = env.get("AWS_CONTAINER_CREDENTIALS_RELATIVE_URI")
        if not relative:
            raise SecretError("No AWS credentials available")
        if self._cached and self._cached[3] > self.clock().timestamp() + 300:
            return self._cached[:3]
        with self.opener(ECS_CREDENTIALS + relative, timeout=5) as response:
            data = json.loads(response.read(65536))
        expires = datetime.fromisoformat(data["Expiration"].replace("Z", "+00:00")).timestamp()
        self._cached = (data["AccessKeyId"], data["SecretAccessKey"], data.get("Token"), expires)
        return self._cached[:3]

    def call(self, action, payload):
        key_id, secret, session = self.credentials()
        host = f"{SERVICE}.{self.region}.amazonaws.com"
        body = json.dumps(payload).encode()
        stamp = self.clock().strftime("%Y%m%dT%H%M%SZ")
        day = stamp[:8]
        headers = {"content-type": "application/x-amz-json-1.1", "host": host, "x-amz-date": stamp,
                   "x-amz-target": f"secretsmanager.{action}"}
        if session:
            headers["x-amz-security-token"] = session
        names = ";".join(sorted(headers))
        canonical = "\n".join(["POST", "/", "", *(f"{k}:{headers[k]}" for k in sorted(headers)), "", names,
                               hashlib.sha256(body).hexdigest()])
        scope = f"{day}/{self.region}/{SERVICE}/aws4_request"
        to_sign = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
        key = _sign(_sign(_sign(_sign(("AWS4" + secret).encode(), day), self.region), SERVICE), "aws4_request")
        signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
        request = Request(f"https://{host}/", data=body, method="POST")
        for name, value in headers.items():
            if name != "host":
                request.add_header(name, value)
        request.add_unredirected_header(
            "Authorization", f"AWS4-HMAC-SHA256 Credential={key_id}/{scope}, SignedHeaders={names}, "
                             f"Signature={signature}")
        try:
            with self.opener(request, timeout=10) as response:
                return json.loads(response.read(1_000_000))
        except OSError as error:
            raise SecretError(f"Secrets Manager {action} failed: {type(error).__name__} "
                              f"{getattr(error, 'code', '')}".strip()) from None

    def get(self, secret_id):
        value = self.call("GetSecretValue", {"SecretId": secret_id}).get("SecretString")
        if not isinstance(value, str):
            raise SecretError(f"Secret {secret_id} has no string value")
        return value

    def put(self, secret_id, value):
        self.call("PutSecretValue", {"SecretId": secret_id, "SecretString": value})
