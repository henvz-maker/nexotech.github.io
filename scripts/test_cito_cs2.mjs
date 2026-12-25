#!/usr/bin/env node
import { appendFileSync } from "node:fs";
/**
 * NINE - Cito API CS2 smoke test.
 * Manual-only diagnostic: never publishes provider data to GitHub Pages.
 * Requires CITO_API_KEY in the GitHub Actions secret store.
 */
const API = "https://api.citoapi.com/api/v1/cs2";
const API_KEY = (process.env.CITO_API_KEY || "").trim();
const TARGET = (process.env.CITO_TARGET_TEAM || "Lynn Vision").trim();
const MATCH_ID = (process.env.CITO_MATCH_ID || "").trim();

function norm(value) {
  return String(value || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]/g, "");
}
function names(match) {
  const teams = match?.teams || {};
  return [teams.team1Name, teams.team2Name, match?.team1Name, match?.team2Name]
    .filter(Boolean).map(String);
}
function fmt(value, digits = 1) {
  return value === null || value === undefined || value === "" ? "—" :
    (typeof value === "number" ? value.toFixed(digits) : String(value));
}
async function get(path) {
  const response = await fetch(API + path, {
    headers: { "x-api-key": API_KEY, "accept": "application/json" },
    signal: AbortSignal.timeout(20000)
  });
  if (!response.ok) {
    let hint = "";
    try {
      const body = await response.json();
      hint = body?.message || body?.error || body?.code || "";
    } catch {}
    throw new Error(`Cito respondeu HTTP ${response.status}${hint ? ": " + hint : ""}`);
  }
  const payload = await response.json();
  if (payload?.success === false) throw new Error("Cito retornou success=false.");
  return payload?.data;
}
function output(markdown) {
  console.log(markdown.replace(/\n/g, "\n"));
  const file = process.env.GITHUB_STEP_SUMMARY;
  if (file) appendFileSync(file, markdown + "\n");
}
async function main() {
  if (!API_KEY) throw new Error("Secret CITO_API_KEY não configurado.");
  let matchId = MATCH_ID;
  let selected = null;

  if (!matchId) {
    const live = await get("/live");
    const matches = Array.isArray(live) ? live : Array.isArray(live?.matches) ? live.matches : [];
    selected = matches.find(match => names(match).some(name => norm(name) === norm(TARGET))) || null;

    if (!selected) {
      const lines = matches.slice(0, 20).map(match =>
        `- ${names(match).join(" × ") || "Equipes não identificadas"} · ID: ${match.matchId || match.id || "—"}`
      );
      output([
        "# Teste Cito API — NINE / CS2",
        "",
        `**Resultado:** nenhuma partida ao vivo de **${TARGET}** encontrada neste momento.`,
        `**Partidas CS2 retornadas:** ${matches.length}`,
        "",
        "## Partidas disponíveis",
        ...(lines.length ? lines : ["- Nenhuma partida retornada pela API."]),
        "",
        "A consulta funcionou; basta repetir durante uma partida coberta ou informar o ID de uma partida."
      ].join("\n"));
      return;
    }
    matchId = selected.matchId || selected.id;
    if (!matchId) throw new Error("Partida localizada, mas sem matchId/id no retorno.");
  }

  const board = await get(`/live/${encodeURIComponent(matchId)}/scoreboard`);
  const teams = Array.isArray(board?.teams) ? board.teams : [];
  const players = Array.isArray(board?.players) ? board.players : [];
  const game = board?.game || {};
  const mapScore = game.score || {};
  const teamLines = teams.map(team =>
    `- **${team.name || "Equipe"}** — mapa: ${team.mapScore ?? "—"} | lado: ${team.side || "—"} | vivos: ${team.playersAlive ?? "—"}`
  );
  const playerLines = players.map(player =>
    `| ${player.nickname || player.name || "—"} | ${fmt(player.kills, 0)} | ${fmt(player.deaths, 0)} | ${fmt(player.assists, 0)} | ${fmt(player.headshots, 0)} | ${fmt(player.adr)} | ${fmt(player.kast === null || player.kast === undefined ? null : player.kast * 100)}% | ${fmt(player.rating, 2)} |`
  );
  output([
    "# Teste Cito API — NINE / CS2",
    "",
    "**Resultado:** scoreboard recebido com sucesso.",
    `- Match ID: ${matchId}`,
    `- Status: ${board.status || "—"}`,
    `- Mapa: ${game.map || "—"}`,
    `- Round: ${game.round ?? "—"}`,
    `- Placar do mapa (CT/T): ${mapScore.ct ?? "—"} : ${mapScore.t ?? "—"}`,
    "",
    "## Equipes",
    ...(teamLines.length ? teamLines : ["- Não informado"]),
    "",
    "## Estatísticas individuais",
    "| Jogador | K | D | A | HS | ADR | KAST | Rating |",
    "|---|---:|---:|---:|---:|---:|---:|---:|",
    ...(playerLines.length ? playerLines : ["| Estatísticas indisponíveis | — | — | — | — | — | — | — |"]),
    "",
    "> Teste privado de integração. Nenhum dado foi publicado no site. O plano gratuito pode entregar dados com atraso de aproximadamente 60 segundos."
  ].join("\n"));
}
main().catch(error => {
  console.error("Falha no teste:", error.message);
  process.exitCode = 1;
});
