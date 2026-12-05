"""Portable renderers for UPMP FlowCatalog process maps.

These renderers consume the graph contract directly and have no web-app or
terminal dependency, so CLI tools and adapters can reuse the same process map.
"""
from __future__ import annotations

import json
from typing import Iterable, Optional, Sequence
from xml.sax.saxutils import escape

from .flow_graph import FlowCatalog, FlowEdge, FlowGraph, layout_flow_graph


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


def _primary_spine(graph: FlowGraph) -> list[str]:
    """Choose a deterministic structural spine; remaining edges become tributaries."""
    nodes = {node.id for node in graph.nodes}
    outgoing: dict[str, list[str]] = {node_id: [] for node_id in nodes}
    incoming: dict[str, int] = {node_id: 0 for node_id in nodes}
    for edge in graph.edges:
        outgoing[edge.source].append(edge.target)
        incoming[edge.target] += 1
    for targets in outgoing.values():
        targets.sort()
    starts = [node_id for node_id in graph.entry_ids if node_id in nodes]
    starts += [node_id for node_id in sorted(nodes) if incoming[node_id] == 0 and node_id not in starts]
    exits = set(graph.exit_ids)
    best: list[str] = []

    def visit(node_id: str, path: list[str]) -> None:
        nonlocal best
        current = path + [node_id]
        if node_id in exits or not outgoing[node_id]:
            if len(current) > len(best):
                best = current
            return
        for target in outgoing[node_id]:
            if target not in current:
                visit(target, current)
        if all(target in current for target in outgoing[node_id]) and len(current) > len(best):
            best = current

    for start in starts:
        visit(start, [])
    return best or ([graph.nodes[0].id] if graph.nodes else [])


def render_svg(graph: FlowGraph, *, title: str = "Process") -> str:
    """Export the UPMP river design as standalone SVG for CLI and integrations."""
    if not graph.nodes:
        return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 300"><text x="24" y="48">No declared process steps</text></svg>'
    raw = layout_flow_graph(graph)
    source_positions = raw["positions"]
    xs = [point["x"] for point in source_positions.values()]
    ys = [point["y"] for point in source_positions.values()]
    left, right = min(xs), max(xs)
    top, bottom = min(ys), max(ys)
    width = max(900, right - left + 260)
    height = max(380, bottom - top + 300)
    x_scale = (width - 210) / max(1, right - left)
    y_scale = (height - 190) / max(1, bottom - top)
    positions = {
        node_id: (105 + (point["x"] - left) * x_scale, 210 + (point["y"] - top) * y_scale)
        for node_id, point in source_positions.items()
    }
    nodes = {node.id: node for node in graph.nodes}
    spine = _primary_spine(graph)
    spine_edges = set(zip(spine, spine[1:]))
    edge_count = max(1, len(graph.edges))
    lane_gap = max(24, min(46, (height - 210) / (edge_count + 1)))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" role="img" aria-label="{escape(title)} interactive process river" tabindex="0">',
        '<defs><linearGradient id="water" x1="0" x2="1"><stop stop-color="#123a5e"/><stop offset=".48" stop-color="#1886b8"/><stop offset="1" stop-color="#63e2ea"/></linearGradient><filter id="glow"><feGaussianBlur stdDeviation="4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter><filter id="focus-glow" x="-40%" y="-80%" width="180%" height="260%"><feGaussianBlur stdDeviation="7" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter><style>.tributary{cursor:pointer;transition:opacity .18s}.tributary:hover .tributary-water,.tributary:focus .tributary-water,.tributary.is-active .tributary-water{stroke-width:11;filter:url(#focus-glow)}.tributary:focus{outline:none}.tributary.is-muted,.process-node.is-muted{opacity:.12}.tributary-label-bg{fill:#102a3a;stroke:#34718c}.tributary.is-active .tributary-label-bg{fill:#163c50;stroke:#9feaff;stroke-width:2}.tributary-label{fill:#eaf4ff;font:12px monospace}.process-node{transition:opacity .18s}.focus-panel{fill:#0d2939;stroke:#8ce7ff;stroke-width:2}.focus-title{fill:#9feaff;font:11px monospace}.focus-detail{fill:#f2f8fc;font:14px sans-serif}.zoom-control{cursor:pointer}.zoom-control rect{fill:#102a3a;stroke:#34718c}.zoom-control:hover rect,.zoom-control:focus rect{stroke:#9feaff;stroke-width:2}.zoom-control text{fill:#eaf4ff;font:14px monospace;pointer-events:none}.focus-mode .tributary:not(.is-active) .tributary-label-group{display:none}.focus-mode .process-node.is-muted{display:none}</style></defs>',
        '<rect width="100%" height="100%" fill="#081421"/>',
        f'<text x="22" y="30" fill="#eaf4ff" font-family="monospace" font-size="14">DECLARED PROCESS RIVER · {escape(title.upper())}</text>',
        '<text x="22" y="51" fill="#9db5c4" font-family="monospace" font-size="10">MAIN CHANNEL = STRUCTURAL SPINE · TRIBUTARIES = OTHER DECLARED PATHS · NO RUNTIME CLAIMS</text>',
        f'<g class="zoom-control" data-zoom="out" role="button" tabindex="0" aria-label="Zoom out"><rect x="{width-135}" y="17" width="30" height="27" rx="5"/><text x="{width-120}" y="36" text-anchor="middle">−</text></g>',
        f'<g class="zoom-control" data-zoom="reset" role="button" tabindex="0" aria-label="Reset zoom and focus"><rect x="{width-99}" y="17" width="58" height="27" rx="5"/><text x="{width-70}" y="36" text-anchor="middle">Reset</text></g>',
        f'<g class="zoom-control" data-zoom="in" role="button" tabindex="0" aria-label="Zoom in"><rect x="{width-35}" y="17" width="30" height="27" rx="5"/><text x="{width-20}" y="36" text-anchor="middle">+</text></g>',
    ]

    def curve(a: tuple[float, float], b: tuple[float, float], lane: Optional[float] = None) -> str:
        if lane is None:
            midpoint = (a[0] + b[0]) / 2
            return f"M {a[0]:.1f} {a[1]:.1f} C {midpoint:.1f} {a[1]:.1f}, {midpoint:.1f} {b[1]:.1f}, {b[0]:.1f} {b[1]:.1f}"
        start_y = a[1] + (-12 if lane < a[1] else 12)
        end_y = b[1] + (-12 if lane < b[1] else 12)
        return f"M {a[0]:.1f} {start_y:.1f} C {a[0]+42:.1f} {start_y:.1f}, {a[0]+35:.1f} {lane:.1f}, {a[0]+78:.1f} {lane:.1f} S {b[0]-55:.1f} {lane:.1f}, {b[0]:.1f} {end_y:.1f}"

    spine_path = " ".join(
        (f"M {positions[spine[0]][0]:.1f} {positions[spine[0]][1]:.1f}" if i == 0 else
         f"C {(positions[spine[i-1]][0]+positions[node_id][0])/2:.1f} {positions[spine[i-1]][1]:.1f}, {(positions[spine[i-1]][0]+positions[node_id][0])/2:.1f} {positions[node_id][1]:.1f}, {positions[node_id][0]:.1f} {positions[node_id][1]:.1f}")
        for i, node_id in enumerate(spine)
    )
    parts.append('<g class="spine-flow">')
    parts.extend([
        f'<path d="{spine_path}" fill="none" stroke="#06101f" stroke-width="52" stroke-linecap="round" stroke-linejoin="round"/>',
        f'<path d="{spine_path}" fill="none" stroke="url(#water)" stroke-width="30" stroke-linecap="round" stroke-linejoin="round"/>',
        f'<path d="{spine_path}" fill="none" stroke="#f8e2a0" stroke-width="2" stroke-dasharray="3 20" filter="url(#glow)"/>',
    ])
    parts.append('</g>')
    non_spine = [edge for edge in graph.edges if (edge.source, edge.target) not in spine_edges]
    for index, edge in enumerate(non_spine):
        a, b = positions[edge.source], positions[edge.target]
        upward = index % 2 == 0
        lane = 86 + index * lane_gap if upward else height - 76 - index * lane_gap
        lane = max(70, min(height - 55, lane))
        d = curve(a, b, lane)
        color = "#a98bff" if edge.kind in {"mutation", "new-process"} else "#4fc3f7"
        dash = ' stroke-dasharray="7 7"' if edge.kind in {"recovery", "deviation", "mutation"} else ""
        edge_label = (edge.label or edge.kind)[:48]
        aria = escape(f"Focus {edge_label}: {nodes[edge.source].label} to {nodes[edge.target].label}", {'"': '&quot;'})
        parts.append(f'<g class="tributary" data-edge="{index}" data-source="{escape(edge.source, {chr(34): "&quot;"})}" data-target="{escape(edge.target, {chr(34): "&quot;"})}" data-source-label="{escape(nodes[edge.source].label, {chr(34): "&quot;"})}" data-target-label="{escape(nodes[edge.target].label, {chr(34): "&quot;"})}" data-label="{escape(edge_label, {chr(34): "&quot;"})}" role="button" tabindex="0" aria-label="{aria}">')
        parts.append(f'<path class="tributary-bank" d="{d}" fill="none" stroke="#0b2f55" stroke-width="18" stroke-linecap="round"/>')
        parts.append(f'<path class="tributary-water" d="{d}" fill="none" stroke="{color}" stroke-width="7" stroke-linecap="round"{dash}/>')
        parts.append(f'<circle cx="{a[0]:.1f}" cy="{a[1]:.1f}" r="5" fill="#63e2ea"/><circle cx="{b[0]:.1f}" cy="{b[1]:.1f}" r="5" fill="#e8c26a"/>')
        label = escape((edge.label or edge.kind)[:48])
        label_x = (a[0] + b[0]) / 2
        label_y = lane - 8 if upward else lane + 20
        parts.append(f'<g class="tributary-label-group"><rect class="tributary-label-bg" x="{label_x-70:.1f}" y="{label_y-14:.1f}" width="140" height="20" rx="5"/><text class="tributary-label" x="{label_x:.1f}" y="{label_y:.1f}" text-anchor="middle">{label}</text></g></g>')
    spine_set = set(spine)
    status_colors = {
        "completed": "#54d6a4", "running": "#63e2ea", "ready": "#63e2ea",
        "waiting": "#eab35e", "retrying": "#eab35e", "failed": "#f07f88",
        "indeterminate": "#eab35e", "skipped": "#5d7886", "pending": "#8aa5b4",
        "queued": "#7d99a8",
    }
    for index, node_id in enumerate(spine):
        x, y = positions[node_id]
        node = nodes[node_id]
        label = escape(node.label[:24])
        color = status_colors.get(node.status, "#8aa5b4")
        node_index = list(nodes).index(node_id) + 1
        parts.append(f'<g class="process-node" data-node="{escape(node_id, {chr(34): "&quot;"})}"><circle cx="{x:.1f}" cy="{y:.1f}" r="10" fill="{color}" stroke="#081421" stroke-width="4"/><rect class="node-card" x="{x-68:.1f}" y="{y+18:.1f}" width="136" height="42" rx="7" fill="#102a3a" stroke="#2e6682"/><text x="{x-60:.1f}" y="{y+35:.1f}" fill="#8eb3c7" font-family="monospace" font-size="9">{node_index:02d} · {escape(node.status.upper())}</text><text x="{x-60:.1f}" y="{y+51:.1f}" fill="#eaf4ff" font-family="sans-serif" font-size="11">{label}</text></g>')
    for node_id, node in nodes.items():
        if node_id in spine_set:
            continue
        x, y = positions[node_id]
        label = escape(node.label[:24])
        color = status_colors.get(node.status, "#8aa5b4")
        node_index = list(nodes).index(node_id) + 1
        parts.append(f'<g class="process-node" data-node="{escape(node_id, {chr(34): "&quot;"})}"><circle cx="{x:.1f}" cy="{y:.1f}" r="7" fill="{color}" stroke="#081421" stroke-width="3"/><rect class="node-card" x="{x-58:.1f}" y="{y+13:.1f}" width="116" height="36" rx="6" fill="#102a3a" stroke="#2876a0"/><text x="{x-51:.1f}" y="{y+27:.1f}" fill="#8eb3c7" font-family="monospace" font-size="8">{node_index:02d} · TRIBUTARY</text><text x="{x-51:.1f}" y="{y+41:.1f}" fill="#eaf4ff" font-family="sans-serif" font-size="10">{label}</text></g>')
    parts.append(f'<circle cx="{positions[spine[0]][0]:.1f}" cy="{positions[spine[0]][1]:.1f}" r="17" fill="none" stroke="#63e2ea" stroke-width="2"/>')
    for index, exit_id in enumerate(graph.exit_ids):
        if exit_id not in positions:
            continue
        x, y = positions[exit_id]
        target_x = width - 38
        target_y = min(height - 36, 105 + index * 58)
        d = f"M {x:.1f} {y:.1f} C {x+55:.1f} {y:.1f}, {target_x-70:.1f} {target_y:.1f}, {target_x:.1f} {target_y:.1f}"
        parts.append(f'<g class="exit-flow"><path d="{d}" fill="none" stroke="#4fc3f7" stroke-width="5" opacity=".78"/><circle cx="{target_x:.1f}" cy="{target_y:.1f}" r="7" fill="#63e2ea"/><text x="{target_x-12:.1f}" y="{target_y-12:.1f}" text-anchor="end" fill="#d6edfa" font-family="monospace" font-size="10">{escape(nodes[exit_id].label[:32])} · EXIT</text></g>')
    parts.append('''<script><![CDATA[
(function(){
  const svg=document.currentScript.ownerSVGElement, original=svg.viewBox.baseVal;
  const full={x:original.x,y:original.y,width:original.width,height:original.height};
  const edges=[...svg.querySelectorAll('.tributary')], nodes=[...svg.querySelectorAll('.process-node')];
  let active=null, zoom=1, cx=full.x+full.width/2, cy=full.y+full.height/2;
  function applyView(){const w=full.width/zoom,h=full.height/zoom;svg.setAttribute('viewBox',`${cx-w/2} ${cy-h/2} ${w} ${h}`)}
  function setFocus(edge){
    active=edge;
    svg.classList.toggle('focus-mode',!!edge);
    edges.forEach(item=>{item.classList.toggle('is-active',item===edge);item.classList.toggle('is-muted',!!edge&&item!==edge)});
    const pathNodes=edge?[edge.dataset.source,edge.dataset.target]:[];
    nodes.forEach(node=>{node.classList.toggle('is-path-node',pathNodes.includes(node.dataset.node));node.classList.toggle('is-muted',!!edge&&!pathNodes.includes(node.dataset.node))});
    svg.querySelectorAll('.spine-flow,.exit-flow').forEach(flow=>flow.classList.toggle('is-muted',!!edge));
  }
  function reset(){setFocus(null);zoom=1;cx=full.x+full.width/2;cy=full.y+full.height/2;applyView()}
  function scale(factor){zoom=Math.max(.7,Math.min(2.6,zoom*factor));if(zoom<=1){reset();return}if(active){const a=active.querySelector('.tributary-water').getBBox();cx=a.x+a.width/2;cy=a.y+a.height/2}applyView()}
  function activate(item){if(item===active){setFocus(null);return}setFocus(item);const b=item.querySelector('.tributary-water').getBBox();zoom=Math.max(1,Math.min(1.65,Math.min(full.width/Math.max(260,b.width*2.7),full.height/Math.max(220,b.height*2.7))));cx=b.x+b.width/2;cy=b.y+b.height/2;applyView()}
  edges.forEach(item=>{item.addEventListener('click',e=>{e.stopPropagation();activate(item)});item.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();activate(item)}})});
  svg.querySelectorAll('.zoom-control').forEach(button=>{const run=()=>{if(button.dataset.zoom==='in')scale(1.25);else if(button.dataset.zoom==='out')scale(.8);else reset()};button.addEventListener('click',e=>{e.stopPropagation();run()});button.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();run()}})});
  svg.addEventListener('click',e=>{if(e.target===svg||e.target.tagName==='rect'&&e.target.parentNode===svg)reset()});
  svg.addEventListener('keydown',e=>{if(e.target.closest('.tributary,.zoom-control'))return;if(e.key==='Escape'||e.key==='0')reset();else if(e.key==='+'||e.key==='=')scale(1.25);else if(e.key==='-')scale(.8)});
  svg.addEventListener('wheel',e=>{e.preventDefault();scale(e.deltaY<0?1.12:.89)},{passive:false});
})();
]]></script></svg>''')
    return "".join(parts)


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
