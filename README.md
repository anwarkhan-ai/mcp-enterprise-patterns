# mcp-enterprise-patterns

> Reference patterns for shipping a **Model Context Protocol (MCP) server** into enterprise production — authorization, observability, and the platform boundaries that matter.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
![Status](https://img.shields.io/badge/status-early%20alpha-orange.svg)
![Python](https://img.shields.io/badge/python-3.11+-blue.svg)

---

## Why this exists

The [MCP specification](https://modelcontextprotocol.io) gives you the protocol. It does not tell you what to do when you ship it behind real OAuth, real multi-tenant authorization, real audit requirements, and real production observability.

This repository is the missing layer: **opinionated, production-tested reference patterns** for the things every enterprise MCP deployment has to solve.

The patterns are generalized from production MCP work and are applicable across enterprise contexts. They are not a framework — take what is useful, leave the rest, audit before deploying.

---

## What's in here

### Authorization patterns

- OAuth client-credentials flow for tool servers
- JWT validation with rotating keys (JWKS)
- Multi-tenant authorization with Redis-cached scopes
- DynamoDB-backed authorization for global deployments
- Tool-call scope enforcement (per-tool, per-tenant)

### Observability patterns

- OpenTelemetry tracing for MCP tool calls
- Structured logging conventions for tool invocations
- Latency budgets and SLO design for tool-server workloads
- Cost observability for token-consuming downstream calls

### Platform-boundary patterns

- What to expose as a tool vs what to keep internal
- Tool registry design with versioning
- Rate limiting and quota patterns
- Failure modes and graceful degradation

### Operational patterns

- Health checks and readiness probes
- Rolling deployment strategies
- Configuration management following the twelve-factor app
- Secret management with AWS Secrets Manager / Vault

---

## Quick start

```bash
git clone https://github.com/anwarkhan-ai/mcp-enterprise-patterns
cd mcp-enterprise-patterns
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Run the basic OAuth-protected example
python examples/python/basic_auth_server.py

# Run the tests
python -m pytest
```

The `examples/` directory contains runnable demos of each pattern. Start there.

---

## Repository layout

```
mcp-enterprise-patterns/
├── src/
│   └── mcp_enterprise/
│       ├── auth/                # OAuth, JWT, multi-tenant scope enforcement
│       ├── observability/       # OpenTelemetry tracing for MCP tool calls
│       └── registry/            # Tool registry with versioning
├── examples/
│   ├── python/                  # Runnable Python examples
│   └── typescript/              # Runnable TypeScript examples (planned)
├── docs/
│   ├── authorization-patterns.md
│   └── observability-patterns.md
├── tests/
└── requirements.txt
```

---

## Project status

This is **early alpha**. Built in public alongside the production systems that generated the patterns.

- Authorization patterns: documented + Python examples shipping
- Observability patterns: in progress
- Platform-boundary patterns: in progress
- Operational patterns: planned

PRs and issues welcome.

---

## What this is NOT

- A production-ready MCP server. Use the official SDKs at [github.com/modelcontextprotocol](https://github.com/modelcontextprotocol).
- A replacement for security review. These are reference patterns, not audited implementations.
- A complete MCP framework.

It is a **patterns library**.

---

## Related resources

- MCP Specification — [modelcontextprotocol.io](https://modelcontextprotocol.io)
- Companion article on RAG productionisation — [Why Your RAG Demo Doesn't Survive Production](https://medium.com/@anwarkhan-ai/why-your-rag-demo-doesnt-survive-production-19195e39001e)
- Speaking on these patterns — [sessionize.com/anwar-khan](https://sessionize.com/anwar-khan)
- Author — [anwarkhan.org](https://anwarkhan.org)

---

## Contributing

PRs welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

Good first contributions:

- Documentation improvements
- Additional example languages (Go, Rust, TypeScript)
- New authorization backends (Vault, AWS Secrets Manager, GCP Secret Manager)
- Performance benchmarks

---

## License

[MIT](LICENSE) — use freely in production, attribute where appropriate.

---

## Author

**Anwar Khan** — Production AI engineering. Find me at [anwarkhan.org](https://anwarkhan.org), [LinkedIn](https://www.linkedin.com/in/anwar-khan-ai), or [Medium](https://medium.com/@anwarkhan-ai).
