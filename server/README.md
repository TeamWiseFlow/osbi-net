> **Current runtime (2026-11-25):** `osbi_server` is retired. The active server is
> `server/wiseflow_server/`, using `material-extract/v4` and channel/schema/seeds/node
> key configuration from `OSBI_CONFIG_FILE` (or `OSBI_CONFIG_DIR/runtime.yaml`).
> See [required v4 link roles and selection](../docs/link-selection.md).
> Model waits default to 300 seconds. `WISEFLOW_LLM_TIMEOUT` overrides
> `OSBI_MODEL_TIMEOUT_SECONDS`, which overrides `server.models.timeoutSeconds`.
> See [current timeout configuration](../docs/supabase-v4-deployment.md).
> Current graph reads support `GET /v1/ontology/graph?libraryId=...&knownRevision=...`.
> Full views include `revision`; a matching revision returns only
> `{"notModified":true,"revision":"..."}` after normal authentication, without
> graph collection or receipt loading. Store writes, provenance merges, graph
> supersession, seed loads, receipt completion and server restarts invalidate
> revisions. The requested node limit is part of the revision. A concurrent
> mutation leaves the returned full view's revision blank so it is checked again.
> This supports the client's saved dashboard views; changed views are replaced
> in full. See [dashboard caching](../client/README.md#dashboard-pages).
> Query reads also reuse prepared entries, normalized snapshots and graph indexes
> per service and library revision, with concurrent preparation shared. At most
> eight libraries and eight channel snapshots per library are retained, alongside
> each library-wide snapshot. Channel evidence normalization stays separate from
> the library-wide graph. Authentication and source-scope filtering still run on
> each request. Entity/path queries reuse URI, alias, name, class and adjacency
> indexes and include schema labels, allowing updated clients to skip `/stats`.
> Evidence filtering, sorting and cursor paging remain request-local; no query
> result or filtered-page cache is introduced. Cold reads and changed revisions
> still prepare complete read views. The cache is in memory and resets on restart.
> The remaining sections still describe the retired runtime; use the implementation
> and `server/config/example/runtime.yaml` for current configuration.

# OSBI Shared Server

Deploy this service independently of local clients. It owns original evidence,
ingestion jobs, relevance/extraction algorithms, channel schemas, authoritative
graphs, customer-key management and authenticated queries. It starts with the
policy/economy schemas and assigns the fixed generic schema to new channels.
Schema entity types and relationship predicates never expand automatically.

## Evidence Identity and Retention

Clients submit a versioned `materialHash`; the server verifies it against the
normalized material. Legacy clients may omit it. The hash excludes caller/request
IDs, source-page URLs and capture metadata, normalizes block/link IDs by position,
and includes title, original blocks, follow-up links/targets, focus and publication
metadata. Block/link order is significant. Shared processing also depends on the
authorized channel/schema set and effective model/prompt/extraction configuration.
Reuse never bypasses authentication or crosses net state directories.

Successful material requests return the saved result immediately; pending ones
attach to the existing work. Caller-local IDs are restored for each response.
The server separately hashes each ontology extraction in its channel/schema store.
Concurrent work awaiting the same extraction shares one completed graph; cancellation
or failure leaves another attempt possible. Valid empty extractions are cached too.

Each independent knowledge unit retains its original block, title/source metadata,
schema/extraction identity and graph reference. Source observations belong to that
unit and repeated observations of the same source are merged. Queries, schema
review and explicit reprocessing do not depend on retained requests or work rows.
SQLite owns metadata, unit originals and queues; Oxigraph owns the RDF graphs and
extraction provenance. Managed net/key permissions live in Supabase/PostgreSQL.

Request records retain ID mappings and provenance without another complete material
copy. In-flight work retains its full processing input. After success, its payload
is compacted to metadata and the result is kept for reuse. Unselected original
blocks are not kept for later server-side relevance reevaluation; a client must
provide that material again if it needs another first-stage decision.

Metadata maintenance runs at startup and every hour by default. Override individual
policy fields with a UTF-8 JSON file selected by `OSBI_RETENTION_FILE`, then restart:

```json
{
  "enabled": true,
  "interval_seconds": 3600,
  "request_days": 30,
  "succeeded_days": 30,
  "failed_days": 7,
  "orphan_days": 30,
  "max_requests": 50000,
  "max_completed_work": 10000,
  "max_dynamic_channels": 200,
  "batch_size": 200
}
```

All numeric settings must be positive integers. Automatic maintenance drains
eligible records in bounded batches, yielding between full batches; request
admission also reclaims terminal records under capacity pressure.
If capacity is occupied by active requests, new requests receive a retryable 429
instead of deleting recovery inputs. In-flight work and its schemas remain protected.
Retention and capacity limits make job IDs/result reuse finite: expired jobs return
404, and a later submission can be processed again using any retained block graphs.

Maintenance removes expired terminal requests/work, obsolete intents/reviews,
orphan source associations, old unused dynamic channels and unreferenced schema
revisions/stores. Active knowledge, its unique sources, current schemas and seed
channels are retained. A referenced historical schema survives even after a newer
revision is activated. Source observations are deduplicated independently of request
history; maintenance does not impose an age limit on active knowledge.
The orphan-schema grace period starts from its latest retained reference or
activation/replacement, allowing rollback after a long-lived schema is retired.

`/v1/status` reports the most recent maintenance counts. For an offline maintenance
pass or SQLite file compaction, stop the server first:

```bash
.venv/bin/osbi-server cleanup
.venv/bin/osbi-server compact-storage
```

In managed mode add the global `--net NET_ID` before either command. New databases
use incremental auto-vacuum; existing files can reuse deleted pages immediately,
and `compact-storage` rebuilds them to return free space and enable incremental
reclamation. Maintenance checkpoints the WAL without requiring another graph owner.

Before upgrading existing state, stop the service and take a
[consistent backup](../docs/running.md#verification-and-state-backup). Startup
migrates legacy active graphs and source observations into independent units before
compacting historical request/work inputs. A missing graph or unresolved schema
aborts migration instead of discarding its evidence. Upgrade clients and server
together; roll back by restoring a matching pre-upgrade snapshot rather than
running older code against compacted state.

## File Structure

```text
server/
├── wiseflow_server/                # Service, worker, graph queries and admin CLI
│   ├── constant.py                 # Startup settings and local prompt overrides
│   ├── runtime_config.py           # External channels, stores and node configuration
│   ├── llmuse.py                   # Default English selection instructions
│   ├── ontology.py                 # Default English extraction instructions
│   └── schemas/                    # Versioned server-owned domain schemas
└── deploy/
    ├── server.env.example          # Extraction model and processing settings
    ├── nginx.conf.example          # HTTPS reverse proxy
    └── osbi-server.service.example # Optional systemd service
```

`contracts/` at the repository root supplies common API models and utility code.
It is installed with the server and does not run as another service. Root
`pyproject.toml` and `requirements.lock` select/constrain dependencies for each
deployment role. Client installation and runtime helpers live in `client/scripts/`;
server deployment assets live in `server/deploy/`.

## Install on the Server Host

Use a separate checkout and Python environment on the server host. This release
uses one source repository with independent `server` and `client` dependency
extras. From the repository root:

```bash
python3 -m venv .venv
.venv/bin/pip install -c requirements.lock -e '.[server]'
```

Python 3.12+ is required. Server deployment needs no Node, browser assets, agent
framework, MCP host or client-only Python dependencies. Configure extraction
models using [the environment template](deploy/server.env.example), then start:

```bash
.venv/bin/osbi-server serve
```

The default internal listener is `127.0.0.1:8780`. Publish HTTPS using
[the reverse-proxy example](deploy/nginx.conf.example), and provision expiring
customer keys for remote clients. The optional
[systemd unit](deploy/osbi-server.service.example) illustrates persistent service
setup. Full model, key, TLS, processing-window, backup and schema-maintenance
commands are in [installation and operation](../docs/running.md).

## System Prompts

Built-in model instructions are generic English. No deployment's editorial
prompt, channel statement, target organization or territory is a built-in prompt.
The channel catalogue in `server/config/example/runtime.yaml` is illustrative;
configure real topics in the external runtime file. Schema labels and original
source text retain their own language and must not be translated merely because
instructions are English.

Create a UTF-8 JSON file outside the repository to replace any instruction
components below. Omitted keys retain defaults. Values may use any language.

| Key | Instruction component |
|---|---|
| `relevance` | Independent body-block and follow-up-link selection |
| `catalog` | Additional instructions for a links-only batch |
| `catalog_window` | Publication-window instructions for link discovery |
| `date_window` | Publication-window instructions for original body blocks |
| `selection_retry` | Corrective instructions after invalid selection output |
| `entities` | Schema-constrained entity extraction |
| `relations` | Evidence-backed relations among supplied entities |

```json
{
  "entities": "Extract only concrete, source-supported entities using exact labels from schema.classes. Preserve names in the source language. Return only a JSON object with an entities array; use an empty array when nothing qualifies."
}
```

```bash
export OSBI_CONFIG_FILE=/etc/osbi-net/runtime.yaml
export OSBI_PROMPTS_FILE=/etc/osbi-net/prompts.local.json
python -m wiseflow_server --host 127.0.0.1 --port 8078
```

`Settings.from_env()` reads and validates the file at startup. Unreadable files,
invalid JSON, unknown keys and blank/non-string values fail startup. Restart the
server after edits. `date_window` and `catalog_window` may use `{as_of}`, `{start}`
and `{end}`; other braces, including JSON examples, remain literal. Selection
combines the relevance instruction with the applicable catalog/window components;
the retry instruction precedes machine-generated validation details. Entity and
relation values replace the respective complete system instructions.

Programmatic callers may pass a validated override mapping as `Settings.prompts`.
Keep the JSON response contracts and evidence/schema constraints when customizing;
validation, publication-date gates and domain/range checks still apply. The retired
`info` and `routing` stages are not supported override keys in this runtime.

Effective instructions participate in selection-cache and ontology extraction
identities. Changing entity/relation instructions changes graph extraction identity;
changing only selection instructions does not invalidate an unchanged graph result.
Existing request IDs retain their original idempotent results. Prompt changes do
not rewrite historical results or automatically reprocess completed graph jobs.
Pending ontology jobs use the current server startup settings when processed. To
rebuild completed jobs explicitly, use the authenticated ontology batch controls
with `reprocess` enabled after restarting with the desired prompt file.

## Deployment Boundary

### Supabase-managed keys and independent nets

Production can use `OSBI_AUTH_MODE=supabase`, `OSBI_CONTROL_URL` and
`OSBI_CONTROL_KEY` to authenticate through the private `ops` control plane.
The service-role credential is server-only. Each request sends only the SHA-256
of the client Bearer key to `ops.osbi_authenticate`; no client key is cached and
there is no local-key fallback if the control plane is unavailable.

Maintain `ops.osbi_nets` and `ops.osbi_keys` in Supabase Studio. Install the administrator-reviewed
[control-plane SQL](deploy/ops-control.sql) on the Supabase database before
starting this authentication mode. The RPCs are restricted to `service_role`;
anonymous and ordinary authenticated roles cannot read credential tables.
Each key belongs to one immutable net. `schema_permissions=NULL` grants the schemas currently
enabled in that net; a list narrows access, and an empty list grants none.
Keys have a required expiry, revocation flag and RPM (zero means unlimited).
These credentials perform authorization only; they do not trigger billing or
participate in any external key synchronization.

The initial networks are `government` (policy/economy) and `general` (general).
The general family uses the bundled fixed generic schema. Automatic channel
creation stays inside that family; it does not publish new vocabulary or schema
families. New schema definitions still require deployment and explicit review.
All original evidence, jobs, deduplication and graphs live below
`<server-state>/nets/<net-id>/`, separately for each net. Model concurrency is
shared across nets within the single server process.

`/v1/identity` reports `netId` and permitted schema names. Existing API routes
resolve their net from the authenticated key; a caller cannot select a different
net through request parameters. Schema administration requires `--net` before
the subcommand in Supabase mode. Key CLI administration is disabled in that mode;
use Studio instead. Local-key mode remains available for standalone deployments
and isolated tests, with its own state and no automatic credential migration.

`/health`, `/healthz` and `/readyz` report process startup status and protocol
version only. They do not expose instance configuration or probe control-plane
availability; actual provider quality and credentials require a separate model
validation. Multi-net backups use the same stopped-server snapshot command and
include each network's SQLite database and graph stores.

Server and client processes use separate environments, credentials and state
directories. Default server state is `~/.osbi/server`, configurable through
`OSBI_SERVER_DATA`. Each client connects through HTTPS with a customer key; do not
share database files or browser profiles between machines. Same-channel evidence
is shared among authorized clients.

TopNews, Weeklyreport, personalized interests/boards, local coverage ledgers and
optional Jev decisions belong to the client backend or agent. The server provides
generic retrieval for those tasks. Read the
[original-content storage and responsibility notice](../README.md#content-storage-intellectual-property-and-responsibility)
before deployment: server state and backups contain source content.
