# Dependency Graphs

Generated views of the import structure. They are pictures, not checks; the rules and why they exist are in [Architecture Enforcement](../enforcement.md), and the intended layering is in [architecture.md](../architecture.md#5-building-block-view).

| File | Content | Produced by |
|------|---------|-------------|
| `dependency_graph.html`, `dependency_report.html` | tach diagram (committed) and report (gitignored) of the declared module dependencies | `tools/tach_docs.sh` / `.bat` |
| `pydeps_graph.dot` | pydeps graph of the actual imports (committed) | `tools/pydeps_graph.sh` / `.bat` |
| `pydeps_graph.html` | static snapshot with its own hard-coded graph; does not render the `.dot` and is not regenerated | static; not regenerated |
| `pydeps_graph.svg` | rendered pydeps graph | `tools/pydeps_graph.sh` / `.bat`, needs [GraphViz](https://graphviz.org/download/) |
