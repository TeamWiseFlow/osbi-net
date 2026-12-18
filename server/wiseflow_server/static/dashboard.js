"use strict";
(() => {
  const ZH = {
    "Server workspace":"服务端工作台","Overview":"运行总览","Reporting nodes":"上报节点","Graph & query":"图谱与查询","Configuration":"服务配置","OSBI application console":"OSBI 应用管理","Sign out":"退出登录","Network":"数据网络","Admin access":"管理员会话","Shared evidence. Traceable connections.":"共享证据，追溯每一次连接。",
    "Your intelligence network, at a glance.":"直观了解节点上报、知识库及处理进展。","Refresh":"刷新","Libraries":"知识库","Known nodes":"已知节点","Completed blocks":"已完成原文块","Pending blocks":"待处理原文块","Library overview":"知识库概况","Schema and processing statistics for the selected network.":"当前数据网络的 schema 与处理统计。","Library":"知识库","Channels":"频道","Classes":"实体类型","Predicates":"关系类型","Completed":"已完成","Pending":"待处理","Recent reporting activity":"最近上报活动","No reporting activity yet":"暂时没有上报记录","Last report":"最近上报","Submissions":"提交次数","Extracted blocks":"已提取原文块","Node":"节点","Sources":"来源数量","Observed":"已有上报","No reports yet":"尚未上报","Node activity is based on submitted material; it is not a live heartbeat.":"节点活动依据材料上报记录展示，不代表实时在线状态。","Inspect reporting activity and source quality.":"查看各节点的上报活动与来源质量。","Selected blocks":"入选原文块","Capture failures":"采集失败","Select a node to inspect its source statistics.":"选择一个节点，查看其来源统计。","Source statistics":"来源统计","Publisher / source":"发布者／来源","Entities":"实体","Relations":"关系","No data yet":"暂无数据","Data will appear after nodes submit material.":"节点提交材料后，此处将显示统计。","Loading…":"加载中…","Explore connections and inspect their original evidence.":"探索实体之间的联系，并查看对应的原文证据。","Knowledge network":"知识网络","Search entities":"搜索实体","All classes":"全部实体类型","All relations":"全部关系类型","All channels":"全部频道","Select an entity":"选择一个实体","Click a node to inspect its evidence or use it in a relationship query.":"点击节点查看原文证据，或把它作为关系查询的起点。","Choose as start":"设为起点","Choose as target":"设为终点","Source entity / URI":"起点实体／URI","Target entity / URI":"终点实体／URI","Find path":"查询关联路径","Reset graph":"恢复完整图谱","Entity details":"实体详情","Original evidence":"原文证据","No evidence for this entity":"该实体暂无原文证据","Seed or reference entities may have no article evidence.":"种子或参考实体可能没有对应文章证据。","Drag to move · scroll to zoom · click to inspect":"拖动节点 · 滚轮缩放 · 点击查看证据","Partial graph shown":"正在显示部分图谱","No supported relationship path found":"未发现有证据支持的关联路径","Evidence query":"原文检索","Search original evidence":"搜索原文标题或内容","Query":"查询","More evidence":"更多原文","View source":"查看来源","No matching evidence":"没有符合条件的原文","The graph is read-only. Queries do not alter stored evidence.":"图谱为只读视图，查询不会修改已保存的证据。","Models, channel statements, schemas and personalized prompts.":"配置模型、频道陈述、schema 和个性化 prompt。","Models":"模型","Channel statements":"频道陈述","Schemas":"Schema","Prompts":"Prompt","Save & apply":"保存并应用","Reload settings":"重新加载配置","Provider endpoint":"模型服务地址","Selection model":"相关性筛选模型","Ontology model":"本体提取模型","Fallback model":"回退模型","Model API key":"模型 API Key","Configured; leave blank to keep":"已配置，留空保留原密钥","Not configured":"尚未配置","Concurrency":"模型并发数","Timeout (seconds)":"超时（秒）","Clear saved API key":"清除已保存的 API Key","Provider settings are shared by the server's extraction models.":"这些服务参数由服务端的筛选和本体提取模型共用。","Title":"名称","Statement":"频道陈述","Publication window (days)":"发布日期窗口（天）","Blank means no publication window.":"留空表示不限制发布日期窗口。","Advanced channel rules (JSON)":"高级频道规则（JSON）","Rules are evaluated by the current extraction pipeline.":"规则由当前的采集处理流程解释。","Turtle schema":"Turtle 格式 schema","Edit labels, classes and predicate constraints. Existing graphs are retained.":"编辑标签、实体类与关系约束，已有图谱会保留。","Invalid Turtle or unknown schema references are rejected before saving.":"无效 Turtle 或未知类型引用会在保存前被拒绝。","Restore built-in instructions":"恢复内置指令","Customized":"已自定义","Built-in default":"内置默认","Built-in instructions are generic English. Custom instructions may use any language.":"内置指令为通用英文，自定义指令可使用任何语言。","Keep each stage's response format and evidence constraints.":"请保留各处理阶段的返回格式和证据约束。","Saved configuration is applied to this OSBI server when it is idle and is retained after restart. Existing material is not automatically rescreened or rebuilt.":"配置在 OSBI 服务空闲时保存应用，并在重启后保留。历史材料不会因此自动重筛或重建。","Configuration is shared across this server's data networks.":"服务配置由本实例的数据网络共用。","Saving and applying…":"正在保存并应用…","Saved and applied":"已保存并应用","Access expired. Open the dashboard token URL again.":"访问会话已失效，请重新打开带 token 的管理地址。","relevance":"正文与链接相关性筛选","catalog":"目录／链接阶段补充指令","catalog_window":"目录发布日期窗口","date_window":"正文发布日期窗口","selection_retry":"无效筛选结果的纠正指令","entities":"实体提取","relations":"关系提取","Empty graph":"图谱暂为空","Collected and extracted evidence will appear here.":"完成提取后，实体和关系将在此显示。","Searching…":"正在搜索…","Search results":"实体搜索结果","Choose an exact entity or URI when names overlap.":"有同名实体时，请选择明确的实体或 URI。","From date":"开始日期","To date":"结束日期","Reporting source list is limited to 2000 rows.":"来源明细最多显示 2000 条。","Batch running":"本体批次正在执行","No active batch":"当前没有执行中的本体批次","Data network is unavailable":"数据网络不可用"
  };
  const state = { language:localStorage.getItem("osbi_server_language") || (navigator.language.startsWith("zh") ? "zh" : "en"), net:"", overview:null, config:null, draft:null, configTab:"models", library:"", chart:null, graph:null, version:0, selected:null };
  const t = text => state.language === "zh" ? ZH[text] || text : text;
  const $ = selector => document.querySelector(selector);
  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key,value] of Object.entries(attrs)) {
      if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
      else if (key === "class") node.className = value;
      else if (key === "checked") node.checked = value;
      else if (key === "value") node.value = value ?? "";
      else if (key === "disabled") node.disabled = value;
      else if (value != null) node.setAttribute(key, value);
    }
    for (const child of children.flat(Infinity)) if (child != null) node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    return node;
  }
  const button = (label, action, secondary = false) => el("button",{class:secondary ? "secondary" : "",onclick:action,type:"button"},t(label));
  const empty = (title, copy = "") => el("div",{class:"empty"},el("span",{class:"empty-symbol"},"◇"),el("strong",{},t(title)),el("p",{},t(copy)));
  let fieldId=0;
  const field = (label, input, hint = "", wide = false) => {
    input.id ||= "osbi-field-"+(++fieldId);
    return el("div",{class:"field"+(wide ? " wide" : "")},el("label",{for:input.id},t(label)),input,hint ? el("small",{},t(hint)) : null);
  };
  const count = value => Number(value || 0).toLocaleString(state.language === "zh" ? "zh-CN" : "en-US");
  const date = value => value ? new Date(value).toLocaleString(state.language === "zh" ? "zh-CN" : "en-GB",{hour12:false}) : "—";
  function banner(message = "") { $("#banner").hidden = !message; $("#banner").textContent = message; }
  async function api(path, body, method = "POST") {
    const response = await fetch("/dashboard/api/"+path,{method:body === undefined ? "GET" : method,credentials:"same-origin",headers:{"Content-Type":"application/json","X-OSBI-Admin":"1"},...(body === undefined ? {} : {body:JSON.stringify(body)})});
    if (response.status === 401) throw new Error(t("Access expired. Open the dashboard token URL again."));
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : data.detail?.message || JSON.stringify(data.detail || data));
    return data;
  }
  function read(path, body) {
    return api("read/v1/"+path+(path.includes("?") ? "&" : "?")+"net="+encodeURIComponent(state.net),body);
  }
  function safeUrl(value) { try { const url = new URL(value); return ["http:","https:"].includes(url.protocol) ? url.href : "#"; } catch { return "#"; } }
  function heading(title, copy, actions = []) { return el("div",{class:"page-heading"},el("div",{},el("span",{class:"kicker"},"OPEN-SOURCE BUSINESS INTELLIGENCE"),el("h1",{},t(title)),el("p",{},t(copy))),el("div",{class:"row"},actions)); }
  function panel(title, body, actions = [], copy = "") { return el("section",{class:"panel"},el("div",{class:"panel-head"},el("div",{},el("h2",{},t(title)),copy ? el("p",{},t(copy)) : null),el("div",{class:"row"},actions)),body); }
  function metrics(items) { return el("div",{class:"cards"},items.map(([icon,label,value]) => el("div",{class:"metric"},el("span",{class:"metric-icon"},icon),el("div",{},el("small",{},t(label)),el("strong",{class:"number"},count(value)))))); }
  function table(headers, rows) { return el("div",{class:"table-wrap"},el("table",{},el("thead",{},el("tr",{},headers.map(label => el("th",{},t(label))))),el("tbody",{},rows))); }
  function nodeCells(node, click) {
    return el("tr",{class:click ? "clickable" : "",...(click ? {onclick:() => click(node)} : {})},el("td",{},node.name || node.id,el("small",{},node.id)),el("td",{},date(node.last_seen)),el("td",{class:"number"},count(node.submissions)),el("td",{class:"number"},count(node.extracted_blocks)),el("td",{},el("span",{class:"tag"+(node.observed ? " green" : "")},t(node.observed ? "Observed" : "No reports yet"))));
  }
  async function overviewPage(version) {
    const data = await api("overview?net="+encodeURIComponent(state.net));
    if (version !== state.version) return;
    state.overview = data;
    const counts = data.libraries.reduce((sum,lib) => ({done:sum.done+(lib.queue.done || 0),pending:sum.pending+(lib.queue.pending || 0)+(lib.queue.running || 0)}),{done:0,pending:0});
    const libraries = table(["Library","Channels","Classes","Predicates","Completed","Pending"],data.libraries.map(lib => el("tr",{class:"clickable",onclick:() => {state.library=lib.id;location.hash="graph";}},el("td",{},lib.title,el("small",{},lib.id)),el("td",{},count(lib.channels.length)),el("td",{},count(lib.classes)),el("td",{},count(lib.predicates)),el("td",{},count(lib.queue.done)),el("td",{},count((lib.queue.pending || 0)+(lib.queue.running || 0))))));
    const recent = [...data.nodes].filter(n => n.observed).sort((a,b) => (b.last_seen || "").localeCompare(a.last_seen || "")).slice(0,5);
    $("#content").replaceChildren(heading("Overview","Your intelligence network, at a glance.",[button("Refresh",route,true)]),metrics([["◈","Libraries",data.libraries.length],["◎","Known nodes",data.nodes.length],["✓","Completed blocks",counts.done],["◷","Pending blocks",counts.pending]]),el("div",{class:"grid-two"},panel("Library overview",libraries,[],"Schema and processing statistics for the selected network."),panel("Recent reporting activity",el("div",{class:"panel-body"},recent.length ? el("div",{class:"mini-list"},recent.map(n => el("div",{class:"mini-item"},el("div",{class:"row"},el("h3",{},n.name || n.id),el("span",{class:"tag green"},count(n.submissions))),el("p",{},date(n.last_seen))))) : empty("No reporting activity yet")))),el("div",{class:"note"},t("Node activity is based on submitted material; it is not a live heartbeat.")),el("p",{class:"hint section-gap"},t(data.batch.running ? "Batch running" : "No active batch")));
  }
  async function nodesPage(version) {
    const data = await api("overview?net="+encodeURIComponent(state.net));
    if (version !== state.version) return;
    const sourcePanel = el("div",{},empty("Select a node to inspect its source statistics."));
    let selectedVersion=0;
    async function inspect(node) {
      const selection=++selectedVersion;
      sourcePanel.replaceChildren(el("div",{class:"loading"},t("Loading…")));
      try {
        const result = await api("sources?net="+encodeURIComponent(state.net)+"&node="+encodeURIComponent(node.id));
        if (version !== state.version || selection !== selectedVersion) return;
        sourcePanel.replaceChildren(el("div",{class:"panel-body"},el("h3",{},node.name || node.id),el("p",{class:"hint"},node.id)),result.items.length ? table(["Publisher / source","Submissions","Selected blocks","Extracted blocks","Entities","Relations","Capture failures"],result.items.map(item => el("tr",{},el("td",{},item.publisher || item.source_key,el("small",{},item.source_url)),...["submissions","selected_blocks","extracted_blocks","entities","relations","capture_failures"].map(key => el("td",{class:"number"},count(item[key])))))) : empty("No data yet","Data will appear after nodes submit material."),el("div",{class:"notice"},t("Reporting source list is limited to 2000 rows.")));
      } catch(error) { banner(error.message); }
    }
    $("#content").replaceChildren(heading("Reporting nodes","Inspect reporting activity and source quality.",[button("Refresh",route,true)]),el("div",{class:"note settings-banner"},t("Node activity is based on submitted material; it is not a live heartbeat.")),panel("Reporting nodes",table(["Node","Last report","Submissions","Extracted blocks","Observed"],data.nodes.map(node => nodeCells(node,inspect)))),panel("Source statistics",sourcePanel));
  }
  async function graphPage(version) {
    const overview = await api("overview?net="+encodeURIComponent(state.net));
    if (version !== state.version) return;
    state.overview=overview;
    const lib=el("select",{"aria-label":t("Library")},overview.libraries.map(item => el("option",{value:item.id},item.title)));
    lib.value=overview.libraries.some(item => item.id === state.library) ? state.library : overview.libraries[0]?.id || "";
    state.library=lib.value;
    const search=el("input",{type:"search",placeholder:t("Search entities"),"aria-label":t("Search entities")});
    const classFilter=el("select",{"aria-label":t("All classes")},el("option",{value:""},t("All classes")));
    const relationFilter=el("select",{"aria-label":t("All relations")},el("option",{value:""},t("All relations")));
    const chartNode=el("div",{id:"graph-chart"});
    const details=el("aside",{class:"panel graph-detail"},empty("Select an entity","Click a node to inspect its evidence or use it in a relationship query."));
    const source=el("input",{placeholder:t("Source entity / URI"),"aria-label":t("Source entity / URI")});
    const target=el("input",{placeholder:t("Target entity / URI"),"aria-label":t("Target entity / URI")});
    const hops=el("select",{"aria-label":"Maximum hops"},[1,2,3,4].map(n => el("option",{value:n},n+" hops"))); hops.value="4";
    const note=el("div",{class:"graph-note"},t("Drag to move · scroll to zoom · click to inspect"));
    const status=el("div",{class:"request-status"});
    let graph=null,requestVersion=0,selectionVersion=0,searchTimer=null;
    const metric=el("div");
    function paint(data) {
      if (version !== state.version) return;
      if (!state.chart) state.chart=echarts.init(chartNode,null,{renderer:"canvas"});
      const nodes=data.nodes.filter(n => !classFilter.value || (n.label || n.cls) === classFilter.value);
      const ids=new Set(nodes.map(n => n.id));
      const edges=data.edges.filter(e => ids.has(e.source) && ids.has(e.target) && (!relationFilter.value || (e.label || e.pred) === relationFilter.value));
      const dense=nodes.length>300 || edges.length>600;
      state.chart.setOption({animation:!dense,tooltip:{renderMode:"richText",formatter:p => p.dataType === "edge" ? p.data.label || p.data.pred : p.data.name},series:[{type:"graph",layout:"force",roam:true,draggable:true,force:{repulsion:260,edgeLength:115,gravity:.06},data:nodes.map(n => ({...n,symbolSize:20+Math.min((n.nblocks || 0)*3,19),itemStyle:{color:n.cls?.includes("Person") ? "#e3ae6c" : n.cls?.includes("Policy") ? "#7da7ca" : "#8d80ce"}})),links:edges,edgeSymbol:["none","arrow"],edgeSymbolSize:5,label:{show:true,position:"bottom",color:"#747c94",fontSize:11},edgeLabel:{show:true,formatter:p => p.data.label || p.data.pred,fontSize:9,color:"#a3a8bb"},lineStyle:{color:"#cdcadf",width:1.2,curveness:.08},emphasis:{focus:"adjacency",label:{show:true},edgeLabel:{show:true},lineStyle:{width:2}}}]},{notMerge:true});
      state.chart.off("click"); state.chart.on("click",p => {if(p.dataType === "node") showNode(p.data);});
      const values=data.stats || {};
      metric.replaceChildren(metrics([["◈","Entities",nodes.length],["↗","Relations",edges.length],["▤","Completed blocks",values.blocks ?? graph?.stats?.blocks ?? 0],["◎","Classes",new Set(nodes.map(n => n.label || n.cls)).size]]));
      note.textContent=t(data.truncated ? "Partial graph shown" : "Drag to move · scroll to zoom · click to inspect");
      if (!nodes.length) details.replaceChildren(empty("Empty graph","Collected and extracted evidence will appear here."));
    }
    async function showNode(node) {
      const selection=++selectionVersion;
      state.selected=node;
      details.replaceChildren(el("div",{class:"detail-label"},t("Entity details")),el("h3",{},node.name),el("span",{class:"tag"},node.label || node.cls),el("p",{class:"hint",style:"overflow-wrap:anywhere"},node.id),el("div",{class:"row section-gap"},button("Choose as start",() => {source.value=node.id;source.title=node.name;},true),button("Choose as target",() => {target.value=node.id;target.title=node.name;},true)),el("hr"),el("div",{class:"detail-label"},t("Original evidence")),el("div",{class:"loading"},t("Loading…")));
      source.value ||= node.id;
      try {
        const result=await read("libraries/"+encodeURIComponent(lib.value)+"/evidence",{entityUris:[node.id],limit:20});
        if (version !== state.version || selection !== selectionVersion) return;
        details.querySelector(".loading")?.remove();
        if (!result.items.length) details.append(empty("No evidence for this entity","Seed or reference entities may have no article evidence."));
        for (const item of result.items) {
          const card=el("div",{class:"source"});
          for (const origin of item.sources || []) card.append(el("a",{href:safeUrl(origin.url || origin.meta?.requestedUrl),target:"_blank",rel:"noopener noreferrer"},item.title || t("View source")),el("small",{},[origin.publisher,item.publishedDate,origin.nodeId].filter(Boolean).join(" · ")));
          card.append(el("blockquote",{},item.text)); details.append(card);
        }
      } catch(error) { if (version === state.version && selection === selectionVersion) banner(error.message); }
    }
    async function load() {
      const requestId=++requestVersion;
      ++selectionVersion; clearTimeout(searchTimer); ++evidenceVersion;
      results.replaceChildren(); more.hidden=true; cursor="";
      details.replaceChildren(empty("Select an entity","Click a node to inspect its evidence or use it in a relationship query."));
      channel.replaceChildren(el("option",{value:""},t("All channels")),...overview.channels.filter(item => item.schemaRef === lib.value).map(item => el("option",{value:item.id},item.title)));
      state.library=lib.value; state.selected=null; source.value=""; target.value=""; classFilter.value=""; relationFilter.value="";
      status.textContent=t("Loading…");
      try {
        const data=await read("ontology/graph?libraryId="+encodeURIComponent(lib.value)+"&limit=1500");
        if(version !== state.version || requestId !== requestVersion) return;
        graph=data; state.graph=data;
        classFilter.replaceChildren(el("option",{value:""},t("All classes")),...[...new Set(data.nodes.map(n => n.label || n.cls))].sort().map(name => el("option",{value:name},name)));
        relationFilter.replaceChildren(el("option",{value:""},t("All relations")),...[...new Set(data.edges.map(e => e.label || e.pred))].sort().map(name => el("option",{value:name},name)));
        paint(data);status.textContent="";
      } catch(error) {if(version === state.version && requestId === requestVersion) {status.textContent="";banner(error.message);}}
    }
    async function findPath() {
      if(!source.value.trim()){banner(t("Select an entity"));return;}
      const requestId=++requestVersion;
      try {
        const result=await read("ontology/query",{source:source.value.trim(),target:target.value.trim() || null,libraryId:lib.value,maxHops:Number(hops.value),maxPaths:5});
        if(version !== state.version || requestId !== requestVersion) return;
        if (target.value && !result.paths?.length) banner(t("No supported relationship path found")); else banner("");
        paint(result);
      } catch(error) {if(version === state.version && requestId === requestVersion) banner(error.message);}
    }
    search.addEventListener("input",() => {
      clearTimeout(searchTimer);const requestId=++selectionVersion;
      if(!search.value.trim()) return;
      searchTimer=setTimeout(async() => {
        try {
          const result=await read("ontology/entities?libraryId="+encodeURIComponent(lib.value)+"&q="+encodeURIComponent(search.value.trim())+"&limit=50");
          if(version !== state.version || requestId !== selectionVersion) return;
          details.replaceChildren(el("div",{class:"detail-label"},t("Search results")+" · "+result.total),el("p",{class:"hint"},t("Choose an exact entity or URI when names overlap.")),el("div",{class:"entity-results"},result.items.map(node => el("button",{onclick:() => showNode(node)},node.name,el("small",{},node.label || node.cls),el("small",{},node.id)))));
        } catch(error) {if(version === state.version) banner(error.message);}
      },250);
    });
    classFilter.addEventListener("change",() => graph && paint(graph));relationFilter.addEventListener("change",() => graph && paint(graph));lib.addEventListener("change",load);
    const queryText=el("input",{type:"search",placeholder:t("Search original evidence"),"aria-label":t("Search original evidence")});
    const from=el("input",{type:"date","aria-label":t("From date")}),to=el("input",{type:"date","aria-label":t("To date")});
    const channel=el("select",{"aria-label":t("All channels")},el("option",{value:""},t("All channels")),overview.channels.map(c => el("option",{value:c.id},c.title)));
    const results=el("div"),more=button("More evidence",() => queryEvidence(true),true);more.hidden=true;
    let cursor="",evidenceVersion=0,evidenceQuery=null;
    async function queryEvidence(append=false) {
      const requestId=++evidenceVersion;
      try {
        if(!append) {cursor="";evidenceQuery={library:lib.value,channel:channel.value,body:{text:queryText.value.trim() || null,fromDate:from.value || null,toDate:to.value || null,limit:30}};}
        const path=evidenceQuery.channel ? "channels/"+encodeURIComponent(evidenceQuery.channel)+"/evidence" : "libraries/"+encodeURIComponent(evidenceQuery.library)+"/evidence";
        const data=await read(path,{...evidenceQuery.body,cursor:cursor || null});
        if(version !== state.version || requestId !== evidenceVersion) return;
        if(!append) results.replaceChildren();
        if(!data.items.length && !append) results.append(empty("No matching evidence"));
        for(const item of data.items) results.append(el("article",{class:"evidence-result"},el("h3",{},item.title),el("div",{class:"row"},el("span",{class:"tag"},item.board || item.channel),item.publishedDate || "",...item.sources.map(s => el("a",{href:safeUrl(s.url || s.meta?.requestedUrl),target:"_blank",rel:"noopener noreferrer"},s.publisher || s.nodeId || t("View source")))),el("p",{},item.text)));
        cursor=data.cursor;more.hidden=!cursor;
      } catch(error) {if(version === state.version && requestId === evidenceVersion) banner(error.message);}
    }
    $("#content").replaceChildren(heading("Graph & query","Explore connections and inspect their original evidence.",[button("Refresh",load,true)]),metric,el("div",{class:"graph-layout"},panel("Knowledge network",el("div",{},el("div",{class:"graph-stage"},chartNode),el("div",{class:"path-row"},source,target,hops,button("Find path",findPath)),note),[lib,search]),details),el("div",{class:"row",style:"margin-bottom:20px"},classFilter,relationFilter,button("Reset graph",() => {if(graph){classFilter.value="";relationFilter.value="";paint(graph);}},true),status),panel("Evidence query",el("div",{},el("div",{class:"evidence-filters"},queryText,from,to,channel,button("Query",() => queryEvidence())),results,el("div",{class:"list-actions"},more))),el("p",{class:"hint"},t("The graph is read-only. Queries do not alter stored evidence.")));
    if(lib.value) await load();
  }
  async function configurationPage(version) {
    if(!state.config) {const config=await api("configuration");if(version !== state.version)return;state.config=config;}
    const config=state.config;
    state.draft ||= {models:{...config.models,apiKey:""},channels:Object.fromEntries(config.channels.map(c => [c.id,{title:c.title,statement:c.statement,dateWindowDays:c.dateWindowDays,rules:JSON.stringify(c.rules,null,2)}])),schemas:Object.fromEntries(config.libraries.map(lib => [lib.id,lib.schema])),prompts:Object.fromEntries(Object.entries(config.prompts).map(([key,value]) => [key,value.value])),clearApiKey:false};
    const draft=state.draft;
    const status=el("span",{class:"save-status","aria-live":"polite"});
    const body=el("div");
    function input(object,key,type="text") {return el("input",{type,value:object[key],oninput:event => object[key]=type === "number" ? Number(event.target.value) : event.target.value});}
    function textarea(object,key,className="") {return el("textarea",{class:className,value:object[key],oninput:event => object[key]=event.target.value,"aria-label":key});}
    function renderTab() {
      tabs.querySelectorAll("button").forEach(n => n.classList.toggle("active",n.dataset.tab === state.configTab));
      if(state.configTab === "models") {
        const apiKey=input(draft.models,"apiKey","password");apiKey.autocomplete="new-password";apiKey.placeholder=t(config.models.keyConfigured ? "Configured; leave blank to keep" : "Not configured");
        const clear=el("input",{type:"checkbox",checked:draft.clearApiKey,onchange:event => draft.clearApiKey=event.target.checked});
        body.replaceChildren(panel("Models",el("div",{class:"panel-body"},el("p",{class:"hint",style:"margin-bottom:20px"},t("Provider settings are shared by the server's extraction models.")),el("div",{class:"form-grid"},field("Provider endpoint",input(draft.models,"baseUrl","url"),"",true),field("Selection model",input(draft.models,"selected")),field("Ontology model",input(draft.models,"ontology")),field("Fallback model",input(draft.models,"fallback")),field("Model API key",apiKey),field("Concurrency",input(draft.models,"concurrency","number")),field("Timeout (seconds)",input(draft.models,"timeoutSeconds","number"))),el("label",{class:"inline-check"},clear,t("Clear saved API key")))));
      } else if(state.configTab === "channels") {
        body.replaceChildren(...config.channels.map(channel => {
          const value=draft.channels[channel.id];
          const days=el("input",{type:"number",min:1,value:value.dateWindowDays ?? "",oninput:event => value.dateWindowDays=event.target.value === "" ? null : Number(event.target.value)});
          return panel(channel.title,el("div",{class:"panel-body"},el("p",{class:"hint",style:"margin-bottom:18px"},channel.id+" · "+channel.schemaRef),field("Title",input(value,"title")),field("Statement",textarea(value,"statement")),field("Publication window (days)",days,"Blank means no publication window."),el("details",{},el("summary",{},t("Advanced channel rules (JSON)")),field("Advanced channel rules (JSON)",textarea(value,"rules","code"),"Rules are evaluated by the current extraction pipeline."))));
        }));
      } else if(state.configTab === "schemas") {
        body.replaceChildren(...config.libraries.map(lib => panel(lib.title,el("div",{class:"panel-body"},el("div",{class:"library-summary"},el("span",{},lib.id),el("span",{},"SHA256 · "+lib.schemaId.slice(0,12))),field("Turtle schema",textarea(draft.schemas,lib.id,"code schema-editor"),"Edit labels, classes and predicate constraints. Existing graphs are retained."),el("p",{class:"hint"},t("Invalid Turtle or unknown schema references are rejected before saving."))))));
      } else {
        body.replaceChildren(el("div",{class:"note settings-banner"},t("Built-in instructions are generic English. Custom instructions may use any language.")),...Object.entries(config.prompts).map(([key,value]) => {
          const editor=textarea(draft.prompts,key,"code prompt-editor");
          const badge=el("span",{class:"tag"},t(draft.prompts[key] === value.default ? "Built-in default" : "Customized"));
          editor.addEventListener("input",() => badge.textContent=t(editor.value === value.default ? "Built-in default" : "Customized"));
          const reset=button("Restore built-in instructions",() => {editor.value=draft.prompts[key]=value.default;badge.textContent=t("Built-in default");},true);
          return panel(t(key),el("div",{class:"panel-body"},el("p",{class:"hint",style:"margin-bottom:12px"},key),editor,el("p",{class:"hint section-gap"},t("Keep each stage's response format and evidence constraints."))),[badge,reset]);
        }));
      }
    }
    const tabs=el("div",{class:"tabs"},[["models","Models"],["channels","Channel statements"],["schemas","Schemas"],["prompts","Prompts"]].map(([key,title]) => el("button",{type:"button","data-tab":key,onclick:() => {state.configTab=key;renderTab();}},t(title))));
    const save=button("Save & apply",async() => {
      save.disabled=true;status.className="save-status";status.textContent=t("Saving and applying…");banner("");
      try {
        const models={...draft.models};delete models.keyConfigured;
        const channels=Object.fromEntries(Object.entries(draft.channels).map(([key,value]) => [key,{...value,rules:JSON.parse(value.rules || "{}")} ]));
        const prompts=Object.fromEntries(Object.entries(draft.prompts).map(([key,value]) => [key,!value.trim() || value === config.prompts[key].default ? null : value]));
        const next=await api("configuration",{revision:config.revision,models,channels,schemas:draft.schemas,prompts,clearApiKey:draft.clearApiKey},"PUT");
        if(version !== state.version)return;
        state.config=next;state.draft=null;status.className="save-status success";status.textContent=t("Saved and applied");
        await configurationPage(version);
        const message=$("#content .save-status");if(message){message.className="save-status success";message.textContent=t("Saved and applied");}
      } catch(error) {status.className="save-status error";status.textContent=error.message;banner(error.message);}
      finally {save.disabled=false;}
    });
    const reload=button("Reload settings",() => {state.config=null;state.draft=null;route();},true);
    $("#content").replaceChildren(heading("Configuration","Models, channel statements, schemas and personalized prompts.",[reload]),el("div",{class:"note settings-banner"},t("Saved configuration is applied to this OSBI server when it is idle and is retained after restart. Existing material is not automatically rescreened or rebuilt.")),el("p",{class:"hint",style:"margin-bottom:18px"},t("Configuration is shared across this server's data networks.")),el("div",{class:"form-actions"},save,status),tabs,body);
    renderTab();
  }
  async function route() {
    const version=++state.version;
    state.chart?.dispose();state.chart=null;state.graph=null;
    const page=["overview","nodes","graph","configuration"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "overview";
    const labels={overview:"Overview",nodes:"Reporting nodes",graph:"Graph & query",configuration:"Configuration"};
    document.documentElement.lang=state.language === "zh" ? "zh-CN" : "en";
    document.querySelectorAll("[data-i18n]").forEach(node => node.textContent=t(node.dataset.i18n));
    document.querySelectorAll("[data-page]").forEach(node => node.classList.toggle("active",node.dataset.page === page));
    $("#page-name").textContent=t(labels[page]);$("#language").value=state.language;
    document.title=t(labels[page])+" · OSBI Server";banner("");
    $("#content").replaceChildren(el("div",{class:"loading"},t("Loading…")));
    try {await ({overview:overviewPage,nodes:nodesPage,graph:graphPage,configuration:configurationPage})[page](version);}catch(error){if(version === state.version){banner(error.message);$("#content").replaceChildren(empty("Data network is unavailable",error.message));}}
  }
  $("#network").addEventListener("change",event => {state.net=event.target.value;state.library="";state.overview=null;route();});
  $("#language").addEventListener("change",event => {state.language=event.target.value;localStorage.setItem("osbi_server_language",state.language);route();});
  $("#logout").addEventListener("click",async() => {try {await api("logout",{});location.replace("/dashboard/");}catch(error){banner(error.message);}});
  window.addEventListener("hashchange",route);window.addEventListener("resize",() => state.chart?.resize());
  (async() => {try {const result=await api("networks");$("#network").replaceChildren(...result.items.map(item => el("option",{value:item.id},item.title)));state.net=result.items[0]?.id || "default";await route();}catch(error){banner(error.message);}})();
})();
