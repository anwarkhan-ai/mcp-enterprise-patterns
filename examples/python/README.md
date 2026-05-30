# Python examples

Each example is a self-contained, runnable script that demonstrates one or more of the patterns from the `src/mcp_enterprise/` library.

| File | What it shows |
|------|--------------|
| `basic_auth_server.py` | JWT-validated, multi-tenant, scope-enforced tool call wrapped in an OpenTelemetry span. Two tenants — one allowed, one denied — to make the policy effect visible. |

Run any example from the repo root after installing dependencies:

```bash
pip install -r requirements.txt
python examples/python/basic_auth_server.py
```

The examples use in-memory stand-ins for Redis and JWT validation so they run with zero external dependencies. In production you swap the stand-ins for the real `redis.asyncio.Redis` client and the real `JWTValidator` against your IdP's JWKS.
