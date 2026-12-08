# Security Policy

## Supported Versions

| Version | Supported |
| ------- | --------- |
| `0.4.x` / `main` | Yes |
| `< 0.4` | Security fixes backported selectively |

## Reporting a Vulnerability

Please **do not** open a public GitHub Issue for security vulnerabilities, credential leaks, or SSRF/XSS/path-traversal reports.

Instead, report privately via [GitHub Security Advisories](https://github.com/ZhuLinsen/alphasift/security/advisories/new) with:
- Component / file path affected (`alphasift/server.py`, `alphasift/mcp.py`, `alphasift/llm_client.py`, `alphasift/notify.py`, GitHub Actions workflow, etc.)
- Minimal reproduction steps and security impact

We aim to acknowledge reports within 48 hours and publish fixes promptly.

## Built-In Security Boundaries

- **Local HTTP Workbench (`alphasift serve` / `alphasift ui`)**:
  - Binds `127.0.0.1` by default (Docker publishes `127.0.0.1:8765:8765` in `docker-compose.yml`).
  - Enforces strict `Host` header allowlisting (`127.0.0.1`, `localhost`, `[::1]` only by default, rejecting DNS-rebinding or unintended LAN Host headers with `403 forbidden_host`; operators who intentionally front with a reverse proxy can opt in via `ALPHASIFT_ALLOWED_HOSTS`).
  - Enforces `Origin` validation across **all** `GET`, `HEAD`, and `POST` routes (`403 forbidden_origin` on cross-origin or `Origin: null` requests), emits `Vary: Origin` (and `Vary: Accept, Origin` on `/`), omits wildcard CORS headers, and sends `CSP` (hashed script execution), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `X-Frame-Options: DENY`.
  - Supports opt-in Bearer / `X-AlphaSift-Token` authentication via `ALPHASIFT_API_TOKEN` across all non-`/health` endpoints (using constant-time comparison).
  - Redacts host-absolute filesystem paths (`saved_path`, `path`, `report_path`, cache/pack directories) to safe `data_dir`-relative or basename values in HTTP JSON responses, validates `run=` references inside `data/runs/`, locks pattern scans to the built-in catalog, validates `detail_url` against `http(s)` / safe relative URLs, and disables paid LLM calls on `GET /daily-report`. Note that explicit `?live=1` on diagnostic endpoints triggers outbound source health probes against public market endpoints.
- **STDIO MCP Server (`alphasift mcp`)**: Locks pattern names to built-in catalog entries, enforces strict schema validation (`additionalProperties: false`), and keeps stdout dedicated exclusively to JSON-RPC frames.
- **LLM & IM Secrets**: Multi-channel credentials without explicit channel keys do not inherit unrelated ambient provider keys, custom endpoints block embedded URL userinfo/query/fragment delimiters and HTTP redirects, and webhook tokens/keys are stripped before error logs (`notify.py`). Notice that explicit `LLM_BASE_URL` / `OPENAI_BASE_URL` overrides on direct provider models remain an intentional operator relay setting.

## Security Acknowledgments

We thank the following researchers for responsibly disclosing issues:

- **Redheart9724** — Reported missing `Host` header validation (DNS rebinding) and `GET`/`HEAD` `Origin` checks on the Workbench HTTP API, along with host filesystem `saved_path` disclosure in `/report` responses and Docker default bind hardening recommendations.
