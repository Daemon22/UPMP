from pathlib import Path

from UPMP.cli import locate_project, main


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
