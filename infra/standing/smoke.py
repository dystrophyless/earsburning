"""Build and check the standing DEV images on Linux with Docker."""
import os
import re
import subprocess
import sys
import time
from uuid import uuid4

from infra.standing import deploy

PROBE = """\
from http.client import HTTPConnection

for port, path in [(8767, "/"), (8080, "/healthz")]:
    connection = HTTPConnection("127.0.0.1", port, timeout=1)
    connection.request("GET", path)
    response = connection.getresponse()
    body = response.read().decode().strip()
    if response.status != 200:
        raise SystemExit(1)
    if path == "/healthz" and (response.getheader("Content-Type", "").partition(";")[0].strip().lower() != "text/plain"
                               or body != "ok"):
        raise SystemExit(1)
    connection.close()
"""


def docker(*args, check=True, timeout=None):
    return subprocess.run(("docker", *args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, errors="replace", check=check, timeout=timeout)


def wait_for_health(web):
    deadline = time.monotonic() + 30
    while (remaining := deadline - time.monotonic()) > 0:
        try:
            result = docker("exec", web, "python", "-c", PROBE, check=False, timeout=min(3, remaining))
            if result.returncode == 0:
                return True
        except subprocess.TimeoutExpired:
            pass
        time.sleep(min(0.5, max(0, deadline - time.monotonic())))
    return False


def smoke(sha):
    repo = "eb-smoke-" + uuid4().hex[:12]
    web, proxy = repo + "-web", repo + "-proxy"
    web_image, proxy_image = repo + ":web", repo + ":proxy"
    network = "container:" + web
    try:
        deploy.build(sha, repo)
        for image, user in [(web_image, "65534:65534"), (proxy_image, "101")]:
            if docker("image", "inspect", "--format", "{{.Config.User}}", image).stdout.strip() != user:
                raise RuntimeError(f"Expected image {image} to run as {user}")

        docker("run", "--pull=never", "-d", "--name", web, "--network", "none", web_image)
        docker("run", "--pull=never", "--rm", "--name", proxy, "--network", network,
               "--entrypoint", "nginx", proxy_image, "-t")
        docker("run", "--pull=never", "-d", "--name", proxy, "--network", network, proxy_image)
        healthy = wait_for_health(web)
        for container in (web, proxy):
            if "Permission denied" in docker("logs", container).stdout:
                raise RuntimeError(f"Permission denied in {container} logs")
        if not healthy:
            raise RuntimeError("Timed out waiting for HTTP 200 from the web app and proxy")
    finally:
        containers = docker("rm", "-f", proxy, web, check=False)
        images = docker("image", "rm", proxy_image, web_image, check=False)
    if containers.returncode or images.returncode:
        raise RuntimeError(f"Could not clean up all {repo} resources")


def main(args):
    if len(args) != 1 or not re.fullmatch(r"[0-9a-fA-F]{40}", args[0]):
        raise SystemExit("Expected one 40-hex commit SHA")
    sha = args[0].lower()
    try:
        local = subprocess.run(("git", "cat-file", "-e", sha + "^{commit}"),
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if local.returncode:
            raise RuntimeError(f"Commit {sha} is not present locally")
        if sys.platform != "linux":
            raise SystemExit("Standing DEV smoke requires Linux with Docker")
        smoke(sha)
    except subprocess.CalledProcessError as error:
        command = " ".join(error.cmd[:2])
        raise SystemExit(f"{command} failed (exit {error.returncode})") from None
    except (OSError, RuntimeError) as error:
        raise SystemExit(str(error)) from None
    print("PASS: standing DEV web and proxy returned HTTP 200")


if __name__ == "__main__":
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    main(sys.argv[1:])
