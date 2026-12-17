# Local Downstream Tasks

The client generates TopNews and Weeklyreport from shared-server evidence. The
server owns channel relevance, original-block retention, ontology and retrieval;
local report models, editorial rules, schedules, files and delivery run on the
client. UI walkthroughs are in the [English](../client/README.md#configure-reports)
and [Chinese](../client/README.zh-CN.md#配置报告任务) client manuals.

## Local Report Profiles

Each `reportProfiles` entry has an ID, name, delivery `targets`, and separate
`topnews`/`weeklyreport` tasks. Each task owns complete boards: stable ID, heading,
channels, query/locality filters, local rules and editorial settings. Copying a board
in Tasks creates an independent copy. Existing section references are expanded on
read and persisted as complete boards on the next configuration save; stable IDs
preserve coverage history. Legacy `sections`, including unused templates, are
retained for compatibility without live board links. Unused entries can be copied
from **Saved settings**. There is no client-created server channel or schema.

Example profile fragment:

```json
{
  "id": "research",
  "name": "Research",
  "targets": [],
  "topnews": {
    "enabled": true,
    "schedule": {"time": "08:40", "timezone": "Asia/Shanghai"},
    "boards": [{
      "id": "updates", "title": "Research updates", "channels": ["economy"],
      "query": {"text": "research"}, "localRules": {"keywords": ["service"]},
      "selector": "candidates", "topN": 3, "excludeZeroRelation": true
    }],
    "dryRun": true
  },
  "weeklyreport": {
    "enabled": true,
    "schedule": {"weekday": "monday", "time": "07:50", "timezone": "Asia/Shanghai"},
    "boards": [{
      "id": "updates", "title": "Research practice", "channels": ["economy"],
      "topicRules": {"focusKeywords": ["research"], "practiceKeywords": ["service"]},
      "selector": "evidence", "topN": 2
    }],
    "docxFilename": "Research weekly",
    "sendFile": true,
    "dryRun": true
  }
}
```

Configure the profile under Tasks or through `configure`. Replacing
`reportProfiles` replaces that entire array, so retain other profiles and stable
IDs. Target IDs are selected independently for each task. The example client
YAML is a reference, not an automatically loaded runtime file.

## Selection and Writing

TopNews uses per-board candidate pools, title/event deduplication, locality/
quality checks and publisher penalties, followed by local editing. Its **加油站**
label is **Do you Know** in English. Weeklyreport combines action-network breadth,
policy–action chains and economic fallback, with local cross-week coverage.
Each TopNews editor sees up to twice its board's output limit after filtering and
deduplication. It may return fewer items or an explicitly empty `<links></links>`;
invalid replies/model failures retain deterministic fallback. Per-board
`excludeZeroRelation` defaults true and can admit `zero_relation` articles when
false; other quality gates and the existing target-leader exception remain.
Board `purpose` reaches the editor as selection intent.

When `fromDate` is omitted or blank, each board independently tries one-, two-,
then three-day lookbacks ending at `toDate` (today when omitted). Widen only
while its filtered, deduplicated pool has fewer than twice the effective output
limit, including a run-level `topN` override. After the third window, use the
available candidates. Evidence uses inclusive calendar dates, not timestamps.
An explicit `fromDate` keeps its range fixed. Results and run logs expose
`boardWindows` with each board's actual range, `candidateCount` and `targetCount`.

TopNews coverage is durable in the local client database and shared across its
profiles/boards, with no server writes or cross-client exclusion. A successfully
saved daily TXT counts as reported even in dry-run mode or if delivery fails.
Candidate-only API/CLI/MCP selection does not record coverage, but filters existing
coverage. Canonical source URLs and merged duplicate URLs remain excluded without
expiry; article IDs and same-publication-day normalized titles/specific event names
also match. Filter before candidate limits and lookback counts. Import existing
`reports/topnews_graph_*.txt` files automatically; old files without publication
dates still supply URL history. History survives output deletion/overwrite and
publisher-penalty resets. Manual and scheduled TopNews generation is serialized
within the client daemon. Results expose `topnewsHistory.recordedCount` and
`importedCount`; the fact-slot send ledger remains separate.

Models write sections, analysis and digest. Source evidence and configured report
copy are not translated by changing dashboard language.

Fresh profiles contain no task boards and both tasks start disabled.
The client report model is configured in Tasks (`reportLlm`); it starts
disabled with an empty endpoint and model name. Deploy a model service separately
or use a remote HTTPS endpoint/key. Model failures fall back to deterministic
selection/formatting; no substantive focus produces an explicit empty report.
Model waits default to 300 seconds. Report editing, facts, weekly board writing
and combined analysis all honor `reportLlm.timeoutSeconds` without stage-specific
caps. `OSBI_MODEL_TIMEOUT_SECONDS` can override saved values; report-specific
`OSBI_REPORT_LLM_TIMEOUT_SECONDS` wins over it. Jev, vision, page budgets,
shared-server reads and CLI/MCP have corresponding environment overrides; see
[timeout configuration](../client/README.md#model-and-request-timeouts). Existing
explicit saved timeouts are preserved until changed or overridden.
Built-in model instructions are generic English. `OSBI_CLIENT_PROMPTS_FILE`
provides validated client-wide defaults; see the client manual for supported keys.
Task/board `prompt` values override the corresponding file or built-in prompts. Local
`nodeRules.topnewsShout`, `topnewsSuffix` and `weeklyIntro` configure output copy;
Weekly introduction wraps the finished digest using `{date}` and `{digest}`.
Weeklyreport writes board drafts first, then makes one combined call for relation
commentary, analysis and digest. Its task prompt replaces the built-in combined
prompt and must return `<relations>`, `<analysis>` and `<digest>` tags. Missing
outputs use deterministic fallbacks. The digest stays in the separate TXT/message
output and is excluded from Markdown and DOCX.

Weekly boards optionally carry `topicRules`: empty `focusKeywords`, `focusContexts`,
`practiceKeywords`, and `noiseKeywords` lists, `focusMatch: any|all`,
`noiseScope: title|all`, and `inheritSectionKeywords: false`. Configured topic,
context and practice groups must all pass on the assembled article. Board-level
hard exclusions remain; its include list is replaced unless inheritance is enabled.
TopNews does not consume weekly board rules. Normalized Latin matching respects word
boundaries. Topic score (title hits ×3, body hits ×1, context/practice hits ×2,
bounded recency) precedes locality and capped graph tie-breakers. Graphs enrich
only the chosen articles, so a sparse graph cannot eliminate a relevant article.
The `evidence` selector also works without topic settings or graph thresholds.
These are literal rules, not a semantic classifier; no customer vocabulary is shipped.

`boards[].format` defaults to `four-part`, with `prose` available. Known label/heading
drift is normalized before assembly. Writers may explicitly decline unsuitable
material. Aggregate relations, fallback analysis and digest are rebuilt from the
selected evidence of written boards; empty selection never falls back to unrelated
raw articles. Action-board coverage is recorded after report writing, excluding
writer-declined boards. `topicSelection` in the run result contains selected term
hits and rejection counts for configured boards.

## Manual and Scheduled Runs

Use Outputs for date windows and recent run logs. Leave the TopNews start date
blank for automatic widening or fill it in for a fixed window. Task-level manual
buttons use the default windows: automatic widening for TopNews, and seven days
before today→today for Weeklyreport. Enabled report schedules run in the local
backend's configured task timezone. Source capture schedules are independent:
collect evidence in advance and account for the server's ontology batch timing.

Dry-run generates files without sending. Turn it off only for intended delivery
to enabled targets: wechat-linux-container sends text; Awada and WeCom webhooks
send text/files. WeCom needs a group webhook URL and supports `msgType: text`
or `markdown`, optional comma-separated `mentioned` user IDs/`@all`, and weekly
DOCX attachments to the same group. Text is split by UTF-8 byte limits, with a
shared per-webhook 20-per-minute send budget in the backend. Saving settings
does not send a test message. Reports and ledgers
remain under `<client-state>/reports/`.

## DOCX Names and Delivery

Set `reportProfiles[].weeklyreport.docxFilename` through Tasks. It is a base name;
generation always appends `_{YYYYMMDD}.docx`, using the generation date. Unicode
and spaces are supported; path/control/reserved characters are rejected. Pasted
`.docx` is normalized away before suffixing. The default base is
`基层工作动态回顾与热点展望`, without an edition suffix. The former built-in
base is upgraded automatically; custom names are preserved. Same base/date replaces that file; use distinct bases
for profiles whose files must coexist.

This name is used for the saved DOCX, recent-file list, download and file delivery.
Markdown and digest TXT keep their previous filename rules. `sendFile` controls
file delivery, not DOCX creation. DOCX failure leaves Markdown/TXT and a diagnostic.
See [filename configuration](../client/README.md#weekly-docx-filename).

## Evidence, Scope and Optional Jev

`all` retrieves a channel's authorized shared contributions; `own` uses the current
node's sources. Explicit board scope overrides `board.query.sourceScope`, then
`queryDefaults.sourceScope`. The query-level field retains migrated legacy scope;
choosing a scope in the UI clears that extra override. Default scope and Jev remain
in Query settings and continue to apply to API queries. Local filters and optional Jev apply after retrieval and never
remove server facts. Jev is disabled by default; low confidence or provider failure
keeps the evidence. It has its own local endpoint/key/model, separate from server
extraction credentials. There is no pre-submission Jev stage in the current UI.

For local agent preparation, CLI/MCP evidence and selection tools remain available:

```bash
.venv/bin/osbi-client channels
.venv/bin/osbi-client query economy ENTITY_NAME
printf '%s' '{"profile":"research","board":"updates","fromDate":"2026-11-01","toDate":"2026-11-07"}' \
  | .venv/bin/osbi-client topnews-select economy
```

Original evidence retains source metadata. Continue generic evidence pagination
until its cursor is empty, even if one page has no items. Keep coverage histories
local; use the existing weekly-history/backfill tools only with the intended
profile, channel and report dates. Backfill previews by default, and `--apply`
records history. Read the [content-storage notice](../README.md#content-storage-intellectual-property-and-responsibility)
when choosing model endpoints and handling original evidence.
