import json
from pathlib import Path

from UPMP.project_scan import scan_repository


def test_scans_declared_local_maps_without_running_project_code(tmp_path: Path):
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "src" / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    marker = tmp_path / "should-not-exist.txt"
    (tmp_path / "src" / "app.py").write_text(
        "import pkg\nopen(%r, 'w').write('executed')\n" % str(marker),
        encoding="utf-8",
    )
    (tmp_path / "src" / "pkg" / "worker.py").write_text("def run(): pass\n", encoding="utf-8")
    (tmp_path / "package.json").write_text(json.dumps({
        "name": "sample",
        "scripts": {"build": "tsc --noEmit && vite build", "deploy": "TOKEN=do-not-export echo publish"},
    }), encoding="utf-8")
    workflow = tmp_path / ".github" / "workflows"
    workflow.mkdir(parents=True)
    (workflow / "ci.yml").write_text(
        "jobs:\n"
        "  lint:\n"
        "    steps:\n"
        "      - name: Check style\n"
        "        run: npm run lint\n"
        "  test:\n"
        "    needs: lint\n"
        "    steps:\n"
        "      - name: Run checks\n"
        "        run: npm test\n",
        encoding="utf-8",
    )

    catalog, warnings = scan_repository(tmp_path)

    assert "Repository module imports" in catalog.process_ids
    assert "sample package scripts" in catalog.process_ids
    assert "GitHub workflow · ci" in catalog.process_ids
    module_graph = catalog.get("Repository module imports")
    assert any(edge.source == "src/app.py" and edge.target == "src/pkg/__init__.py" for edge in module_graph.edges)
    script_graph = catalog.get("sample package scripts")
    assert any(edge.source == "build:1" and edge.target == "build:2" for edge in script_graph.edges)
    workflow_graph = catalog.get("GitHub workflow · ci")
    assert any(edge.source == "lint" and edge.target == "test" for edge in workflow_graph.edges)
    step_graph = catalog.get("GitHub workflow · ci · lint steps")
    assert [node.label for node in step_graph.nodes] == ["Check style"]
    assert not marker.exists()
    serialized = json.dumps(catalog.to_dict())
    assert "do-not-export" not in serialized
    assert "npm run lint" not in serialized
    assert any("do not claim runtime behavior" in warning for warning in warnings)


def test_ignores_dependencies_and_hidden_directories(tmp_path: Path):
    (tmp_path / "src").mkdir()
    (tmp_path / "node_modules" / "fake").mkdir(parents=True)
    (tmp_path / ".hidden").mkdir()
    (tmp_path / "src" / "main.ts").write_text('import { run } from "./run";\n', encoding="utf-8")
    (tmp_path / "src" / "run.ts").write_text("export const run = () => 1;\n", encoding="utf-8")
    (tmp_path / "node_modules" / "fake" / "index.js").write_text("secret-ish", encoding="utf-8")
    (tmp_path / ".hidden" / "private.py").write_text("private", encoding="utf-8")

    catalog, _ = scan_repository(tmp_path)

    graph = catalog.get("Repository module imports")
    assert len(graph.nodes) == 2
    assert len(graph.edges) == 1
    assert {node.id for node in graph.nodes} == {"src/main.ts", "src/run.ts"}
