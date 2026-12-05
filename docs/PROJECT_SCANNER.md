# Deterministic project scanner

`upmp-scan` builds a FlowCatalog from supported local project declarations. It is offline and uses no AI service, model key, or network request. It reads source text and metadata only; it never imports or executes scanned project code or package scripts.

## Run

From a checkout with UPMP installed:

```powershell
upmp-scan C:\path\to\project --output project-flowcatalog.json
upmp-map project-flowcatalog.json --format tree
```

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
