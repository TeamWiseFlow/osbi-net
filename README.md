# OSBI-NET

English | [简体中文](README.zh-CN.md)

**Open-Source Business Intelligence Network — distributed collection, shared intelligence.**

OSBI-Net is built for enterprises with multiple departments, subsidiaries and
business lines. Let each team collect the information it needs, bring the evidence
into a shared repository, and connect entities and relationships across sources.
Over time, those contributions build a group-wide, ontology-based world model
that supports both everyday reports and your own business applications.

> **Planning a private deployment?** We welcome inquiries at
> **[35252986@qq.com](mailto:35252986@qq.com)** about enterprise rollout,
> domain ontologies and integration with your existing systems.

## When Separate Clues Become Useful Intelligence

A procurement team follows suppliers. A regional office tracks projects and
policy changes. A business development team watches market activity. Each sees a
different part of the same business environment.

For example, a company's expansion announcement, a local project approval and
an equipment tender may become more useful when viewed together: they could
suggest a potential customer, a competitive move or a risk worth investigating.
OSBI-Net gives analysts and agents a shared evidence base for examining these
connections and checking them against the original sources.

It is especially suited to organizations that want departments to collect
independently while accumulating knowledge for the whole group. You can start
with one server and one client, then connect more teams as the pilot grows.

## What You Get

| Capability | What it enables |
| --- | --- |
| Distributed collection | Departments run their own clients, sources and collection schedules, contributing to a shared intelligence repository. |
| Web, RSS and optional WeChat sources | Browser-based acquisition, feed collection and an authorized WeChat module cover different information channels. |
| Shared, traceable evidence | Retain original content blocks, source URLs and publication metadata alongside extracted entities and relationships. |
| A domain ontology and knowledge graph | Define the entity types and relationships relevant to your organization, then accumulate a structured view of its business environment. |
| Ready-to-use reports | Generate TopNews and weekly analysis with independent topics, selection rules, writing prompts and schedules. |
| APIs, CLI and MCP | Reuse the same evidence and graph for enterprise applications and agent workflows. |
| Deployment control | Host clients and the shared server in your own environment and choose your model endpoints. |

## From Department Collection to Group Knowledge

```mermaid
flowchart LR
    A["Procurement client<br/>Supplier sources"] --> S["Shared intelligence server<br/>Original evidence + ontology graphs"]
    B["Regional client<br/>Projects and policies"] --> S
    C["Business development client<br/>Market sources"] --> S
    S --> R["Client reports<br/>TopNews + weekly analysis"]
    S --> Q["APIs / MCP<br/>Business applications and agents"]
```

Each client manages its own sources and browser sessions. The server selects
relevant material for configured channels, preserves original evidence and queues
ontology extraction for batch processing. The graph dashboard lets users explore
entities, relationships, paths and supporting sources as results become available.

Nodes in the same authorized network share contributions. Queries can use shared
evidence or only the current node's contributions; separate networks have separate
state. Report profiles and editorial history stay on each client, so departments
can use shared knowledge while preparing different outputs.

The server's configured schemas define the domain's entity types and relationship
types. Extracted facts and their evidence populate that model over time, building
a reusable representation of organizations, people, projects, policies and other
concepts relevant to your deployment.

## Two Built-In Tasks, Ready for Daily Work

- **TopNews:** an edited news brief organized into your own topical boards. Set
  selection intent, keywords, locality and quality rules; the editor can choose
  from up to twice the desired number of items. Each department can configure
  its own focus and schedule.
- **Weekly analysis:** combine selected evidence and graph context into thematic
  sections and an overall analysis, with coverage history across weeks. Generate
  Markdown, a Word document and a separate digest for review and distribution.

Configure the report model, independent boards and prompts in **Tasks**. Both tasks
support manual and scheduled runs, local files and optional delivery through
configured WeChat, Awada or WeCom targets. WeCom group webhooks support text and
file delivery. The dashboard is available in English and Simplified Chinese.

See [report configuration](client/README.md#configure-reports) and
[task behavior](docs/downstream-tasks.md) for selection, output and delivery details.

## Build Your Own Downstream Applications

The shared evidence and graph are also available through HTTP APIs, with local
CLI and MCP interfaces for agent access. Connect them to your enterprise systems
or agent framework to build workflows such as:

| Application | How the shared knowledge can help |
| --- | --- |
| Evidence-based Q&A | Retrieve entities, relationships and original passages to support answers with sources. |
| Research and writing | Assemble source material for briefings, newsletters, proposals and industry research. |
| Public opinion analysis | Bring related organizations, events and source material together for an agent's analysis. |
| Business risk analysis | Investigate links between suppliers, counterparties, projects and policy changes. |
| Customer discovery | Examine expansion plans, procurement signals and project activity for potential leads. |

These are extension scenarios you can implement using the interfaces. The client
ships with the two report tasks above and a DeepSeek Harness integration for
management and querying; the underlying repository can support additional tasks
without requiring every department to collect the same material again.

Start with the [HTTP contract](docs/client-server-contract.md),
[query skill](client/skills/osbi-query/SKILL.md) and
[CLI / agent integration guide](client/README.md#cli-and-agent-hosts).

## Powered by xiaobei and xiaobei-browser

**OSBI-Net's core components come from the
[xiaobei project](https://github.com/TeamWiseFlow/xiaobei).** In particular, its
managed browser is adapted from **xiaobei-browser**, xiaobei's Camoufox-based
browser stack, with persistent browser identities and sessions and support for
visible human interaction when acquisition needs assistance.

OSBI-Net packages these core components into a standalone client/server system
for distributed information collection and shared ontology intelligence. See
[third-party notices](THIRD_PARTY_NOTICES.md) for dependency and browser-asset
attribution.

## Try It with One Team

You need a shared server and at least one client. For a new network, have an
administrator follow the [server guide](server/README.md) and
[deployment guide](docs/supabase-v4-deployment.md) to configure channels, domain
schemas, model credentials and access keys. If your organization already has a
server, obtain its HTTPS URL and your customer/node key.

On a client machine, try the current source:

```bash
git clone --branch dev https://github.com/TeamWiseFlow/osbi-net.git
cd osbi-net
bash client/scripts/install.sh
bash client/scripts/run.sh
```

Open **http://127.0.0.1:8781/settings**, enter the server URL and key, add a few
sources and choose their submission channels. After collection and the server's
ontology batch, explore the graph and configure a report in **Tasks**.

Ubuntu 22.04+ x86_64 is the verified client platform; visible browser interaction
needs a graphical session. The shared server uses Python 3.12+. Configure your
model services separately. For packaged releases, GitHub/domestic installers,
WeChat setup, schedules and upgrades, follow the complete client manual:
**[English](client/README.md)** · **[简体中文](client/README.zh-CN.md)**.

### Optional WeChat Module

[WX_CONTAINER](WX_CONTAINER/README.md) provides deployment templates for the
optional WeChat acquisition module. Its implementation and container images are
private and require authorization. The public templates contain no credentials
and do not grant access to the images. Contact us to discuss access and deployment.

## Private Deployment and Enterprise Integration

**We welcome private deployment inquiries at
[35252986@qq.com](mailto:35252986@qq.com).**

Tell us about your departments, information sources and intended downstream
tasks. We can discuss deployment architecture, department/node access, domain
ontology configuration, collection workflows and integration with your enterprise
applications or agent frameworks.

## Content Storage, Intellectual Property and Responsibility

> **Before deployment:** the server stores original content blocks, not just
> summaries or extracted entities. Original evidence can be returned to authorized
> users in the same channel. Server state and backups therefore contain source
> content. Source content is also sent to the configured model endpoint for
> relevance assessment and extraction.

Before collecting, uploading, storing, processing or sharing content, users must
review and comply with intellectual property laws and regulations in their
location and all other applicable jurisdictions. Users must obtain any necessary
rights-holder authorization and comply with applicable source terms and license
conditions. Making this code available does not grant rights to third-party content.

**Project statement:** we make this code available to the open-source community
for technical sharing and exchange. We do not participate in or operate any
user's deployments, business or other operational activities. All users must
ensure that their use does not infringe anyone's intellectual property rights.
Users are responsible for their own use and operations and bear the resulting
infringement disputes, losses, legal liabilities and other consequences, as
determined by applicable law.

Deployment operators should account for source-content storage when choosing
server/model locations and configuring access, retention, deletion and backups.
This notice supplements the existing [LICENSE](LICENSE); it does not replace its
terms or exclude responsibilities that applicable law does not permit to be excluded.


## Documentation

- [Client deployment and user manual — English](client/README.md)
- [Client 部署与使用手册 — 简体中文](client/README.zh-CN.md)
- [Shared server](server/README.md)
- [Installation and operation](docs/running.md)
- [Authentication and deployment](docs/supabase-v4-deployment.md)
- [Client/server HTTP contract](docs/client-server-contract.md)
- [Local report tasks](docs/downstream-tasks.md)
- [Query skill for agents](client/skills/osbi-query/SKILL.md)
