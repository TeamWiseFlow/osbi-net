#!/usr/bin/env node
// Bundle fixed data; the large browser and fingerprint model install on target.
import { mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { targetLock as lock } from "../backend/browser/scripts/asset-paths.mjs";
import { downloadAsset } from "../backend/browser/scripts/download-asset.mjs";

const directory = fileURLToPath(new URL("../backend/browser/data/", import.meta.url));
mkdirSync(directory, { recursive: true });
for (const [pin, name] of [
  [lock.geoip, `geoip-aio-all-${lock.geoip.version}.mmdb`],
  [lock.ubo, `ublock_origin-${lock.ubo.version}.xpi`],
]) {
  await downloadAsset(pin.url, join(directory, name), pin.sha256);
}
