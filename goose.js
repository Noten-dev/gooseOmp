import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { isAbsolute, join } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

/** @typedef {import('@oh-my-pi/pi-coding-agent').ExtensionContext} Context */

const WIDGET = "omp-goose";
const TICK_MS = 80;
const TOOL_GLIMPSE_MS = 320;
const LONG_TASK_MS = 15_000;
const DESKTOP_START_MS = 10_000;
const HOME_CORNERS = new Set(["top-left", "top-right", "bottom-left", "bottom-right", "off"]);
const CONFIG_HOME = process.env.XDG_CONFIG_HOME;
const SETTINGS_DIR = join(CONFIG_HOME && isAbsolute(CONFIG_HOME) ? CONFIG_HOME : join(homedir(), ".config"), "omp-goose");
const DEFAULT_SETTINGS = { home: "off", sound: false, quiet: false };
const GOOSE_USAGE = "/goose [on|off|still|run|desktop|feed|home <угол|off>|sound <on|off>|quiet <on|off>]";
const TOGGLE_OPTIONS = ["on", "off"];
const GOOSE_SUBCOMMANDS = new Map([
  ["home", HOME_CORNERS],
  ["sound", TOGGLE_OPTIONS],
  ["quiet", TOGGLE_OPTIONS],
]);
const GOOSE_OPTIONS = [...TOGGLE_OPTIONS, "still", "run", "desktop", "feed", ...GOOSE_SUBCOMMANDS.keys()];

/** @typedef {"stand" | "walk" | "low" | "reach" | "sit" | "sleep" | "oneLeg"} Stance */
/** @typedef {[ticks: number, stance: Stance, eye: string, wing: string, prop?: string]} Frame */
/** @typedef {{label: string, frames: Frame[]}} Animation */

/** @satisfies {Record<string, Animation>} */
const SCENES = {
  idle: { label: "отдыхает", frames: [[1, "sit", "-", "-"]] },
  think: { label: "думает", frames: [
    [6, "stand", "o", "-", "."], [8, "reach", "o", "-", ". o"], [3, "stand", "O", "^", ". o O"],
  ] },
  reply: { label: "пишет ответ", frames: [
    [2, "sit", "o", "/", "[  ]"], [2, "low", "o", "-", "[_ ]"], [2, "sit", "o", "/", "[_ ]"],
    [2, "low", "o", "-", "[__]"], [6, "sit", "o", "-", "[__]"],
  ] },
  search: { label: "ищет", frames: [
    [4, "walk", "O", "-", "o--"], [3, "walk", "o", "-", " o--"],
    [5, "low", "O", "/", "  o--"], [2, "reach", "O", "-", "o--"],
  ] },
  read: { label: "читает", frames: [
    [9, "sit", "o", "-", "[::|::]"], [9, "sit", "o", "-", "[:.|::]"],
    [4, "sit", "o", "/", "[:/|::]"], [5, "sit", "O", "-", "[::|.:]"],
  ] },
  edit: { label: "правит файлы", frames: [
    [3, "sit", "o", "/", "[ - ]"], [4, "low", "o", "/", "[ + ]"], [6, "sit", "O", "-", "[ + ]"],
  ] },
  run: { label: "запускает команду", frames: [
    [2, "walk", "o", "-", "[>   ]"], [2, "walk", "o", "^", "[>_  ]"],
    [2, "walk", "O", "/", "[>__ ]"], [2, "walk", "o", "-", "[>___]"],
  ] },
  delegate: { label: "зовёт помощников", frames: [
    [4, "stand", "o", "-", "<o)"], [2, "reach", "O", "^", "<o)"], [2, "stand", "o", "/", "<o) <o)"],
    [2, "reach", "O", "^", "<o) <o)"], [6, "stand", "o", "-", "<o) <o)"],
  ] },
  ask: { label: "ждёт твоего ответа", frames: [[8, "reach", "O", "-", "[? ...]"], [4, "reach", "o", "-", "[?  .]"]] },
  wait: { label: "ждёт разрешения", frames: [[8, "stand", "O", "-", "[!?]"], [4, "stand", "o", "-", "[!?]"]] },
  work: { label: "работает", frames: [
    [4, "sit", "o", "^", "[*  ]"], [4, "sit", "O", "-", "[ * ]"], [4, "sit", "o", "/", "[  *]"],
  ] },
};

/** @typedef {keyof typeof SCENES} Scene */
/** @typedef {"checked" | "cancelled"} Reaction */

/** @satisfies {Record<string, Animation & {ms: [number, number]}>} */
const IDLE_POSES = {
  walk: { label: "гуляет", frames: [[1, "walk", "o", "-"]], ms: [3200, 5600] },
  look: { label: "оглядывается", frames: [
    [5, "stand", "o", "-"], [5, "reach", "O", "-"], [5, "stand", "o", "-"],
  ], ms: [1200, 1700] },
  rest: { label: "отдыхает", frames: [
    [9, "sit", "o", "-"], [6, "sit", "-", "-"], [9, "sit", "o", "-"],
  ], ms: [2500, 5000] },
  nap: { label: "спит", frames: [[8, "sleep", "-", "-", "z"], [9, "sleep", "-", "-", "z Z"]], ms: [20_000, 20_000] },
  preen: { label: "чистит перья", frames: [[3, "low", "o", "/"], [3, "low", "-", "^"]], ms: [1400, 2000] },
  balance: { label: "стоит на одной лапе", frames: [[1, "oneLeg", "o", "-"]], ms: [1600, 2400] },
  stretch: { label: "потягивается", frames: [[5, "reach", "o", "^"], [4, "stand", "o", "/"]], ms: [1200, 1800] },
  yawn: { label: "зевает", frames: [
    [3, "sit", "o", "-"], [9, "reach", "-", "^", "…"], [5, "sit", "o", "-"],
  ], ms: [1360, 1360] },
  flap: { label: "машет крыльями", frames: [
    [2, "stand", "o", "^"], [2, "stand", "o", "\\"],
  ], ms: [960, 960] },
  peck: { label: "клюёт на месте", frames: [
    [3, "stand", "o", "-"], [3, "low", "o", "/"], [4, "stand", "O", "-"],
    [3, "low", "o", "/"], [5, "stand", "o", "-"],
  ], ms: [1440, 1440] },
};
const HABITS = /** @type {const} */ (["preen", "balance", "stretch", "yawn", "flap", "peck"]);

/** @param {keyof typeof DEFAULT_SETTINGS} key */
function readSetting(key) {
  try {
    return JSON.parse(readFileSync(join(SETTINGS_DIR, `${key}.json`), "utf8"));
  } catch (error) {
    if (error?.code === "ENOENT" || error instanceof SyntaxError) return undefined;
    throw error;
  }
}

/** @param {keyof typeof DEFAULT_SETTINGS} key @param {string | boolean} value */
function saveSetting(key, value) {
  mkdirSync(SETTINGS_DIR, { recursive: true, mode: 0o700 });
  // Independent files let concurrent sessions change different preferences without a stale lock.
  const pending = mkdtempSync(join(SETTINGS_DIR, ".save-"));
  try {
    const file = join(pending, "value");
    writeFileSync(file, `${JSON.stringify(value)}\n`, { mode: 0o600 });
    renameSync(file, join(SETTINGS_DIR, `${key}.json`));
  } finally {
    rmSync(pending, { recursive: true });
  }
}

const CHECK_TARGET = /^(?:tests?|check|lint|type-?check)(?::[\w.-]+)*$/;
const NON_CHECK_OPTION = /^(?:-[hVw]|--(?:help|version|watch(?:All|-all)?|list(?:Tests)?|showConfig|collect-only|dry-run|if-present))(?:=|$)/;

/** @param {string[]} words */
function isCheckInvocation(words) {
  if (words.some(word => NON_CHECK_OPTION.test(word))) return false;
  let start = 0;
  while (/^[A-Za-z_]\w*=/.test(words[start] ?? "")) start++;
  // Recognize a package runner only in executable position, not in an argument or output string.
  switch (words[start]) {
    case "npx":
    case "bunx":
      start++;
      if (words[start] === "-y" || words[start] === "--yes") start++;
      break;
    case "npm":
    case "pnpm":
    case "yarn":
      if (words[start + 1] === "exec") start += 2;
      break;
    case "uv":
    case "poetry":
      if (words[start + 1] === "run") start += 2;
      break;
  }
  if (words[start] === "--") start++;
  const program = words[start];
  const action = words[start + 1];
  switch (program) {
    case "npm":
    case "pnpm":
    case "yarn":
    case "bun":
      if (action === "run") return CHECK_TARGET.test(words[start + 2] ?? "");
      return action === "test" || ((program === "pnpm" || program === "yarn") && CHECK_TARGET.test(action ?? ""));
    case "make":
      return action !== undefined && words.slice(start + 1).every(word => CHECK_TARGET.test(word));
    case "cargo": return action === "test" || action === "check" || action === "clippy" || action === "nextest" && words[start + 2] === "run";
    case "go": return action === "test" || action === "vet";
    case "node": return action === "--test" || action === "--check";
    case "python":
    case "python3": return action === "-m" && /^(?:pytest|unittest|py_compile|compileall)$/.test(words[start + 2] ?? "");
    case "ruff":
    case "biome": return action === "check" || action === "lint";
    case "playwright": return action === "test";
    case "vitest": return action === "run" || words.includes("--run", start + 1);
    case "tsc": return words.includes("--noEmit", start + 1);
    case "prettier": return words.includes("--check", start + 1);
    case "pytest":
    case "jest":
    case "eslint":
    case "shellcheck":
    case "mypy":
    case "pyright": return true;
    default: return false;
  }
}

/** @param {unknown} command */
function isCheckCommand(command) {
  if (typeof command !== "string") return false;
  // Accept literal commands, optionally joined with && after a leading cd. A pipe,
  // separator, expansion or fallback can obscure the check's actual exit status.
  const token = /[ \t]+|&&|(?:[^\s"'\\;&|<>()$`#]+|'[^'\r\n]*'|"[^"$`\\\r\n]*")+/gy;
  const words = [];
  let first = true;
  const script = command.trim();
  while (token.lastIndex < script.length) {
    const match = token.exec(script)?.[0];
    if (!match) return false;
    if (match === "&&") {
      if (!(first && words.length === 2 && words[0] === "cd") && !isCheckInvocation(words)) return false;
      first = false;
      words.length = 0;
    } else if (match[0] !== " " && match[0] !== "\t") {
      words.push(match.replace(/'([^']*)'|"([^"]*)"/g, (_part, single, double) => single ?? double));
    }
  }
  return isCheckInvocation(words);
}

const GAIT = ["   /  \\", "    /|", "    | |", "   | \\"];
const COMPACT_GAIT = [" / \\", "  /", " | |", "  \\"];
const MIRROR = { "<": ">", ">": "<", "(": ")", ")": "(", "/": "\\", "\\": "/" };

/** @param {number} distance @param {number} span */
function bounce(distance, span) {
  if (span <= 0) return 0;
  const offset = distance % (span * 2);
  return Math.min(offset, span * 2 - offset);
}

/**
 * @param {number} width
 * @param {number} height
 * @param {number} distance
 * @param {number} step
 * @param {string} eye
 * @param {string} wing
 * @param {import('@oh-my-pi/pi-coding-agent').ExtensionTheme} theme
 * @param {Stance} stance
 * @param {boolean} [roam]
 */
function drawGoose(width, height, distance, step, eye, wing, theme, stance, roam = false) {
  if (width < 1 || height < 1) return [];
  const full = width >= 12 && height >= 6;
  const walking = stance === "walk";
  const low = stance === "low" || stance === "sleep";
  const seated = stance === "sit" || stance === "sleep";
  const tall = stance === "reach";
  const offset = tall || walking && step % 2 === 0 ? 1 : 0;
  const neck = offset ? "        " : "       ";
  const sprite = full ? [
    low || seated ? "" : `${neck} __`,
    low ? "       __" : seated ? "" : `${neck}(${eye}${offset ? "" : " "})>`,
    low ? `  __  (${eye} )>` : seated ? `  __   (${eye})>` : offset ? "  __    / /" : "  __   / /",
    low ? " /  \\_/ /" : seated ? " /  \\__/" : ` /  \\_${offset ? "_" : ""}/ /`,
    ` \\__${wing}__/`,
    seated ? "" : walking ? GAIT[step % GAIT.length] : stance === "oneLeg" ? "     |" : "    | |",
  ] : [`_(${eye})>`.slice(-width)];
  if (sprite.length === 1 && height >= 2 && width >= 5) {
    sprite.push(seated ? "" : walking ? COMPACT_GAIT[step % COMPACT_GAIT.length]
      : stance === "oneLeg" ? "   |" : low ? " _ _" : wing === "-" ? " | |" : ` |${wing}|`);
  }

  const spriteWidth = full ? 12 : Math.min(width, 5);
  const span = width - spriteWidth;
  const x = bounce(distance, span);
  const left = bounce(distance + 1, span) < x;
  const y = roam ? bounce(Math.floor(distance / 4), height - sprite.length) : 0;
  const padding = " ".repeat(x);
  const rows = Array(y).fill("");
  for (const [index, line] of sprite.entries()) {
    let art = line;
    if (left) {
      art = " ".repeat(spriteWidth - line.length);
      for (let col = line.length - 1; col >= 0; col--) art += MIRROR[line[col]] ?? line[col];
    }
    rows.push(padding + theme.fg(index === sprite.length - 1 && sprite.length > 1 ? "warning" : "accent", art));
  }
  return rows;
}

/** @param {{size?: () => {rows: number}, terminal?: {rows: number}}} host */
function terminalRows(host) {
  // OMP factories receive either the UI host or the older TUI with a terminal property.
  return (typeof host.size === "function" ? host.size()?.rows : undefined)
    ?? host.terminal?.rows ?? process.stdout.rows ?? 24;
}

/** @param {Context} ctx */
function runGoose(ctx) {
  return ctx.ui.custom((host, theme, _keys, done) => {
    let tick = 0;
    const timer = ctx.setInterval(() => {
      tick++;
      host.requestRender();
    }, TICK_MS);
    return {
      render(width) {
        const rows = terminalRows(host);
        const fieldHeight = Math.max(1, rows - 1);
        const lines = drawGoose(width, fieldHeight, tick * 2, tick, "o", "-", theme, "walk", true);
        if (rows > 1) {
          while (lines.length < fieldHeight) lines.push("");
          lines.push(theme.fg("muted", "Esc / q · назад".slice(0, width)));
        }
        return lines;
      },
      handleInput(data) {
        // Fullscreen views receive raw input, including Kitty's CSI-u key encoding.
        if (data === "\x1b" || data === "q" || data === "\x03" ||
          /^\x1b\[(?:(?:27|113)(?:;1(?::[12])?)?|99;5(?::[12])?)u$/.test(data)) done(undefined);
      },
      dispose() {
        ctx.clearTimer(timer);
      },
    };
  }, { overlay: true, fullscreen: true });
}

/** @param {string} name @returns {Scene} */
function toolScene(name) {
  switch (name) {
    case "find":
    case "glob":
    case "grep":
    case "ast_grep":
    case "web_search": return "search";
    case "read": return "read";
    case "edit":
    case "write":
    case "ast_edit": return "edit";
    case "bash":
    case "eval":
    case "debug": return "run";
    case "task": return "delegate";
    case "ask": return "ask";
    default: return "work";
  }
}

/** @param {Context} ctx */
function isMainTui(ctx) {
  return ctx.mode === "tui" && ctx.hasUI && ctx.agent.kind === "main";
}

/** @param {import('@oh-my-pi/pi-coding-agent').ExtensionAPI} pi */
export default function goose(pi) {
  pi.setLabel("Гусь");

  /** @type {Map<string, Scene>} */
  const tools = new Map();
  /** @type {Set<string>} */
  const approvals = new Set();
  /** @type {'on' | 'off' | 'still'} */
  let preference = "on";
  /** @type {'idle' | 'think' | 'reply'} */
  let phase = "idle";
  /** @type {keyof typeof IDLE_POSES} */
  let idlePose = "rest";
  /** @type {Scene} */
  let scene = "idle";
  let frameIndex = 0;
  let frameTick = 0;
  let distance = 0;
  let idleTick = 0;
  let idleLimit = 0;
  let lastHabit = -1;
  let closingBook = false;
  let holdUntil = 0;
  /** @type {ReturnType<Context['setTimeout']> | undefined} */
  let settle;
  /** @type {ReturnType<Context['setInterval']> | undefined} */
  let ticker;
  /** @type {(() => void) | undefined} */
  let repaint;
  /** @type {{child: import('node:child_process').ChildProcessWithoutNullStreams, ready: boolean} | undefined} */
  let desktop;
  const settings = { ...DEFAULT_SETTINGS };
  /** @type {{ kind: Reaction, at: number } | undefined} */
  let reaction;
  let renderedNod = false;
  /** @type {ReturnType<Context['setTimeout']> | undefined} */
  let reactionTimer;
  /** @type {number | undefined} */
  let taskStartedAt;

  /** @param {Scene | Reaction | 'feed' | 'done' | 'done long' | `sound ${'on' | 'off'}` | `quiet ${'on' | 'off'}` | `home ${string}`} command */
  function sendDesktop(command) {
    desktop?.child.stdin.write(`${command}\n`);
  }

  /** @param {Context} ctx */
  function clearReaction(ctx) {
    if (reactionTimer !== undefined) ctx.clearTimer(reactionTimer);
    reactionTimer = undefined;
    reaction = undefined;
  }

  /** @param {Context} ctx @param {Reaction} kind */
  function react(ctx, kind) {
    clearReaction(ctx);
    reaction = { kind, at: performance.now() };
    sendDesktop(kind);
    repaint?.();
    reactionTimer = ctx.setTimeout(() => {
      reactionTimer = undefined;
      reaction = undefined;
      repaint?.();
    }, kind === "checked" ? 1500 : 2100);
  }

  function isNodding() {
    if (reaction?.kind !== "checked" || scene === "ask" || scene === "wait") return false;
    const age = performance.now() - reaction.at;
    return age >= 120 && age < 380;
  }

  /** @param {Context} ctx @param {keyof typeof DEFAULT_SETTINGS} key @param {string | boolean} value */
  function persistSetting(ctx, key, value) {
    try {
      saveSetting(key, value);
    } catch (error) {
      ctx.ui.notify(`Не удалось сохранить настройки гуся: ${error instanceof Error ? error.message : String(error)}`, "warning");
    }
  }

  /** @param {Animation} activity */
  function advanceFrame({ frames }) {
    if (frames.length < 2 || ++frameTick < frames[frameIndex][0]) return false;
    frameTick = 0;
    frameIndex = (frameIndex + 1) % frames.length;
    return true;
  }

  /** @param {keyof typeof IDLE_POSES} next */
  function startIdlePose(next) {
    idlePose = next;
    idleTick = 0;
    frameIndex = frameTick = 0;
    const [min, max] = IDLE_POSES[next].ms;
    idleLimit = Math.ceil((min + Math.random() * (max - min)) / TICK_MS);
  }

  function advanceIdle() {
    if (reaction?.kind === "cancelled") return false;
    if (idlePose === "walk") distance++;
    if (++idleTick < idleLimit) {
      return advanceFrame(IDLE_POSES[idlePose]) || idlePose === "walk";
    }
    if (idlePose === "walk") startIdlePose("look");
    else if (idlePose === "look") startIdlePose("rest");
    else if (idlePose === "rest") {
      const choice = Math.random();
      if (choice < 0.13) startIdlePose("nap");
      else if (choice < 0.75) {
        lastHabit = lastHabit < 0 ? Math.floor(Math.random() * HABITS.length)
          : (lastHabit + 1 + Math.floor(Math.random() * (HABITS.length - 1))) % HABITS.length;
        startIdlePose(HABITS[lastHabit]);
      } else startIdlePose("walk");
    } else startIdlePose("walk");
    return true;
  }

  function stopDesktop() {
    const active = desktop;
    desktop = undefined;
    if (active?.ready) active.child.stdin.end();
    else active?.child.kill();
  }

  /** @param {Context} ctx */
  function toggleDesktop(ctx) {
    if (desktop) {
      stopDesktop();
      mount(ctx);
      return;
    }
    const { DISPLAY, WAYLAND_DISPLAY, XDG_SESSION_TYPE } = process.env;
    // An X11 session can inherit WAYLAND_DISPLAY from the desktop or shell.
    const wayland = XDG_SESSION_TYPE !== "x11" &&
      (Boolean(WAYLAND_DISPLAY) || XDG_SESSION_TYPE === "wayland");
    if (process.platform !== "linux" || (!wayland && !DISPLAY)) {
      ctx.ui.notify("Питомцу на рабочем столе нужен сеанс Linux с X11 или Wayland. В терминале: /goose run.", "warning");
      return;
    }

    const child = spawn("python3", [fileURLToPath(new URL("./desktop-goose.py", import.meta.url))], {
      env: { ...process.env, GDK_BACKEND: wayland ? "wayland" : "x11" },
      stdio: "pipe",
    });
    const active = desktop = { child, ready: false };
    let detail = "";
    let timedOut = false;
    const startTimer = setTimeout(() => {
      timedOut = true;
      child.kill();
    }, DESKTOP_START_MS);
    // The helper writes to stdout only after GTK has opened the window.
    createInterface({ input: child.stdout }).on("line", line => {
      if (line !== "ready" || timedOut || active.ready || desktop !== active) return;
      clearTimeout(startTimer);
      active.ready = true;
      ctx.ui.setWidget(WIDGET, undefined);
    });
    child.stderr.setEncoding("utf8").on("data", data => {
      detail = (detail + data).slice(-600);
    });
    child.once("error", error => { detail = error.message; });
    child.stdin.on("error", error => {
      if (error.code !== "EPIPE") detail = error.message;
    });
    child.once("close", (code, signal) => {
      clearTimeout(startTimer);
      if (desktop !== active) return;
      desktop = undefined;
      if (!active.ready || code !== 0) {
        const reason = timedOut ? "окно не открылось за 10 секунд" :
          detail.trim() || (signal ? `сигнал ${signal}` : code ? `код выхода ${code}` : "окно не открылось");
        ctx.ui.notify(`Питомец на рабочем столе: ${reason}`, "warning");
      }
      if (active.ready) mount(ctx);
    });
    if (settings.quiet) sendDesktop("quiet on");
    if (settings.home !== "off") sendDesktop(`home ${settings.home}`);
    if (settings.sound) sendDesktop("sound on");
    sendDesktop(scene);
  }

  /** @param {Context} ctx */
  function syncAnimation(ctx) {
    const animate = repaint && preference === "on" && !settings.quiet;
    if (animate && ticker === undefined) {
      ticker = ctx.setInterval(() => {
        // A live extension suspension may hide the widget and skip agent_end.
        if (phase !== "idle" && ctx.isIdle()) {
          reset(ctx);
          return;
        }
        const idle = scene === "idle";
        const changed = idle ? advanceIdle() : advanceFrame(SCENES[scene]);
        if (changed && !idle) closingBook = false;
        if (changed || renderedNod !== isNodding()) repaint?.();
      }, TICK_MS);
    } else if (!animate && ticker !== undefined) {
      ctx.clearTimer(ticker);
      ticker = undefined;
    }
  }

  /** @param {Context} ctx */
  function clearSettle(ctx) {
    if (settle === undefined) return;
    ctx.clearTimer(settle);
    settle = undefined;
  }

  /** @param {Context} ctx */
  function update(ctx) {
    /** @type {Scene | undefined} */
    let lastTool;
    for (const activity of tools.values()) {
      lastTool = activity;
      if (activity === "ask") break;
    }
    const next = approvals.size ? "wait" : lastTool ?? phase;
    if (scene === next) {
      clearSettle(ctx);
      return;
    }
    const remaining = holdUntil - performance.now();
    if ((preference !== "off" || desktop) && remaining > 0 &&
      next !== "idle" && next !== "reply" && next !== "ask" && next !== "wait") {
      // Coalesce short tool changes, but never delay a question or a real stop.
      settle ??= ctx.setTimeout(() => {
        settle = undefined;
        update(ctx);
      }, Math.ceil(remaining));
      return;
    }
    clearSettle(ctx);
    closingBook = scene === "read" && next === "edit";
    scene = next;
    frameIndex = frameTick = 0;
    if (scene === "idle") startIdlePose("rest");
    holdUntil = lastTool && scene !== "ask" && scene !== "wait" ? performance.now() + TOOL_GLIMPSE_MS : 0;
    sendDesktop(scene);
    repaint?.();
  }

  /** @param {Context} ctx */
  function reset(ctx) {
    phase = "idle";
    holdUntil = 0;
    tools.clear();
    approvals.clear();
    update(ctx);
  }

  /** @param {Context} ctx */
  function mount(ctx) {
    if (preference === "off" || desktop) return;
    ctx.ui.setWidget(WIDGET, (host, theme) => {
      const requestRender = () => host.requestRender();
      repaint = requestRender;
      syncAnimation(ctx);
      return {
        render(width) {
          const animate = preference === "on" && !settings.quiet;
          const idle = scene === "idle" && animate;
          const activity = idle ? IDLE_POSES[idlePose] : SCENES[scene];
          const [, stance, eye, wing, prop] = activity.frames[animate ? frameIndex : 0];
          const cancelled = scene === "idle" && reaction?.kind === "cancelled";
          const checked = reaction?.kind === "checked";
          const nod = renderedNod = animate && isNodding();
          const height = terminalRows(host) < 14 ? 2 : 6;
          const step = idle ? Math.floor(idleTick / 2) : frameIndex;
          const rows = drawGoose(width, height, distance, step,
            cancelled || nod ? "-" : eye, wing, theme, cancelled || nod ? "low" : stance);
          const label = cancelled ? "работа прервана" : activity.label;
          const sceneProp = animate && closingBook ? "[::]" : prop;
          const caption = `Гусь${checked ? " ✓" : ""} · ${label}${sceneProp ? `  ${sceneProp}` : ""}${checked ? " · проверка прошла" : ""}`;
          rows.push(theme.fg("muted", caption.slice(0, width)));
          return rows;
        },
        dispose() {
          if (repaint !== requestRender) return;
          repaint = undefined;
          syncAnimation(ctx);
        },
      };
    });
  }

  /** @param {unknown} _event @param {Context} ctx */
  function startSession(_event, ctx) {
    if (!isMainTui(ctx)) return;
    distance = 0;
    lastHabit = -1;
    clearReaction(ctx);
    taskStartedAt = undefined;
    reset(ctx);
    startIdlePose("walk");
    mount(ctx);
  }

  pi.on("session_start", (event, ctx) => {
    if (!isMainTui(ctx)) return;
    for (const key of ["home", "sound", "quiet"]) {
      try {
        const value = readSetting(key);
        if (key === "home") settings.home = HOME_CORNERS.has(value) ? value : DEFAULT_SETTINGS.home;
        else settings[key] = value === true;
      } catch {
        // An unreadable preference must not prevent starting a session.
      }
    }
    startSession(event, ctx);
  });
  pi.on("session_switch", startSession);
  pi.on("session_branch", startSession);
  pi.on("session_shutdown", (_event, ctx) => {
    if (!isMainTui(ctx)) return;
    stopDesktop();
    clearReaction(ctx);
    reset(ctx);
    ctx.ui.setWidget(WIDGET, undefined);
  });

  pi.on("agent_start", (_event, ctx) => {
    if (!isMainTui(ctx)) return;
    if (reaction?.kind === "cancelled") clearReaction(ctx);
    taskStartedAt ??= performance.now();
    phase = "think";
    update(ctx);
  });
  pi.on("agent_end", ({ messages, willContinue }, ctx) => {
    if (!isMainTui(ctx)) return;
    reset(ctx);
    if (willContinue) return;
    const longTask = taskStartedAt !== undefined && performance.now() - taskStartedAt >= LONG_TASK_MS;
    taskStartedAt = undefined;
    const lastReply = messages.findLast(message => message.role === "assistant");
    if (lastReply?.stopReason === "aborted") react(ctx, "cancelled");
    else if (lastReply?.stopReason === "stop") sendDesktop(longTask ? "done long" : "done");
  });
  pi.on("turn_start", (_event, ctx) => {
    if (!isMainTui(ctx) || phase === "think") return;
    phase = "think";
    update(ctx);
  });
  pi.on("message_update", ({ assistantMessageEvent: { type } }, ctx) => {
    if (!isMainTui(ctx) || phase === "idle") return;
    const next = type === "text_start" || type === "text_delta" ? "reply"
      : type === "thinking_start" || type === "thinking_delta" ? "think"
      : phase;
    if (phase === next) return;
    phase = next;
    update(ctx);
  });

  pi.on("tool_execution_start", ({ toolCallId, toolName }, ctx) => {
    if (!isMainTui(ctx) || phase === "idle") return;
    tools.set(toolCallId, toolScene(toolName));
    phase = "think";
    update(ctx);
  });
  pi.on("tool_execution_end", ({ toolCallId }, ctx) => {
    if (isMainTui(ctx) && tools.delete(toolCallId)) update(ctx);
  });
  pi.on("tool_result", ({ toolName, input, details, isError }, ctx) => {
    if (!isMainTui(ctx) || phase === "idle" || toolName !== "bash" || isError ||
      !details || details.timedOut || details.outputIncomplete || details.async || details.service || details.terminalId ||
      (details.exitCode !== undefined && details.exitCode !== 0) || input.async === true ||
      input.name !== undefined || input.ready !== undefined) return;
    if (isCheckCommand(input.command)) react(ctx, "checked");
  });
  pi.on("tool_approval_requested", ({ approvalId }, ctx) => {
    if (!isMainTui(ctx) || phase === "idle") return;
    approvals.add(approvalId);
    update(ctx);
  });
  pi.on("tool_approval_resolved", ({ approvalId }, ctx) => {
    if (isMainTui(ctx) && approvals.delete(approvalId)) update(ctx);
  });

  pi.registerCommand("goose", {
    description: `Гусь: ${GOOSE_USAGE}`,
    getArgumentCompletions(argumentPrefix) {
      const [option, subcommand, extra] = argumentPrefix.trimStart().toLowerCase().split(/\s+/);
      if (extra !== undefined) return null;
      const choices = subcommand === undefined ? GOOSE_OPTIONS : GOOSE_SUBCOMMANDS.get(option);
      if (!choices) return null;
      const prefix = subcommand ?? option;

      const items = [];
      for (const label of choices) {
        if (!label.startsWith(prefix)) continue;
        const takesArgument = subcommand === undefined && GOOSE_SUBCOMMANDS.has(label);
        if (label === prefix && !takesArgument) continue;
        const value = subcommand !== undefined ? `${option} ${label}` : takesArgument ? `${label} ` : label;
        items.push({ label, value });
      }
      return items.length ? items : null;
    },
    async handler(args, ctx) {
      if (!isMainTui(ctx)) return;
      const option = args.trim().toLowerCase();
      if (option === "desktop") {
        toggleDesktop(ctx);
        return;
      }
      if (option === "feed") {
        if (desktop) sendDesktop("feed");
        else ctx.ui.notify("Сначала выпусти питомца: /goose desktop.", "warning");
        return;
      }
      if (option === "home" || option.startsWith("home ")) {
        const corner = option.slice(4).trim();
        if (!HOME_CORNERS.has(corner)) {
          ctx.ui.notify("/goose home <top-left|top-right|bottom-left|bottom-right|off>", "warning");
          return;
        }
        settings.home = corner;
        sendDesktop(`home ${corner}`);
        ctx.ui.notify(corner === "off" ? "Любимое место гуся сброшено." : `Любимое место гуся: ${corner}`, "info");
        persistSetting(ctx, "home", corner);
        return;
      }
      if (option === "sound on" || option === "sound off") {
        settings.sound = option === "sound on";
        sendDesktop(option);
        ctx.ui.notify(!settings.sound ? "Звук гуся выключен." : settings.quiet
          ? "Звук включён, но в тихом режиме гусь молчит." : "Гусь будет подавать голос (нужен paplay).", "info");
        persistSetting(ctx, "sound", settings.sound);
        return;
      }
      if (option === "quiet on" || option === "quiet off") {
        settings.quiet = option === "quiet on";
        sendDesktop(option);
        syncAnimation(ctx);
        repaint?.();
        ctx.ui.notify(settings.quiet ? "Тихий режим гуся включён." : "Тихий режим гуся выключен.", "info");
        persistSetting(ctx, "quiet", settings.quiet);
        return;
      }
      if (option === "run") {
        await runGoose(ctx);
        return;
      }
      const next = option || (preference === "off" && !desktop ? "on" : "off");
      if (next !== "on" && next !== "off" && next !== "still") {
        ctx.ui.notify(`Использование: ${GOOSE_USAGE}`, "warning");
        return;
      }
      if (next === preference && !desktop) return;
      const wasHidden = preference === "off" || desktop !== undefined;
      stopDesktop();
      preference = next;
      if (next === "off") {
        update(ctx);
        ctx.ui.setWidget(WIDGET, undefined);
      } else if (wasHidden) {
        mount(ctx);
      } else {
        syncAnimation(ctx);
        repaint?.();
      }
    },
  });
}
