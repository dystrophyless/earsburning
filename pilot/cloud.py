"""Fargate storage adapter. Only hashed invitation keys reach DynamoDB."""

import json
import os
import socket
import time

import pilot
from public_app import make_app, Throttle


class Events:
    def __init__(self, table):
        self.table = table

    def check(self):
        self.table.get_item(
            Key={"pk": "health", "sk": "health"}, ProjectionExpression="pk"
        )

    def record(self, data):
        code, visit, seq, name, plan, x, extra, price = pilot.validate(data)
        if not code:
            return
        participant = pilot.digest(code)
        key = {"pk": "invite", "sk": participant}
        invite = self.table.get_item(Key=key, ConsistentRead=True).get("Item")
        now = time.time()
        if not invite or invite["expires"] <= now:
            return
        row = {
            "participant": participant,
            "visit": visit,
            "seq": seq,
            "received": now,
            "event": name,
            "plan": plan,
            "x": x,
            "extra": extra,
            "price": price,
        }
        try:
            self.table.put_item(
                Item={
                    "pk": "qa" if invite.get("qa") else pilot.VERSION,
                    "sk": f"{participant}#{visit}#{seq}",
                    "payload": json.dumps(row),
                    "expires": invite["expires"],
                },
                ConditionExpression="attribute_not_exists(pk)",
            )
        except self.table.meta.client.exceptions.ConditionalCheckFailedException:
            pass


def serve():
    import boto3
    import waitress
    from botocore.config import Config
    from botocore.exceptions import BotoCoreError, ClientError
    from threading import local

    # Boto resources belong to the worker thread using them.
    state = local()
    throttle = Throttle()

    def application(env, start_response):
        started = time.monotonic()
        if not hasattr(state, "app"):
            db = boto3.session.Session().resource(
                "dynamodb",
                config=Config(
                    connect_timeout=2, read_timeout=3, retries={"max_attempts": 1}
                ),
            )
            state.app = make_app(
                None,
                os.environ["PILOT_ORIGIN"],
                Events(db.Table(os.environ["TABLE"])),
                throttle=throttle,
            )
        try:
            result = state.app(env, start_response)
        except (BotoCoreError, ClientError):
            start_response("503 Service Unavailable", [("Cache-Control", "no-store")])
            result = [b""]
        if env["PATH_INFO"] != "/healthz":
            ms = (time.monotonic() - started) * 1000
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                    sock.sendto(
                        f"pilot_latency:{ms:.2f}|ms".encode(), ("127.0.0.1", 8125)
                    )
            except OSError:
                pass
        return result

    waitress.serve(
        application,
        host="0.0.0.0",
        port=8766,
        threads=4,
        trusted_proxy="*",
        trusted_proxy_count=1,
        trusted_proxy_headers={"x-forwarded-for"},
        max_request_body_size=2048,
        max_request_header_size=8192,
        expose_tracebacks=False,
    )


if __name__ == "__main__":
    serve()
