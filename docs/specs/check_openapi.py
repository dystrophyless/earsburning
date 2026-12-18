"""Check the OpenAPI operation inventory against Discover's literal HTTP dispatch."""

import ast
from pathlib import Path
import re

import yaml


ROOT = Path(__file__).resolve().parents[2]
ROUTE = re.compile(r"/(?:healthz|api/[a-z0-9/_-]*[a-z0-9_-])(?:\?.*)?")
HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}


def implemented_operations(source):
    """The API and readiness probe use literal paths in the HTTP handler.

    auth_post is the delegated POST dispatcher. Ignore prefix guards and SPA
    fallback paths. OpenAPI records invoice's query string separately.
    """
    methods = {}
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.FunctionDef):
            continue
        method = "post" if node.name == "auth_post" else node.name.removeprefix("do_").lower()
        if method not in HTTP_METHODS:
            continue
        methods.setdefault(method, set()).update(
            literal.value.partition("?")[0]
            for literal in ast.walk(node)
            if isinstance(literal, ast.Constant)
            and isinstance(literal.value, str)
            and ROUTE.fullmatch(literal.value)
        )
    return {(method, path) for method, paths in methods.items() for path in paths}


def documented_operations(spec):
    return {
        (method, path)
        for path, operations in spec["paths"].items()
        for method in operations.keys() & HTTP_METHODS
    }


def main():
    source = (ROOT / "discover/__main__.py").read_text(encoding="utf-8")
    spec = yaml.safe_load((ROOT / "docs/specs/openapi.yaml").read_text(encoding="utf-8"))
    implemented = implemented_operations(source)
    documented = documented_operations(spec)
    for label, difference in (
        ("Missing from OpenAPI", implemented - documented),
        ("Missing from Discover", documented - implemented),
    ):
        for method, path in sorted(difference):
            print(f"{label}: {method.upper()} {path}")
    if implemented != documented:
        return 1
    print(f"{len(implemented)} Discover HTTP operations match OpenAPI")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
