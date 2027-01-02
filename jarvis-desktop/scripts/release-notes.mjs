/**
 * "What changed?" for a desktop release, in plain words.
 *
 * Run by .github/workflows/desktop-release.yml. The text goes into `latest.json`
 * (what Settings -> Updates shows, and what `backend/jarvis_quick.py` reads to
 * answer "what changed in the update?" in chat) and into the release page, so
 * the two cannot say different things.
 *
 * The changes are the plain-words notes added under changelog.d/ since the
 * previous published build, sorted into New and Fixed by
 * tools/gen_client_changes.py - the same code the phone's page uses. Known
 * problems come from docs/known-problems.md, which is kept by hand. Nothing is
 * cut off: whole lines are left out and counted instead.
 *
 *   node scripts/release-notes.mjs --version 0.2.320 --commit 0c15f81 \
 *     --since 1a2b3c4
 *
 * Prints the notes to stdout. Exit 1 only for a version/commit it cannot use.
 */
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

/** The repository root, from this file's own place (scripts -> app -> root). */
export const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");

/** Under what chat reads back whole (`_release_notes` cuts at 1500). */
export const MAX_CHARS = 1400;
export const NOTHING = "Small behind-the-scenes improvements only.";

/** The lines under "## <heading>" in docs/known-problems.md. */
export function knownProblems(text, heading) {
  const out = [];
  let inside = false;
  for (const line of String(text || "").split(/\r?\n/)) {
    if (/^##\s+/.test(line)) {
      inside = line.replace(/^##\s+/, "").trim() === heading;
    } else if (inside && /^-\s+/.test(line)) {
      out.push(line.replace(/^-\s+/, "").trim());
    }
  }
  return out;
}

/** The notes text for one release. Pure, so the test drives it directly. */
export function buildNotes({
  version, commit, groups = {}, known = [], maxChars = MAX_CHARS,
} = {}) {
  if (!/^\d+\.\d+\.\d+$/.test(String(version || ""))) {
    throw new Error(`version must look like 1.2.3, got ${JSON.stringify(version)}`);
  }
  if (!/^[0-9a-f]{7,40}$/.test(String(commit || ""))) {
    throw new Error(`commit must be a hex sha, got ${JSON.stringify(commit)}`);
  }
  const lists = [["New", groups.new || []], ["Fixed", groups.fixed || []]];
  const problems = known.length
    ? ["", "Known problems", ...known.map((k) => `- ${k}`)] : [];
  // Room is shared out one line at a time, so neither list crowds out the other.
  const kept = lists.map(() => []);
  const size = () => [...kept.flat(), ...problems].join("\n").length + 120;
  for (let i = 0; lists.some(([, all]) => i < all.length); i++) {
    for (let j = 0; j < lists.length; j++) {
      const line = lists[j][1][i];
      if (line !== undefined && kept[j].length === i &&
          size() + line.length + 3 <= maxChars) {
        kept[j].push(`- ${line}`);
      }
    }
  }
  const out = [`Atlas Desktop ${version}`];
  lists.forEach(([name, all], j) => {
    if (!all.length) return;
    out.push("", name, ...kept[j]);
    const more = all.length - kept[j].length;
    if (more > 0) out.push(`- And ${more} more.`);
  });
  if (!lists.some(([, all]) => all.length)) out.push("", NOTHING);
  out.push(...problems);
  return out.join("\n");
}

/** {new, fixed} for the notes added in `rev` ("old..new", or one commit). */
export function readGroups(rev, root = ROOT) {
  for (const python of ["python3", "python"]) {
    try {
      return JSON.parse(execFileSync(python,
        [join(ROOT, "tools", "gen_client_changes.py"), "--root", root,
          "--rev", rev, "--groups"], { encoding: "utf8" }));
    } catch (e) {
      if (python === "python") throw e;
    }
  }
}

function args(argv) {
  const out = {};
  for (let i = 0; i < argv.length; i += 2) {
    const key = argv[i];
    if (!key.startsWith("--") || i + 1 >= argv.length) {
      throw new Error(`expected --name value pairs, got ${key}`);
    }
    out[key.slice(2)] = argv[i + 1];
  }
  return out;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const a = args(process.argv.slice(2));
  let known = [];
  try {
    known = knownProblems(
      readFileSync(join(ROOT, "docs", "known-problems.md"), "utf8"), "Windows");
  } catch {
    /* no file: the notes simply have no Known problems list */
  }
  const notes = buildNotes({
    version: a.version,
    commit: a.commit,
    // With no usable previous build (the first publish), the newest 40 commits.
    groups: readGroups(a.since ? `${a.since}..${a.commit}` : `${a.commit}~40..${a.commit}`),
    known,
  });
  process.stdout.write(`${notes}\n`);
  console.error(`release notes: ${notes.length} characters`);
}
