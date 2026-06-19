# MCP Apps Sales Dashboard — Production Hardening

Date: 2026-06-19
Status: Design — pending user review

## Goal

Take the working sales-dashboard MCP App and make it ship-ready and senior-grade:
a deep test suite (TDD), a single-command launcher that runs server + tunnel
together, and an open-source-quality README that a newcomer can follow end to
end. Framed as a standalone OSS project; no client references; subtle dac.digital
credit only.

This is a hardening pass on an existing, functioning codebase — not a rewrite.
Behaviour of the tools, the data model, and the UI is preserved; the work is
testability, ergonomics, and docs.

## Confirmed decisions

1. **Launcher:** Python CLI (`argparse`, stdlib-only). No Docker. **The Cloudflare
   tunnel is mandatory** — `serve` always exposes the server over HTTPS and
   **fails fast (non-zero exit + install hint) if `cloudflared` is not on PATH**,
   without starting the server. No local-only serve mode; a bare local run stays
   available via `uv run server.py` purely for dev / MCP Inspector.
2. **Tests:** Python-only, deep. JS stays a static asset (its Python-checkable
   contract is covered). No JS toolchain.
3. **Auth:** out of scope; document the public-exposure caveat.
4. **Attribution:** OSS + subtle dac.digital credit (MIT `LICENSE` © dac.digital,
   small README footer, one muted line in the dashboard).
5. **Trim:** no GitHub Actions CI, no `CONTRIBUTING.md`.
6. Delete the 3 shell scripts + `tests/smoke_client.py` (CLI + in-memory tests
   replace them). Keep thin root `server.py` / `seed.py` entrypoints.
7. Replace the personal hardcoded tunnel-host default with an `example.com` placeholder.

## Quality bar & tooling

- **Dev deps** in a PEP-735 `[dependency-groups] dev` set (uv-native):
  `pytest`, `pytest-cov`, `pytest-asyncio`, `ruff`, `mypy`.
- **Runtime deps unchanged:** only `fastmcp[apps]`. CLI uses stdlib
  (`argparse`, `subprocess`, `signal`, `socket`, `re`, `threading`).
- **Python floor 3.13 → 3.11** (no 3.13-only syntax in the code; widens reach).
  `.python-version` → `3.12`. Dev verified on 3.13.
- `pyproject.toml` gains `[tool.ruff]` (E,F,I,UP,B,SIM; line-length 100; target
  py311), `[tool.mypy]` (strict over `src/sales_dashboard`), and
  `[tool.pytest.ini_options]` (`testpaths=["tests"]`,
  `--cov=sales_dashboard --cov-report=term-missing --cov-fail-under=90`,
  `asyncio_mode=auto`).
- Remove dead imports (`Any` in `server.py`, `date` in `queries.py`); full type
  hints; existing "why" comments preserved.

## Refactors (testability + polish)

### One connection per tool call
Today `_valid_region` and `_resolve_range` each open their own `connect()`, so
`get_dashboard_data` opens three connections. Refactor so each tool opens one
`with connect() as conn:` and passes `conn` to the validators and queries:

- `_valid_region(conn, region)` and `_resolve_range(conn, date_from, date_to)`
  take an open connection instead of opening their own.
- Each `@mcp.tool` opens exactly one connection.

### Injectable DB path
- `config.resolve_db_path() -> Path` returns `Path($MCP_DB_PATH)` when set, else
  `config.DB_PATH`.
- `db.connect(db_path: Path | None = None)` resolves `db_path or
  resolve_db_path()` at call time (calls are lazy/per-request, so an env set
  before the first call wins).
- `seed.main()` writes to `resolve_db_path()` too.

This gives tests a clean temp-DB seam with no monkeypatching of module constants.

## CLI: `src/sales_dashboard/cli.py`

Console script `mcp-apps` (via `[project.scripts]`) with two subcommands.

```
uv run mcp-apps seed
uv run mcp-apps serve [--named HOST] [--tunnel-name NAME]
                      [--host H] [--port P] [--path /mcp]
```

- `seed` → `sales_dashboard.seed.main()`.
- `serve` **always** starts the server *and* a Cloudflare tunnel — the tunnel is
  not optional. Its first action is a `cloudflared` preflight: if the binary is
  not found, print an install hint to stderr and exit non-zero **before** the
  server starts.
- Default is a **quick tunnel** (ephemeral `*.trycloudflare.com`). `--named HOST`
  switches to a stable named tunnel (`--tunnel-name` default `mcp-demo`); its
  banner is `https://HOST{path}`, printed immediately (no URL parsing needed).
- Root `server.py` / `seed.py` remain one-line entrypoints. `uv run server.py`
  runs the server **without** a tunnel — a dev/Inspector escape hatch only, not a
  documented deployment mode.

### Pure helpers (unit-tested in isolation)
- `parse_tunnel_url(line) -> str | None` — regex-extract a `*.trycloudflare.com`
  URL from a cloudflared log line.
- `build_connector_url(public_url, path) -> str` — join with exactly one slash;
  ensure `path` leads with `/`.
- `format_banner(connector_url) -> str` — the boxed "paste this into Claude"
  banner.
- `wait_for_port(host, port, timeout=10.0, interval=0.1) -> bool` — TCP-connect
  poll; tested against a real ephemeral listening socket.

### Glue (tested with injected fakes — no real processes)
- `require_cloudflared(which=shutil.which) -> str` — return the resolved path, or
  raise `SystemExit(2)` with an install hint. Called first thing in `serve`.
- `_spawn_cloudflared(port, *, named, tunnel_name) -> subprocess.Popen` — builds
  argv (`tunnel --url http://localhost:PORT` quick, or
  `tunnel run --url ... NAME` named), merges stdout/stderr, text+line-buffered,
  `start_new_session=True` (POSIX) for group teardown.
- `_run_server(host, port, path, stateless) -> None` — blocking server run.
- `announce_tunnel(proc, path, *, out=print, parse=parse_tunnel_url, timeout)
  -> str | None` — reads `proc.stdout` lines synchronously, echoing each; on the
  first URL hit prints the banner and returns the connector URL. The critical,
  deterministic seam. (cloudflared assigns the quick-tunnel URL independently of
  upstream health, so this runs before the blocking server starts.)
- `serve(*, named, tunnel_name, host, port, path, stateless,
  require=require_cloudflared, spawn_tunnel=_spawn_cloudflared,
  run_server=_run_server, wait_for_port=wait_for_port, out=print)`:
  1. `require()` — abort with install hint + non-zero exit if `cloudflared`
     missing (server not started).
  2. `wait_for_port`; `proc = spawn_tunnel(...)`; `announce_tunnel(...)` (named
     mode prints its banner immediately instead); start a daemon thread to keep
     draining `proc.stdout`; `try: run_server(...)` `finally:` SIGTERM the
     process group, `proc.wait(grace)` then kill.
  3. `KeyboardInterrupt` around `run_server` → clean teardown, no traceback.

Windows is not targeted by the launcher (matches the brew/cloudflared
instructions); POSIX process-group teardown only.

## Test suite (TDD-first)

```
tests/
  conftest.py
  unit/
    test_seed.py
    test_queries.py
    test_validation.py
    test_cli.py
    test_ui_assembly.py
  integration/
    test_tools.py
    test_app_resource.py
```

**Fixtures (`conftest.py`)**
- `seeded_db` (session): temp dir → set `MCP_DB_PATH` → `seed.main()` once
  (full ~24-month seed; <1s). Yields the path.
- `client` (function, async): `async with Client(mcp) as c: yield c` —
  fastmcp in-memory transport, no network. Relies on lazy DB access + the
  `seeded_db` env.

**Unit**
- `test_seed.py` — same seed ⇒ byte-identical DB; schema/index presence; row
  counts in expected ranges; `_seasonal`/`_weekday_factor`/`_month_index` math;
  prices land in category bands; re-run drops+rebuilds.
- `test_queries.py` — against `seeded_db`: every query's column shape; region
  filter narrows; all four `list_orders` sorts ordered correctly; product filter
  keeps only matching orders; `get_sales_summary` deltas + `_prev_period` window
  math; AOV zero-order guard; empty date range returns empty/zeros.
- `test_validation.py` — `_valid_date` rejects junk; `_resolve_range` fills
  bounds + rejects `df>dt`; `_valid_region` maps `""/All/all/None`→`None`,
  rejects unknown, accepts known.
- `test_cli.py` — `parse_tunnel_url` (hit/miss/multiple); `build_connector_url`
  (slash normalisation); `format_banner` contains the URL; `wait_for_port` true
  on a real listening socket, false on timeout; `announce_tunnel` with a fake
  proc emitting noise+URL → banner + return value; `require_cloudflared` returns
  the path when present and raises `SystemExit` with a hint when absent; `serve`
  aborts (non-zero) and never spawns/serves when `cloudflared` is missing;
  `serve` quick-tunnel teardown terminates the fake proc in `finally`; `serve`
  named-mode banner uses `https://HOST{path}`; `KeyboardInterrupt` path tears
  down cleanly.
- `test_ui_assembly.py` — `build_dashboard_html`: no leftover `/*__…__*/`
  markers; embeds `window.__CONFIG__`/`window.__INITIAL__`; `_ui_version`
  changes when any asset's bytes change (monkeypatch `UI_DIR`) and is stable
  otherwise.

**Integration (in-memory `Client(mcp)`, runs without a server)**
- `test_tools.py` — `list_tools()` == the 8 expected; each data tool returns
  valid structured JSON; region filter changes results; `get_dashboard_data`
  bundles all six keys; `open_sales_dashboard` returns applied filters + data.
- `test_app_resource.py` — `ui://` resource listed; `mimeType ==
  text/html;profile=mcp-app`; `open_sales_dashboard` `_meta.ui.resourceUri`
  equals the content-versioned `DASHBOARD_URI`; read HTML has no leftover
  markers.

Coverage gate **≥90%** on `sales_dashboard`. JS is static; its only
Python-observable contract (marker substitution + hash-busting) is covered by
`test_ui_assembly`.

## Docs

- **README** (OSS quickstart):
  1. Title + one-line pitch + screenshot.
  2. Badges: MIT license, Python 3.11+ (static).
  3. **60-second quickstart:** install `cloudflared` (hard prerequisite) →
     `uv sync` → `uv run mcp-apps seed` → `uv run mcp-apps serve` → paste the
     printed HTTPS URL into Claude → "open the sales dashboard." (`serve` always
     opens the tunnel; it stops with an install hint if `cloudflared` is absent.)
  4. Add it to Claude (connector + reconnect-after-restart note).
  5. Use it (prompts + live clicks).
  6. How it works (arch diagram).
  7. Customize (the `config.py` block).
  8. Develop & test (`uv run pytest`, `ruff`, `mypy`; coverage; note
     `uv run server.py` for a bare local server + MCP Inspector).
  9. Troubleshooting table (carry forward existing entries; add a public-exposure
     / no-auth caveat).
  10. **What we learned — SEP-1865 gotchas** (the hard-won list; the showcase).
  11. Project layout. 12. Pinned versions. 13. Footer: *Built by dac.digital · MIT.*
- **LICENSE** — MIT, © 2026 dac.digital.
- **DEMO.md** — CLI commands; `example.com` placeholder; no personal refs.
- **dashboard.html** — one small muted footer line ("Sales Dashboard · built by
  dac.digital") + minimal CSS.

## Out of scope (explicit)

Endpoint auth (caveat-documented only) · JS test toolchain · Docker · the
stateful-session reconnect-after-restart constraint (claude.ai-side; documented).

## Acceptance criteria

- `uv sync` installs (incl. dev group) on Python 3.11–3.13.
- `uv run mcp-apps seed` builds the DB deterministically.
- `uv run mcp-apps serve` brings up server + tunnel and prints the connector
  URL; Ctrl-C kills both with no orphaned `cloudflared` and no traceback.
- `serve` exits non-zero with an install hint when `cloudflared` is missing,
  without starting the server.
- `uv run pytest` is green with coverage ≥90% and needs no live server.
- `uv run ruff check .` and `uv run mypy src` are clean.
- A newcomer can follow the README quickstart end to end.
- No client references anywhere; dac.digital credit present (LICENSE + footers).
- Old shell scripts + `smoke_client.py` removed; root `server.py`/`seed.py`
  still run.

## Open questions

1. dac.digital footer links to `https://dac.digital`? (assumed yes)
