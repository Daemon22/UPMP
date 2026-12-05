from pathlib import Path
import json

from UPMP.flow_graph import FlowCatalog, FlowNode, FlowEdge, build_flow_graph
from UPMP.flow_render import render_tree, render_mermaid, render_svg
import re

examples = {
    "Online order fulfillment": (
        ["Browse products", "Add to basket", "Review checkout", "Authorize payment", "Payment confirmed", "Pack order", "Ship parcel", "Delivery confirmed", "Payment review", "Cancel order"],
        [(0,1,"Choose item"),(1,2,"Continue"),(2,3,"Submit payment"),(3,4,"Approved"),(3,8,"Review needed"),(8,4,"Release hold"),(4,5,"Fulfil"),(5,6,"Dispatch"),(6,7,"Delivered"),(8,9,"Declined")], [0], [7,9]),
    "Software release": (
        ["Code change", "Run checks", "Build package", "Review release", "Deploy safely", "Verify service", "Correct failure", "Stop release"],
        [(0,1,"Commit"),(1,2,"Pass"),(1,6,"Fail"),(2,3,"Package ready"),(3,4,"Approved"),(3,7,"Rejected"),(4,5,"Release"),(5,6,"Issue found"),(6,1,"Retry")], [0], [5,7]),
    "Data import and quality": (
        ["Data source", "Collect records", "Validate fields", "Clean records", "Add context", "Publish dataset", "Quarantine invalid rows", "Correct source"],
        [(0,1,"Scheduled import"),(1,2,"Collected"),(2,3,"Valid"),(2,6,"Invalid"),(6,7,"Correct source"),(7,1,"Retry import"),(3,4,"Clean"),(4,5,"Ready")], [0], [5,6]),
    "Account recovery": (
        ["Request recovery", "Find account", "Send one-time link", "Verify link", "Set new password", "Sign in", "No matching account", "Link expired"],
        [(0,1,"Submit address"),(1,2,"Account found"),(1,6,"No match"),(2,3,"Open link"),(3,4,"Valid link"),(3,7,"Expired"),(7,0,"Try again"),(4,5,"Updated")], [0], [5,6]),
    "Customer support ticket": (
        ["Receive request", "Classify issue", "Send known answer", "Assign specialist", "Investigate", "Resolve request", "Customer confirms", "Reopen ticket"],
        [(0,1,"Create ticket"),(1,2,"Known issue"),(1,3,"Needs specialist"),(2,6,"Helpful"),(2,3,"Not solved"),(3,4,"Accepted"),(4,5,"Solution found"),(4,3,"More expertise"),(5,6,"Ask customer"),(6,7,"Still broken")], [0], [6,7]),
    "Purchase approval": (
        ["Submit purchase", "Check budget", "Manager review", "Finance review", "Place order", "Confirm delivery", "Revise request", "Decline request"],
        [(0,1,"New request"),(1,2,"Within budget"),(1,6,"Over budget"),(2,3,"Approved"),(2,7,"Declined"),(3,4,"Approved"),(3,6,"Needs changes"),(4,5,"Delivered")], [0], [5,7]),
    "Backup and restore": (
        ["Start backup", "Capture snapshot", "Verify archive", "Store copy", "Report backup issue", "Request restore", "Inspect restore point", "Restore files", "Validate service"],
        [(0,1,"Scheduled"),(1,2,"Snapshot ready"),(2,3,"Checksums match"),(2,4,"Mismatch"),(4,1,"Retry"),(3,5,"Restore requested"),(5,6,"Choose point"),(6,7,"Selected"),(7,8,"Files restored")], [0], [8,4]),
    "Incident response": (
        ["Detect alert", "Triage severity", "Contain impact", "Notify owners", "Mitigate cause", "Restore service", "Review incident", "Escalate response"],
        [(0,1,"Alert received"),(1,2,"High severity"),(1,3,"Standard response"),(1,7,"Critical"),(2,4,"Impact contained"),(3,4,"Owners engaged"),(4,5,"Cause addressed"),(5,6,"Service restored")], [0], [6,7]),
    "IoT sensor telemetry": (
        ["Sensor reading", "Gateway receive", "Authenticate device", "Normalize units", "Store reading", "Raise threshold alert", "Retry delivery", "Reject unknown device"],
        [(0,1,"Transmit"),(1,2,"Receive payload"),(1,6,"Network unavailable"),(6,1,"Reconnect"),(2,3,"Trusted device"),(2,7,"Unrecognized"),(3,4,"Valid reading"),(4,5,"Threshold exceeded")], [0], [4,5,7]),
    "Content publishing": (
        ["Create draft", "Editorial review", "Rights review", "Schedule release", "Publish content", "Measure response", "Revise draft", "Hold publication"],
        [(0,1,"Submit draft"),(1,2,"Approved"),(1,6,"Changes requested"),(6,1,"Resubmit"),(2,3,"Rights cleared"),(2,7,"Permission unclear"),(3,4,"Release time"),(4,5,"Live"),(7,2,"Resolve rights")], [0], [5,7]),
    "Appointment booking": (
        ["Request appointment", "Check availability", "Reserve time", "Send confirmation", "Send reminder", "Appointment attended", "Choose another time", "Cancel booking"],
        [(0,1,"Choose service"),(1,2,"Slot available"),(1,6,"No slot"),(2,3,"Hold slot"),(3,4,"Confirmed"),(4,5,"Attended"),(3,7,"Cancelled"),(6,1,"Try again")], [0], [5,7]),
    "Payment reconciliation": (
        ["Import statements", "Match transactions", "Auto-match", "Manual review", "Record adjustment", "Close period", "Flag missing record", "Resolve difference"],
        [(0,1,"Statements loaded"),(1,2,"Exact match"),(1,3,"Difference found"),(1,6,"No record"),(3,4,"Adjustment approved"),(3,7,"Record located"),(6,7,"Source located"),(7,5,"Balanced"),(2,5,"Matched")], [0], [5,6]),
    "Machine learning inference": (
        ["Receive request", "Validate input", "Build features", "Run model", "Check output", "Return result", "Use safe fallback", "Reject request"],
        [(0,1,"Received"),(1,2,"Valid"),(1,7,"Invalid"),(2,3,"Features ready"),(3,4,"Prediction ready"),(4,5,"Within policy"),(4,6,"Needs fallback"),(6,5,"Safe result")], [0], [5,7]),
    "Document signing": (
        ["Prepare document", "Validate fields", "Invite signers", "First signer", "Final signer", "Complete signing", "Correct document", "Invitation expires"],
        [(0,1,"Draft ready"),(1,2,"Valid"),(1,6,"Missing details"),(6,1,"Resubmit"),(2,3,"Invitation opened"),(2,7,"No response"),(7,2,"Invite again"),(3,4,"First signature"),(4,5,"All signatures")], [0], [5,7]),
    "API request handling": (
        ["Receive API call", "Authenticate caller", "Check rate limit", "Validate payload", "Run operation", "Return response", "Reject request", "Ask caller to retry"],
        [(0,1,"HTTPS request"),(1,2,"Credentials valid"),(1,6,"Credentials invalid"),(2,3,"Within limit"),(2,7,"Rate limited"),(3,4,"Payload valid"),(3,6,"Payload invalid"),(4,5,"Complete")], [0], [5,6,7]),
    "Warehouse replenishment": (
        ["Check stock", "Forecast demand", "Compare threshold", "Request replenishment", "Receive shipment", "Update inventory", "Wait for review", "Review forecast"],
        [(0,1,"Inventory snapshot"),(1,2,"Demand forecast"),(2,3,"Below target"),(2,6,"Stock sufficient"),(3,4,"Order approved"),(4,5,"Checked"),(5,0,"Inventory updated"),(6,7,"Review cycle"),(7,1,"Forecast revised")], [0], [5,6]),
}

catalog = FlowCatalog()
for title, (labels, edge_specs, entries, exits) in examples.items():
    nodes = [FlowNode(f"n{i+1}", label, status="ready") for i, label in enumerate(labels)]
    edges = [FlowEdge(f"n{source+1}", f"n{target+1}", label) for source, target, label in edge_specs]
    graph = build_flow_graph(nodes, edges, [f"n{i+1}" for i in entries], [f"n{i+1}" for i in exits])
    catalog.register(title, graph, {"example": True, "data": "synthetic"})

payload = json.dumps(catalog.to_dict(), ensure_ascii=False, indent=2)
out = Path(__file__).parent / "examples" / "river_maps"
out.mkdir(parents=True, exist_ok=True)
(out / "catalog.json").write_text(payload, encoding="utf-8")
for title, graph_data in catalog._processes.items():
    graph = graph_data["graph"]
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    (out / f"{slug}.txt").write_text(render_tree(graph, title=title) + "\n", encoding="utf-8")
    (out / f"{slug}.mmd").write_text(render_mermaid(graph, title=title) + "\n", encoding="utf-8")
    (out / f"{slug}.svg").write_text(render_svg(graph, title=title), encoding="utf-8")
