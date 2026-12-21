---
name: osbi-manage
description: Configure OSBI connections, acquisition sources, browser workflows, local models and scheduled reports from user requests through MCP or CLI; monitor runs and resolve waiting tasks.
---

# OSBI Management

Translate the user's request into local configuration through MCP `settings` and
`configure(update)`. The user need not open the dashboard or edit a file. The
persistent backend owns acquisition, schedules and reports independently of the
agent session. Use `osbi-query` for evidence retrieval and agent-written reports.

## Connect and update settings

MCP tools use `OSBI_CLIENT_DATA` (default `~/.osbi/client`) and `OSBI_CLIENT_URL`
(default `http://127.0.0.1:8781`). These identify the local backend, while
`serverUrl` identifies the shared server. Match both local variables to the
running instance; a different data directory has a different local token.
MCP does not start a daemon. If it is unavailable, report the connection problem;
start or install it when that is part of the user's request. Tarball installations
use `systemctl --user start|stop|restart|status osbi-client.service`; the CLI and
MCP executables are `~/osbi-client/current/.venv/bin/osbi-client` and
`~/osbi-client/current/.venv/bin/osbi-mcp` (adjust for a custom program root).
Source installation from checkout root uses `bash client/scripts/install.sh --agent dsh`;
source startup uses `bash client/scripts/run.sh`. Other agent hosts use the same
MCP/CLI backend.

CLI equivalents (global options precede the command):

```bash
osbi-client config
osbi-client channels
osbi-client configure < requested-update.json
osbi-client --data ~/.osbi/client-demo --url http://127.0.0.1:8782 config
```

CLI `configure` reads a JSON object from stdin; pass secret input through stdin
or a protected local file, without embedding it in command arguments or reports.
`client/config/example/client.yaml` is an example, not an automatically loaded
runtime file. Saved settings reside in `<client-state>/client.db`; use the API
instead of editing SQLite during normal configuration.

Read `settings` first, resolve the requested source/profile/section by stable ID,
and send only writable fields needed for the change. Configuration is strict:
use JSON booleans/numbers/arrays, exact field names and declared enum values.
Read back saved settings and describe the result. Saving does not start a manual
run or send a test message, but enabled schedules can run when due. Do not add
capture, model calls, connection probes or delivery tests unless they are part
of the request. A requested real run can itself query models or send messages
according to its configuration.

**Patch semantics matter:**

- `sources` and `reportProfiles` replace their entire arrays. Read, edit the
  selected item, and send the complete preserved array; omission removes items.
  Nested `sections`, `boards`, `targets`, `accounts`, `channels` and `targetIds`
  are also lists, not updates keyed by ID. Deleting a section/target requires
  updating its task references in the same patch.
- `jev`, `vision`, `reportLlm`, `captureCache`, `submissionCache` and
  `domainConcurrency` merge one object level. Their nested maps, such as `domains`
  and `domainTtlSeconds`, replace the whole map if supplied.
- `nodeRules` and `queryDefaults` replace their whole objects; merge current
  values yourself to preserve customizations. Omitted members reset to defaults.
- Never echo a whole `settings` response into `configure`. Remove read-only
  `revision`, `sourceNextRuns`, root/model `keyConfigured` and `keySuffix`.
  `sourceNextRuns` contains Unix timestamps of saved source schedules, not inputs.
- Omit an unchanged `serverKey` or model `apiKey`; an explicit empty string
  clears it. Target `token`/`webhookUrl` behave differently: omitted or blank
  values preserve the stored secret for the same profile/target IDs. Target
  readback markers are not credentials. Keep stable IDs to retain those secrets
  and private report history. To remove a target secret, remove/recreate the
  target as intended rather than treating blank as a clear operation.

## Shared connection, acquisition and caches

Defaults below are model defaults; keep saved values unless changing them.

| Field | Meaning and allowed values |
| --- | --- |
| `serverUrl` | Shared OSBI API base, without credentials/query/fragment. Remote requires HTTPS; HTTP is allowed on loopback. Required to start acquisition, including sources with no contribution channels. |
| `serverKey` | Write-only node Bearer key supplied by the server operator. It determines identity and authorized network/channels; it is not an LLM key. |
| `serverCA` | Local path to a PEM CA bundle for the shared server. Empty uses system trust. |
| `maxUrls` | Maximum visited URLs per source run, including followed links; 1–200, default 20. Not a global daily quota. |
| `browserConcurrency` | Derived, read-only page capacity: max(6, distinct sources[].profile IDs), including idle configured profiles. Several sources sharing an ID count once. Legacy saved values are normalized and do not override this formula. Domain limits can reduce actual concurrency. |
| `domainConcurrency.defaultConcurrency` | Concurrent pages per normalized base domain across all profiles, 1–100, default 1. |
| `domainConcurrency.domains` | Domain-to-limit overrides, e.g. `{"gov.cn":3,"mp.weixin.qq.com":2}`. Keys normalize to base domains; the WeChat article domain is separate from `qq.com`. Preserve other overrides. |
| `timeoutSeconds` | Shared-server/RSS HTTP request timeout, 10–300 seconds, default 300. Browser and model operations have their own timeout rules. |
| `headless` | Legacy input, normalized to true. New profile rounds start headless; verification automatically uses the same profile visibly in serial mode. |
| `submissionConcurrency` | Concurrent client submissions, 1–32, default 4; independent of browser page capacity. |
| `maxPendingSubmissions` | Pause new page admission at this pending submission count, 1–2000, default 100. |
| `humanPromptTimeoutSeconds` | Manual prompt deadline, 60–1800 seconds, default 1800. Legacy larger values are capped at 1800. Heartbeats and resume never extend the deadline. |
| `partialCaptureGraceSeconds` | Headless partial-page grace, 0–3600 seconds, default 300; recheck the existing page before recording CAPTURE_PARTIAL failure; this does not request manual handling. |
| `humanCheckIntervalSeconds` | Automatic DOM-only verification checks, 10–3600 seconds, default 60. Explicit manual workflow steps require user confirmation. |
| `forbiddenDomains` | Unique nonempty URL substrings blocking discovered/followed URLs, including domain/path fragments. Explicit seed URLs are exempt; this is not an access-control list. |
| `captureCache.defaultTtlSeconds` | Local page reuse lifetime, 0–31536000 seconds, default 21600 (6 h); zero prevents reuse. |
| `captureCache.domainTtlSeconds` | Hostname-to-TTL overrides with the same bounds; exact hosts/subdomains match and the longest match wins. No ports, paths or wildcard prefixes. |
| `captureCache.maxEntries` / `maxBytes` | Capture-cache limits: 1–100000 entries (default 1000), 1–2147483648 bytes (default 134217728). |
| `submissionCache.ttlSeconds` | Reuse lifetime for prior server submission outcomes; 0–31536000 seconds, default 604800 (7 d). Separate from page reuse. |
| `submissionCache.maxEntries` | Submission-cache entry limit, 1–100000, default 10000. |
| `submissionCache.historyDays` | Local submission history retention, 1–3650 days, default 30. Does not set shared-server retention. |
| `queryDefaults.sourceScope` | Default report evidence scope: `all` (default) reads authorized shared contributions; `own` restricts to the authenticated node's contributions. |

Complex table/metadata parsing limits fail the page with `CAPTURE_UNSUPPORTED`;
exhausted partial-page grace fails it with `CAPTURE_PARTIAL`. Both emit a failure
notification and allow other pages to continue. They never request human
verification or restart a profile. Reserve manual prompts for real login or
verification gates and explicit workflow steps. Affected pages are not submitted.
`CAPTURE_UNSUPPORTED` also creates a local failure record under the capture
cache's scope, TTL and capacity limits. Later runs skip the page without another
warning and retain its failed status. Restarting preserves this record; expiry,
explicit refresh or extractor changes permit a new attempt. Partial-load,
network and verification failures do not create this record.
Failed-run completion notifications summarize the outcome; the detailed reason
remains in the run's error and the event's `details.error`.

Each profile owns a headless automatic queue and a separate manual FIFO.
Defer verification pages and explicit manual workflows without stopping the
profile's other automatic pages or captured submissions. After automatic pages
and link-discovery responses drain, switch the same profile to a visible browser
and process manual items one at a time. Keep that profile headed until its FIFO
finishes; other profiles continue independently. New automatic work waits for
the next headless phase. Do not open a second instance of the same profile.

Normal source work retains its original three-hour deadline. Deferred manual
work is independent. Its at-most-30-minute clock starts on the first actual
prompt, never while queued; heartbeats and resume do not renew it. A manual
expiry retires only that profile's current manual batch and stops its headed
browser, preserving automatic work, submissions and other profiles. Later
manual requests can enter a fresh batch. Use pageId/promptId to target one
manual item; cancelling a source without those IDs still cancels its entire run.
Unknown interactions require explicit confirmation before replay. Active legacy
runs are interrupted on first page-queue upgrade; cancel and restart them.


## Sources and workflows

Each `sources[]` item describes one acquisition job template, not a report.

| Field | Meaning and allowed values |
| --- | --- |
| `id` | Unique stable ID, starts with a letter, then letters/digits/`_`/`-`, at most 64 characters. Used by `start_source` and schedules. |
| `url` | HTTP(S) starting page/feed; for `mp`, use a sentinel such as `https://mp.weixin.qq.com/`. |
| `kind` | `web` (default): browser page/workflow; `rss`: feed discovery followed by article capture; `mp`: local WeChat catalog discovery followed by browser article capture. |
| `enabled` | Default true. Controls automatic scheduling; the manual start endpoint can still run a disabled source. |
| `intervalMinutes` | Repeating interval, 0–525600, default 0. Used only when daily times are empty; zero with empty times means manual only. |
| `schedule.times` | Up to 48 unique 24-hour `HH:MM` daily capture slots, e.g. `["08:00","12:30","18:00"]`. Nonempty times take priority over the interval. Empty `[]` disables daily slots. |
| `schedule.timezone` | IANA zone for daily capture times, default `Asia/Shanghai`. Independent of report schedules. |
| `profile` | Persistent browser profile/session ID, default `default`; controls login/cookie continuity. Unrelated to a report profile ID. |
| `channels` | Up to 8 unique global server channel IDs. Multiple channels create separate submissions; `[]` means acquisition only. Discover channels before choosing IDs. |
| `accounts` | `mp` only: required, nonempty whitelist of exact account display names, unique after trimming, at most 100 names. Invalid for other kinds. |
| `steps` | Up to 40 typed browser steps for a web workflow. `mp` forbids them; RSS is a feed workflow rather than a programmable web workflow. |

For an existing source requested to run at three daily times, edit its `schedule`
in the current `sources` array and preserve all other sources. Return the new
`sourceNextRuns` value after saving. Missed daily slots coalesce into one catch-up
run; an active run prevents another run for that source. Disabling/removing a
source stops future scheduling but does not cancel an existing run.

Workflow steps start from the source page. Each has `action` and the relevant
parameters; these are stored step fields, not arbitrary browser API parameters:

| Action | Parameters and behavior |
| --- | --- |
| `navigate` | `url`: HTTP(S) destination. |
| `click` | `selector` (CSS) or current snapshot `ref`. |
| `fill` / `select` | `selector` or `ref`, plus `text` for input or selection value. |
| `wait` | `selector` to await an element, or `ms` (0–30000, default 1000). |
| `scroll` | `amount`, -3000–3000 pixels, default 500. |
| `switch` | `index`, tab index 0–20, default 0. |
| `capture` | Capture the current result page and end the navigation sequence. Do not reopen its URL and lose interactive state. |
| `wait_for_user` | Pause; `text` explains the interaction required. |

`frame` is an optional frame selector forwarded with interaction steps. Prefer
stable CSS selectors for saved workflows; snapshot refs are session-specific.

An `mp` source needs a separately deployed, logged-in `wechat-linux-container`
and access to its database/key files. In the backend environment,
`WECHAT_LINUX_CONTAINER_CONTAINER` selects the Docker name (default
`wechat-linux-container`). Standard deployments only need the container started
and WeChat logged in: the client automatically scans all account directories in
`/home/wechat/Documents/xwechat_files` and the legacy
`/home/wechat/.local/share/weixin/data`, selecting the newest message directory
among accounts with `db_storage/message/biz_message_0.db`. It does not require a
`wxid_` prefix. `WECHAT_LINUX_CONTAINER_WX_USER_DIR` optionally overrides discovery
for a nonstandard layout or a specific account; its value is the container path
above `db_storage`. Unset/empty enables discovery; remove stale overrides rather
than asking users to configure account paths for normal deployments.
`WECHAT_LINUX_CONTAINER_KEYS_FILE` overrides the key JSON path inside the container
(default `/home/wechat/.xwechat/wechat_keys.json`).
These are environment variables, not `configure` fields. `OSBI_MP_WINDOW_HOURS`
can set a positive integer catalog lookback; otherwise it is at least 24 h
(interval-based lookback includes a 2 h overlap). Catalog reuse is fixed at
15 minutes, separate from article capture TTLs. A missing whitelist account is a
warning; discovery emits only whitelisted article catalogs, not arbitrary chats.

## Local model settings

These credentials are independent of `serverKey` and each other. Do not reuse a
server key as a model key. Endpoints permit HTTPS remotely and HTTP on loopback,
without embedded credentials/query/fragment. Enabling a remote model requires
its own `apiKey`. Explain what content goes to an endpoint when configuring it.

| Object / field | Meaning and default |
| --- | --- |
| `jev.enabled` | Optional local post-query evidence decision service, default false. It does not gate submission or change the shared graph. |
| `jev.baseUrl` / `apiKey` / `model` | Decision endpoint, write-only provider key, model ID. Defaults: `https://api.typesafe.ai/v1`, empty key, `jev-latest`. |
| `jev.postQuery` | Enables decisions after retrieval when the service is enabled, default true. |
| `jev.discardConfidence` | Minimum confidence for a discard decision, 0–1, default 0.8; low confidence or unavailable decisions keep material. |
| `jev.timeoutSeconds` | Decision request timeout, 1–600 seconds, default 300. |
| `vision.enabled` | Body-image text recognition, default false. Sends image URLs to the configured vision model service. |
| `vision.baseUrl` / `apiKey` | OpenAI-compatible vision endpoint and write-only key; both start empty. Supply an endpoint before enabling recognition. |
| `vision.model` | Primary model, initially empty; required when enabled. |
| `vision.fallbackModel` / `extraModel` | Second/third models after failures; both initially empty. Empty disables that fallback. Invalid images stop the chain. |
| `vision.concurrency` / `timeoutSeconds` | Concurrent recognitions 1–6 (default 3); per-model timeout including retries, 10–600 seconds (default 300). |
| `reportLlm.enabled` | Report editor/writer model, default false. Independent of the agent host's model. Disabled/unavailable models use deterministic fallbacks. |
| `reportLlm.baseUrl` / `apiKey` / `model` | OpenAI-compatible report endpoint, write-only key, model ID. All initially empty; endpoint and model are required when enabled. Deploy the model service separately. |
| `reportLlm.timeoutSeconds` | Report request timeout, 10–600 seconds, default 300; configured on Tasks. Evidence and report prompts go to this endpoint. |

Model/request defaults are 300 seconds. `OSBI_MODEL_TIMEOUT_SECONDS` in the process
environment overrides saved waits for report models, Jev, vision, shared-server
reads and CLI/MCP local API calls. Component overrides take precedence:
`OSBI_REPORT_LLM_TIMEOUT_SECONDS`, `OSBI_JEV_TIMEOUT_SECONDS`,
`OSBI_VISION_TIMEOUT_SECONDS`, `OSBI_VISION_PAGE_TIMEOUT_SECONDS`,
`OSBI_SERVER_READ_TIMEOUT_SECONDS`, `OSBI_SELECTION_READ_TIMEOUT_SECONDS`, and
`OSBI_LOCAL_API_TIMEOUT_SECONDS`. The selection-read override wins over the
server-read override. The page budget applies only when explicitly set and is
independent of model waits; otherwise queued images and fallback models can
complete their bounded attempts. Values
must be positive finite seconds; blank values are ignored and invalid nonblank
values rejected. Overrides do not rewrite saved settings. The Server uses
`WISEFLOW_LLM_TIMEOUT` ahead of the common variable. Set CLI/MCP variables in that
process too; a shell export does not update an already-running systemd service.
Report stages no longer supply their own shorter timeout overrides.

## Report profiles and independent task boards

`reportProfiles[]` stores client-local interests. Each profile has a stable `id`,
display `name`, `targets`, `topnews` and `weeklyreport`. Each task owns complete
boards with `id`, `title`, `channels`, `query` and `localRules`. Profile, board and
target IDs use letters/digits/`_`/`-`, start with an alphanumeric and are at most
64 characters. Limits: 30 profiles, 10 targets per profile, 20 boards/target
references per task. Board IDs and titles must each be unique within their task;
the same ID may appear independently in both tasks.

Fresh profiles have no boards and both tasks start disabled. The Tasks page contains
the report model editor, independent board editors, schedules and delivery. Default source
scope and Jev stay in Query settings and apply to API queries too. Copying a board
is a one-time copy, not a live reference. Legacy `sections` plus `boards[].section`
inputs are accepted and materialized into full boards while retaining IDs, effective
rules, task prompts/schedules/targets and archived unused sections. Read config
before editing; returned boards are canonical and must be edited directly.
`sections` is legacy archive data and no longer controls existing boards.

| Board field (`topnews.boards[]` / `weeklyreport.boards[]`) | Meaning |
| --- | --- |
| `id` / `title` | Stable history/reference ID and output heading, unique within each task. |
| `channels` | 1–8 unique existing server channels merged for backend-generated reports. |
| `query.text` | Literal case-insensitive substring in evidence title/body, at most 1000 characters; not a semantic relevance prompt. Empty adds no text filter. |
| `query.entityUris` | Up to 500 graph entity URIs; keeps evidence involving any listed entity. Use discovered URIs, not `article:` item references. |
| `query.contentTypes` | Up to 20 content-type labels returned by evidence, matching any listed label. Empty accepts all; these are not ontology classes. |
| `query.territoryPreference` | Up to 20 territory names matched against evidence entities; default empty. |
| `query.territoryMode` | `prefer` (default) ranks territorial matches higher; `only` requires a match when preferences are nonempty. |
| `query.sourceScope` | `inherit` (default), `all` or `own`. Inherit uses the global query default. |
| `localRules.keywords` | Local article title/body include terms; any match passes, empty allows all. Up to 50. Applied after retrieval across all returned article blocks, with Unicode normalization and Latin word boundaries. Weekly board topic rules may replace this include list. |
| `localRules.excludeKeywords` | Local title/body exclusion substrings; any match discards. Up to 50. |
| `localRules.leaderBoost` / `localityPenalty` | Enable leader priority / nonlocal-leader penalty in local report ranking, each default true. Do not change shared graph admission. |
| `localRules.jev` | `inherit` (default), `on` or `off` for optional local filtering. `off` bypasses it; `on` still requires global `jev.enabled` and `postQuery`. |

| Task field (`topnews` / `weeklyreport`) | Meaning |
| --- | --- |
| `enabled` | Automatic generation switch, default false. Enabled tasks require at least one board. Manual report endpoints can still run a disabled task with configured boards. |
| `schedule.time` | One `HH:MM` generation time; not source capture times. Default profiles use TopNews `08:40`, Weeklyreport `07:50`. |
| `schedule.weekday` | Lowercase `monday`…`sunday`, or null for daily. Default Weeklyreport is Monday; TopNews is daily. |
| `schedule.timezone` | IANA zone, default `Asia/Shanghai`. Collect sources early enough for server batch processing before generation. |
| `boards` | Ordered complete task-local boards. Order defines report section order. |
| `boards[].id` | Stable task-local board ID; legacy `section` inputs are accepted only with a matching archived section. |
| `boards[].selector` | `candidates`: TopNews editorial pool; `action`: weekly action networks; `policy`: policy/action chains; `evidence`: generic originals. Default `candidates`. Specialized selectors depend on available schema data. |
| `boards[].topN` | Requested maximum items, 1–20, default 3. Full TopNews gives its editor up to twice this count; a valid empty selection stays empty. |
| `boards[].excludeZeroRelation` | Full TopNews generation only: exclude articles marked `zero_relation`, default true. False admits them while retaining other quality filters and the existing target-leader exception. |
| `boards[].minEdges` | Minimum supporting relations for action-network candidates, 1–100, default 4; not an evidence-page limit. |
| `boards[].purpose` | Local TopNews editor/weekly writer intent and optional Jev intent, at most 4000 characters. Does not become shared-server relevance or automatic topical filtering. |
| `boards[].prompt` | Board-level writer/editor prompt override, at most 8000 characters. |
| `boards[].sourceScope` | `inherit` (default), `all` or `own`. Resolution: explicit board scope → board query scope → `queryDefaults.sourceScope`. The UI clears the query override when scope changes. |
| `boards[].topicRules` | Weekly-only article rules; all word lists start empty. `focusKeywords` requires any/all terms (`focusMatch`); `focusContexts` and `practiceKeywords` each require one match when configured. `noiseKeywords` hard-excludes title matches by default, or title/body with `noiseScope: all`. Each list allows 50 terms of 1–120 characters. Topic score precedes graph/locality tie-breakers and supports sparse graphs. |
| `boards[].topicRules.inheritSectionKeywords` | Default false: an active weekly topic rule replaces this board's include keywords; true requires both. Its exclusions remain active. TopNews is unchanged. |
| `boards[].format` | Weekly writing format: `four-part` (default) or `prose`. Known field labels stay Normal paragraphs; topic titles are Heading 3. Custom prompts remain full overrides. |
| `prompt` | Task-level prompt override, at most 12000 characters. TopNews uses it for the Do you Know fact editor; Weeklyreport uses it for one combined relations/analysis/digest call after board drafts, requiring `<relations>`, `<analysis>`, `<digest>` tags. Empty keeps the built-in prompt. |
| `targetIds` | IDs of profile-level targets used by this task. Empty means no delivery destinations. |
| `dryRun` | Default true: generate/save without sending. False permits delivery to the task's enabled targets when a report runs. |
| `sendFile` | Weeklyreport-only behavior, default true: also deliver DOCX when sending is enabled. Does not control DOCX creation; TopNews ignores it. |
| `docxFilename` | Weeklyreport DOCX base, 1–120 characters and at most 240 UTF-8 bytes. Generation appends `_YYYYMMDD.docx` using the generation date; pasted `.docx` is stripped. No paths/control/reserved characters. TopNews ignores it. |

Same DOCX base/date overwrite the same file; use distinct bases for profiles
whose files must coexist. Markdown and introduction TXT keep their existing
naming rules. The digest is excluded from Markdown and DOCX, and remains in
TXT/messages. The default DOCX base omits the former edition suffix; the former
built-in name upgrades automatically while custom names remain. A DOCX failure can leave usable Markdown/TXT. Outputs, publisher
penalties and report ledgers live in `<client-state>/reports/`; selection/coverage
history also uses the local database. Dry-run still updates local artifacts and
ledgers; it is a delivery switch, not a side-effect-free preview.

Use the full weekly generator for topic rules. Query-time lightweight selection
helpers do not execute the full report pipeline. Topic rules are literal matching,
so use context/practice groups for extra conditions. Aggregate analysis/digest use
only selected evidence from written boards; writer-declined boards are not recorded
in coverage. No substantive focus yields an explicit empty report, never an unrelated
material overview. Run results include `topicSelection` term hits and rejection counts.

For “only our contributions, three items at 09:00, weekly Word name Research”,
edit the intended profile's board `sourceScope`/`topN`, task `schedule.time`, and
`weeklyreport.docxFilename` in the preserved full array. Use the global scope
only when all inheriting profiles should change. Set `query.text`/`keywords`
for literal filters; put semantic requirements in `purpose`/`prompt` and assess
evidence. See `osbi-query` for limitations of lightweight selection tools.

## Node wording and locality rules

`nodeRules` affects local wording/ranking. Node name and jurisdiction fields start
empty; configure the actual jurisdiction and section territories when needed. These do not change node identity, channels or schemas.

| Field | Meaning |
| --- | --- |
| `nodeName` | Full node/jurisdiction display name used in writing. |
| `city` / `district` / `street` | Report jurisdiction names; city/district also configure local leader recognition. |
| `leaderBoost` / `localityPenalty` | Node-wide leader score boost / non-target leader penalty switches, both default true. Section switches can suppress their use. |
| `genericEntityNames` | Replace generic-name set excluded from meaningful entity scoring; empty retains built-in rules. |
| `localityScore` | Replace locality score map; empty retains built-in rules. Tier keys: `target`, `shanghai` (city tier), `other_district`, `other_province`, `national`, `unknown`, with integer scores. Supply the whole intended map. |
| `relationHints` | Territory clues for local policy/action relation scoring; empty uses configured city/district/street, with no preset territory. |
| `leaderOverrides` | Advanced recognized lists below; unknown keys are not applied. Empty retains built-in rules. |
| `topnewsShout` / `topnewsSuffix` | Opening shout / trailing help text for TopNews delivery; empty uses default copy. |
| `weeklyIntro` | Weekly delivery introduction wrapping the generated digest. Supports `{date}` and `{digest}`; empty uses default copy. Does not control digest generation. |

Recognized `leaderOverrides` keys contain lists of strings:

- `targetTerritory`: local district/street/place clues;
  `cityLeaderTerms`: city-level leadership titles.
- `otherDistricts` / `otherDistrictShort` / `otherProvinces`: full/short district
  names and province clues distinguishing nonlocal activity.
- `knownNationalLeaders` / `nationalMarkers` / `nationalTitles`: national-level
  names, organization cues and titles used by the local classifier.
- `leaderTitleTerms` / `leaderVerbs`: titles and activity verbs for leader
  sentence recognition; `concurrentCityTitles` / `districtPostTerms`: concurrent
  city titles and substantive district posts for attribution.
- `relevantBoards`: headings favored by policy-chain scoring;
  `noiseImplementers`: generic actors excluded from implementation scoring;
  `genericPolicyTerms`: generic document/policy terms for chain selection.

These lists replace their corresponding rules rather than extending them.
Leader-recognition list overrides apply only when nonempty; retain other lists
and keys when making a targeted change.

## Delivery targets

Each `targets[]` entry has stable `id`, `type`, display `label`, `enabled`
(default true), and provider-specific `config`. It must also appear in a task's
`targetIds` to be used. A target does not provision or log in to the provider.

| Type | `config` fields and behavior |
| --- | --- |
| `wechat-linux-container` | `baseUrl`: HTTP API base, default `http://127.0.0.1:8899`; `window`: exact destination chat/group name; `token`: write-only API Bearer token; `configPath`: optional private provider JSON. Text only; DOCX returns `file_not_supported`. |
| `awada` | `configPath`: private Awada relay/publisher JSON; `channelId`: text destination; `fileChannelId`: file destination, falls back to `channelId`. IDs are strings. Supports text/files. Set an explicit destination rather than relying on development defaults. |
| `wecom-webhook` | `webhookUrl`: write-only official HTTPS group webhook URL; `msgType`: `text` (default) or `markdown`; `mentioned`: comma-separated member user IDs or `@all` (a string list is also accepted). Supports summaries and weekly DOCX files to the same group. No custom app or receiving endpoint is needed. |

For `wechat-linux-container`, nonempty target values override environment/file
defaults. Otherwise resolution is `WECHAT_LINUX_CONTAINER_BASE_URL`,
`WECHAT_LINUX_CONTAINER_TOKEN`, `WECHAT_LINUX_CONTAINER_WINDOW` → provider JSON
section `wechat-linux-container` with `base_url`, `token`, `window` → built-in
loopback/empty defaults. Missing token/window skips sending. `base_url` and
`config_path` are accepted target aliases; Awada also accepts `channel_id` and
`file_channel_id`. Prefer camelCase. Readback masks secrets using
`tokenConfigured`/`tokenSuffix` or `webhookConfigured`.

WeCom also accepts `webhook_url`; prefer `webhookUrl`. Blank/omitted credentials
keep the stored value for the same target ID and type. Remove a target to delete
its credential. Saving does not send a test message. Enable the target, select
it in `targetIds`, turn off task dry-run for intended delivery, and set weekly
`sendFile: true` for DOCX attachments. Plain text/Markdown split at 2048/4096 UTF-8
bytes, with mentions only in the first part. The backend shares a rolling
20-message/minute budget per webhook across targets and text/file sends. Other
clients using the same webhook consume the provider's quota independently.
Files must be >5 bytes and <=20 MiB; upload and send use the same webhook.
Provider errors and partial sends return `sent: false`; `partsSent`/`partsTotal`
describe text progress. Sends are not retried automatically, including timeouts
where provider acceptance is unknown. Check the group before a manual retry.

## Monitor and interact

Call `start_source(source_id, force_refresh=false)` and follow its durable ID
with `runs`; CLI equivalents are `run SOURCE_ID [--refresh]`, `runs`, `events`,
`resume RUN_ID --prompt-id PROMPT_ID`, and `cancel RUN_ID`. `force_refresh`
bypasses local acquisition caches; it does not promise server re-extraction.
States include `pending`, `running`, `waiting_for_user`, `waiting_server`,
`interrupted`, `succeeded`, `failed`, and `cancelled`. Acquisition completion
does not mean ontology batch processing has finished.

For a waiting/interrupted run, inspect its prompt and operate the same session
using `browser_action(run_id, action, params)`. Supported actions: `snapshot`,
`click`, `fill`, `select`, `scroll`, `wait`, `switch`, `tabs`, `open`, `eval`, `url`.
CLI `browser RUN_ID` reads `{"action":...,"params":...}` from stdin. Refresh the
snapshot after navigation before using refs. Resume with the current prompt ID
after interaction is complete. Inspect uncertain results before retrying. Cancel
only the selected run; preserve unrelated sessions. GeoIP warnings permit
acquisition to continue and appear in notifications.

## Generate reports through the local API

MCP/CLI `topnews_select` and `weekly_select` prepare evidence for an agent; they
do not generate backend files. Full generation uses authenticated local
`POST /api/topnews/run` or `POST /api/weekly/run`:

```python
import asyncio
from osbi_client.cli import call_local

job = asyncio.run(call_local(
    "~/.osbi/client", "http://127.0.0.1:8781", "POST", "/api/weekly/run",
    {"profile": "default", "fromDate": "2026-11-16",
     "toDate": "2026-11-23", "send": False},
))
```

Use actual state/URL/profile/dates. `call_local` handles the token/write header.
`send:false` explicitly generates without delivery; omitted `send` uses task
`dryRun`, and `send:true` overrides it for real delivery. For TopNews, omitted or
blank `fromDate` automatically tries one-, two-, then three-day lookbacks from
`toDate` (today when omitted), independently per board until twice its effective
output limit qualifies after filtering and deduplication. Use available candidates
after the third window. Dates are inclusive; explicit `fromDate` stays fixed.
`boardWindows` in results/logs records actual ranges and candidate/target counts.
TopNews removes previously reported stories before pool limits and widening.
Its permanent local database history is shared across this client's profiles and
boards, never across clients. A successfully saved daily TXT counts as coverage,
including `send:false`/dry-run or failed delivery. Candidate-only selection does
not consume stories. Existing daily TXT files are imported automatically; deleting
outputs or resetting publisher penalties does not clear history. Source URLs and
merged duplicates match without expiry; titles and specific event names also
match on the same publication day. `topnewsHistory` returns recorded/imported
item counts. The Do you Know send ledger remains separate.
Weeklyreport defaults to seven days before today→today.
`useLlm` defaults true; Weeklyreport `sendFile` overrides file delivery for that
run. TopNews also accepts `topN`, `recordPenalty`, `didYouKnow`. Do not invent
CLI/MCP generation tools.

Poll `GET /api/reports/jobs/{jobId}` to `succeeded`/`failed`; inspect `result`,
`docxError`, text and file delivery results before claiming success.
`GET /api/reports`, `/api/topnews/latest`, `/api/weekly/latest` and
`/api/reports/{kind}/logs` inspect outputs (`kind`: `topnews` or `weekly`).
Settings changes and generation are distinct operations. Channel creation,
relevance, ontology and extraction models remain server-owned.
