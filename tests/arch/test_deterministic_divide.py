"""Static guard: the deterministic calculator must remain offline and model-free."""

import ast
from pathlib import Path

CALCULATOR_ROOT = Path(__file__).resolve().parents[2] / "src" / "calculator"
FORBIDDEN_IMPORT_ROOTS = {
    "openai",
    "anthropic",
    "google.generativeai",
    "litellm",
    "instructor",
    "langchain",
    "langchain_openai",
    "langgraph",
    "requests",
    "http",
    "httpx",
    "urllib",
    "urllib3",
    "socket",
    "aiohttp",
    "websockets",
    "ftplib",
    "subprocess",
    "importlib",
}
FORBIDDEN_CALLS = {
    "urlopen",
    "create_connection",
    "create_subprocess_exec",
    "create_subprocess_shell",
    "system",
    "popen",
    "__import__",
    "import_module",
}


def _is_forbidden_module(module: str) -> bool:
    return any(module == root or module.startswith(f"{root}.") for root in FORBIDDEN_IMPORT_ROOTS)


def _dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _dotted_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    return ""


def _violations(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    errors: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _is_forbidden_module(alias.name):
                    errors.append(f"{path}:{node.lineno}: forbidden import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            if node.module and _is_forbidden_module(node.module):
                errors.append(f"{path}:{node.lineno}: forbidden import {node.module}")
        elif isinstance(node, ast.Call):
            called = _dotted_name(node.func)
            root = called.split(".", 1)[0]
            if called in FORBIDDEN_CALLS:
                errors.append(f"{path}:{node.lineno}: forbidden dynamic/network call {called}")
            elif root in {"requests", "httpx", "urllib", "socket", "aiohttp", "websockets"}:
                errors.append(f"{path}:{node.lineno}: forbidden network call {called}")

    return errors


def test_calculator_has_no_llm_or_network_imports_or_calls() -> None:
    """Fail if calculator source directly imports model/network code or invokes I/O APIs."""
    assert CALCULATOR_ROOT.is_dir(), f"Expected calculator package at {CALCULATOR_ROOT}"
    source_files = sorted(CALCULATOR_ROOT.rglob("*.py"))
    assert source_files, "Calculator package must contain Python source files"

    violations = [issue for path in source_files for issue in _violations(path)]
    assert not violations, "\n".join(violations)
