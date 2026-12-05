# Deterministic project scanner

`upmp-scan` builds a FlowCatalog from supported local project declarations. It is offline and uses no AI service, model key, or network request. It reads source text and metadata only; it never imports or executes scanned project code or package scripts.

## Run

From a checkout with UPMP installed:

```powershell
river C:\path\to\project map
river C:\path\to\project open
```

You can target a local project by exact folder name. UPMP searches the current
directory, Downloads, Documents, and Projects, or a caller-supplied root. If
the name matches multiple folders, use the full path or `--root` to
disambiguate:

```powershell
river zig-dash map
river zig-dash open
river "software release" open --process "Software release"
```

`map` scans and saves `.upmp/flowcatalog.json`. `open` creates an interactive,
animated SVG in `.upmp/maps/` and opens it in a browser. It does not start the
repository, run scripts, or execute workflow steps. With no action, `open` is
the default. Use `--no-browser` to write the SVG without launching a viewer.

`watch` re-scans recognized project files when they change:

```powershell
river zig-dash watch
```

This starts a loopback-only local viewer and refreshes it when recognized
source files change. It watches repository structure, not runtime success.
Actual execution monitoring requires a UPMP runtime adapter to supply observed
events; without those events the display never claims a flow succeeded.

## Publish to the existing Interface Lab project

To make the same declared map appear in the Interface Lab workspace, create a
project API key there, add the local folder as a source, and copy that source's
ID. The key must have `maps:write` scope. Set the values in the terminal; do not
put the key in shell history or commit it:

```powershell
$env:UPMP_API_KEY = Read-Host "Paste one-time project key"
$env:UPMP_SOURCE_ID = "<source ID from Interface Lab>"
river C:\path\to\project publish
```

For ongoing updates, `river C:\path\to\project watch --publish` watches the
same recognized source files and posts each newly mapped catalog to the
existing `upmp-interface-lab.vercel.app` project. It uses the project-scoped
API endpoint; it does not create a Vercel project or upload repository files.
The map content is stored as private project data. Set `UPMP_API_URL` only when
the existing Interface Lab API uses a different endpoint.

The lower-level `upmp-scan` and `upmp-map` commands and their Python module
entry points remain available.

During development, run the module directly from the UPMP repository:

```powershell
python -m UPMP.project_scan C:\path\to\project --output project-flowcatalog.json
python -m UPMP.flow_cli project-flowcatalog.json --format tree
```

The catalog can also be rendered as Mermaid or interactive SVG for compatible tools:

```powershell
python -m UPMP.flow_cli project-flowcatalog.json --format mermaid
python -m UPMP.flow_cli project-flowcatalog.json --format svg --output project-map.svg
```

## What it maps

- Local Python imports, resolved to files inside the project.
- Relative JavaScript and TypeScript imports, resolved to local files.
- `package.json` scripts, showing executable names and order only where `&&` explicitly connects commands.
- GitHub Actions workflow job dependencies declared with `needs` and ordered step names.

Hidden folders, build outputs, dependency folders, symlinks, common credential filenames, and source files larger than 1 MB are skipped. The default scan limit is 5,000 source files.

## Limits

The scanner maps declarations that are explicit in source. Imports show module references, not runtime call order. Workflow `needs` shows declared job dependencies, and workflow step names show file order; conditions and shell command behavior are not inferred. Package scripts only produce sequencing edges for explicit `&&` operators. Unsupported languages and implicit business processes are reported as unmapped rather than guessed. A remote repository must first be available as a local checkout or folder.
