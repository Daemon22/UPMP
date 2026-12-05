"""Faithful interactive SVG rendering for declared FlowGraph edges."""
from __future__ import annotations

from xml.sax.saxutils import escape

from .flow_graph import FlowGraph, layout_flow_graph


def render_declared_river_svg(graph: FlowGraph, *, title: str = "Process") -> str:
    """Draw each supplied node and edge once; do not infer a primary route."""
    if not graph.nodes:
        return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 300"><text x="24" y="48">No declared process steps</text></svg>'

    layout = layout_flow_graph(graph)
    raw_positions = layout["positions"]
    width = max(900.0, float(layout["width"]) + 160)
    height = max(380.0, float(layout["height"]) + 100)
    positions = {
        node_id: (float(point["x"]) + 70, float(point["y"]) + 52)
        for node_id, point in raw_positions.items()
    }
    nodes = {node.id: node for node in graph.nodes}

    def attr(value: object) -> str:
        return escape(str(value), {'"': "&quot;", "'": "&apos;"})

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" role="img" aria-label="{escape(title)} interactive declared process river" tabindex="0">',
        '<defs><linearGradient id="water" x1="0" x2="1"><stop stop-color="#123a5e"/><stop offset=".48" stop-color="#1886b8"/><stop offset="1" stop-color="#63e2ea"/></linearGradient><filter id="focus-glow" x="-40%" y="-80%" width="180%" height="260%"><feGaussianBlur stdDeviation="7" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter><style>.tributary{cursor:pointer;transition:opacity .18s}.tributary-water{transition:stroke-width .18s,filter .18s}.tributary:hover .tributary-water,.tributary:focus .tributary-water,.tributary.is-active .tributary-water{stroke-width:11;filter:url(#focus-glow)}.flow-current{fill:none;stroke:#c8f8ff;stroke-width:2.4;stroke-linecap:round;stroke-dasharray:2 18;pointer-events:none;opacity:.9;animation:river-current 2.8s linear infinite}.tributary.is-muted .flow-current{opacity:.08}.tributary:focus{outline:none}.tributary.is-muted,.process-node.is-muted{opacity:.12}.tributary-label-bg{fill:#102a3a;stroke:#34718c}.tributary.is-active .tributary-label-bg{fill:#163c50;stroke:#9feaff;stroke-width:2}.tributary-label{fill:#eaf4ff;font:12px monospace}.process-node{transition:opacity .18s}.node-card{fill:#102a3a;stroke:#34718c}.node-title{fill:#eaf4ff;font:13px sans-serif}.node-meta{fill:#92adbc;font:9px monospace}.zoom-control{cursor:pointer}.zoom-control rect{fill:#102a3a;stroke:#34718c}.zoom-control:hover rect,.zoom-control:focus rect{stroke:#9feaff;stroke-width:2}.zoom-control text{fill:#eaf4ff;font:14px monospace;pointer-events:none}.focus-mode .tributary:not(.is-active) .tributary-label-group{display:none}@keyframes river-current{to{stroke-dashoffset:-80}}@media(prefers-reduced-motion:reduce){.flow-current{animation:none}}</style></defs>',
        '<rect width="100%" height="100%" fill="#081421"/>',
        f'<text x="22" y="30" fill="#eaf4ff" font-family="monospace" font-size="14">DECLARED PROCESS RIVER · {escape(title.upper())}</text>',
        '<text x="22" y="51" fill="#9db5c4" font-family="monospace" font-size="10">CHANNELS FOLLOW SUPPLIED CONNECTIONS · NO GUESSED ROUTES · NO RUNTIME CLAIMS</text>',
        f'<g class="zoom-control" data-zoom="out" role="button" tabindex="0" aria-label="Zoom out"><rect x="{width-135:.0f}" y="17" width="30" height="27" rx="5"/><text x="{width-120:.0f}" y="36" text-anchor="middle">−</text></g>',
        f'<g class="zoom-control" data-zoom="reset" role="button" tabindex="0" aria-label="Reset zoom and focus"><rect x="{width-99:.0f}" y="17" width="58" height="27" rx="5"/><text x="{width-70:.0f}" y="36" text-anchor="middle">Reset</text></g>',
        f'<g class="zoom-control" data-zoom="in" role="button" tabindex="0" aria-label="Zoom in"><rect x="{width-35:.0f}" y="17" width="30" height="27" rx="5"/><text x="{width-20:.0f}" y="36" text-anchor="middle">+</text></g>',
    ]

    edge_count = max(1, len(graph.edges))
    for index, edge in enumerate(graph.edges):
        a, b = positions[edge.source], positions[edge.target]
        bend = max(44.0, abs(b[0] - a[0]) * .42)
        if b[0] > a[0]:
            path = f"M {a[0]:.1f} {a[1]:.1f} C {a[0]+bend:.1f} {a[1]:.1f}, {b[0]-bend:.1f} {b[1]:.1f}, {b[0]:.1f} {b[1]:.1f}"
        else:
            lane = min(height-36, max(82, (a[1]+b[1])/2 + (index-(edge_count-1)/2)*22))
            path = f"M {a[0]:.1f} {a[1]:.1f} C {a[0]+48:.1f} {a[1]:.1f}, {a[0]+48:.1f} {lane:.1f}, {a[0]:.1f} {lane:.1f} S {b[0]-48:.1f} {lane:.1f}, {b[0]:.1f} {b[1]:.1f}"
        edge_label = (edge.label or edge.kind)[:44]
        aria = attr(f"{edge_label}: {nodes[edge.source].label} to {nodes[edge.target].label}")
        color = "#a98bff" if edge.kind in {"mutation", "new-process"} else "#4fc3f7"
        dash = ' stroke-dasharray="7 7"' if edge.kind in {"recovery", "deviation", "mutation"} else ""
        parts.append(f'<g class="tributary" data-source="{attr(edge.source)}" data-target="{attr(edge.target)}" data-source-label="{attr(nodes[edge.source].label)}" data-target-label="{attr(nodes[edge.target].label)}" data-label="{attr(edge_label)}" role="button" tabindex="0" aria-label="{aria}">')
        parts.append(f'<path class="tributary-bank" d="{path}" fill="none" stroke="#0b2f55" stroke-width="22" stroke-linecap="round"/>')
        parts.append(f'<path class="tributary-water" d="{path}" fill="none" stroke="{color}" stroke-width="8" stroke-linecap="round"{dash}/>')
        parts.append(f'<path class="flow-current" d="{path}"/>')
        label_width = min(220, max(74, len(edge_label)*7+18))
        label_x, label_y = (a[0]+b[0])/2, (a[1]+b[1])/2 - 12
        parts.append(f'<g class="tributary-label-group"><rect class="tributary-label-bg" x="{label_x-label_width/2:.1f}" y="{label_y-14:.1f}" width="{label_width:.1f}" height="20" rx="6"/><text class="tributary-label" x="{label_x:.1f}" y="{label_y:.1f}" text-anchor="middle">{escape(edge_label)}</text></g></g>')

    colors = {"completed":"#54d6a4","running":"#63e2ea","ready":"#63e2ea","waiting":"#eab35e","retrying":"#eab35e","failed":"#f07f88","indeterminate":"#eab35e","skipped":"#5d7886","pending":"#8aa5b4","queued":"#7d99a8"}
    for index, node in enumerate(graph.nodes, 1):
        x, y = positions[node.id]
        label = escape(node.label[:34])
        color = colors.get(node.status, "#8aa5b4")
        parts.append(f'<g class="process-node" data-node="{attr(node.id)}"><circle cx="{x:.1f}" cy="{y:.1f}" r="10" fill="{color}" stroke="#081421" stroke-width="4"/><rect class="node-card" x="{x-82:.1f}" y="{y+18:.1f}" width="164" height="48" rx="8"/><text class="node-meta" x="{x-72:.1f}" y="{y+34:.1f}">{index:02d} · {escape(node.status.upper())}</text><text class="node-title" x="{x-72:.1f}" y="{y+53:.1f}">{label}</text><title>{escape(node.label)} · {escape(node.id)}</title></g>')
    for node_id in graph.entry_ids:
        if node_id in positions:
            x, y = positions[node_id]
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="17" fill="none" stroke="#63e2ea" stroke-width="2"/>')
    for node_id in graph.exit_ids:
        if node_id in positions:
            x, y = positions[node_id]
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="20" fill="none" stroke="#54d6a4" stroke-width="2" stroke-dasharray="3 4"/>')
    parts.append('''<script><![CDATA[
(()=>{const svg=document.currentScript.ownerSVGElement, vb=svg.viewBox.baseVal, full={x:vb.x,y:vb.y,width:vb.width,height:vb.height};let active=null,zoom=1,cx=full.x+full.width/2,cy=full.y+full.height/2;const edges=[...svg.querySelectorAll('.tributary')],nodes=[...svg.querySelectorAll('.process-node')];function view(){const w=full.width/zoom,h=full.height/zoom;svg.setAttribute('viewBox',`${cx-w/2} ${cy-h/2} ${w} ${h}`)}function focus(edge){active=edge;svg.classList.toggle('focus-mode',!!edge);edges.forEach(item=>{item.classList.toggle('is-active',item===edge);item.classList.toggle('is-muted',!!edge&&item!==edge)});const ids=edge?[edge.dataset.source,edge.dataset.target]:[];nodes.forEach(node=>{node.classList.toggle('is-muted',!!edge&&!ids.includes(node.dataset.node))})}function reset(){focus(null);zoom=1;cx=full.x+full.width/2;cy=full.y+full.height/2;view()}function scale(f){zoom=Math.max(.7,Math.min(2.6,zoom*f));if(zoom<=1){reset();return}if(active){const b=active.querySelector('.tributary-water').getBBox();cx=b.x+b.width/2;cy=b.y+b.height/2}view()}function activate(edge){if(active===edge){reset();return}focus(edge);const b=edge.querySelector('.tributary-water').getBBox();zoom=Math.max(1,Math.min(1.7,Math.min(full.width/Math.max(280,b.width*2.5),full.height/Math.max(220,b.height*2.5))));cx=b.x+b.width/2;cy=b.y+b.height/2;view()}edges.forEach(edge=>{edge.addEventListener('click',e=>{e.stopPropagation();activate(edge)});edge.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();activate(edge)}})});svg.querySelectorAll('.zoom-control').forEach(button=>{const action=()=>button.dataset.zoom==='in'?scale(1.25):button.dataset.zoom==='out'?scale(.8):reset();button.addEventListener('click',e=>{e.stopPropagation();action()});button.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();action()}})});svg.addEventListener('click',e=>{if(e.target===svg||e.target.tagName==='rect'&&e.target.parentNode===svg)reset()});svg.addEventListener('keydown',e=>{if(e.target.closest('.tributary,.zoom-control'))return;if(e.key==='Escape'||e.key==='0')reset();else if(e.key==='+'||e.key==='=')scale(1.25);else if(e.key==='-')scale(.8)});svg.addEventListener('wheel',e=>{e.preventDefault();scale(e.deltaY<0?1.12:.89)},{passive:false})})();
]]></script></svg>''')
    return "".join(parts)
