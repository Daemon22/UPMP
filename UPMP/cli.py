"""Local-first UPMP command line for mapping, watching, and opening rivers."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import webbrowser
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Iterable, Optional

from .flow_graph import FlowCatalog
from .flow_render import render_svg
from .project_scan import IGNORED_DIRS, scan_repository


def _search_roots(cwd: Path, supplied: list[str]) -> list[Path]:
    roots = [Path(item).expanduser() for item in supplied]
    if not supplied:
        home = Path.home()
        roots = [cwd, home / "Downloads", home / "Documents", home / "Projects"]
    result = []
    seen = set()
    for root in roots:
        try:
            resolved = root.resolve()
        except OSError:
            continue
        key = os.path.normcase(str(resolved))
        if resolved.is_dir() and key not in seen:
            seen.add(key)
            result.append(resolved)
    return result


def locate_project(project: str, *, roots: Optional[list[str]] = None,
                   cwd: Optional[Path] = None, max_depth: int = 4) -> Path:
    """Resolve a supplied path or an exact folder name in local search roots."""
    direct = Path(project).expanduser()
    if direct.exists() and direct.is_dir():
        return direct.resolve()
    current = (cwd or Path.cwd()).resolve()
    matches: dict[str, Path] = {}
    for root in _search_roots(current, roots or []):
        if root.name.casefold() == project.casefold():
            matches[os.path.normcase(str(root))] = root
        for base, dirs, _files in os.walk(root, followlinks=False):
            base_path = Path(base)
            depth = len(base_path.relative_to(root).parts)
            dirs[:] = sorted(
                item for item in dirs
                if item not in IGNORED_DIRS and not item.startswith(".")
                and not (base_path / item).is_symlink()
            ) if depth < max_depth else []
            if depth >= max_depth:
                continue
            for name in dirs:
                if name.casefold() == project.casefold():
                    candidate = (base_path / name).resolve()
                    matches[os.path.normcase(str(candidate))] = candidate
    if not matches:
        raise FileNotFoundError(
            f"Could not find project folder {project!r}. Pass its full path or add a search root with --root."
        )
    if len(matches) > 1:
        choices = "\n".join(f"  {path}" for path in sorted(matches.values()))
        raise ValueError(f"Project name {project!r} is ambiguous. Use a full path or --root:\n{choices}")
    return next(iter(matches.values()))


def _catalog_path(project: Path, override: Optional[str]) -> Path:
    return Path(override).expanduser().resolve() if override else project / ".upmp" / "flowcatalog.json"


def _scan(project: Path, output: Path) -> FlowCatalog:
    catalog, notes = scan_repository(project)
    if not catalog.process_ids:
        raise ValueError("No supported declared flows were found in this project.")
    output.parent.mkdir(parents=True, exist_ok=True)
    catalog.save(output)
    print(f"Mapped {len(catalog.process_ids)} flow(s) from {project}")
    print(f"Saved catalog: {output}")
    for note in notes:
        print(f"Note: {note}", file=sys.stderr)
    return catalog


def _choose_process(catalog: FlowCatalog, requested: Optional[str]) -> str:
    if requested:
        if requested not in catalog.process_ids:
            raise ValueError("Unknown flow %r. Available: %s" % (requested, ", ".join(catalog.process_ids)))
        return requested
    if len(catalog.process_ids) == 1:
        return catalog.process_ids[0]
    if sys.stdin.isatty():
        print("Available flows:")
        for index, name in enumerate(catalog.process_ids, 1):
            print(f"  {index}. {name}")
        choice = input("Open flow number (Enter for first): ").strip()
        if choice:
            try:
                return catalog.process_ids[int(choice)-1]
            except (ValueError, IndexError):
                raise ValueError("Choose a listed flow number.")
    selected = catalog.process_ids[0]
    print(f"Multiple flows found; opening {selected!r}. Use --process to choose another.")
    return selected


def _open(project: Path, catalog_path: Path, process_id: Optional[str],
          *, no_browser: bool = False) -> int:
    catalog = FlowCatalog.load(catalog_path) if catalog_path.is_file() else _scan(project, catalog_path)
    selected = _choose_process(catalog, process_id)
    maps_dir = project / ".upmp" / "maps"
    maps_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", selected.casefold()).strip("-") or "process"
    output = maps_dir / f"{slug}.svg"
    output.write_text(render_svg(catalog.get(selected), title=selected), encoding="utf-8")
    print(f"Opened-flow file: {output}")
    if not no_browser and webbrowser.open(output.resolve().as_uri()):
        print("The standalone river map is open. It does not run repository code.")
    else:
        print("Open the SVG file in a browser or SVG viewer. Repository code was not run.")
    return 0


def _snapshot(project: Path) -> dict[str, tuple[int, int]]:
    snapshot = {}
    for base, dirs, names in os.walk(project, followlinks=False):
        base_path = Path(base)
        relative = base_path.relative_to(project)
        depth = len(relative.parts)
        dirs[:] = sorted(
            name for name in dirs if name not in IGNORED_DIRS and not name.startswith(".")
            and not (base_path / name).is_symlink()
        )
        for name in names:
            path = base_path / name
            include = path.suffix.lower() in {".py", ".pyw", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
            include = include or (depth == 0 and name == "package.json")
            if path.is_symlink() or not include:
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            snapshot[path.relative_to(project).as_posix()] = (stat.st_mtime_ns, stat.st_size)
    workflows = project / ".github" / "workflows"
    if workflows.is_dir() and not workflows.is_symlink():
        for path in list(workflows.glob("*.yml")) + list(workflows.glob("*.yaml")):
            if path.is_symlink():
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            snapshot[path.relative_to(project).as_posix()] = (stat.st_mtime_ns, stat.st_size)
    return snapshot


def _watch(project: Path, output: Path, interval: float,
           process_id: Optional[str] = None, *, no_browser: bool = False) -> int:
    if interval <= 0:
        raise ValueError("--interval must be greater than zero")
    catalog = _scan(project, output)
    selected = _choose_process(catalog, process_id)
    slug = re.sub(r"[^a-z0-9]+", "-", selected.casefold()).strip("-") or "process"
    map_path = project / ".upmp" / "maps" / f"{slug}.svg"
    map_path.parent.mkdir(parents=True, exist_ok=True)
    state = {"version": 1, "svg": render_svg(catalog.get(selected), title=selected), "process": selected}
    map_path.write_text(state["svg"], encoding="utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - stdlib HTTP handler API
            if self.path.startswith("/map.svg"):
                payload = state["svg"].encode("utf-8")
                content_type = "image/svg+xml; charset=utf-8"
            elif self.path == "/version":
                payload = json.dumps({"version": state["version"], "process": state["process"]}).encode("utf-8")
                content_type = "application/json; charset=utf-8"
            elif self.path == "/" or self.path.startswith("/?"):
                page = '''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>UPMP live river</title><style>html,body{margin:0;width:100%;height:100%;background:#081421}object{display:block;width:100%;height:100%}</style><object id="river" type="image/svg+xml" data="/map.svg"></object><script>let v=1;setInterval(async()=>{try{const r=await fetch('/version',{cache:'no-store'});const d=await r.json();if(d.version!==v){v=d.version;document.querySelector('#river').data='/map.svg?v='+v;document.title='UPMP live river · '+d.process}}catch{}},700)</script>'''
                payload = page.encode("utf-8")
                content_type = "text/html; charset=utf-8"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *_args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    current = _snapshot(project)
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"Live river viewer: {url}")
    print("The river is animated and refreshes when recognized project files change. Project code is not executed; runtime success is not inferred.")
    print("Press Ctrl+C to stop watching.")
    if not no_browser:
        webbrowser.open(url)
    try:
        while True:
            time.sleep(interval)
            updated = _snapshot(project)
            if updated != current:
                current = updated
                print("Project files changed; refreshing live map…")
                catalog = _scan(project, output)
                if selected not in catalog.process_ids:
                    selected = catalog.process_ids[0]
                state["process"] = selected
                state["svg"] = render_svg(catalog.get(selected), title=selected)
                state["version"] += 1
                slug = re.sub(r"[^a-z0-9]+", "-", selected.casefold()).strip("-") or "process"
                map_path = project / ".upmp" / "maps" / f"{slug}.svg"
                map_path.parent.mkdir(parents=True, exist_ok=True)
                map_path.write_text(state["svg"], encoding="utf-8")
    except KeyboardInterrupt:
        print("Stopped watching.")
    finally:
        server.shutdown()
        server.server_close()
    return 0


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Local-first UPMP river maps; no AI or project execution required.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    river = subparsers.add_parser("river", help="map, watch, or open a local project flow")
    river.add_argument("project", help="project folder path or exact folder name")
    river.add_argument("action", nargs="?", choices=("map", "watch", "open"), default="open")
    river.add_argument("--root", action="append", default=[], help="search this folder for a named project; repeatable")
    river.add_argument("--catalog", help="use or save this FlowCatalog path instead of .upmp/flowcatalog.json")
    river.add_argument("--process", help="flow name to open")
    river.add_argument("--no-browser", action="store_true", help="write SVG but do not open a browser")
    river.add_argument("--interval", type=float, default=1.0, help="watch polling interval in seconds")
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        project = locate_project(args.project, roots=args.root)
        catalog_path = _catalog_path(project, args.catalog)
        if args.action == "map":
            _scan(project, catalog_path)
            return 0
        if args.action == "watch":
            return _watch(project, catalog_path, args.interval, args.process, no_browser=args.no_browser)
        return _open(project, catalog_path, args.process, no_browser=args.no_browser)
    except (OSError, ValueError) as error:
        print(f"upmp: {error}", file=sys.stderr)
        return 2


def river_main() -> int:
    """Entry point for the short ``river <project>`` command."""
    return main(["river", *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
