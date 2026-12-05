import xml.etree.ElementTree as ET

from UPMP.flow_graph import FlowEdge, FlowNode, build_flow_graph
from UPMP.flow_render import render_svg


def test_svg_preserves_all_declared_nodes_and_edges_without_inventing_spine():
    graph = build_flow_graph(
        [FlowNode("start", "Start"), FlowNode("branch", "Branch"), FlowNode("retry", "Retry")],
        [FlowEdge("start", "branch", "continue"), FlowEdge("branch", "retry", "recover"), FlowEdge("retry", "branch", "repeat")],
        entry_ids=["start"],
        exit_ids=["branch"],
    )

    root = ET.fromstring(render_svg(graph, title="Faithful map"))
    namespace = {"svg": "http://www.w3.org/2000/svg"}
    tributaries = [node for node in root.findall(".//svg:g", namespace) if node.get("class") == "tributary"]
    process_nodes = [node for node in root.findall(".//svg:g", namespace) if node.get("class") == "process-node"]
    labels = {edge.get("data-label") for edge in tributaries}

    assert len(process_nodes) == len(graph.nodes)
    assert len(tributaries) == len(graph.edges)
    assert labels == {"continue", "recover", "repeat"}
    assert root.find(".//svg:script", namespace) is not None
    assert root.find(".//svg:marker", namespace) is None
    assert root.find(".//svg:g[@class='tributary']/svg:path[@class='flow-current']", namespace) is not None
    assert "NO GUESSED ROUTES" in "".join(root.itertext())
