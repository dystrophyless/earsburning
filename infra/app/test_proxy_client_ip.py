"""Exercise the production proxy image without an ALB or an application database."""

import os
import subprocess
import time
import unittest
from pathlib import Path
from uuid import uuid4


APP_DIR = Path(__file__).resolve().parent
UPSTREAM_CONFIG = """\
pid /tmp/upstream.pid;
error_log stderr;
events {}
http {
    access_log off;
    client_body_temp_path /tmp/body;
    proxy_temp_path /tmp/proxy;
    fastcgi_temp_path /tmp/fastcgi;
    uwsgi_temp_path /tmp/uwsgi;
    scgi_temp_path /tmp/scgi;
    server {
        listen 127.0.0.1:8767;
        location / {
            return 200 "$http_x_real_ip\\n$http_x_forwarded_for\\n";
        }
    }
}
"""


def docker(*args, check=True, timeout=30):
    result = subprocess.run(
        ["docker", *args], capture_output=True, text=True, timeout=timeout,
    )
    if check and result.returncode:
        raise AssertionError(f"docker {args[0]} failed: {result.stderr or result.stdout}")
    return result


class ProxyClientIPTest(unittest.TestCase):
    def test_proxy_forwards_the_address_appended_by_the_load_balancer(self):
        try:
            engine = docker("version", "--format", "{{.Server.Os}}", check=False, timeout=45)
            if engine.returncode or engine.stdout.strip() != "linux":
                raise RuntimeError(engine.stderr.strip() or "Docker is not using Linux containers")
        except (OSError, subprocess.TimeoutExpired, RuntimeError) as error:
            if os.environ.get("EB_REQUIRE_INTEGRATION") == "1":
                self.fail(f"Linux Docker is required: {error}")
            self.skipTest(f"Linux Docker is unavailable: {error}")

        run = f"eb-test-proxy-{uuid4().hex[:12]}"
        image = os.environ.get("EB_PROXY_IMAGE")
        if not image:
            image = f"{run}:local"
            docker("build", "-f", str(APP_DIR / "Proxyfile"), "-t", image, str(APP_DIR),
                   timeout=300)
            self.addCleanup(docker, "image", "rm", image, check=False)

        proxy = f"{run}-proxy"
        upstream = f"{run}-upstream"
        docker("network", "create", "--internal", "--subnet", "172.30.253.0/28", run)
        self.addCleanup(docker, "network", "rm", run, check=False)
        self.addCleanup(docker, "rm", "-f", proxy, check=False)
        docker("run", "-d", "--name", proxy, "--network", run, image)

        # Match the task layout: the upstream is available only on the proxy's loopback.
        self.addCleanup(docker, "rm", "-f", upstream, check=False)
        docker(
            "run", "-d", "--name", upstream, "--network", f"container:{proxy}",
            "--entrypoint", "/bin/sh", image, "-c",
            'printf "%s" "$1" > /tmp/upstream.conf && '
            'exec nginx -c /tmp/upstream.conf -g "daemon off;"',
            "sh", UPSTREAM_CONFIG,
        )
        for _ in range(30):
            ready = docker("exec", proxy, "wget", "-qO-", "-T", "1",
                           "http://127.0.0.1:8080/healthz", check=False)
            if ready.returncode == 0:
                break
            time.sleep(0.2)
        else:
            proxy_log = docker("logs", proxy, check=False).stderr
            upstream_log = docker("logs", upstream, check=False).stderr
            self.fail(f"Proxy and upstream did not become ready.\n{proxy_log}\n{upstream_log}")

        # The client container represents the ALB peer inside the trusted subnet.
        forwarded_for = "6.6.6.6, 203.0.113.7"
        client = f"{run}-alb"
        self.addCleanup(docker, "rm", "-f", client, check=False)
        response = docker(
            "run", "--rm", "--name", client, "--network", run, "--entrypoint", "wget", image,
            "-qO-", "-T", "5", "--header", "X-Real-IP: 198.51.100.99",
            "--header", f"X-Forwarded-For: {forwarded_for}", "--post-data", "{}",
            f"http://{proxy}:8080/api/auth/signup",
        )
        self.assertEqual(response.stdout.splitlines(), ["203.0.113.7", forwarded_for])
