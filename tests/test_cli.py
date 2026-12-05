from pathlib import Path
import json
from unittest.mock import patch

from UPMP.cli import _publish, _scan, locate_project, main


def test_named_local_project_can_be_mapped_then_opened_without_running_code(tmp_path: Path):
    project = tmp_path / "example-project"
    project.mkdir()
    (project / "package.json").write_text(
        '{"name":"example-project","scripts":{"build":"tsc && vite build"}}',
        encoding="utf-8",
    )
    catalog_path = tmp_path / "saved.json"

    assert locate_project("example-project", roots=[str(tmp_path)]) == project.resolve()
    assert main(["river", "example-project", "map", "--root", str(tmp_path), "--catalog", str(catalog_path)]) == 0
    assert catalog_path.is_file()
    assert main(["river", "example-project", "open", "--root", str(tmp_path), "--catalog", str(catalog_path), "--process", "example-project package scripts", "--no-browser"]) == 0
    svg_path = project / ".upmp" / "maps" / "example-project-package-scripts.svg"
    assert svg_path.is_file()
    svg = svg_path.read_text(encoding="utf-8")
    assert "marker-end" not in svg
    assert "<polygon" not in svg


def test_project_name_lookup_reports_ambiguity(tmp_path: Path):
    (tmp_path / "one" / "same-name").mkdir(parents=True)
    (tmp_path / "two" / "same-name").mkdir(parents=True)
    try:
        locate_project("same-name", roots=[str(tmp_path)])
    except ValueError as error:
        assert "ambiguous" in str(error)
    else:
        raise AssertionError("ambiguous local project names must require disambiguation")


def test_publish_sends_declared_catalog_to_existing_project_key(monkeypatch, tmp_path: Path):
    project = tmp_path / "publish-project"
    project.mkdir()
    (project / "package.json").write_text(
        '{"name":"publish-project","scripts":{"build":"tsc"}}',
        encoding="utf-8",
    )
    catalog_path = tmp_path / "flowcatalog.json"
    _scan(project, catalog_path)
    monkeypatch.setenv("UPMP_API_KEY", "upmp_test_project_key")
    monkeypatch.setenv("UPMP_SOURCE_ID", "source-id-from-existing-project")
    captured = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"saved":true,"process_count":1}'

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["payload"] = json.loads(request.data)
        captured["timeout"] = timeout
        return Response()

    with patch("UPMP.cli.urlopen", fake_urlopen):
        result = _publish(project, catalog_path)

    assert result["saved"] is True
    assert captured["url"] == "https://upmp-interface-lab.vercel.app/api/upmp/v1/catalog"
    assert captured["payload"]["source_id"] == "source-id-from-existing-project"
    assert captured["payload"]["revision"]
    assert captured["payload"]["catalog"]["processes"]
    assert captured["timeout"] == 20
