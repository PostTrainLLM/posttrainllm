"""Read fixed counters from a trusted, operator-selected loopback Serve port."""

import http.client
import json

TOOL = {
    "name": "get_local_serve_status",
    "description": "Read readiness and OpenAI/Ollama generation attempts since Serve started.",
    "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    "annotations": {"readOnlyHint": True, "openWorldHint": False},
}


def read(port: int) -> dict:
    # Never use environment proxies, redirects or caller-supplied addresses.
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request(
            "GET", "/v1/posttrainllm/status", headers={"X-PostTrainLLM-Status": "1"}
        )
        response = conn.getresponse()
        if (
            response.status != 200
            or response.headers.get_content_type() != "application/json"
        ):
            raise ValueError
        body = response.read(513)
        if len(body) > 512:
            raise ValueError
        result = json.loads(body)
        if (
            not isinstance(result, dict)
            or set(result) != {"service", "ready", "openai", "ollama"}
            or result["service"] != "posttrainllm.serve.v1"
            or result["ready"] is not True
            or any(
                type(result[k]) is not int or not 0 <= result[k] <= 2**53 - 1
                for k in ("openai", "ollama")
            )
        ):
            raise ValueError
        return result
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise ValueError("Local Serve status unavailable.") from exc
    finally:
        conn.close()
