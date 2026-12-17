"""Durable page workers and per-profile browser mode coordination."""
import asyncio
from collections import Counter, defaultdict, deque
from contextlib import nullcontext
import json
import logging
import secrets
import time

import feedparser
import httpx
from osbi_contracts.storage import encode, digest
from osbi_contracts.urls import canonical_url
from hunters import hunter_for
from .browser import BrowserError
from .domain_policy import base_domain, page_capacity, DOMAIN_GAP_MS, RETRY_DELAYS_MS, WECHAT_DOMAIN
from .material_urls import attachment_url, forbidden_url
from .models import ClientConfig, Source

RUN_TIMEOUT_SECONDS = 3 * 3600
PROFILE_SWITCH_RETRY_SECONDS = (5, 15)
PROFILE_SWITCH_TIMEOUT_SECONDS = 160
TERMINAL = {"succeeded", "failed", "cancelled"}
PAGE_TERMINAL = {"done", "failed", "cancelled"}
logger = logging.getLogger(__name__)


class Acquisition:
    def __init__(self, daemon):
        self.daemon = daemon
        self.state = daemon.state
        self.switching = set()
        self.transitions = {}
        self.locks = defaultdict(asyncio.Lock)
        self.background = set()
        self.probes = {}
        self.cleanups = set()
        self.last_profile = ""
        self.retired = set()

    def spawn(self, work):
        task = asyncio.create_task(work)
        self.background.add(task)
        def done(future):
            self.background.discard(future)
            if not future.cancelled():
                error = future.exception()
                if error:
                    self.state.event("browser_control_error", "浏览器后台操作失败", level="warning", details={"type": type(error).__name__})
        task.add_done_callback(done)
        return task

    def profile(self, name):
        self.state.execute("INSERT OR IGNORE INTO browser_profiles(profile,updated) VALUES (?,?)", (name, time.time()))
        return self.state.one("SELECT * FROM browser_profiles WHERE profile=?", (name,))

    def active(self, run_id):
        row = self.state.one("SELECT * FROM runs WHERE id=?", (run_id,))
        if not row or row["state"] in TERMINAL:
            return False
        if not row["automatic_expired"] and time.time() >= (row["deadline"] or row["created"] + RUN_TIMEOUT_SECONDS):
            self.expire_automatic(run_id)
            return self.state.one("SELECT state FROM runs WHERE id=?", (run_id,))["state"] not in TERMINAL
        return True

    def expire_automatic(self, run_id):
        """Preserve independent manual work and already captured submissions."""
        if not self.state.one("SELECT 1 FROM acquisition_pages WHERE run_id=? AND lane='manual'", (run_id,)):
            self.cancel(run_id, "信源本次执行已达到 3 小时上限")
            return
        self.state.execute("UPDATE runs SET automatic_expired=1 WHERE id=?", (run_id,))
        pages = self.state.rows("SELECT id FROM acquisition_pages WHERE run_id=? AND lane='automatic' AND state NOT IN ('done','failed','cancelled')", (run_id,))
        self.state.execute("UPDATE acquisition_pages SET state='cancelled',prompt='',error='正常采集已达到 3 小时上限' WHERE run_id=? AND lane='automatic' AND state NOT IN ('done','failed','cancelled')", (run_id,))
        for page in pages:
            task = self.daemon.running.get(page["id"])
            if task and (not self._in_loop() or task is not asyncio.current_task()):
                task.cancel()
        self.state.event("automatic_expired", "正常采集已达到 3 小时上限，人工队列和已采集材料的提交保留", run_id=run_id, level="warning")
        self.refresh(run_id)

    def scope(self, page_id, browser):
        factory = getattr(self.daemon.browser, "page_scope", None)
        return factory(page_id, browser.get("runtimeGeneration")) if factory else nullcontext()

    def save_browser(self, page_id, browser, *, step=None):
        if step is None:
            self.state.execute("UPDATE acquisition_pages SET browser=?,updated=? WHERE id=? AND state NOT IN ('done','failed','cancelled') AND generation=?",
                               (encode(browser), time.time(), page_id, browser.get('epoch', 0)))
        else:
            self.state.execute("UPDATE acquisition_pages SET browser=?,step=?,updated=? WHERE id=? AND state NOT IN ('done','failed','cancelled') AND generation=?",
                               (encode(browser), step, time.time(), page_id, browser.get('epoch', 0)))

    def seed(self, row):
        browser = json.loads(row["browser"])
        source = Source.model_validate(json.loads(row["source"]))
        if row["automatic_expired"]:
            return
        if not browser.get("pageQueueReady"):
            self.profile(source.profile)
            browser["pageQueueReady"] = True
            self.state.execute("UPDATE runs SET browser=?,deadline=CASE WHEN deadline=0 THEN created+? ELSE deadline END WHERE id=?",
                               (encode(browser), RUN_TIMEOUT_SECONDS, row["id"]))
            if source.kind in {"mp", "rss"} and not browser.get("hunter_discovered") and not browser.get("rss_discovered"):
                self.enqueue(row["id"], source.url, kind="discovery")
                return
        discovery = self.state.one("SELECT 1 FROM acquisition_pages WHERE run_id=? AND kind='discovery' AND state NOT IN ('done','failed','cancelled')", (row["id"],))
        if discovery:
            return
        current = self.state.one("SELECT * FROM runs WHERE id=?", (row["id"],))
        config = ClientConfig.model_validate(json.loads(row["config"]))
        visited = json.loads(current["visited"])
        aliases = set(json.loads(current["browser"]).get("visitedAliases", []))
        outstanding = self.state.one("SELECT count(*) n FROM acquisition_pages WHERE run_id=? AND kind='page' AND state NOT IN ('done','failed','cancelled')", (row["id"],))["n"]
        budget = max(0, config.maxUrls - len(visited) - outstanding)
        for url in json.loads(current["queue"]):
            key = canonical_url(url)
            if key in aliases or key in {canonical_url(u) for u in visited}:
                continue
            if attachment_url(url) or (url != source.url and forbidden_url(url, config.forbiddenDomains)):
                self.drop_url(row["id"], url)
                continue
            if self.state.one("SELECT 1 FROM acquisition_pages WHERE run_id=? AND url_key=?", (row["id"], key)):
                continue
            if not budget:
                break
            self.enqueue(row["id"], url)
            budget -= 1

    def enqueue(self, run_id, url, *, kind="page"):
        now = time.time()
        page_id = "page_" + secrets.token_hex(12)
        self.state.execute("INSERT OR IGNORE INTO acquisition_pages(id,run_id,url,url_key,kind,created,updated) VALUES (?,?,?,?,?,?,?)",
                           (page_id, run_id, url, canonical_url(url), kind, now, now))

    def drop_url(self, run_id, url):
        row = self.state.one("SELECT queue FROM runs WHERE id=?", (run_id,))
        queue = [u for u in json.loads(row["queue"]) if canonical_url(u) != canonical_url(url)]
        self.state.execute("UPDATE runs SET queue=? WHERE id=?", (encode(queue), run_id))

    def refresh(self, run_id):
        if not self.active(run_id):
            return
        run = self.state.one("SELECT * FROM runs WHERE id=?", (run_id,))
        pages = self.state.rows("SELECT * FROM acquisition_pages WHERE run_id=?", (run_id,))
        states = Counter(page["state"] for page in pages)
        prompt = next((page for page in pages if page["state"] == "waiting_for_user"), None)
        outstanding = self.state.one("SELECT count(*) n FROM outbox WHERE run_id=? AND state NOT IN ('done','failed','cancelled')", (run_id,))["n"]
        error = ""
        if prompt:
            state, error = "waiting_for_user", prompt["error"]
        elif states["interrupted"]:
            state = "interrupted"
            error = next(page["error"] for page in pages if page["state"] == "interrupted")
        elif states["running"]:
            state = "running"
        elif any(page["state"] == "pending" and page["lane"] == "automatic" for page in pages):
            state = "pending"
        elif outstanding:
            state = "waiting_server"
        elif any(page["lane"] == "manual" and page["state"] == "pending" for page in pages):
            state = "waiting_manual"
        else:
            failed = states["failed"] or any(page["state"] == "cancelled" and page["error"] for page in pages) or self.state.one("SELECT 1 FROM outbox WHERE run_id=? AND state='failed'", (run_id,))
            state = "failed" if failed else "succeeded"
            if failed:
                submission = self.state.one("SELECT error FROM outbox WHERE run_id=? AND state='failed' AND error!='' ORDER BY rowid LIMIT 1", (run_id,))
                error = next((p["error"] for p in pages if p["state"] in {"failed", "cancelled"} and p["error"]),
                             submission["error"] if submission else "共享服务处理失败")
        self.state.execute("UPDATE runs SET state=?,prompt=?,error=?,updated=? WHERE id=? AND state NOT IN ('succeeded','failed','cancelled')",
                           (state, prompt["prompt"] if prompt else "", error, time.time(), run_id))
        if state in TERMINAL:
            self.state.event("run_finished" if state == "succeeded" else "run_failed",
                             "采集与筛选处理已完成" if state == "succeeded" else "采集任务已结束，存在失败记录",
                             run_id=run_id, details={"error": error} if state == "failed" else None)

    def cancel(self, run_id, reason="任务已取消", *, terminal="cancelled"):
        row = self.state.one("SELECT state FROM runs WHERE id=?", (run_id,))
        if not row or row["state"] in TERMINAL:
            return
        self.state.execute("UPDATE runs SET state=?,prompt='',error=?,updated=? WHERE id=?", (terminal, reason, time.time(), run_id))
        self.state.execute("UPDATE acquisition_pages SET state='cancelled',prompt='' WHERE run_id=? AND state NOT IN ('done','failed','cancelled')", (run_id,))
        self.state.execute("UPDATE outbox SET state='cancelled' WHERE run_id=? AND state NOT IN ('done','failed','cancelled')", (run_id,))
        for page in self.state.rows("SELECT id FROM acquisition_pages WHERE run_id=?", (run_id,)):
            task = self.daemon.running.get(page["id"])
            if task and (not self._in_loop() or task is not asyncio.current_task()):
                task.cancel()
            probe = self.probes.get(page["id"])
            if probe:
                probe.cancel()
        for out_id, task in getattr(self.daemon, "submitting", {}).items():
            owner = self.state.one("SELECT run_id FROM outbox WHERE id=?", (out_id,))
            if owner and owner["run_id"] == run_id:
                task.cancel()
        self.state.event("run_cancelled" if terminal == "cancelled" else "run_failed", reason, run_id=run_id, level="warning")

    @staticmethod
    def _in_loop():
        try:
            asyncio.get_running_loop()
            return True
        except RuntimeError:
            return False

    def profile_pages(self, profile):
        return self.state.rows("SELECT p.* FROM acquisition_pages p JOIN runs r ON r.id=p.run_id WHERE json_extract(r.source,'$.profile')=? AND r.state NOT IN ('succeeded','failed','cancelled') AND p.state NOT IN ('done','failed','cancelled') ORDER BY p.manual_queued,p.created,p.id", (profile,))

    def automatic_busy(self, profile):
        if any(page["lane"] == "automatic" and page["state"] in {"pending", "running"} for page in self.profile_pages(profile)):
            return True
        # A selection response can discover more automatic URLs. Drain it first.
        return bool(self.state.one("SELECT 1 FROM outbox o JOIN runs r ON r.id=o.run_id WHERE json_extract(r.source,'$.profile')=? AND r.automatic_expired=0 AND r.state NOT IN ('succeeded','failed','cancelled') AND o.state NOT IN ('done','failed','cancelled') AND o.links_applied=0", (profile,)))

    def worker_busy(self, profile):
        for page_id, task in self.daemon.running.items():
            if task.done():
                continue
            owner = self.state.one("SELECT r.source FROM acquisition_pages p JOIN runs r ON r.id=p.run_id WHERE p.id=?", (page_id,))
            if owner and json.loads(owner["source"])["profile"] == profile:
                return True
        return False

    def clear_manual(self, profile, reason="人工等待超时，该 Profile 当前人工队列已作废"):
        # No await between taking the queue snapshot and retiring every item.
        pages = [page for page in self.profile_pages(profile) if page["lane"] == "manual"]
        mode = self.profile(profile)
        stopping = bool(pages) and (mode["mode"] == "headed" or bool(mode["switch_target"]))
        with self.state.transaction() as conn:
            for page in pages:
                conn.execute("UPDATE acquisition_pages SET state='cancelled',prompt='',error=?,updated=? WHERE id=?", (reason, time.time(), page["id"]))
            if stopping:
                conn.execute("UPDATE browser_profiles SET mode='manual_stopping',generation=generation+1,return_page='',sticky=0,switch_target='',switch_attempts=0,switch_next_at=0,updated=0 WHERE profile=?", (profile,))
        if stopping and self._in_loop() and profile not in self.switching:
            self.switching.add(profile)
            self.spawn(self.stop_manual_profile(profile))
        for page in pages:
            task = self.daemon.running.get(page["id"])
            if task:
                task.cancel()
            probe = self.probes.get(page["id"])
            if probe:
                probe.cancel()
        for run_id in {page["run_id"] for page in pages}:
            self.refresh(run_id)
        self.state.event("manual_queue_expired", reason, level="warning", details={"profile": profile, "pageIds": [page["id"] for page in pages]})

    async def stop_manual_profile(self, profile):
        try:
            async with self.locks[profile]:
                await self.daemon.browser.command(profile, "profile.stop")
                self.state.execute("UPDATE browser_profiles SET mode='headless',updated=? WHERE profile=? AND mode='manual_stopping'", (time.time(), profile))
                self.state.execute("UPDATE acquisition_pages SET browser='{}' WHERE lane='manual' AND state='cancelled' AND run_id IN (SELECT id FROM runs WHERE json_extract(source,'$.profile')=?)", (profile,))
        except BrowserError as error:
            self.state.execute("UPDATE browser_profiles SET updated=? WHERE profile=?", (time.time(), profile))
            logger.exception("Failed to stop browser profile %s", profile)
            self.state.event("browser_control_error", "关闭该 Profile 失败，稍后重试", level="warning",
                             details={"profile": profile, "type": type(error).__name__, "code": error.code,
                                      "action": "profile.stop", "error": str(error)})
        finally:
            self.switching.discard(profile)

    def expire(self):
        now = time.time()
        expired_profiles = set()
        for page in self.state.rows("SELECT p.*,r.config,r.source FROM acquisition_pages p JOIN runs r ON r.id=p.run_id WHERE p.lane='manual' AND (p.prompt_started>0 OR p.manual_started>0) AND p.state NOT IN ('done','failed','cancelled') AND r.state NOT IN ('succeeded','failed','cancelled')"):
            config = ClientConfig.model_validate(json.loads(page["config"]))
            profile = json.loads(page["source"])["profile"]
            started = page["prompt_started"] or page["manual_started"]
            if profile not in expired_profiles and now >= started + config.humanPromptTimeoutSeconds:
                expired_profiles.add(profile)
                self.clear_manual(profile, "人工等待超时，该 Profile 当前人工队列已作废" if page["prompt_started"] else "人工页面未能就绪，该 Profile 当前人工队列已超时作废")
        for row in self.state.rows("SELECT id FROM runs WHERE automatic_expired=0 AND state NOT IN ('succeeded','failed','cancelled') AND (CASE WHEN deadline=0 THEN created+? ELSE deadline END)<=?", (RUN_TIMEOUT_SECONDS, now)):
            self.expire_automatic(row["id"])

    def advance_profiles(self):
        for mode in self.state.rows("SELECT * FROM browser_profiles"):
            profile = mode["profile"]
            if profile in self.switching:
                continue
            if mode["mode"] == "manual_stopping":
                if time.time() >= mode["updated"] + 5:
                    self.switching.add(profile)
                    self.spawn(self.stop_manual_profile(profile))
                continue
            if self.worker_busy(profile):
                continue
            pages = self.profile_pages(profile)
            manual = [page for page in pages if page["lane"] == "manual"]
            if manual and (mode["mode"] == "headed" or not self.automatic_busy(profile)):
                first = next((page for page in manual if page["id"] == mode["return_page"]), manual[0])
                self.start_manual(first["id"])
            if mode["switch_target"]:
                if time.time() >= mode["switch_next_at"]:
                    headed = mode["switch_target"] == "headed" and bool(manual)
                    self.switching.add(profile)
                    self.spawn(self.switch(profile, manual[0]["id"] if headed else "", headed=headed))
                continue
            if mode["mode"] == "headless" and manual and not self.automatic_busy(profile):
                if manual[0]["state"] == "pending":
                    self.switching.add(profile)
                    self.spawn(self.switch(profile, manual[0]["id"], headed=True))
            elif mode["mode"] == "headed" and not manual:
                self.switching.add(profile)
                self.spawn(self.switch(profile, "", headed=False))

    def start_manual(self, page_id):
        # Start only on admission to the manual phase, never on FIFO enqueue.
        self.state.execute("UPDATE acquisition_pages SET manual_started=? WHERE id=? AND lane='manual' AND manual_started=0 AND prompt_started=0 AND state NOT IN ('done','failed','cancelled')", (time.time(), page_id))

    def candidates(self):
        choices = defaultdict(deque)
        occupied = set()
        for mode in self.state.rows("SELECT * FROM browser_profiles ORDER BY profile"):
            profile = mode["profile"]
            if mode["switch_target"]:
                continue
            pages = self.profile_pages(profile)
            if mode["mode"] == "headed":
                manual = [page for page in pages if page["lane"] == "manual"]
                if not manual:
                    continue
                first = next((page for page in manual if page["id"] == mode["return_page"]), manual[0])
                if first["state"] == "pending":
                    choices[profile].append(first)
                elif first["state"] in {"waiting_for_user", "interrupted"}:
                    occupied.add(profile)
            elif mode["mode"] == "headless":
                choices[profile].extend(sorted((page for page in pages if page["lane"] == "automatic" and page["state"] == "pending"), key=lambda page: (-page["priority"], page["updated"], page["created"])))
        return choices, occupied

    def schedule(self, config):
        self.expire()
        self.daemon.running = {key: task for key, task in self.daemon.running.items() if not task.done()}
        runs = self.state.rows("SELECT * FROM runs WHERE state NOT IN ('succeeded','failed','cancelled') AND (state!='interrupted' OR EXISTS(SELECT 1 FROM acquisition_pages p WHERE p.run_id=runs.id)) ORDER BY created")
        for run in runs:
            self.seed(run)
        self.advance_profiles()
        backlog = self.state.one("SELECT count(*) n FROM outbox WHERE state NOT IN ('done','failed','cancelled')")["n"]
        if backlog >= config.maxPendingSubmissions:
            return
        capacity = page_capacity(source.profile for source in config.sources)
        active = self.state.rows("SELECT p.*,r.source FROM acquisition_pages p JOIN runs r ON r.id=p.run_id WHERE p.state='running' AND r.state NOT IN ('succeeded','failed','cancelled')")
        active_profiles = Counter(json.loads(p["source"])["profile"] for p in active)
        active_domains = Counter(base_domain(p["url"]) for p in active)
        candidates, occupied = self.candidates()
        order = deque(sorted(candidates))
        if self.last_profile in order:
            order.rotate(-order.index(self.last_profile)-1)
        admitted = len(self.daemon.running) + len(occupied)
        while order and admitted < capacity:
            profile = order.popleft()
            if profile in self.switching or profile in occupied:
                continue
            mode = self.profile(profile)
            if mode["mode"] == "headed" and (active_profiles[profile] or self.worker_busy(profile)):
                continue
            selected = None
            for page in candidates[profile]:
                if page["id"] in self.daemon.running or (page["id"] in self.probes and not self.probes[page["id"]].done()):
                    continue
                browser = json.loads(page["browser"])
                domain = base_domain(page["url"])
                resuming = browser.get("pageReady") or page["lane"] == "manual"
                cooldown = self.state.one("SELECT next_at FROM domain_cooldowns WHERE domain=?", (domain,))
                not_before = browser.get("retryNotBefore", 0)
                if not resuming:
                    not_before = max(not_before, self.daemon._domain_gap.get(domain, 0), cooldown["next_at"] if cooldown else 0)
                if active_domains[domain] >= config.domainConcurrency.limit_for(domain) or time.time() < not_before:
                    continue
                selected = page
                break
            if selected is None:
                continue
            candidates[profile].remove(selected)
            if selected["lane"] == "manual":
                self.state.execute("UPDATE browser_profiles SET return_page=? WHERE profile=?", (selected["id"], profile))
            self.state.execute("UPDATE acquisition_pages SET state='running',updated=?,generation=? WHERE id=? AND state='pending'", (time.time(), mode['generation'], selected["id"]))
            self.daemon.running[selected["id"]] = asyncio.create_task(self.process(selected["id"]))
            self.last_profile = profile
            admitted += 1
            active_profiles[profile] += 1
            active_domains[base_domain(selected["url"])] += 1
            self.daemon._domain_gap[base_domain(selected["url"])] = time.time() + DOMAIN_GAP_MS / 1000
            self.refresh(selected["run_id"])
            if candidates[profile]:
                order.append(profile)

    async def acquire_next(self, run_id):
        if not self.active(run_id):
            return
        run = self.state.one("SELECT * FROM runs WHERE id=?", (run_id,))
        self.seed(run)
        profile = json.loads(run["source"])["profile"]
        pages = self.profile_pages(profile)
        mode = self.profile(profile)
        manual = [page for page in pages if page["lane"] == "manual"]
        if mode["mode"] == "headless" and manual and manual[0]["state"] == "pending" and not self.automatic_busy(profile) and not self.worker_busy(profile) and time.time() >= mode["switch_next_at"]:
            self.start_manual(manual[0]["id"])
            await self.switch(profile, manual[0]["id"], headed=True)
        choices, _ = self.candidates()
        page = next((page for page in choices[profile] if page["run_id"] == run_id), None)
        if page:
            self.state.execute("UPDATE acquisition_pages SET state='running' WHERE id=?", (page["id"],))
            if page["lane"] == "manual":
                self.state.execute("UPDATE browser_profiles SET return_page=? WHERE profile=?", (page["id"], profile))
            await self.process(page["id"])
        else:
            self.refresh(run_id)

    async def discover(self, run, source, config):
        browser = json.loads(run["browser"])
        if source.kind == "mp":
            await self.daemon._discover_catalog(run["id"], source, config, browser, hunter_for(source.kind))
        else:
            scope = digest(["rss-feed/v1", source.profile])
            cached = None if browser.get("forceRefresh") else self.daemon.cache.capture_get(source.url, scope, config.captureCache)
            if cached:
                urls = cached["feedUrls"]
            else:
                async with httpx.AsyncClient(timeout=config.timeoutSeconds, follow_redirects=True, trust_env=False) as client:
                    response = await client.get(source.url)
                    response.raise_for_status()
                urls = list(dict.fromkeys(entry.link for entry in feedparser.parse(response.content).entries if canonical_url(getattr(entry, "link", ""))))
                if urls:
                    self.daemon.cache.capture_put(source.url, scope, {"feedUrls": urls}, config.captureCache)
            urls = [url for url in urls if not forbidden_url(url, config.forbiddenDomains)][:config.maxUrls]
            if not urls:
                raise ValueError("RSS 未返回有效文章链接")
            if self.active(run["id"]):
                browser.update(rss_discovered=True, pageQueueReady=True)
                self.state.execute("UPDATE runs SET queue=?,browser=? WHERE id=?", (encode(urls), encode(browser), run["id"]))

    async def process(self, page_id):
        page = self.state.one("SELECT * FROM acquisition_pages WHERE id=?", (page_id,))
        run_id = page["run_id"]
        if not self.active(run_id):
            return
        run = self.state.one("SELECT * FROM runs WHERE id=?", (run_id,))
        source = Source.model_validate(json.loads(run["source"]))
        config = ClientConfig.model_validate(json.loads(run["config"]))
        profile = source.profile
        epoch = self.profile(profile)["generation"]
        browser = json.loads(page["browser"])
        browser["epoch"] = epoch
        parent_browser = json.loads(run["browser"])
        cache_scope = ""
        capture_revision = None
        failure_cached = False
        self.state.execute("UPDATE acquisition_pages SET generation=? WHERE id=?", (epoch, page_id))
        try:
            # Persisted page jobs may predate the attachment admission rule.
            if page['kind'] == 'page' and attachment_url(page['url']):
                self.drop_url(run_id, page['url'])
                self.state.execute("UPDATE acquisition_pages SET state='done',prompt='',error='' WHERE id=?", (page_id,))
                self.state.event('attachment_skipped', '已跳过附件链接', run_id=run_id,
                                 details={'url': page['url']})
                return
            if page["kind"] == "discovery":
                await self.discover(run, source, config)
                current = self.state.one("SELECT state FROM runs WHERE id=?", (run_id,))
                self.state.execute("UPDATE acquisition_pages SET state=? WHERE id=? AND state!='cancelled'",
                                   ("failed" if current["state"] == "failed" else "done", page_id))
                return
            config.headless = self.profile(profile)["mode"] == "headless"
            if config.headless and page["url"] == source.url and any(step.action == "wait_for_user" for step in source.steps):
                await self.defer_manual(page_id, "信源包含人工操作，已加入该 Profile 的人工队列", browser)
                return
            with self.scope(page_id, browser):
                first = page["url"] == source.url
                cache_scope = self.daemon.cache.scope(source, config, first)
                capture_revision = self.daemon.cache.capture_revision()
                material = None
                if not parent_browser.get("forceRefresh") and not browser.get("pageReady") and page["step"] == 0:
                    failure = self.daemon.cache.capture_failure_get(page["url"], cache_scope, config.captureCache, revision=capture_revision)
                    if failure:
                        failure_cached = True
                        raise BrowserError(failure["code"], failure["message"])
                    material = self.daemon.cache.capture_get(page["url"], cache_scope, config.captureCache)
                if material is None:
                    if browser.get("replayConfirmation") and not browser.get("confirmed"):
                        await self.capture_confirmation(page, source, config, browser)
                        return
                    material = await self.capture(page, source, config, browser, parent_browser)
                    if material is None:
                        return
                    if not self.page_active(page_id, run_id, epoch):
                        return
                    self.daemon.cache.capture_put(page["url"], cache_scope, material, config.captureCache)
                    self.state.execute("UPDATE domain_cooldowns SET strikes=0 WHERE domain=?", (base_domain(page["url"]),))
                else:
                    self.state.event("capture_cached", "复用本地页面缓存，跳过浏览器抓取", run_id=run_id)
                if not self.page_active(page_id, run_id, epoch):
                    return
                fresh = self.state.one("SELECT * FROM runs WHERE id=?", (run_id,))
                await self.daemon._submit_material(run_id, source, config, page["url"], material,
                                                   json.loads(fresh["queue"]), json.loads(fresh["visited"]), json.loads(fresh["browser"]))
                self.state.execute("UPDATE acquisition_pages SET state='done',prompt='',error='' WHERE id=? AND state='running'", (page_id,))
            await self.finish_verification(profile, page_id)
        except asyncio.CancelledError:
            raise
        except BrowserError as error:
            if not self.page_active(page_id, run_id, epoch):
                return
            if error.code in {"CAPTURE_PARTIAL", "CAPTURE_UNSUPPORTED"}:
                if error.code == "CAPTURE_UNSUPPORTED" and cache_scope and not failure_cached:
                    # Concurrent workers may both have missed the record before capture.
                    known = self.daemon.cache.capture_failure_get(page["url"], cache_scope, config.captureCache, revision=capture_revision)
                    self.daemon.cache.capture_failure_put(page["url"], cache_scope, error.code, str(error), config.captureCache, revision=capture_revision)
                    failure_cached = bool(known) and not parent_browser.get("forceRefresh")
                self.state.execute("UPDATE acquisition_pages SET state='failed',error=? WHERE id=?", (str(error), page_id))
                self.drop_url(run_id, page["url"])
                self.state.event("capture_failure_cached" if failure_cached else "capture_failed",
                                 "该页面已有解析失败记录，本次不重复告警" if failure_cached else str(error),
                                 run_id=run_id, level="info" if failure_cached else "warning",
                                 details={"code": error.code, "url": page["url"]})
                await self.finish_verification(profile, page_id)
            elif error.code == "OUTCOME_UNKNOWN":
                self.state.execute("UPDATE acquisition_pages SET state='interrupted',error='交互结果未知，请检查后确认继续',browser=? WHERE id=?", (encode(browser), page_id))
            elif error.code == "VERIFICATION_REQUIRED":
                if config.headless:
                    await self.defer_manual(page_id, str(error), browser)
                else:
                    message = "请完成验证，并确认可以重新执行结果未知的信源交互步骤后继续" if browser.get("replayConfirmation") else str(error)
                    self.prompt(page_id, message, browser)
            elif error.code in {"STALE_GENERATION", "RUNTIME_UPGRADE_REQUIRED"}:
                self.state.execute("UPDATE acquisition_pages SET state='interrupted',browser='{}',step=0,error=? WHERE id=?", (str(error) + "；页面已失效，确认可以重新执行信源步骤后继续", page_id))
            else:
                retries = browser.get("captureRetries", 0)
                if error.code != "CAPTURE_EMPTY" and retries < len(RETRY_DELAYS_MS):
                    browser["captureRetries"] = retries + 1
                    browser["retryNotBefore"] = time.time() + RETRY_DELAYS_MS[retries] / 1000
                    self.state.execute("UPDATE acquisition_pages SET state='pending',browser=? WHERE id=?", (encode(browser), page_id))
                    self.state.event("capture_retry", "页面采集失败，稍后重试", run_id=run_id, details={"code": error.code, "url": page["url"]})
                else:
                    self.state.execute("UPDATE acquisition_pages SET state='failed',error=? WHERE id=?", (str(error), page_id))
                    self.drop_url(run_id, page["url"])
        except Exception as error:
            if self.page_active(page_id, run_id, epoch):
                self.state.execute("UPDATE acquisition_pages SET state='failed',error=? WHERE id=?", (f"页面采集失败：{type(error).__name__}", page_id))
                self.drop_url(run_id, page["url"])
        finally:
            if profile not in self.switching and epoch == self.profile(profile)["generation"]:
                current = self.state.one("SELECT * FROM acquisition_pages WHERE id=?", (page_id,))
                if current and current["state"] in PAGE_TERMINAL:
                    await self.dispose(current, profile)
            if self.active(run_id):
                self.seed(self.state.one("SELECT * FROM runs WHERE id=?", (run_id,)))
                self.refresh(run_id)

    def page_active(self, page_id, run_id, epoch):
        if not self.active(run_id):
            return False
        run = self.state.one("SELECT source FROM runs WHERE id=?", (run_id,))
        profile = json.loads(run["source"])["profile"]
        page = self.state.one("SELECT state FROM acquisition_pages WHERE id=?", (page_id,))
        return epoch == self.profile(profile)["generation"] and page["state"] == "running"

    async def defer_manual(self, page_id, message, browser):
        page = self.state.one("SELECT * FROM acquisition_pages WHERE id=?", (page_id,))
        profile = json.loads(self.state.one("SELECT source FROM runs WHERE id=?", (page["run_id"],))["source"])["profile"]
        browser["replayConfirmation"] = browser.get("pendingStep", -1) >= 0
        self.state.execute("UPDATE acquisition_pages SET lane='manual',state='pending',manual_queued=CASE WHEN manual_queued=0 THEN ? ELSE manual_queued END,prompt='',prompt_started=0,step=0,error=?,browser=?,updated=? WHERE id=? AND state='running'",
                           (time.time(), message, encode(browser), time.time(), page_id))
        await self.dispose(self.state.one("SELECT * FROM acquisition_pages WHERE id=?", (page_id,)), profile)
        self.state.event("manual_queued", "内容已加入该 Profile 的人工队列，正常采集继续", run_id=page["run_id"], details={"profile": profile, "pageId": page_id, "url": page["url"]})

    async def capture_confirmation(self, page, source, config, browser):
        # Recreate the visible page without replaying an uncertain interaction.
        simple = source.model_copy(update={"steps": []})
        browser["manualStep"] = True
        await self.capture(page, simple, config, browser, {})
        self.prompt(page["id"], "交互结果未知；确认可以重新执行信源步骤后继续", browser)

    async def finish_verification(self, profile, page_id):
        mode = self.profile(profile)
        if mode["mode"] == "headed" and mode["return_page"] == page_id:
            # Keep the profile headed until its entire manual FIFO is drained.
            self.state.execute("UPDATE browser_profiles SET verified=?,return_page='' WHERE profile=?", (time.time(), profile))
            self.state.event("manual_finished", "人工项已处理，继续该 Profile 的人工队列", details={"profile": profile, "pageId": page_id})

    async def retire_legacy(self, session):
        # Older resident daemons understand session leases but not page leases.
        owners = self.state.rows("SELECT * FROM runs WHERE json_extract(source,'$.profile')=? OR json_extract(browser,'$.session')=?", (session, session))
        if any(row["state"] not in TERMINAL and not json.loads(row["browser"]).get("pageQueueReady") for row in owners):
            raise BrowserError("RUNTIME_UPGRADE_REQUIRED", "请先取消同一 Profile 尚未结束的旧版本任务")
        tokens = [None] + [json.loads(row["browser"]).get("lease") for row in owners if row["state"] in TERMINAL]
        for token in dict.fromkeys(tokens):
            try:
                await self.daemon.browser.command(session, "stop", {}, token)
                return {"running": False}
            except BrowserError as error:
                if error.code not in {"SESSION_BUSY", "LEASE_EXPIRED"}:
                    raise
        raise BrowserError("RUNTIME_UPGRADE_REQUIRED", "旧浏览器仍被其他操作占用，请关闭旧会话后继续")

    async def capture(self, page, source, config, browser, parent_browser):
        session, page_id = source.profile, page["id"]
        self.retired.discard(session)
        async with self.locks[session]:
            if session in self.switching:
                raise asyncio.CancelledError()
            status = await self.daemon.browser.command(session, "status")
            capabilities = status.get("capabilities")
            if status.get("running") and isinstance(capabilities, list) and "page.create" not in capabilities:
                status = await self.retire_legacy(session)
            if status.get("running") and status.get("headless") != config.headless:
                restart = getattr(self.daemon.browser, "restart_profile", None)
                if restart:
                    await restart(session, headed=not config.headless)
                else:
                    await self.daemon.browser.command(session, "profile.stop")
            await self.daemon.browser.command(session, "start", {"headless": config.headless}, headed=not config.headless)
        if browser.get("lease"):
            try:
                await self.daemon.browser.command(session, "lease.renew", {"ttlMs": 300000}, browser["lease"])
            except BrowserError as error:
                if error.code != "LEASE_EXPIRED":
                    raise
                browser.pop("lease", None)
        if not browser.get("lease"):
            lease = await self.daemon.browser.command(session, "lease.acquire", {"ttlMs": 300000})
            browser.update(lease=lease["leaseToken"], runtimeGeneration=lease.get("generation"))
        self.save_browser(page_id, browser)
        lease = browser["lease"]
        if not config.headless:
            await self.daemon.browser.command(session, "page.activate", {}, lease)
        if page["step"] == 0 and not browser.get("pageReady"):
            browser["pendingStep"] = -1
            self.save_browser(page_id, browser)
            await self.daemon.browser.command(session, "open", {"url": page["url"]}, lease)
            browser["pageReady"] = True
            browser.pop("pendingStep", None)
            self.save_browser(page_id, browser)
        for index, step in enumerate(source.steps if page["url"] == source.url else []):
            if index < page["step"]:
                continue
            if step.action == "wait_for_user":
                browser["manualStep"] = True
                self.save_browser(page_id, browser, step=index+1)
                self.prompt(page_id, step.text or "请完成操作后继续", browser)
                return None
            if step.action == "capture":
                break
            params = {key: value for key, value in step.model_dump().items() if key != "action" and value not in ("", None)}
            action = {"navigate": "open"}.get(step.action, step.action)
            if action == "wait":
                params = {"selector": step.selector} if step.selector else {"ms": step.ms}
            if action == "select":
                params["value"] = step.text
            browser["pendingStep"] = index
            self.save_browser(page_id, browser)
            await self.daemon.browser.command(session, action, params, lease)
            browser.pop("pendingStep", None)
            self.save_browser(page_id, browser, step=index+1)
        return await self.daemon._capture_with_partial_grace(
            session, page["url"], lease, parent_browser.get("seedMeta", {}).get(canonical_url(page["url"])),
            self.daemon._vision_enricher(config, page["run_id"]), config, browser, page["run_id"])

    def prompt(self, page_id, message, browser):
        page = self.state.one("SELECT * FROM acquisition_pages WHERE id=?", (page_id,))
        if not page or not self.active(page["run_id"]):
            return
        profile = json.loads(self.state.one("SELECT source FROM runs WHERE id=?", (page["run_id"],))["source"])["profile"]
        epoch = browser.get("epoch", page["generation"])
        if epoch != self.profile(profile)["generation"]:
            return
        browser["humanCheckAt"] = time.time()
        changed = self.state.execute("UPDATE acquisition_pages SET lane='manual',manual_queued=CASE WHEN manual_queued=0 THEN ? ELSE manual_queued END,state='waiting_for_user',prompt=?,prompt_started=CASE WHEN prompt_started=0 THEN ? ELSE prompt_started END,error=?,browser=?,updated=? WHERE id=? AND state NOT IN ('done','failed','cancelled') AND generation=?",
                                     (time.time(), "prompt_" + secrets.token_hex(12), time.time(), message, encode(browser), time.time(), page_id, epoch))
        if changed.rowcount != 1:
            return
        self.state.event("prompt", message, run_id=page["run_id"], level="warning", details={"pageId": page_id, "url": page["url"]})
        self.refresh(page["run_id"])

    def act(self, run_id, action, prompt_id=None, page_id=None):
        if page_id is not None and (not isinstance(page_id, str) or not page_id):
            raise ValueError("人工项 ID 必须为非空字符串")
        if prompt_id is not None and not isinstance(prompt_id, str):
            raise ValueError("人工提示 ID 必须为字符串")
        prompt_id = prompt_id or None
        if not self.active(run_id):
            return self.state.run(run_id)
        if action == "cancel":
            if prompt_id or page_id:
                page = self.state.one("SELECT * FROM acquisition_pages WHERE run_id=? AND lane='manual' AND state NOT IN ('done','failed','cancelled') AND (? IS NULL OR id=?) AND (? IS NULL OR prompt=?)", (run_id, page_id, page_id, prompt_id, prompt_id))
                if not page:
                    raise ValueError("人工提示已失效或任务当前不能继续")
                self.state.execute("UPDATE acquisition_pages SET state='cancelled',prompt='',error='人工项已跳过',updated=? WHERE id=?", (time.time(), page["id"]))
                probe = self.probes.get(page["id"])
                if probe:
                    probe.cancel()
                task = self.daemon.running.get(page["id"])
                if task:
                    task.cancel()
                self.state.event("prompt_resolved", "人工项已跳过，队列继续", run_id=run_id)
                self.refresh(run_id)
            else:
                self.cancel(run_id)
            return self.state.run(run_id)
        if action != "resume":
            raise ValueError("不支持的操作")
        if page_id:
            page = self.state.one("SELECT * FROM acquisition_pages WHERE run_id=? AND id=? AND lane='manual' AND state IN ('waiting_for_user','interrupted') AND (? IS NULL OR prompt=?)", (run_id, page_id, prompt_id, prompt_id))
        elif prompt_id:
            page = self.state.one("SELECT * FROM acquisition_pages WHERE run_id=? AND state='waiting_for_user' AND prompt=?", (run_id, prompt_id))
        else:
            page = self.state.one("SELECT * FROM acquisition_pages WHERE run_id=? AND state='interrupted' ORDER BY created LIMIT 1", (run_id,))
        if not page:
            row = self.state.run(run_id)
            if prompt_id and not row["prompt"]:
                return row
            raise ValueError("人工提示已失效或任务当前不能继续")
        browser = json.loads(page["browser"])
        browser.pop("manualStep", None)
        browser.pop("replayConfirmation", None)
        browser["confirmed"] = True
        step = page["step"]
        if "pendingStep" in browser:
            step = max(step, browser.pop("pendingStep") + 1)
            browser["pageReady"] = True
        self.state.execute("UPDATE acquisition_pages SET state='pending',prompt='',error='',browser=?,step=?,priority=2 WHERE id=?",
                           (encode(browser), step, page["id"]))
        self.state.event("prompt_resolved", "任务已恢复", run_id=run_id)
        self.refresh(run_id)
        return self.state.run(run_id)

    async def switch(self, profile, page_id, *, headed, uncertain=False):
        if profile in self.transitions:
            await asyncio.shield(self.transitions[profile])
            return
        self.switching.add(profile)
        task = self.spawn(self._switch(profile, page_id, headed, uncertain))
        self.transitions[profile] = task
        try:
            await asyncio.shield(task)
        finally:
            if task.done():
                self.transitions.pop(profile, None)

    async def _switch(self, profile, page_id, headed, uncertain):
        mode = self.profile(profile)
        target = "headed" if headed else "headless"
        attempts = mode["switch_attempts"] if mode["switch_target"] == target else 0
        self.state.execute("UPDATE browser_profiles SET switch_target=?,switch_attempts=?,switch_next_at=0 WHERE profile=?", (target, attempts, profile))
        if headed:
            self.start_manual(page_id)
        try:
            async with asyncio.timeout(PROFILE_SWITCH_TIMEOUT_SECONDS), self.locks[profile]:
                siblings = self.profile_pages(profile)
                tasks = []
                for sibling in siblings:
                    if sibling["id"] == page_id:
                        continue
                    task = self.daemon.running.get(sibling["id"])
                    if task and not task.done():
                        task.cancel()
                        tasks.append(task)
                await asyncio.gather(*tasks, return_exceptions=True)
                if self.profile(profile)["generation"] != mode["generation"]:
                    return
                if not any(self.active(sibling["run_id"]) for sibling in siblings):
                    await self.daemon.browser.command(profile, "profile.stop")
                    self.state.execute("UPDATE browser_profiles SET mode='headless',sticky=0,return_page='',switch_target='',switch_attempts=0,switch_next_at=0,generation=generation+1,updated=? WHERE profile=?", (time.time(), profile))
                    self.retired.add(profile)
                    return
                restart = getattr(self.daemon.browser, "restart_profile", None)
                if restart:
                    await restart(profile, headed=headed)
                else:
                    await self.daemon.browser.command(profile, "profile.stop")
                    await self.daemon.browser.command(profile, "start", {"headless": not headed}, headed=headed)
                if self.profile(profile)["generation"] != mode["generation"]:
                    return
                if not any(self.active(sibling["run_id"]) for sibling in siblings):
                    await self.daemon.browser.command(profile, "profile.stop")
                    self.state.execute("UPDATE browser_profiles SET mode='headless',sticky=0,return_page='',switch_target='',switch_attempts=0,switch_next_at=0,generation=generation+1,updated=? WHERE profile=?", (time.time(), profile))
                    self.retired.add(profile)
                    return
                sticky = False
                self.state.execute("UPDATE browser_profiles SET mode=?,generation=generation+1,sticky=?,return_page=?,switch_target='',switch_attempts=0,switch_next_at=0,updated=? WHERE profile=?",
                                   ("headed" if headed else "headless", int(sticky), page_id if headed else "", time.time(), profile))
                for sibling in siblings:
                    if not self.active(sibling["run_id"]):
                        continue
                    old = json.loads(sibling["browser"])
                    interrupted = sibling["state"] == "interrupted" or uncertain and sibling["id"] == page_id or old.get("pendingStep", -1) >= 0
                    retained = {"replayConfirmation": True} if old.get("replayConfirmation") else {}
                    self.state.execute("UPDATE acquisition_pages SET state=?,step=0,browser=?,prompt='',error=?,priority=?,updated=?,generation=? WHERE id=? AND state NOT IN ('done','failed','cancelled')",
                                       ("interrupted" if interrupted else "pending", encode(retained), "交互结果未知；确认可以重新执行信源步骤后继续" if interrupted else sibling["error"] if sibling["lane"] == "manual" else "", 2 if sibling["id"] == page_id else 0, time.time(), mode["generation"]+1, sibling["id"]))
                    self.refresh(sibling["run_id"])
                self.state.event("browser_mode_changed", "浏览器已切换为有头串行" if headed else "浏览器已恢复无头并发",
                                 details={"profile": profile, "sticky": sticky})
        except Exception as error:
            logger.exception("Browser profile %s switch to %s failed (attempt %s)", profile, target, attempts + 1)
            siblings = self.profile_pages(profile)
            current = self.profile(profile)
            stale = current["generation"] != mode["generation"]
            retry = not stale and attempts < len(PROFILE_SWITCH_RETRY_SECONDS)
            next_at = time.time() + PROFILE_SWITCH_RETRY_SECONDS[attempts] if retry else 0
            details = {"profile": profile, "targetMode": target, "pageId": page_id,
                       "pageIds": [page["id"] for page in siblings],
                       "runIds": sorted({page["run_id"] for page in siblings}),
                       "type": type(error).__name__, "code": getattr(error, "code", ""),
                       "action": getattr(error, "action", "") or "restart_profile",
                       "error": str(error), "attempt": attempts + 1,
                       "maxAttempts": len(PROFILE_SWITCH_RETRY_SECONDS) + 1,
                       "retryAt": next_at, "stale": stale}
            message = f"浏览器切换失败（{details['code'] or details['type']}，{details['action']}）：{error}"
            self.state.event("browser_mode_change_failed", message + ("；稍后自动重试" if retry else "；已停止本次切换"),
                             level="warning" if retry else "error", details=details)
            if stale:
                return
            if not retry:
                message += "；重试次数已用尽，请检查浏览器后重新运行信源"
            with self.state.transaction() as conn:
                if retry:
                    conn.execute("UPDATE browser_profiles SET switch_attempts=?,switch_next_at=?,updated=? WHERE profile=?", (attempts + 1, next_at, time.time(), profile))
                else:
                    # The runtime may have stopped or started before losing its
                    # response. Fence it off until profile.stop succeeds.
                    conn.execute("UPDATE browser_profiles SET mode='manual_stopping',generation=generation+1,return_page='',sticky=0,switch_target='',switch_attempts=0,switch_next_at=0,updated=0 WHERE profile=?", (profile,))
                for sibling in siblings:
                    conn.execute("UPDATE acquisition_pages SET error=?,updated=? WHERE id=?", (message, time.time(), sibling["id"]))
                    if not retry:
                        conn.execute("UPDATE acquisition_pages SET state='failed',prompt='' WHERE id=?", (sibling["id"],))
            for run_id in {page["run_id"] for page in siblings}:
                self.refresh(run_id)
        finally:
            self.switching.discard(profile)
            self.transitions.pop(profile, None)

    async def dispose(self, page, profile):
        browser = json.loads(page["browser"])
        if not browser.get("lease"):
            return
        try:
            with self.scope(page["id"], browser):
                try:
                    await self.daemon.browser.command(profile, "page.close", {}, browser["lease"])
                except BrowserError as error:
                    if error.code == "LEASE_EXPIRED":
                        await self.daemon.browser.command(profile, "page.close")
                    else:
                        raise
        except BrowserError as error:
            if error.code != "STALE_GENERATION":
                return
        retained = {"replayConfirmation": True} if browser.get("replayConfirmation") and page["state"] not in PAGE_TERMINAL else {}
        self.state.execute("UPDATE acquisition_pages SET browser=? WHERE id=? AND (state IN ('done','failed','cancelled') OR (lane='manual' AND state='pending' AND prompt_started=0))", (encode(retained), page["id"]))

    async def check_prompt(self, page):
        run = self.state.one("SELECT * FROM runs WHERE id=?", (page["run_id"],))
        browser = json.loads(page["browser"])
        config = ClientConfig.model_validate(json.loads(run["config"]))
        if browser.get("manualStep") or browser.get("replayConfirmation") or time.time()-browser.get("humanCheckAt", 0) < config.humanCheckIntervalSeconds:
            return
        browser["humanCheckAt"] = time.time()
        self.save_browser(page["id"], browser)
        profile = json.loads(run["source"])["profile"]
        try:
            with self.scope(page["id"], browser):
                await self.daemon.browser.command(profile, "lease.renew", {"ttlMs": 300000}, browser.get("lease"))
                result = await self.daemon.browser.human_state(profile, browser.get("lease"))
            if result.get("resolved") and self.active(run["id"]):
                current = self.state.one("SELECT prompt,state FROM acquisition_pages WHERE id=?", (page["id"],))
                if current["state"] == "waiting_for_user" and current["prompt"] == page["prompt"]:
                    self.act(run["id"], "resume", page["prompt"])
        except BrowserError:
            pass

    async def maintenance(self):
        self.expire()
        for page in self.state.rows("SELECT p.*,r.source FROM acquisition_pages p JOIN runs r ON r.id=p.run_id WHERE p.state='waiting_for_user'"):
            if page["id"] not in self.probes or self.probes[page["id"]].done():
                self.probes[page["id"]] = self.spawn(self.check_prompt(page))
        for page in self.state.rows("SELECT p.*,r.source FROM acquisition_pages p JOIN runs r ON r.id=p.run_id WHERE (p.state IN ('done','failed','cancelled') OR (p.lane='manual' AND p.state='pending' AND p.prompt_started=0)) AND json_extract(p.browser,'$.lease') IS NOT NULL"):
            if page["id"] not in self.cleanups:
                self.cleanups.add(page["id"])
                self.spawn(self._cleanup(page))

    async def _cleanup(self, page):
        try:
            await self.dispose(page, json.loads(page["source"])["profile"])
        finally:
            self.cleanups.discard(page["id"])

    async def retire_idle(self):
        for mode in self.state.rows("SELECT * FROM browser_profiles"):
            profile = mode["profile"]
            async with self.locks[profile]:
                busy = self.state.one("SELECT 1 FROM runs WHERE state NOT IN ('succeeded','failed','cancelled') AND (json_extract(source,'$.profile')=? OR json_extract(browser,'$.session')=?)", (profile, profile))
                if busy or profile in self.switching or profile in self.retired:
                    continue
                self.switching.add(profile)
                try:
                    status = await self.daemon.browser.command(profile, "status")
                    capabilities = status.get("capabilities")
                    if status.get("running") and isinstance(capabilities, list) and "page.create" not in capabilities:
                        await self.retire_legacy(profile)
                    else:
                        await self.daemon.browser.command(profile, "profile.stop")
                    self.retired.add(profile)
                    self.state.execute("UPDATE browser_profiles SET mode='headless',sticky=0,verified=0,return_page='',switch_target='',switch_attempts=0,switch_next_at=0 WHERE profile=?", (profile,))
                    self.state.event("browser_closed", "空闲浏览器已关闭", details={"profile": profile})
                except BrowserError:
                    pass
                finally:
                    self.switching.discard(profile)

    def apply_links(self, row, result, payload):
        if not self.active(row["run_id"]):
            return
        run = self.state.one("SELECT * FROM runs WHERE id=?", (row["run_id"],))
        if run["automatic_expired"]:
            self.state.execute("UPDATE outbox SET links_applied=1 WHERE id=?", (row["id"],))
            return
        config = ClientConfig.model_validate(json.loads(run["config"]))
        queue, visited = json.loads(run["queue"]), json.loads(run["visited"])
        seen = {canonical_url(u) for u in queue+visited} | set(json.loads(run["browser"]).get("visitedAliases", []))
        mapping = payload.get("urlMap") or {item["id"]: item["url"] for item in payload.get("links", []) if "url" in item}
        for link_id in result.get("selection", {}).get("linkIds", []):
            url = mapping.get(link_id)
            if url and canonical_url(url) not in seen and not forbidden_url(url, config.forbiddenDomains):
                queue.append(url)
                seen.add(canonical_url(url))
        with self.state.transaction() as conn:
            conn.execute("UPDATE outbox SET links_applied=1 WHERE id=?", (row["id"],))
            conn.execute("UPDATE runs SET queue=? WHERE id=?", (encode(queue[:max(0, config.maxUrls-len(visited))]), row["run_id"]))
        self.seed(self.state.one("SELECT * FROM runs WHERE id=?", (row["run_id"],)))
        self.refresh(row["run_id"])
