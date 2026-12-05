"""Portable renderers for UPMP FlowCatalog process maps.

These renderers consume the graph contract directly and have no web-app or
terminal dependency, so CLI tools and adapters can reuse the same process map.
"""
from __future__ import annotations

import json
from typing import Iterable, Optional, Sequence
from xml.sax.saxutils import escape

from .flow_graph import FlowCatalog, FlowEdge, FlowGraph
from .river_svg import render_declared_river_svg


def render_tree(graph: FlowGraph, *, title: str = "Process") -> str:
    """Render a directed process graph as a readable tributary tree.

    DAG joins and loops are shown as references instead of duplicating nodes.
    """
    nodes = {node.id: node for node in graph.nodes}
    outgoing: dict[str, list[FlowEdge]] = {node_id: [] for node_id in nodes}
    incoming: dict[str, int] = {node_id: 0 for node_id in nodes}
    for edge in graph.edges:
        outgoing[edge.source].append(edge)
        incoming[edge.target] += 1
    roots = [node_id for node_id in graph.entry_ids if node_id in nodes]
    roots += [node_id for node_id in nodes if incoming[node_id] == 0 and node_id not in roots]
    lines = [title]
    visited: set[str] = set()

    def walk(node_id: str, prefix: str, connector: str = "", edge_label: str = "") -> None:
        node = nodes[node_id]
        lines.append(f"{prefix}{connector}{edge_label}{node.label} [{node.id}]")
        visited.add(node_id)
        edges = outgoing[node_id]
        child_prefix = prefix + ("    " if not connector or connector.startswith("└") else "│   ")
        for index, edge in enumerate(edges):
            last = index == len(edges) - 1
            branch = "└── " if last else "├── "
            label = f"{edge.label}: " if edge.label else ""
            if edge.target in visited:
                lines.append(f"{child_prefix}{branch}{label}↪ {nodes[edge.target].label} [{edge.target}]")
            else:
                walk(edge.target, child_prefix, branch, label)

    for index, root in enumerate(roots):
        if root not in visited:
            walk(root, "")
    leftovers = [node_id for node_id in nodes if node_id not in visited]
    if leftovers:
        lines.append("Unconnected or cyclic components")
        for node_id in leftovers:
            if node_id not in visited:
                walk(node_id, "")
    return "\n".join(lines)


def render_mermaid(graph: FlowGraph, *, title: str = "Process") -> str:
    """Render a FlowGraph as Mermaid left-to-right river flow."""
    ids = {node.id: f"n{index}" for index, node in enumerate(graph.nodes)}
    lines = ["flowchart LR", f"  %% {title.replace(chr(10), ' ')}"]
    for node in graph.nodes:
        label = node.label.replace('"', "'").replace("\n", " ")
        lines.append(f"  {ids[node.id]}[\"{label}\"]")
    for edge in graph.edges:
        label = edge.label.replace('"', "'").replace("|", "/").replace("\n", " ")
        connector = f" -->|{label}| " if label else " --> "
        lines.append(f"  {ids[edge.source]}{connector}{ids[edge.target]}")
    return "\n".join(lines)


def render_svg(graph: FlowGraph, *, title: str = "Process") -> str:
    """Export the declared graph as a standalone interactive river SVG."""
    return render_declared_river_svg(graph, title=title)

def render_html(graph: FlowGraph, *, title: str = "Process") -> str:
    """Render an adaptive map: interactive river on wide screens, vertical flow on phones."""
    nodes = {node.id: node for node in graph.nodes}
    outgoing: dict[str, list[FlowEdge]] = {node_id: [] for node_id in nodes}
    incoming = {node_id: 0 for node_id in nodes}
    for edge in graph.edges:
        outgoing[edge.source].append(edge)
        incoming[edge.target] += 1
    for edges in outgoing.values():
        edges.sort(key=lambda item: (item.label, item.target))
    entries = [node_id for node_id in graph.entry_ids if node_id in nodes]
    entries.extend(node_id for node_id in nodes if incoming[node_id] == 0 and node_id not in entries)
    seen: set[str] = set()

    def branch(node_id: str, ancestors: frozenset[str] = frozenset()) -> str:
        node = nodes[node_id]
        status = escape(node.status.title())
        text = [f'<li class="step"><article><small>{status}</small><strong>{escape(node.label)}</strong></article>']
        if node_id in ancestors:
            text.append('<p class="loop-note">Returns to an earlier step.</p></li>')
            return "".join(text)
        if node_id in seen:
            text.append('<p class="loop-note">This route joins a step shown above.</p></li>')
            return "".join(text)
        seen.add(node_id)
        edges = outgoing[node_id]
        if edges:
            text.append('<ul>')
            for edge in edges:
                label = f'<span class="route-label">{escape(edge.label)}</span>' if edge.label else ""
                text.append(f'<li class="route">{label}<ul>{branch(edge.target, ancestors | {node_id})}</ul></li>')
            text.append('</ul>')
        text.append('</li>')
        return "".join(text)

    tree = ''.join(branch(node_id) for node_id in entries)
    leftovers = ''.join(branch(node.id) for node in graph.nodes if node.id not in seen)
    svg = render_svg(graph, title=title)
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)} · Process river</title>
<style>
:root{{color-scheme:dark;font-family:Inter,system-ui,sans-serif;background:#071522;color:#eaf4ff}}*{{box-sizing:border-box}}body{{margin:0;padding:clamp(12px,3vw,32px);background:radial-gradient(ellipse at 50% 0%,#12304a,#071522 60%)}}header{{max-width:1200px;margin:0 auto 16px}}h1{{font-size:clamp(20px,4vw,30px);margin:0 0 6px}}.hint{{color:#a9c0ce;font-size:14px;margin:0}}.desktop{{max-width:1500px;margin:auto;border:1px solid #23445a;border-radius:14px;overflow:hidden}}.desktop svg{{display:block;width:100%;height:auto}}.mobile{{display:none}}.flow{{list-style:none;margin:20px auto;padding:0;max-width:620px}}.flow ul{{list-style:none;margin:0;padding:0 0 0 22px;border-left:2px solid #23516a}}.step{{position:relative;padding:0 0 12px 18px}}.step:before{{content:"";position:absolute;left:-6px;top:17px;width:10px;height:10px;border-radius:50%;background:#63e2ea;box-shadow:0 0 12px #63e2ea}}article{{display:grid;gap:3px;padding:12px 14px;border:1px solid #29536a;border-radius:10px;background:#0c2233}}article small{{color:#74cadb;font:10px ui-monospace,monospace;text-transform:uppercase;letter-spacing:.08em}}article strong{{font-size:15px;line-height:1.35}}.route{{padding:7px 0 0 2px}}.route-label{{display:inline-block;margin:0 0 7px;padding:4px 8px;border:1px solid #28516a;border-radius:999px;color:#bed7e3;background:#0b1b2a;font-size:11px}}.loop-note{{margin:6px 0 8px;color:#9eb2bf;font-size:12px}}@media(max-width:700px){{body{{padding:14px}}.desktop{{display:none}}.mobile{{display:block}}.flow{{margin-top:16px}}article strong{{font-size:14px}}}}
</style></head><body><header><h1>{escape(title)}</h1><p class="hint">Follow the main steps downward. Indented routes show branches and where they rejoin.</p></header><main class="desktop">{svg}</main><main class="mobile"><ul class="flow">{tree}{leftovers}</ul></main></body></html>'''


def render_catalog(catalog: FlowCatalog, *, output_format: str = "tree",
                  process_ids: Optional[Sequence[str]] = None) -> str:
    """Render selected or all catalog processes as tree, Mermaid, or JSON."""
    selected = tuple(process_ids) if process_ids else catalog.process_ids
    if output_format == "json":
        payload = catalog.to_dict()
        if process_ids:
            payload = {**payload, "processes": {
                process_id: payload["processes"][process_id]
                for process_id in selected
            }}
        return json.dumps(payload, ensure_ascii=False, indent=2)
    rendered = []
    for process_id in selected:
        graph = catalog.get(process_id)
        if output_format == "mermaid":
            rendered.append(render_mermaid(graph, title=process_id))
        elif output_format == "svg":
            rendered.append(render_svg(graph, title=process_id))
        elif output_format == "html":
            rendered.append(render_html(graph, title=process_id))
        elif output_format == "tree":
            rendered.append(render_tree(graph, title=process_id))
        else:
            raise ValueError("format must be tree, mermaid, svg, html, or json")
    return "\n\n".join(rendered)


def _main(argv: Optional[Iterable[str]] = None) -> int:
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="Render UPMP FlowCatalog process maps.")
    parser.add_argument("catalog", help="FlowCatalog JSON exported by UPMP")
    parser.add_argument("--format", choices=("tree", "mermaid", "svg", "html", "json"), default="tree")
    parser.add_argument("--output", help="write rendered output to a file instead of stdout")
    parser.add_argument("--process", action="append", dest="process_ids", help="Process ID to render; repeat to select several")
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        catalog = FlowCatalog.load(args.catalog)
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        rendered = render_catalog(catalog, output_format=args.format, process_ids=args.process_ids)
        if args.output:
            from pathlib import Path
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            print(rendered)
        return 0
    except (OSError, ValueError, KeyError) as error:
        print(f"upmp-map: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(_main())
