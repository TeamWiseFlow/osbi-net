#!/usr/bin/env node
// Keep an unconfigured bridge resident without contacting a placeholder bot.
import { existsSync, mkdirSync, readFileSync, realpathSync, writeFileSync, renameSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { setTimeout as delay } from "node:timers/promises";

const release = resolve(dirname(fileURLToPath(import.meta.url)), "../../..");
const directory = join(homedir(), ".dsh-feishu");
const configPath = process.env.FEISHU_DSH_CONFIG || join(directory, "config.json");
const dshHome = process.env.DSH_HOME || join(homedir(), ".dsh");
const workspace = join(homedir(), "Documents/deepseek-harness/default-workspace");
const bridge = join(release, "client/dsh-feishu");
const expand = value => String(value).replace(/^~(?=$|\/)/, homedir());

export function pendingConfiguration(config, home = dshHome) {
  if (config.enabled === false) return "disabled in config.json";
  const projects = Object.values(config.projects || {});
  if (!projects.length) return "configure a Feishu bot in config.json";
  for (const project of projects) {
    const credentials = project.feishu || {};
    if (!credentials.appId?.trim() || ["cli_xxx", "cli_yyy"].includes(credentials.appId.trim()))
      return "waiting for a Feishu App ID in config.json";
    const secret = expand(credentials.appSecretPath || join(directory, "app-secret"));
    if (!existsSync(secret) || !readFileSync(secret, "utf8").trim())
      return "waiting for a Feishu App Secret file";
  }
  if (!existsSync(join(home, "profiles/web/cordis.patch.yml")))
    return "configure the DSH provider and default model using its Web profile";
  return "";
}

export async function main() {
  mkdirSync(directory, { recursive: true, mode: 0o700 });
  mkdirSync(workspace, { recursive: true, mode: 0o700 });
  let previous;
  while (true) {
    let config, pending;
    try {
      config = JSON.parse(readFileSync(configPath, "utf8"));
      pending = pendingConfiguration(config);
    } catch {
      pending = `waiting for a valid private configuration at ${configPath}`;
    }
    if (pending) {
      if (pending !== previous) console.log(`DSH Feishu: ${pending}`);
      previous = pending;
      await delay(5000);
      continue;
    }
    const socket = join(directory, "steer.sock");
    const steerPatch = join(directory, "steer.patch.yml");
    writeFileSync(steerPatch, "- insert:\n    - id: feishu-steer\n      name: " +
      JSON.stringify(join(bridge, "steer-plugin/index.js")) + "\n      config:\n        socketPath: " +
      JSON.stringify(socket) + "\n", { mode: 0o600 });
    const runtime = { ...config,
      dshBin: join(release, "tools/dsh/node_modules/@deepseek-ai/dsh/lib/bin.js"),
      dshArgs: ["--profile", "acp", "--patch", join(release, "client/scripts/deepseek-harness/cordis.patch.yml")],
      webPatch: join(dshHome, "profiles/web/cordis.patch.yml"),
      patch: join(bridge, "acp.patch.yml"), steerPatch, steerSocket: socket,
      statePath: config.statePath || join(directory, "state.json"),
      defaultCwd: expand(config.defaultCwd || workspace),
    };
    const path = join(directory, "runtime.json");
    writeFileSync(path + ".tmp", JSON.stringify(runtime, null, 2) + "\n", { mode: 0o600 });
    renameSync(path + ".tmp", path);
    process.env.FEISHU_DSH_CONFIG = path;
    process.env.DSH_INSTALL_DIR = join(release, "tools/dsh/node_modules/@deepseek-ai/dsh");
    await import(pathToFileURL(join(bridge, "feishu-dsh-bridge.mjs")));
    return;
  }
}

if (process.argv[1] && existsSync(process.argv[1]) && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) await main();
