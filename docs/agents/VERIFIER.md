# Verification image

Build the trusted [Dockerfile](../../orchestrator/Verifier.Dockerfile) with
Linux containers and BuildKit. The build needs access to Docker Hub and PyPI.
Use the Dockerfile as the entire input so the builder receives no checkout,
Git metadata or credentials. This PowerShell example runs from the repository root.

```powershell
Get-Content -Raw orchestrator/Verifier.Dockerfile | docker build -t eb-verifier:local -
```

The pinned Python base includes Git and GNU `timeout`. The build adds the
Node 22 executable and Ruff, then checks the tools offline as UID 65534.
Review any changes to the base digests and Ruff version before rebuilding.

## Preload the reviewed image

Have the authorized publisher push the reviewed image to a trusted registry
and record the resulting manifest digest. Use the published repository name
and SHA-256 digest on the worker. For a local build, select the full immutable image ID with
`$env:EB_CHECK_IMAGE = docker image inspect eb-verifier:local --format '{{.Id}}'`.
[The runner](../../orchestrator/checks.py) rejects mutable tags.

```powershell
$env:EB_CHECK_IMAGE = Read-Host 'Reviewed registry/repository@sha256 digest reference'
docker pull $env:EB_CHECK_IMAGE
docker image inspect $env:EB_CHECK_IMAGE --format '{{json .RepoDigests}}'
```

Confirm the reference matches the approved digest. From a clean trusted
checkout without secrets, smoke-test the actual suite before starting a live run.

```powershell
python -B -c "import os, pathlib, sys; from orchestrator.checks import verify; results = verify(pathlib.Path.cwd(), os.environ['EB_CHECK_IMAGE'], 120); print(results); sys.exit(any(r['exit_code'] for r in results))"
```

Expect zero exit codes for Ruff, Python unittest and Node tests. The runner
starts each command in a fresh container with pulls disabled, no network,
a read-only root and a read-only checkout at `/src`. Keep checkout files
readable by UID 65534. The runner mounts a writable temporary filesystem at
`/tmp` for HOME and disposable Git repositories. Keep credentials and the
Docker socket outside the checkout and container.

## Verified directories

The suite in [checks.py](../../orchestrator/checks.py) runs Ruff over the
orchestrator, the two skill script directories, `discover/` and `landing/`.
It runs the orchestrator and `discover/` unit tests plus
`landing.test_server` (the landing Python server). CI runs the same checks on
every pull request, and `orchestrator.test_checks` proves that a failing
`discover/` test fails the suite inside the image (set `EB_CHECK_IMAGE` to run it).

Not verified: the TypeScript landing frontend, `pilot/` (needs extra packages)
and browser end-to-end tests. Adding a product directory to the suite is a
reviewed change to `checks.py`; a managed candidate cannot edit that file.

A managed product Issue needs the `ai-agent` label (or `skills`) because the
runner only accepts those, plus its type label such as `feature` or `bug`.
