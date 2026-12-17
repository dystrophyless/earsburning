"""Operator-run disposable preview. Run only from a trusted checkout."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
import urllib.request

REPO = "dystrophyless/earsburning"
HOST = "dev.earsburning.app"
URL = "https://" + HOST
STACK = "earsburning-dev-62"
END = datetime(2026, 12, 17, 17, 40, tzinfo=timezone.utc)


def gh(path, body=None):
    args = ["gh", "api", f"repos/{REPO}/{path}"]
    if body is not None:
        args += ["--input", "-"]
    return json.loads(subprocess.check_output(
        args, input=json.dumps(body).encode() if body is not None else None))


def check(pr, sha):
    item = gh(f"pulls/{pr}")
    head = item["head"]
    if not (re.fullmatch("[0-9a-f]{40}", sha) and head["sha"] == sha
            and head["repo"]["full_name"] == REPO and item["state"] == "open"
            and item["base"]["ref"] == "main" and not item["draft"]
            and item["user"]["login"] in {"dystrophyless", "Ramung55", "240103098-code"}):
        raise ValueError("Untrusted or stale PR")
    runs = gh(f"commits/{sha}/check-runs?per_page=100")
    if (runs["total_count"] != len(runs["check_runs"])
            or not {"Issue workflow", "verify"} <= {
                r["name"] for r in runs["check_runs"] if r["app"]["slug"] == "github-actions"}
            or any(r["conclusion"] != "success" for r in runs["check_runs"])):
        raise ValueError("Checks incomplete")


def bootstrap(sha):
    lines = []
    for name in ("index.html", "pilot.py", "public_app.py"):
        data = subprocess.check_output(["git", "show", f"{sha}:pilot/{name}"])
        lines.append(hashlib.sha256(data).hexdigest() + "  " + name)
    script = Path(__file__).with_name("bootstrap.sh").read_text()
    return script.replace("@SHA@", sha).replace("@HASHES@", "\n".join(lines))


def template(image, script):
    resources = {}

    def add(name, kind, depends=(), **props):
        resources[name] = {"Type": "AWS::" + kind, "Properties": props}
        if depends:
            resources[name]["DependsOn"] = list(depends)
        return {"Ref": name}

    vpc = add("Network", "EC2::VPC", CidrBlock="10.62.0.0/24", EnableDnsSupport=True)
    subnet = add("Public", "EC2::Subnet", VpcId=vpc, CidrBlock="10.62.0.0/24")
    gateway = add("Gateway", "EC2::InternetGateway")
    add("Link", "EC2::VPCGatewayAttachment", VpcId=vpc, InternetGatewayId=gateway)
    table = add("Routes", "EC2::RouteTable", VpcId=vpc)
    add("Internet", "EC2::Route", ["Link"], RouteTableId=table,
        DestinationCidrBlock="0.0.0.0/0", GatewayId=gateway)
    add("Binding", "EC2::SubnetRouteTableAssociation", SubnetId=subnet, RouteTableId=table)
    group = add("Web", "EC2::SecurityGroup", VpcId=vpc, GroupDescription="DEV only",
                SecurityGroupIngress=[dict(IpProtocol="tcp", FromPort=p, ToPort=p,
                                           CidrIp="0.0.0.0/0") for p in (80, 443)])
    add("Preview", "EC2::Instance", ["Internet", "Binding"], ImageId=image,
        InstanceType="t3.micro", InstanceInitiatedShutdownBehavior="terminate",
        CreditSpecification={"CPUCredits": "standard"},
        MetadataOptions={"HttpTokens": "required"},
        NetworkInterfaces=[dict(DeviceIndex="0", GroupSet=[group], SubnetId=subnet,
                                AssociatePublicIpAddress=True)],
        UserData=base64.b64encode(script.encode()).decode())
    add("Domain", "Route53::RecordSet", HostedZoneName="earsburning.app.",
        Name=HOST + ".", Type="A", TTL="30",
        ResourceRecords=[{"Fn::GetAtt": ["Preview", "PublicIp"]}])
    return {"Resources": resources}


def health(sha):
    with urllib.request.urlopen(URL + "/healthz", timeout=8) as response:
        if (response.status != 200 or response.url != URL + "/healthz"
                or response.headers.get("X-Preview-SHA") != sha):
            raise ValueError("Wrong release")


def run(pr, sha):
    import boto3
    from botocore.config import Config
    check(pr, sha)
    script = bootstrap(sha)
    aws = boto3.Session(profile_name="earsburning", region_name="eu-central-1")
    images = aws.client("ec2").describe_images(Owners=["136693071363"], Filters=[
        {"Name": "name", "Values": ["debian-12-amd64-*"]},
        {"Name": "state", "Values": ["available"]}])["Images"]
    image = max(images, key=lambda i: i["CreationDate"])["ImageId"]
    cf = aws.client("cloudformation", config=Config(retries={"max_attempts": 0}))
    if datetime.now(timezone.utc) >= END:
        raise ValueError("Outside experiment window")
    stack = cf.create_stack(StackName=STACK, TimeoutInMinutes=12,
                            OnFailure="DELETE", TemplateBody=json.dumps(template(image, script)))["StackId"]
    deployment = None
    try:
        cf.get_waiter("stack_create_complete").wait(StackName=stack)
        for _ in range(40):
            try:
                health(sha)
                break
            except OSError:
                time.sleep(10)
        else:
            raise TimeoutError("DEV unavailable")
        check(pr, sha)
        deployment = gh("deployments", dict(ref=sha, environment="dev", auto_merge=False,
                                           transient_environment=True, production_environment=False))
        check(pr, sha)
        health(sha)
        gh(f"deployments/{deployment['id']}/statuses", dict(state="success", environment_url=URL))
        print(URL, sha, flush=True)
        for _ in range(30):
            time.sleep(60)
            check(pr, sha)
            health(sha)
    finally:
        cf.delete_stack(StackName=stack)
        cf.get_waiter("stack_delete_complete").wait(StackName=stack)
        if deployment:
            gh(f"deployments/{deployment['id']}/statuses", dict(state="inactive"))
        with urllib.request.urlopen("https://earsburning.app/healthz", timeout=8) as response:
            print("Cleanup complete, pilot HTTP", response.status)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("pr", type=int)
    parser.add_argument("--reviewed-sha", required=True)
    args = parser.parse_args()
    run(args.pr, args.reviewed_sha)
