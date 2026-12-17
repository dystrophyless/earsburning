"""Private pilot operations. Requires a separate IAM identity with table access."""

import argparse
import json
import secrets
import time

import pilot

ORIGIN = "https://earsburning.app"


def table():
    import boto3

    return boto3.resource("dynamodb", region_name="eu-central-1").Table(
        "earsburning-pilot"
    )


def issue(db, *, qa=False):
    code = secrets.token_urlsafe(12)
    db.put_item(
        Item={
            "pk": "invite",
            "sk": pilot.digest(code),
            "expires": int(time.time()) + (3600 if qa else 30 * 86400),
            "qa": qa,
        },
        ConditionExpression="attribute_not_exists(pk)",
    )
    return code


def report(db, qa_hash=None):
    from boto3.dynamodb.conditions import Key

    expression = Key("pk").eq(pilot.VERSION)
    if qa_hash:
        expression = Key("pk").eq("qa") & Key("sk").begins_with(qa_hash + "#")
    params = {"KeyConditionExpression": expression, "ConsistentRead": True}
    rows = []
    now = time.time()
    while True:
        page = db.query(**params)
        rows.extend(
            json.loads(item["payload"])
            for item in page["Items"]
            if item["expires"] > now
        )
        if "LastEvaluatedKey" not in page:
            break
        params["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    return pilot.summarize(sorted(rows, key=lambda row: row["received"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["report", "issue"])
    args = parser.parse_args()
    if args.operation == "report":
        print(json.dumps(report(table()), indent=2))
    else:
        # Run only in a private terminal. Do not capture output in CI.
        print(ORIGIN + "/?p=" + issue(table()))
