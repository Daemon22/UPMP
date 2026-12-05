"""Deterministic, offline project-to-FlowCatalog scanner.

The scanner reads recognized project metadata and static import declarations.
It never imports or executes project code and does not infer runtime behavior.
"""
from __future__ import annotations

import ast
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Iterable, Optional

from .flow_graph import FlowCatalog, FlowEdge, FlowNode, build_flow_graph

IGNORED_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", "node_modules",
    "vendor", "dist", "build", "target", "coverage", ".next", ".cache",
    "__pycache__", ".tox", ".mypy_cache", ".pytest_cache",
}
SOURCE_SUFFIXES = {".py", ".pyw", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
SECRET_NAMES = {".env", ".env.local", ".env.production", "secrets.json", "credentials.json"}
MAX_FILE_BYTES = 1_000_000
JS_IMPORT = re.compile(
    r"(?:\bfrom\s*|\bimport\s*\(|\brequire\s*\()\s*['\"]([^'\"]+)['\"]"
)


def _safe_files(root: Path, max_files: int) -> tuple[list[Path], list[str]]:
    files: list[Path] = []
    warnings: list[str] = []
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(
            name for name in dirs
            if name not in IGNORED_DIRS and not name.startswith(".")
            and not (Path(current) / name).is_symlink()
        )
        for name in sorted(names):
            path = Path(current) / name
            if path.is_symlink() or name.lower() in SECRET_NAMES:
                continue
            if path.suffix.lower() in SOURCE_SUFFIXES:
                try:
                    if path.stat().st_size > MAX_FILE_BYTES:
                        continue
                except OSError:
                    continue
                files.append(path)
                if len(files) >= max_files:
                    warnings.append(f"Source scan stopped at the {max_files} file safety limit.")
                    return files, warnings
    return files, warnings


def _python_imports(path: Path, root: Path) -> set[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeError, SyntaxError):
        return set()
    imports: set[str] = set()
    for item in ast.walk(tree):
        if isinstance(item, ast.Import):
            imports.update(alias.name for alias in item.names)
        elif isinstance(item, ast.ImportFrom):
            rel = path.relative_to(root)
            package = list(rel.parent.parts)
            if path.name == "__init__.py":
                package = list(rel.parent.parts)
            if item.level:
                keep = max(0, len(package) - item.level + 1)
                prefix = package[:keep]
                module = list(filter(None, (item.module or "").split(".")))
                base = prefix + module
                if item.module is None:
                    imports.update(".".join(base + [alias.name]) for alias in item.names)
                else:
                    imports.add(".".join(base))
            elif item.module:
                imports.add(item.module)
    return {value for value in imports if value}


def _python_candidates(root: Path, module: str) -> list[Path]:
    parts = module.split(".")
    roots = [root, root / "src", root / "lib", root / "app"]
    candidates = []
    for source_root in roots:
        base = source_root.joinpath(*parts)
        candidates.extend((base.with_suffix(".py"), base / "__init__.py"))
    return candidates


def _js_candidates(base: Path) -> list[Path]:
    return [base.with_suffix(ext) for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")] + [
        base / f"index{ext}" for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
    ]


def _add_module_map(catalog: FlowCatalog, root: Path, files: list[Path]) -> tuple[int, int]:
    known = {path.resolve(): path for path in files}
    edges: dict[tuple[str, str], str] = {}
    for path in files:
        relative = path.relative_to(root).as_posix()
        if path.suffix.lower() in {".py", ".pyw"}:
            for module in _python_imports(path, root):
                for candidate in _python_candidates(root, module):
                    target = candidate.resolve()
                    if target in known and target != path.resolve():
                        edges[(relative, known[target].relative_to(root).as_posix())] = module
                        break
        else:
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                continue
            for specifier in JS_IMPORT.findall(text):
                if not specifier.startswith("."):
                    continue
                for candidate in _js_candidates(path.parent / specifier):
                    target = candidate.resolve()
                    if target in known and target != path.resolve():
                        edges[(relative, known[target].relative_to(root).as_posix())] = specifier
                        break
    if not edges:
        return 0, 0
    connected = sorted({item for pair in edges for item in pair})
    nodes = [FlowNode(
        node_id,
        Path(node_id).name,
        status="ready",
        details={"resource_ref": node_id, "source_kind": "static module import"},
    ) for node_id in connected]
    links = [FlowEdge(source, target, label, kind="declared-import")
             for (source, target), label in sorted(edges.items())]
    catalog.register(
        "Repository module imports",
        build_flow_graph(nodes, links),
        {"title": "Repository module imports", "repository": root.name,
         "description": "Static local imports only; import links do not claim runtime call order.",
         "evidence": "source"},
    )
    return len(nodes), len(links)


def _add_package_scripts(catalog: FlowCatalog, root: Path) -> int:
    path = root / "package.json"
    if not path.is_file() or path.is_symlink():
        return 0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return 0
    scripts = data.get("scripts")
    if not isinstance(scripts, dict):
        return 0
    nodes: list[FlowNode] = []
    edges: list[FlowEdge] = []
    for script_name, command in sorted(scripts.items()):
        if not isinstance(command, str):
            continue
        # Split only on the explicit sequential shell operator. Keep command
        # arguments and environment values out of the generated catalog.
        chunks = [chunk.strip() for chunk in command.split("&&") if chunk.strip()]
        previous: Optional[str] = None
        for number, chunk in enumerate(chunks, 1):
            node_id = f"{script_name}:{number}"
            prefix = re.sub(r"^(?:\w+=[^ ]+\s+)+", "", chunk).split(maxsplit=1)[0]
            executable = Path(prefix.replace("\\", "/")).name or "command"
            nodes.append(FlowNode(
                node_id,
                f"{script_name} · {executable}",
                status="ready",
                details={"source_ref": "package.json#scripts." + str(script_name),
                         "step": number},
            ))
            if previous is not None:
                edges.append(FlowEdge(previous, node_id, "then", kind="declared-order"))
            previous = node_id
    if not nodes:
        return 0
    name = str(data.get("name") or root.name)
    catalog.register(
        f"{name} package scripts",
        build_flow_graph(nodes, edges),
        {"title": f"{name} package scripts", "repository": root.name,
         "description": "Commands are shown by executable name and explicit && order only.",
         "evidence": "source", "source_ref": "package.json#scripts"},
    )
    return len(nodes)


def _workflow_jobs(path: Path) -> tuple[dict[str, dict[str, Any]], list[tuple[str, str]]]:
    """Read the common GitHub Actions jobs/needs/steps subset without YAML dependencies."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return {}, []
    jobs: dict[str, dict[str, Any]] = {}
    dependencies: list[tuple[str, str]] = []
    in_jobs = False
    current_job: Optional[str] = None
    current_step: Optional[dict[str, str]] = None
    in_steps = False
    for line in lines:
        if re.match(r"^jobs:\s*(?:#.*)?$", line):
            in_jobs = True
            continue
        if not in_jobs:
            continue
        if line and not line[0].isspace():
            break
        job_match = re.match(r"^  ([A-Za-z0-9_-]+):\s*(?:#.*)?$", line)
        if job_match:
            current_job = job_match.group(1)
            jobs[current_job] = {"steps": []}
            current_step = None
            in_steps = False
            continue
        if current_job is None:
            continue
        needs_match = re.match(r"^\s{4}needs:\s*(.+?)\s*$", line)
        if needs_match:
            raw = needs_match.group(1).split("#", 1)[0].strip()
            dependencies.extend((need, current_job) for need in re.findall(r"[A-Za-z0-9_-]+", raw))
            continue
        if re.match(r"^\s{4}steps:\s*$", line):
            in_steps = True
            continue
        step_match = re.match(r"^\s{6}-\s*(?:name:\s*(.*))?$", line)
        if in_steps and step_match:
            current_step = {"name": step_match.group(1).strip().strip("\"'") if step_match.group(1) else ""}
            jobs[current_job]["steps"].append(current_step)
            continue
        if in_steps and current_step:
            name_match = re.match(r"^\s{8}name:\s*(.*?)\s*$", line)
            if name_match and not current_step.get("name"):
                current_step["name"] = name_match.group(1).strip().strip("\"'")
    return jobs, dependencies


def _add_github_workflows(catalog: FlowCatalog, root: Path) -> int:
    folder = root / ".github" / "workflows"
    if not folder.is_dir():
        return 0
    count = 0
    workflows = [path for path in list(folder.glob("*.yml")) + list(folder.glob("*.yaml"))
                 if not path.is_symlink() and path.stat().st_size <= MAX_FILE_BYTES]
    for workflow in sorted(workflows):
        jobs, dependencies = _workflow_jobs(workflow)
        if not jobs:
            continue
        nodes = [FlowNode(job, job.replace("_", " ").replace("-", " ").title(),
                          status="ready", details={"source_ref": workflow.relative_to(root).as_posix()})
                 for job in jobs]
        edges = [FlowEdge(source, target, "needs", kind="declared-dependency")
                 for source, target in dependencies if source in jobs and target in jobs]
        title = f"GitHub workflow · {workflow.stem}"
        catalog.register(title, build_flow_graph(nodes, edges),
                         {"title": title, "repository": root.name,
                          "description": "Jobs and needs dependencies declared in workflow YAML.",
                          "evidence": "source", "source_ref": workflow.relative_to(root).as_posix()})
        count += 1
        for job_id, job in jobs.items():
            labels = [step.get("name") or f"Step {index}" for index, step in enumerate(job["steps"], 1)]
            if not labels:
                continue
            step_nodes = [FlowNode(f"{job_id}:{index}", label, status="ready",
                                   details={"source_ref": workflow.relative_to(root).as_posix(), "job": job_id})
                          for index, label in enumerate(labels, 1)]
            step_edges = [FlowEdge(step_nodes[i - 1].id, step_nodes[i].id, "then", kind="declared-order")
                          for i in range(1, len(step_nodes))]
            title = f"GitHub workflow · {workflow.stem} · {job_id} steps"
            catalog.register(title, build_flow_graph(step_nodes, step_edges),
                             {"title": title, "repository": root.name,
                              "description": "Step names in file order; run commands are never read into the map.",
                              "evidence": "source", "source_ref": workflow.relative_to(root).as_posix()})
    return count


def scan_repository(path: Any, *, max_files: int = 5000) -> tuple[FlowCatalog, list[str]]:
    """Map supported static project declarations without executing project code."""
    root = Path(path).expanduser().resolve()
    if max_files < 1:
        raise ValueError("max_files must be a positive integer")
    if not root.is_dir():
        raise ValueError(f"project folder does not exist or is not a directory: {root}")
    files, warnings = _safe_files(root, max_files)
    catalog = FlowCatalog()
    node_count, edge_count = _add_module_map(catalog, root, files)
    script_count = _add_package_scripts(catalog, root)
    workflow_count = _add_github_workflows(catalog, root)
    if not catalog.process_ids:
        warnings.append("No supported import relationships, package scripts, or GitHub workflow jobs were found.")
    warnings.append("Static maps show declared imports and workflow order; they do not claim runtime behavior or infer business meaning.")
    return catalog, warnings


def main(argv: Optional[Iterable[str]] = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Create a FlowCatalog from recognized local project structure (offline, no AI).")
    parser.add_argument("project", help="local project or repository folder")
    parser.add_argument("--output", default="upmp-flowcatalog.json", help="catalog JSON output path")
    parser.add_argument("--max-files", type=int, default=5000, help="maximum source files to inspect")
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        catalog, warnings = scan_repository(args.project, max_files=args.max_files)
        if not catalog.process_ids:
            for warning in warnings:
                print(f"upmp-scan: {warning}", file=sys.stderr)
            return 1
        catalog.save(args.output)
        print(f"Saved {len(catalog.process_ids)} deterministic map(s) to {args.output}")
        for process_id in catalog.process_ids:
            print(f"  - {process_id}")
        for warning in warnings:
            print(f"Note: {warning}", file=sys.stderr)
        return 0
    except (OSError, ValueError) as error:
        print(f"upmp-scan: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
