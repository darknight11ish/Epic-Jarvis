/**
 * Settings -> Jarvis's voice: custom voices, in words, with no page in them
 * (tests/custom-voices.mjs checks every sentence against the backend's real
 * GET /api/voice/voices and POST answers in tests/fixtures/
 * voice-training-cases.json).
 *
 * docs/JARVIS-API.md section 15. Jarvis can speak in a voice the owner
 * recorded: a sentence Jarvis shows, read aloud (the words ARE the shown
 * sentence - this app transcribes nothing), or a WAV file with its words
 * typed in. Adding a voice and switching to one each raise ONE approval
 * card; going back to the built-in voice and deleting a voice are
 * immediate. The better voice on the second graphics card is its own
 * switch: ON a card, OFF at once. A recording that sounds like the owner
 * is refused - Jarvis speaking in the owner's voice could pass its own "is
 * it the owner?" check. How fast every voice speaks (Slower / Normal /
 * Faster) is the PC's `speed` block: no card either way. Which of Kokoro's
 * own voices the built-in one uses is the PC's `speaker` block, the same
 * shape: no card either way. "Voice follows the face" (an animal face
 * speaks in its own built-in voice) is the PC's `face_voice` block, an
 * on/off switch: no card either way. Under it, each animal's own voice,
 * pitch and pace (`face_voice.animals`), with "Try it" and "Reset to its
 * own voice": no card either way.
 *
 * The server's sentences (`why`, `error`, `fallback`) are written for the
 * owner and are shown as they are, first letter raised.
 *
 * @module custom-voices
 */

const obj = (v) => (v && typeof v === "object" && !Array.isArray(v) ? v : {});
const yes = (v) => v === true;
const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : 0);

/** The server's own sentence, first letter up, one full stop. */
export function sentence(text) {
  const s = String(text || "").trim().replace(/[.\s]+$/, "");
  return s ? `${s.charAt(0).toUpperCase()}${s.slice(1)}.` : "";
}

/** What makes the sound, in words. */
export const ENGINES = Object.freeze({
  kokoro: "the built-in voice",
  zipvoice: "the chosen voice, made on this PC's processor",
  // Pocket TTS is built but not switched on: it would REPLACE ZipVoice if
  // the owner's bake-off says so (jarvis_voices.PROCESSOR_ENGINE), and it
  // is the same thing to the owner - so the same words, never a new row.
  pocket: "the chosen voice, made on this PC's processor",
  f5: "the better voice, made on the second graphics card",
  none: "nothing - no voice could speak",
});

/**
 * "How fast Atlas speaks": `{show, choice, choices: [{id, label}], title,
 * detail, note}` from the PC's own `speed` block. The choices and every
 * word are the PC's (a new choice needs no app release); `show` is false on
 * a PC too old to have it. No card either way.
 */
export function speedView(status) {
  const sp = obj(obj(status).speed);
  const choices = (Array.isArray(sp.choices) ? sp.choices : [])
    .filter((c) => c && typeof c.id === "string" && c.id && typeof c.label === "string" && c.label)
    .map((c) => ({ id: c.id, label: c.label }));
  if (!choices.length) {
    return { show: false, choice: "", choices: [], title: "", detail: "", note: "" };
  }
  return {
    show: true,
    choice: typeof sp.choice === "string" ? sp.choice : "",
    choices,
    title: String(sp.title || "How fast Atlas speaks"),
    detail: String(sp.detail || ""),
    note: String(sp.note || ""),
  };
}

/**
 * "Jarvis's built-in voice": which of Kokoro's own voices - the same
 * shape as speedView, from the PC's `speaker` block. No card either way.
 */
export function speakerView(status) {
  const sk = obj(obj(status).speaker);
  // `detail`: the PC's one plain line under a voice's name - only Ashby and
  // Clara, the two voices made for Jarvis, carry one ("" for every other).
  const choices = (Array.isArray(sk.choices) ? sk.choices : [])
    .filter((c) => c && typeof c.id === "string" && c.id && typeof c.label === "string" && c.label)
    .map((c) => ({ id: c.id, label: c.label, detail: typeof c.detail === "string" ? c.detail.trim() : "" }));
  if (!choices.length) {
    return { show: false, choice: "", choices: [], title: "", detail: "", note: "" };
  }
  return {
    show: true,
    choice: typeof sk.choice === "string" ? sk.choice : "",
    choices,
    title: String(sk.title || "Jarvis's built-in voice"),
    detail: String(sk.detail || ""),
    note: String(sk.note || ""),
  };
}

/** "Voice for my messages": the PC's `mine` block, same shape as speakerView. */
export function mineView(status) {
  const m = obj(obj(status).mine);
  const choices = (Array.isArray(m.choices) ? m.choices : [])
    .filter((c) => c && typeof c.id === "string" && c.id && typeof c.label === "string" && c.label)
    .map((c) => ({ id: c.id, label: c.label, detail: "" }));
  if (!choices.length) {
    return { show: false, choice: "", choices: [], title: "", detail: "", note: "" };
  }
  return {
    show: true,
    choice: typeof m.choice === "string" ? m.choice : "",
    choices,
    title: String(m.title || "Voice for my messages"),
    detail: String(m.detail || ""),
    note: String(m.note || ""),
  };
}

/**
 * "Voice follows the face": `{show, enabled, speaking, title, detail, line}`
 * from the PC's `face_voice` block - an on/off switch, no card either way.
 * `line` is the PC's own sentence about what is happening now; `show` is
 * false on a PC too old to have it.
 */
export function faceVoiceView(status) {
  const fv = obj(status).face_voice;
  if (!fv || typeof fv !== "object" || Array.isArray(fv) || typeof fv.enabled !== "boolean") {
    return { show: false, enabled: false, speaking: false, title: "", detail: "", line: "" };
  }
  return {
    show: true,
    enabled: fv.enabled,
    speaking: yes(fv.speaking),
    title: String(fv.title || "Voice follows the face"),
    detail: String(fv.detail || ""),
    line: String(fv.line || ""),
  };
}

/** The eight animal faces, and the robot (counted as one here as everywhere,
 *  2026-09-28), that have a voice of their own. */
export const ANIMAL_FACES = Object.freeze(["redpanda", "pygmyowl", "seaotter", "monkey", "robot", "cat", "penguin", "axolotl", "dragon",
  "steward", "archivist", "navigator", "oracle", "prism", "knight", "breakwater", "keystone", "diver", "whiz",
  "moonherald", "rainmaker", "headliner", "olympian", "vanguard", "made"]);

/**
 * The one-time question the PC asks after an animal face is picked (the
 * owner, 2026-09-28): `{show, face, question, use, keep}` from
 * `face_voice.offer`, or `show: false` when there is none. Every word is
 * the PC's, shown as it is ("The Red Panda has its own voice. Use it?",
 * "Use it", "Keep my voice"). voice_training.rs `face_offer_of` checks the
 * same shape for the Faces window.
 */
export function faceOfferView(status) {
  const o = obj(obj(obj(status).face_voice).offer);
  const word = (v) => (typeof v === "string" ? v.trim() : "");
  const view = { face: word(o.face), question: word(o.question), use: word(o.use), keep: word(o.keep) };
  const whole = ANIMAL_FACES.includes(view.face) && view.question && view.use && view.keep;
  return whole ? { show: true, ...view } : { show: false, face: "", question: "", use: "", keep: "" };
}

/** The pitch range when the PC does not say: 3 steps deeper to 4 higher. */
export const PITCH_RANGE = Object.freeze({ min: -3, max: 4, step: 0.5 });

/**
 * A pitch in plain words, for the slider's value and for a screen reader:
 * "2 steps higher", "1.5 steps deeper", "Normal pitch". The same words the
 * PC uses in its own lines (jarvis_voices.pitch_words).
 */
export function pitchWords(semis) {
  const s = num(semis);
  if (Math.abs(s) < 1e-9) return "Normal pitch";
  const n = String(Math.abs(s));
  return `${n} step${n === "1" ? "" : "s"} ${s > 0 ? "higher" : "deeper"}`;
}

/** The slider's short value: "+2", "-1.5", "0". */
export function pitchShort(semis) {
  const s = num(semis);
  return s > 0 ? `+${s}` : String(s);
}

/**
 * Each animal's voice, under "Voice follows the face": `{show, title,
 * detail, voices: [{id, label}], paces: [{id, label}], pitch: {min, max,
 * step}, animals: [{face, name, speaker, semitones, pace, changed, line}]}`
 * from the PC's `face_voice` block. Every choice and word is the PC's; no
 * card either way. `show` is false on a PC too old to have it.
 */
export function animalVoicesView(status) {
  const fv = obj(obj(status).face_voice);
  const ch = obj(fv.animal_choices);
  const pick = (list) => (Array.isArray(list) ? list : [])
    .filter((c) => c && typeof c.id === "string" && c.id && typeof c.label === "string" && c.label)
    .map((c) => ({ id: c.id, label: c.label }));
  const voices = pick(ch.voices);
  const paces = pick(ch.paces);
  const p = obj(ch.pitch);
  const fin = (v, d) => (typeof v === "number" && Number.isFinite(v) ? v : d);
  const pitch = {
    min: fin(p.min, PITCH_RANGE.min),
    max: fin(p.max, PITCH_RANGE.max),
    step: fin(p.step, PITCH_RANGE.step) > 0 ? fin(p.step, PITCH_RANGE.step) : PITCH_RANGE.step,
  };
  const animals = (Array.isArray(fv.animals) ? fv.animals : [])
    .filter((a) => a && typeof a.face === "string" && a.face && typeof a.name === "string"
      && typeof a.speaker === "string" && typeof a.pace === "string"
      && typeof a.semitones === "number" && Number.isFinite(a.semitones))
    .map((a) => ({
      face: a.face,
      name: a.name,
      speaker: a.speaker,
      semitones: a.semitones,
      pace: a.pace,
      changed: yes(a.changed),
      // Its answer to the one-time question: "use", "keep" or null.
      answer: a.answer === "use" || a.answer === "keep" ? a.answer : null,
      line: String(a.line || ""),
    }));
  if (!animals.length || !voices.length || !paces.length) {
    return { show: false, title: "", detail: "", voices: [], paces: [], pitch, animals: [] };
  }
  return {
    show: true,
    title: String(fv.animals_title || "Each animal's voice"),
    detail: String(fv.animals_detail || ""),
    voices,
    paces,
    pitch,
    animals,
  };
}

/*
 * "Try it" for one animal, in words. The phone says exactly the same
 * (CustomVoices.kt `TRY_*`, held together by tests/custom-voices.mjs).
 * The sound plays in the window that asked for it - Settings here - and
 * never over Jarvis: it is refused while Jarvis is talking or listening,
 * and stopped the moment a question or an answer starts.
 */
/** While the PC makes the sound. */
export const TRY_ASKING = "Asking the PC for the sound…";
/** Refused: Jarvis is talking, or listening to the owner. */
export const TRY_BUSY = "Atlas is busy talking or listening. Try it again in a moment.";
/** Cut short: a question or an answer started while it played. */
export const TRY_STOPPED = "Stopped, because Atlas is talking or listening now.";
/** A PC whose backend has no "Try it" route yet (said by the Rust, voice_training.rs). */
export const TRY_UPDATE = "Your PC cannot play an animal's voice yet. In PowerShell on the PC, in the Jarvis folder, run: .\\scripts\\apply-patches.ps1 . Then restart Jarvis.";
/** While it plays. */
export const tryPlaying = (name) => `Playing the ${name}'s voice.`;
/** Once it has played to the end. */
export const tryDone = (name) => `That was the ${name}'s voice.`;

/*
 * "Hear it" for one built-in voice (2026-09-29): a button on every voice in
 * "Jarvis's built-in voice". The PC says one fixed line in that voice, by
 * name, and the voice Jarvis uses does not change. It plays the way "Try it"
 * does - here, never over Jarvis, stopped when a question or answer starts -
 * and says the same words as "Try it" while it asks (`TRY_ASKING`) and when a
 * question cuts it short (`TRY_STOPPED`). The phone says exactly the same
 * (CustomVoices.kt `HEAR_*`, held together by tests/custom-voices.mjs).
 */
/** The button on each voice. */
export const HEAR_LABEL = "Hear it";
/** Refused: Jarvis is talking, or listening to the owner, or Jarvis Live has the microphone. */
export const HEAR_BUSY = "Atlas is busy talking or listening. Try again in a moment.";
/** Refused: App lock would ask again (the button is out of reach then; belt and braces). */
export const HEAR_LOCKED = "Atlas is locked right now. Unlock it, then try again.";
/** A PC whose backend has no sample route yet (said by the Rust, voice_training.rs). */
export const HEAR_UPDATE = "Your PC cannot play voice samples yet. In PowerShell on the PC, in the Jarvis folder, run: .\\scripts\\apply-patches.ps1 . Then restart Jarvis.";
/** The button's words while a sample plays (pressing it again stops the sample). */
export const HEAR_STOP = "Stop";
/** Said next to the voice when the owner stops a sample. */
export const HEAR_STOPPED = "Stopped.";
/** While it plays: the voice's own label ("American (female) - Bella"). */
export const hearPlaying = (label) => `Playing ${label}.`;
/** Once it has played to the end. */
export const hearDone = (label) => `That was ${label}.`;

/** Which voice Jarvis speaks in, and what makes the next sentence. */
export function speakingLine(status) {
  const st = obj(status);
  const name = String(st.active_name || "").trim() || "Built-in voice";
  const engine = ENGINES[st.speaking_with] || "";
  const who = st.active === "builtin" || !st.active ? "its built-in voice" : `"${name}"`;
  return `Jarvis speaks in ${who}.${engine && st.active !== "builtin" ? ` The next sentence is made with ${engine}.` : ""}`;
}

/** Why the built-in voice is used instead of the chosen one, or null. */
export function fallbackLine(status) {
  const why = String(obj(status).fallback || "").trim().replace(/\.$/, "");
  return why ? `Atlas is using its built-in voice instead, because ${why}.` : null;
}

/** A card waiting to add a voice or switch to one, or null. */
export function pendingLine(status, approveWhere) {
  const p = obj(status).pending;
  if (!p || typeof p !== "object") return null;
  const name = String(p.name || p.voice || "").trim();
  if (p.kind === "create") {
    return `Waiting for your approval to add "${name}". Approve it ${approveWhere} — nothing is kept until you do.`;
  }
  return `Waiting for your approval to speak in "${name}". Approve it ${approveWhere} — nothing changes until you do.`;
}

/** How the last voice card ended - the server's own sentence - or null. */
export function lastLine(status) {
  const l = obj(status).last;
  if (!l || typeof l !== "object") return null;
  return sentence(l.why) || null;
}

/**
 * One row per voice for the list: `{id, name, detail, tone, builtin,
 * ready, active}`. A custom voice says how long its recording is; a voice
 * that cannot be used says why.
 */
export function voiceRows(status) {
  const st = obj(status);
  const rows = Array.isArray(st.voices) ? st.voices : [];
  return rows.filter((v) => v && typeof v.id === "string" && v.id).map((v) => {
    const builtin = yes(v.builtin) || v.id === "builtin";
    const ready = yes(v.ready);
    let detail;
    if (!ready) {
      detail = `Cannot be used: ${String(v.why || "it is not ready").trim().replace(/\.$/, "")}.`;
    } else if (builtin) {
      detail = "Atlas's own voice. Always there to fall back on.";
    } else {
      detail = `A ${num(v.seconds).toFixed(1)}-second recording.`;
    }
    return {
      id: v.id,
      name: String(v.name || v.id),
      detail,
      tone: ready ? "" : "warn",
      builtin,
      ready,
      active: st.active === v.id,
    };
  });
}

/** The better voice's switch, in words: `{show, on, waiting, canTurnOn, lines}`. */
export function betterView(status, approveWhere) {
  const b = obj(obj(status).better_voice);
  if (!Object.keys(b).length) return { show: false, on: false, waiting: false, canTurnOn: false, lines: [] };
  const on = yes(b.enabled);
  const waiting = !on && yes(b.pending);
  const canTurnOn = yes(b.can_turn_on);
  const lines = [];
  if (waiting) {
    lines.push({ text: `Waiting for your approval to turn it on. Approve it ${approveWhere} — nothing changes until you do.`, tone: "waiting" });
  }
  if (b.why) lines.push({ text: sentence(b.why), tone: canTurnOn ? "" : "why" });
  if (on || waiting) {
    const state = { off: "Off", loading: "Loading", ready: "Ready", failed: "Failed" }[b.state] || "";
    if (state) lines.push({ text: `${state}: ${sentence(b.state_why) || "no reason given."}`, tone: b.state === "failed" ? "why" : "" });
    // The files' reason, unless the state line has just said it.
    if (b.files === false && b.files_why && String(b.state_why || "").trim() !== String(b.files_why).trim()) {
      lines.push({ text: sentence(b.files_why), tone: "why" });
    }
  }
  const last = obj(b.last);
  if (last.why) lines.push({ text: sentence(last.why), tone: "" });
  // The switch is offered only with a capable second card (the doc's
  // "offer the switch only when can_turn_on"), and while it is on or its
  // card waits, so it can always be turned off.
  return { show: canTurnOn || on || waiting, on, waiting, canTurnOn, lines };
}

/** One line per recent say() (`timings`, oldest first): newest first, at most `n`. */
export function timingLines(status, n = 5) {
  const rows = Array.isArray(obj(status).timings) ? obj(status).timings : [];
  return rows.slice(-n).reverse().map((t) => {
    const r = obj(t);
    if (r.engine === "none") {
      return `Nothing was said: ${String(r.failed || "no voice could speak").trim().replace(/\.$/, "")}.`;
    }
    const what = ENGINES[r.engine] || "a voice";
    let line = `${what.charAt(0).toUpperCase()}${what.slice(1)}: ${num(r.seconds).toFixed(1)} s to make ${num(r.audio_seconds).toFixed(1)} s of speech (${Math.round(num(r.chars))} characters).`;
    const fb = String(r.fallback || "").trim().replace(/\.$/, "");
    if (fb) line += ` The chosen voice was not used, because ${fb}.`;
    const note = String(r.note || "").trim();
    if (note) line += ` ${sentence(note)}`;
    return line;
  });
}

/** The sentence to show while recording, from the server's list. */
export function sentenceToRead(status, index) {
  const list = (Array.isArray(obj(status).sentences) ? obj(status).sentences : [])
    .filter((s) => typeof s === "string" && s.trim());
  if (!list.length) return "";
  const i = ((Number(index) || 0) % list.length + list.length) % list.length;
  return list[i];
}

/** The server's limits for a voice, with its own numbers when missing. */
export function voiceLimits(status) {
  const l = obj(obj(status).limits);
  return {
    minSeconds: num(l.min_seconds) || 3,
    maxSeconds: num(l.max_seconds) || 10,
    maxName: num(l.max_name_chars) || 40,
    maxWords: num(l.max_transcript_chars) || 300,
    maxBytes: num(l.max_clip_bytes) || 2900000,
    maxVoices: num(l.max_voices) || 20,
  };
}

/**
 * Why "Add this voice" cannot be pressed, or null. `way` is "record" or
 * "file"; `recording` is the held recording's `{seconds, peak}`; `file`
 * `{name, size}`. The server checks everything again.
 */
export function addBlocker({ way, name, words, recording, file, linkBlocker, status }) {
  const lim = voiceLimits(status);
  const n = String(name || "").trim();
  if (linkBlocker) return linkBlocker;
  if (!n) return "Give the voice a name.";
  if (n.length > lim.maxName) return `The name is ${n.length} characters; the most is ${lim.maxName}.`;
  if (way === "file") {
    if (!file) return "Choose a WAV file.";
    if (!/\.wav$/i.test(String(file.name || ""))) return "That is not a WAV file. Choose a file ending in .wav.";
    if (num(file.size) > lim.maxBytes) return `That file is too big; the most is ${(lim.maxBytes / 1e6).toFixed(1)} MB. Use a clip of ${lim.maxSeconds} seconds at most.`;
    const w = String(words || "").trim();
    if (!w) return "Type exactly what is said in the recording.";
    if (w.length > lim.maxWords) return `The words are ${w.length} characters; the most is ${lim.maxWords}.`;
    return null;
  }
  const r = obj(recording);
  if (!recording) return "Record the sentence first.";
  if (num(r.peak) < 0.02) return "That was silent. Check the microphone, then record it again.";
  if (num(r.seconds) < lim.minSeconds) return `That was too short. Read the whole sentence; it needs ${lim.minSeconds} to ${lim.maxSeconds} seconds.`;
  return null;
}

/** The plain sentence for a recording that sounds like the owner. */
export const OWNER_VOICE = "This sounds like you, so Atlas won't copy it.";

/**
 * What the PC answered to adding, switching, deleting or the better voice,
 * in words: `{text, detail, tone, waiting}`. `detail` carries the server's
 * own sentence under a plain one.
 */
export function voiceReply(answer, approveWhere) {
  const a = obj(answer);
  if (a.refused === "owner_voice") {
    return { text: OWNER_VOICE, detail: sentence(a.error), tone: "bad", waiting: false };
  }
  if (a.refused === "owner_check_failed" || a.refused === "no_voice_check") {
    return {
      text: "Atlas could not make sure this is not your own voice, so it won't copy it.",
      detail: sentence(a.error),
      tone: "bad",
      waiting: false,
    };
  }
  if (a.error) return { text: sentence(a.error), detail: "", tone: "bad", waiting: false };
  if (a.ok === true && a.pending === true) {
    return {
      text: `Waiting for your approval. Approve it ${approveWhere} — nothing changes until you do.`,
      detail: "",
      tone: "ok",
      waiting: true,
    };
  }
  if (a.ok === true && a.deleted) return { text: "Deleted.", detail: "", tone: "ok", waiting: false };
  if (a.ok === true) return { text: sentence(a.message) || "Done.", detail: "", tone: "ok", waiting: false };
  return { text: "Atlas did not say whether it changed.", detail: "", tone: "bad", waiting: false };
}

/** The question asked before deleting a voice. */
export function deleteQuestion(row) {
  const r = obj(row);
  return `Delete the voice "${r.name}" for good? Its recording is deleted from your PC.${r.active ? " Atlas goes back to its built-in voice." : ""}`;
}

/** Said beside "Add a voice", always. */
export const CONSENT =
  "Only add the voice of someone who has agreed to it. A recording that sounds like you is refused. The recording stays on your PC; nothing is sent anywhere else.";
