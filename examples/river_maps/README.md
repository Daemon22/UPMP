# UPMP river maps for CLI and integrations

These examples use fictional workflows. Each one has a plain command-line tree (`.txt`), Mermaid source (`.mmd`), and a standalone interactive river map (`.svg`). `catalog.json` contains all 16 for CLI rendering. There are no app pages or website previews in this set.

## Read in a terminal

Open `all-examples.txt`, or choose one of the matching `.txt` files. For example:

```powershell
Get-Content .\software-release.txt
```

## Render one from the catalog

From the UPMP source folder, run:

```powershell
python -m UPMP.flow_cli ..\..\outputs\river-map-cli-examples\catalog.json --process "Software release" --format tree
```

To save a result:

```powershell
python -m UPMP.flow_cli ..\..\outputs\river-map-cli-examples\catalog.json --process "Software release" --format tree --output software-release.txt
```

## Plug into a flowchart tool

Each `.mmd` file contains Mermaid flowchart source for one example. Paste it into a Mermaid-compatible editor or documentation tool. The same catalog can be loaded by other tools that read UPMP FlowCatalog JSON.

## Open the river view

Open any `.svg` file directly in a browser or an SVG-compatible viewer. Click a tributary to focus it; use Reset or Esc to return to the whole flow. The river SVGs are self-contained and do not launch the UPMP app.

## Included examples

Account recovery, API request handling, appointment booking, backup and restore, content publishing, customer support, data import, document signing, incident response, machine learning inference, online orders, payment reconciliation, purchase approval, software release, IoT telemetry, and warehouse replenishment.
