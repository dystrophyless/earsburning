"""One-time supervised DEV batch for issue 140. Never execute PR files on the runner."""
from contextlib import ExitStack
import os
import subprocess
import time
from urllib.error import URLError
from urllib.request import urlopen

from . import preview

HEADS = {
    135: "ab1d685ed7c6e889a5ca58149812b8040d30a682",
    139: "e0acf68229d06e04e2a0b035bb97e7e7ec95084c",
}
IMAGE = "ami-0c19e5586843f456c"
REGION = "eu-central-1"
TAG = {"Key": "Preview", "Value": "eb-dev-140"}


def tags(kind):
    return [{"ResourceType": kind, "Tags": [TAG]}]


def network(ec2, cleanup):
    def create(kind, key, **args):
        fn = getattr(ec2, "create_" + kind.replace("-", "_"))
        value = fn(**args, TagSpecifications=tags(kind))
        ident = value[key + "Id"] if key == "Group" else value[key][key + "Id"]
        cleanup.callback(getattr(ec2, "delete_" + kind.replace("-", "_")), **{key + "Id": ident})
        return ident

    vpc = create("vpc", "Vpc", CidrBlock="10.62.0.0/24")
    ec2.get_waiter("vpc_available").wait(VpcIds=[vpc])
    subnet = create("subnet", "Subnet", VpcId=vpc, CidrBlock="10.62.0.0/24")
    gateway = create("internet-gateway", "InternetGateway")
    link = dict(VpcId=vpc, InternetGatewayId=gateway)
    ec2.attach_internet_gateway(**link)
    cleanup.callback(ec2.detach_internet_gateway, **link)
    table = create("route-table", "RouteTable", VpcId=vpc)
    ec2.create_route(RouteTableId=table, GatewayId=gateway, DestinationCidrBlock="0.0.0.0/0")
    association = ec2.associate_route_table(RouteTableId=table, SubnetId=subnet)
    cleanup.callback(ec2.disassociate_route_table, AssociationId=association["AssociationId"])
    group = create("security-group", "Group", VpcId=vpc, GroupName="eb-dev-140", Description="DEV HTTP and TLS")
    ec2.authorize_security_group_ingress(GroupId=group, IpPermissions=[
        dict(IpProtocol="tcp", FromPort=p, ToPort=p, IpRanges=[dict(CidrIp="0.0.0.0/0")])
        for p in (80, 443)])
    return subnet, group


def terminate(ec2, ids):
    ec2.terminate_instances(InstanceIds=ids)
    ec2.get_waiter("instance_terminated").wait(InstanceIds=ids, WaiterConfig=dict(Delay=10, MaxAttempts=42))


def publish(pr, sha, cleanup):
    preview.check(pr, sha)
    preview.health(sha)
    deployment = preview.gh("deployments", dict(ref=sha, environment="dev", auto_merge=False,
                            transient_environment=True, production_environment=False))
    path = f"deployments/{deployment['id']}/statuses"
    cleanup.callback(preview.gh, path, dict(state="inactive"))
    preview.check(pr, sha)
    preview.health(sha)
    preview.gh(path, dict(state="success", environment_url=preview.URL))
    print("DEV verified", pr, sha, flush=True)
    for _ in range(12):
        time.sleep(15)
        preview.check(pr, sha)
        preview.health(sha)


def serve(ec2, dns, zone, subnet, group, pr, sha):
    preview.check(pr, sha)
    script = preview.bootstrap(sha)
    with ExitStack() as cleanup:
        result = ec2.run_instances(ImageId=IMAGE, InstanceType="t3.micro", MinCount=1, MaxCount=1,
            UserData=script, InstanceInitiatedShutdownBehavior="terminate",
            CreditSpecification={"CpuCredits": "standard"}, MetadataOptions={"HttpTokens": "required"},
            NetworkInterfaces=[dict(DeviceIndex=0, Groups=[group], SubnetId=subnet,
                                    AssociatePublicIpAddress=True, DeleteOnTermination=True)],
            TagSpecifications=tags("instance") + tags("volume"))
        ids = [result["Instances"][0]["InstanceId"]]
        cleanup.callback(terminate, ec2, ids)
        ec2.get_waiter("instance_running").wait(InstanceIds=ids, WaiterConfig=dict(Delay=5, MaxAttempts=36))
        ip = ec2.describe_instances(InstanceIds=ids)["Reservations"][0]["Instances"][0]["PublicIpAddress"]
        record = dict(Name=preview.HOST + ".", Type="A", TTL=30, ResourceRecords=[dict(Value=ip)])

        def change(action):
            dns.change_resource_record_sets(HostedZoneId=zone, ChangeBatch=dict(
                Changes=[dict(Action=action, ResourceRecordSet=record)]))

        change("CREATE")
        cleanup.callback(change, "DELETE")
        print("Waiting for HTTPS", pr, flush=True)
        deadline = time.monotonic() + 600
        while time.monotonic() < deadline:
            try:
                preview.health(sha)
                break
            except (URLError, TimeoutError, ConnectionError):
                time.sleep(10)
        else:
            raise TimeoutError("No verified HTTPS response")
        publish(pr, sha, cleanup)


def main():
    import boto3
    from botocore.config import Config

    for pr, sha in HEADS.items():
        preview.check(pr, sha)
        subprocess.run(["git", "cat-file", "-e", sha + "^{commit}"], check=True)
        preview.bootstrap(sha)
    config = Config(region_name=REGION, retries={"max_attempts": 0})
    ec2 = boto3.client("ec2", config=config)
    dns = boto3.client("route53", config=config)
    try:
        with ExitStack() as cleanup:
            subnet, group = network(ec2, cleanup)
            for pr, sha in HEADS.items():
                serve(ec2, dns, os.environ["DEV_ZONE"], subnet, group, pr, sha)
    finally:
        with urlopen("https://earsburning.app/healthz", timeout=10) as response:
            print("Pilot HTTP", response.status)


if __name__ == "__main__":
    main()
