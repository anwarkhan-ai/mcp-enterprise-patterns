# Contributing to mcp-enterprise-patterns

Thanks for the interest in contributing. This repository is a patterns library for production-grade Model Context Protocol deployments, and pull requests, issues, and discussions are all welcome.

## Ground rules

1. Patterns must be **generalisable**. If a pattern only works in one company's infrastructure, it does not belong here. The goal is reference material that other practitioners can adapt.
2. Patterns must be **production-grounded**. Toy examples that ignore observability, error handling, or multi-tenancy are not useful. Patterns should reflect what production actually requires.
3. Examples must be **runnable**. Each example file should run end to end with `python <file>` or `npm run <script>` after the documented setup.

## How to contribute

### Documentation improvements

The fastest way to help. Typos, clearer explanations, missing context — open a PR directly.

### New examples

Open an issue first describing:

- The pattern the example demonstrates
- The runtime (Python, TypeScript, Go, Rust)
- Any external dependencies (Redis, DynamoDB, Postgres, JWKS provider)

Then submit a PR with the example, an updated `examples/<lang>/README.md`, and a brief paragraph in the main `README.md` describing what the example shows.

### New authorization backends

The current Python examples cover Redis and DynamoDB. Other backends welcome:

- HashiCorp Vault
- AWS Secrets Manager
- Google Secret Manager
- Azure Key Vault
- Postgres-backed scope store

### Performance benchmarks

Numbers are useful. If you benchmark a pattern at scale, share the methodology and results in a `docs/benchmarks/` markdown file.

## Code style

- Python: format with `ruff format` and lint with `ruff check`
- TypeScript: format with `prettier` and lint with `eslint`
- Commit messages: imperative mood, lowercase, no period (`add multi-tenant scope cache` not `Added scope cache.`)

## Review

PRs are reviewed asynchronously. Expect feedback within a few days. Reviews focus on:

- Generalisability of the pattern
- Production-readiness of the example
- Correctness of the documentation

## Code of conduct

Be respectful, be specific, be patient. Disagreements about technical approach are welcome — disagreements about people are not.

## License

By submitting a contribution you agree it is licensed under the MIT License of this repository.
