#!/usr/bin/env node
/**
 * NINE source registry guard.
 * This script does not scrape or make network requests. It only exposes
 * sources whose permission has been verified and which are explicitly enabled.
 */
const fs = require("node:fs");
const path = require("node:path");

const registryPath = path.join(__dirname, "..", "data", "source-registry.json");
const registry = JSON.parse(fs.readFileSync(registryPath, "utf8"));
const allowedMethods = new Set(registry.policy.allowed_methods);
const approved = registry.sources.filter((source) =>
  source.enabled === true &&
  source.status === "approved" &&
  source.permission_verified === true &&
  allowedMethods.has(source.method) &&
  typeof source.url === "string" &&
  source.url.startsWith("https://")
);

const rejected = registry.sources.filter((source) => !approved.includes(source));
console.log(JSON.stringify({
  approved_count: approved.length,
  approved_sources: approved.map(({ id, name, games, method, url }) => ({ id, name, games, method, url })),
  held_count: rejected.length
}, null, 2));
