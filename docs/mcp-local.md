# Local MCP discovery

PostTrainLLM exposes a small read-only Model Context Protocol server for agent
clients. It uses the [2026-07-28 stateless protocol](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning)
with fallback support for the [2025-11-25 initialize handshake](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle).
It reads the tracked recipe registry, learning-path registry, and public
experiment archive in `docs/attempts.json`.

Start it from a local client using the repository's Python 3 interpreter:

```json
{
  "mcpServers": {
    "posttrainllm": {
      "command": "python3",
      "args": ["/absolute/path/to/posttrainllm/scripts/mcp/server.py"]
    }
  }
}
```

The server uses MCP's stdio JSON-RPC transport. The seven tools cover:

- `list_recipes` and `get_recipe`
- `list_learning_paths` and `get_learning_path`
- `list_experiments` and `get_experiment`
- `read_experiment_evidence`

Experiment search supports keyword, family, status, and pagination. Each
record links to its public dossier. Detail results include the recorded outcome,
evidence, confidence, lessons, and experiment lineage where available.

`read_experiment_evidence` lists the dossier's source links and returns an
excerpt of the selected source. Source 0 is the primary source. The response
pins repository links to the cached public `origin/main` revision and includes
`next_offset` for pagination. External sources are returned as links.

Run `python3 scripts/mcp/smoke.py` to check both protocol versions and verify
that evidence comes from the public revision.
