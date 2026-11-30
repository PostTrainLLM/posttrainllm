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

The server uses MCP's stdio JSON-RPC transport. The six discovery tools cover:

- `list_recipes` and `get_recipe`
- `list_learning_paths` and `get_learning_path`
- `list_experiments` and `get_experiment`

Experiment search supports keyword, family, status, and pagination. Each
record links to its public dossier. Detail results include the recorded outcome,
evidence, confidence, and lessons. To check the local protocol without a model or network, run
`python3 scripts/mcp/smoke.py`.
