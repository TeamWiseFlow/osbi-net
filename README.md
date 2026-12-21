# OSBI-Net

English | [简体中文](README.zh-CN.md)

**Find business intelligence worth investigating in the public sources you choose.**

> When a carmaker suddenly asks suppliers to stock more parts, is that good news or a warning sign?
>
> In December 2024, Jiyue Auto’s business [unraveled overnight](https://companies.caixin.com/2024-12-13/102267572.html). But as one industry insider [later recalled](https://m.huxiu.com/article/3910599.html), Jiyue was already asking suppliers for volumes well above its vehicle sales in September and October. On their own, the orders looked like a sign of strong demand. Put them alongside publicly reported sales, and the mismatch becomes clear.

OSBI-Net (Open Source Business Intelligence Network) helps teams keep track of what's changing outside their organization. It collects information on a schedule from designated public sources and uses a domain ontology to extract entities, events and relationships. Connect clues across sources, then go back to the original evidence to decide what's worth following up.

## What can you use it for?

| Use case | What to follow |
| --- | --- |
| Policy tracking | Watch agency announcements, policy revisions and public consultations for changes relevant to your work. |
| Industry intelligence | Bring industry announcements, tenders and project updates together to spot trends worth investigating. |
| Competitor monitoring | Follow product launches, investments, expansions and partnerships from selected companies. |
| Supply chain risk | Read supplier announcements, project changes and regional policies together to flag risks for review. |
| Research monitoring | Follow selected journals, preprint feeds or research institutions, and find links between topics, institutions and projects. |

## Interface preview

![OSBI-Net interface: intelligence graph, task settings, reports and notifications](docs/ui_ref.png)

*Screens shown in Chinese with fictional demo data.*

check a real case demo video: https://youtu.be/7cMu_wEQ1LE

## How it works

1. **Distributed collection.** Departments run their own clients and choose their own public sources, schedules and submission channels. They contribute material to a shared server.
2. **Consistent extraction and storage on the server.** The server selects material for each configured channel and processes it in batches through a persistent queue. A domain ontology defines the entities and relationships to extract. Facts from different sources go into the same graph with their original excerpts, links and publication dates.
3. **A shared graph and evidence service.** Authorized nodes can reuse the graph and supporting evidence through the dashboard, HTTP API, CLI or MCP. Teams can query shared contributions or just their own, while keeping report settings and history local.

```mermaid
flowchart LR
    A["Procurement client<br/>Supplier sources"] --> S["Shared intelligence server<br/>Original evidence + ontology graphs"]
    B["Regional client<br/>Projects and policies"] --> S
    C["Business development client<br/>Market sources"] --> S
    S --> R["Client reports<br/>TopNews + weekly analysis"]
    S --> Q["APIs / MCP<br/>Business applications and agents"]
```

## Quick start: begin with one source

1. **Get a shared server.** If you already have one, ask the administrator for its HTTPS URL and your node key. Otherwise, use the [server guide](server/README.md) and the [deployment guide](docs/supabase-v4-deployment.md) to configure channels, a domain ontology, model access and credentials.
2. **Start a client.** The source-install example below uses the verified Ubuntu 22.04+ (x86_64) setup. For other installation routes, see the [client guide](client/README.md).

   ```bash
   git clone --branch dev https://github.com/TeamWiseFlow/osbi-net.git
   cd osbi-net
   bash client/scripts/install.sh
   bash client/scripts/run.sh
   ```

3. **Run your first collection.** Open [Source Settings](http://127.0.0.1:8781/settings), enter your server URL and key, then add one public policy bulletin or RSS feed. Choose a submission channel and run the source manually. Check progress in Notifications. Once the server has processed the material, open an entity in the graph to check its relationships and original evidence. To turn the findings into a brief, configure TopNews or a weekly report in Tasks.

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

## Optional WeChat Module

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
