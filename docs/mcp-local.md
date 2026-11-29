# Local MCP discovery

PostTrainLLM exposes a small read-only Model Context Protocol server for agent
clients. It uses the [2026-07-28 stateless protocol](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning)
with fallback support for the [2025-11-25 initialize handshake](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle).
It reads only the tracked `docs/recipes/registry.json` and
`docs/learn/path-registry.json` catalogs. It does not search the filesystem or
read runs, datasets, model artifacts, environment files, or credentials.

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

The server uses MCP's stdio JSON-RPC transport. It offers four discovery tools:

- `list_recipes` and `get_recipe`
- `list_learning_paths` and `get_learning_path`

These catalogs describe retained learning material, not authorization to run an
experiment. Training, artifact access, arbitrary file paths, and shell execution
are not exposed. To check the local protocol without a model or network, run
`python3 scripts/mcp/smoke.py`.
