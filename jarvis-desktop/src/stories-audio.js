/**
 * The Story desk's sound: recording, replay, talking into a box, and hearing a page read back.
 *
 * It offers one thing, `window.StoriesAudio`:
 *   recorder({person, title, onUpdate})  record with the microphone, saving while it records
 *   uploadFile(file, {person, title, onProgress})  add a recording that already exists
 *   player()                             replay a saved recording from any second
 *   dictateInto(input, {onState})        press to start, press again to stop; words go at the caret
 *   readAloud({person, page, text, ...}) read a page back, playing their real voice for quotes
 *
 * Everything goes through the desktop bridge (stories_get / stories_do). No sound is kept
 * here once it has been sent or played, and nothing here ever submits a form or runs a command.
 * The words Atlas's model writes never go into a box: dictation is only the person's own speech.
 */
(function () {
  "use strict";

  const PIECE_S = 15;
  const SEND_BYTES = 128 * 1024;      // send a piece of a live recording once this much is waiting
  const MAX_BYTES = 1024 * 1024;      // one piece sent, well under the bridge's ceiling
  const RATE = 16000;
  const CLIP_S = 75;                  // one dictation clip; it carries on into the next one

  const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
  const toast = (text, bad) => {
    if (window.Stories && window.Stories.toast) window.Stories.toast(text, bad);
  };

  /* -- the bridge -------------------------------------------------------- */

  async function call(command, args) {
    try {
      const reply = await window.__TAURI__.core.invoke(command, args);
      const body = reply && reply.body !== undefined ? reply.body : reply;
      const status = reply && reply.status !== undefined ? reply.status : 200;
      if (body && typeof body === "object") {
        return { ...body, status, ok: body.ok !== false && status < 400 };
      }
      return { ok: false, status, said: "The PC sent back nothing I could use." };
    } catch (error) {
      const said = typeof error === "string" ? error : (error && error.message) || "";
      return { ok: false, status: 0, said: said || "Atlas on this PC did not answer." };
    }
  }

  const get = (query) => call("stories_get", { query });
  const send = (body) => call("stories_do", { body });

  /* -- small tools ------------------------------------------------------- */

  function toBase64(bytes) {
    let text = "";
    for (let i = 0; i < bytes.length; i += 0x8000) {
      text += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    }
    return btoa(text);
  }

  function wavUrl(base64) {
    const text = atob(base64);
    const bytes = new Uint8Array(text.length);
    for (let i = 0; i < text.length; i += 1) bytes[i] = text.charCodeAt(i);
    return URL.createObjectURL(new Blob([bytes], { type: "audio/wav" }));
  }

  function joinBytes(parts, total) {
    const out = new Uint8Array(total);
    let at = 0;
    for (const part of parts) {
      out.set(part, at);
      at += part.length;
    }
    return out;
  }

  async function openMic() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      throw new Error("This window cannot use a microphone.");
    }
    try {
      return await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
    } catch (error) {
      if (error && error.name === "NotFoundError") throw new Error("No microphone was found. Plug one in.");
      if (error && error.name === "NotAllowedError") {
        throw new Error("The microphone is blocked for this app. Allow it in Windows privacy settings.");
      }
      throw new Error("The microphone could not be opened.");
    }
  }

  const stopTracks = (stream) => stream && stream.getTracks().forEach((track) => track.stop());

  /* ======================================================================
     Recording: saved on the PC while it is being made
     ====================================================================== */

  const busyRecorders = new Set();

  window.Stories.recordingBusy = () => busyRecorders.size > 0;

  window.addEventListener("beforeunload", (event) => {
    if (!busyRecorders.size) return;
    event.preventDefault();
    event.returnValue = "A recording is still going. Stop it before you close this window.";
  });

  function recorder(options) {
    const person = options.person;
    const title = options.title || "";
    const state = { status: "idle", seconds: 0, level: 0, said: "", saved: 0, rec: "" };
    const everything = [];              // the whole recording, so it can be sent again
    let waiting = [];
    let waitingBytes = 0;
    let upload = "";
    let seq = 0;
    let restarted = false;
    let media = null;
    let stopped = null;
    let dropped = false;
    let stream = null;
    let audio = null;
    let analyser = null;
    let ticker = 0;
    let startedAt = 0;
    let before = 0;
    let chain = Promise.resolve();
    let pumping = null;

    const tell = () => options.onUpdate && options.onUpdate({ ...state });
    const set = (patch) => {
      Object.assign(state, patch);
      tell();
    };
    const elapsed = () => before + (state.status === "recording" ? (performance.now() - startedAt) / 1000 : 0);

    async function open() {
      const name = `Recording ${stamp()}.webm`;
      const reply = await send({ do: "upload_start", person, name, bytes: 0, title, recorded: true });
      if (!reply.ok) throw new Error(reply.said || "The recording could not be started.");
      upload = reply.upload;
      seq = 0;
      return reply;
    }

    function cancelUpload() {
      if (!upload) return Promise.resolve();
      const gone = upload;
      upload = "";
      return send({ do: "upload_finish", upload: gone, cancel: true });
    }

    async function start() {
      if (state.status !== "idle") return false;
      set({ status: "starting", said: "" });
      try {
        await open();                   // the person's yes to being recorded is checked here
        stream = await openMic();
      } catch (error) {
        await cancelUpload();
        set({ status: "error", said: error.message });
        return false;
      }
      const type = ["audio/webm;codecs=opus", "audio/webm"].find((t) => MediaRecorder.isTypeSupported(t));
      media = new MediaRecorder(stream, type ? { mimeType: type, audioBitsPerSecond: 48000 } : {});
      media.ondataavailable = (event) => {
        if (!event.data || !event.data.size) return;
        chain = chain.then(async () => {
          const bytes = new Uint8Array(await event.data.arrayBuffer());
          everything.push(bytes);
          waiting.push(bytes);
          waitingBytes += bytes.length;
          if (waitingBytes >= SEND_BYTES) pump(false);
        });
      };
      // Kept from the start: a recorder the microphone dropped out of has already stopped.
      stopped = new Promise((done) => media.addEventListener("stop", done));
      media.start(1000);
      stream.getTracks().forEach((track) => track.addEventListener("ended", () => {
        if (state.status !== "recording" && state.status !== "paused") return;
        dropped = true;
        stop();
      }));
      audio = new AudioContext();
      analyser = audio.createAnalyser();
      analyser.fftSize = 512;
      audio.createMediaStreamSource(stream).connect(analyser);
      startedAt = performance.now();
      busyRecorders.add(api);
      set({ status: "recording" });
      const samples = new Uint8Array(analyser.fftSize);
      ticker = setInterval(() => {
        analyser.getByteTimeDomainData(samples);
        let peak = 0;
        for (const value of samples) peak = Math.max(peak, Math.abs(value - 128));
        set({ level: Math.min(1, peak / 90), seconds: elapsed() });
      }, 100);
      return true;
    }

    /** One piece to the PC, asking again if the answer was lost. */
    async function sendPiece(bytes) {
      const data = toBase64(bytes);
      for (let tries = 0; ; tries += 1) {
        const reply = await send({ do: "upload_chunk", upload, seq: seq + 1, data });
        if (reply.ok) {
          seq += 1;
          return true;
        }
        const gone = reply.status === 404 || reply.status === 409;
        if (gone && !restarted) {       // the PC lost the upload: send everything again
          restarted = true;
          return startOver();
        }
        set({ said: "The PC is not taking the recording just now. Atlas keeps trying; keep talking." });
        if (tries >= 5 && state.status === "finishing") return false;
        await sleep(Math.min(8000, 500 * 2 ** tries));
      }
    }

    async function startOver() {
      try {
        await open();
      } catch (error) {
        set({ said: error.message });
        return false;
      }
      const all = joinBytes(everything, everything.reduce((n, p) => n + p.length, 0));
      waiting = [];
      waitingBytes = 0;
      for (let at = 0; at < all.length; at += MAX_BYTES) {
        if (!(await sendPiece(all.subarray(at, at + MAX_BYTES)))) return false;
      }
      return true;
    }

    /** Sends what is waiting, one piece at a time. Returns false only when it gave up. */
    function pump(all) {
      const run = async () => {
        while (waitingBytes >= (all ? 1 : SEND_BYTES)) {
          const joined = joinBytes(waiting, waitingBytes);
          const piece = joined.subarray(0, MAX_BYTES);
          const rest = joined.subarray(piece.length);
          waiting = rest.length ? [rest] : [];
          waitingBytes = rest.length;
          if (!(await sendPiece(piece))) return false;
          set({ saved: seq, said: "" });
        }
        return true;
      };
      pumping = (pumping || Promise.resolve(true)).then((ok) => (ok === false ? false : run()));
      return pumping;
    }

    function pause() {
      if (state.status !== "recording") return;
      before = elapsed();
      media.pause();
      set({ status: "paused", level: 0, seconds: before });
    }

    function resume() {
      if (state.status !== "paused") return;
      media.resume();
      startedAt = performance.now();
      set({ status: "recording" });
    }

    async function stop() {
      if (state.status !== "recording" && state.status !== "paused") return false;
      before = elapsed();
      clearInterval(ticker);
      set({ status: "finishing", level: 0, seconds: before });
      if (media.state !== "inactive") media.stop();
      await Promise.race([stopped, sleep(3000)]);
      stopTracks(stream);
      if (audio) audio.close();
      await chain;
      return finish();
    }

    async function finish() {
      if (pumping) await pumping;       // never two pieces on the way at once
      pumping = null;
      const sent = await pump(true);
      // The total tells the PC whether all of it arrived; it refuses the recording if not.
      const bytes = everything.reduce((n, p) => n + p.length, 0);
      const reply = sent ? await finishUpload(upload, bytes) : { ok: false };
      if (!reply.ok) {
        set({
          status: "error",
          said: (reply.said || "The recording did not reach the PC.")
            + " It is still here: press \"Send it again\", or save a copy.",
        });
        return false;
      }
      upload = "";
      busyRecorders.delete(api);
      everything.length = 0;
      const said = dropped ? "The microphone stopped, so the recording ended there. What it heard is saved."
        : reply.said || "";
      set({ status: "done", said, rec: reply.rec || "" });
      return true;
    }

    /** After a failure: send the whole recording again from the start. */
    async function retry() {
      if (state.status !== "error" || !everything.length) return false;
      set({ status: "finishing", said: "" });
      if (pumping) await pumping;
      await cancelUpload();
      restarted = true;
      if (!(await startOver())) {
        set({ status: "error", said: "It still did not reach the PC. The recording is still here." });
        return false;
      }
      return finish();
    }

    /** A link to keep a copy of the sound, in case the PC cannot take it. */
    function copyUrl() {
      return everything.length ? URL.createObjectURL(new Blob(everything, { type: "audio/webm" })) : "";
    }

    async function cancel() {
      clearInterval(ticker);
      if (media && media.state !== "inactive") media.stop();
      stopTracks(stream);
      if (audio && audio.state !== "closed") audio.close();
      await cancelUpload();
      everything.length = 0;
      busyRecorders.delete(api);
      set({ status: "idle", seconds: 0, level: 0 });
    }

    const api = {
      start, pause, resume, stop, retry, cancel, copyUrl, state,
      get person() { return person; },
      get hasSound() { return everything.length > 0; },
    };
    return api;
  }

  function stamp() {
    const d = new Date();
    const two = (n) => String(n).padStart(2, "0");
    const day = `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
    return `${day} ${two(d.getHours())}.${two(d.getMinutes())}`;
  }

  /** Asking to finish again is safe: the PC gives the same answer if the first one got lost. */
  async function finishUpload(upload, bytes) {
    let reply = null;
    for (let tries = 0; tries < 3; tries += 1) {
      reply = await send({ do: "upload_finish", upload, bytes });
      if (reply.ok || (reply.status !== 0 && reply.status !== 503)) break;
      await sleep(700 * (tries + 1));
    }
    return reply;
  }

  /** A recording (or a video of one) that is already a file on this PC. */
  async function uploadFile(file, options) {
    const { person, title = "", onProgress } = options;
    const start = await send({
      do: "upload_start", person, name: file.name, bytes: file.size, title, recorded: false,
    });
    if (!start.ok) return start;
    let seq = 0;
    for (let at = 0; at < file.size; at += MAX_BYTES) {
      const bytes = new Uint8Array(await file.slice(at, at + MAX_BYTES).arrayBuffer());
      const data = toBase64(bytes);
      let reply = null;
      for (let tries = 0; tries < 4; tries += 1) {
        reply = await send({ do: "upload_chunk", upload: start.upload, seq: seq + 1, data });
        if (reply.ok || reply.status === 404) break;
        await sleep(600 * (tries + 1));
      }
      if (!reply.ok) {
        await send({ do: "upload_finish", upload: start.upload, cancel: true });
        return reply;
      }
      seq += 1;
      if (onProgress) onProgress(Math.min(1, (at + bytes.length) / file.size));
    }
    return finishUpload(start.upload, file.size);
  }

  /* ======================================================================
     Replay: 15-second pieces, the next one fetched ahead of time
     ====================================================================== */

  function player() {
    const listeners = new Set();
    const cache = new Map();            // piece number -> {url, seconds, last} or a promise of it
    let person = "";
    let rec = "";
    let duration = 0;
    let at = 0;                         // where we are, in seconds
    let index = -1;                     // the piece in `sound`
    let sound = new Audio();
    let spare = new Audio();
    let playing = false;
    let loading = false;
    let speed = 1;
    let said = "";
    let turn = 0;                       // each load or seek; older answers are ignored
    let queue = Promise.resolve();

    const state = () => ({ rec, person, time: at, duration, playing, loading, speed, said });
    const tell = () => listeners.forEach((fn) => fn(state()));

    function ready(element) {
      element.preservesPitch = true;
      element.playbackRate = speed;
    }

    function drop(keep) {
      for (const [key, piece] of cache) {
        if (keep.includes(key) || piece.then) continue;
        URL.revokeObjectURL(piece.url);
        cache.delete(key);
      }
    }

    /** A piece of sound. Asked for one at a time, never in a flood. */
    function piece(k) {
      const got = cache.get(k);
      if (got) return Promise.resolve(got);
      const mine = turn;
      const promise = queue.then(async () => {
        if (mine !== turn) return null;
        const reply = await get({ what: "audio", person, rec, from: k * PIECE_S });
        if (mine !== turn) return null;
        if (!reply.ok) {
          cache.delete(k);
          throw new Error(reply.said || "Part of this recording could not be read.");
        }
        const out = { url: reply.wav ? wavUrl(reply.wav) : "", seconds: reply.seconds || 0, last: !!reply.last };
        cache.set(k, out);
        if (out.last) duration = Math.max(duration, k * PIECE_S + out.seconds);
        return out;
      });
      queue = promise.catch(() => null);
      cache.set(k, promise);
      return promise;
    }

    function ahead(k) {
      for (const n of [k + 1, k + 2]) {
        if (n * PIECE_S < (duration || Infinity)) {
          piece(n).then((p) => {
            if (p && p.url && n === index + 1 && spare.src !== p.url) {
              spare.src = p.url;
              spare.load();
              ready(spare);
            }
          }).catch(() => null);
        }
      }
    }

    async function show(k, offset) {
      const mine = turn;
      loading = true;
      said = "";
      tell();
      let got;
      try {
        got = await piece(k);
      } catch (error) {
        if (mine !== turn) return;
        loading = false;
        playing = false;
        said = `${error.message} Try another place, or press play to try again.`;
        index = -1;
        tell();
        return;
      }
      if (mine !== turn || !got) return;
      loading = false;
      index = k;
      if (!got.url) {                   // past the end
        playing = false;
        at = duration;
        tell();
        return;
      }
      if (spare.src === got.url) [sound, spare] = [spare, sound];
      else if (sound.src !== got.url) sound.src = got.url;
      spare.pause();
      ready(sound);
      wire(sound);
      try {
        sound.currentTime = Math.min(offset, Math.max(0, got.seconds - 0.05));
      } catch {
        /* not loaded yet: it starts from the beginning of the piece */
      }
      if (playing) sound.play().catch(() => null);
      drop([k - 1, k, k + 1, k + 2]);
      ahead(k);
      tell();
    }

    function wire(element) {
      element.ontimeupdate = () => {
        if (element !== sound || index < 0 || loading) return;
        at = index * PIECE_S + element.currentTime;
        tell();
      };
      element.onended = () => {
        if (element !== sound) return;
        const got = cache.get(index);
        if (got && got.last) {
          playing = false;
          at = duration;
          tell();
          return;
        }
        at = (index + 1) * PIECE_S;
        show(index + 1, 0);
      };
    }

    function seek(seconds) {
      if (!rec) return;
      at = Math.max(0, Math.min(seconds, duration ? Math.max(0, duration - 0.2) : seconds));
      const k = Math.floor(at / PIECE_S);
      if (k === index && !loading) {
        sound.currentTime = at - k * PIECE_S;
        if (playing) sound.play().catch(() => null);
        tell();
        return;
      }
      sound.pause();
      turn += 1;
      for (const [key, got] of cache) if (got.then) cache.delete(key);
      queue = Promise.resolve();
      show(k, at - k * PIECE_S);
    }

    function play() {
      if (!rec) return;
      playing = true;
      if (duration && at >= duration - 0.3) at = 0;
      if (index === Math.floor(at / PIECE_S) && sound.src && !said) sound.play().catch(() => null);
      else seek(at);
      tell();
    }

    function pause() {
      playing = false;
      sound.pause();
      tell();
    }

    function reset() {
      turn += 1;
      playing = false;
      loading = false;
      sound.pause();
      spare.pause();
      sound.removeAttribute("src");
      spare.removeAttribute("src");
      for (const [, got] of cache) if (got.url) URL.revokeObjectURL(got.url);
      cache.clear();
      queue = Promise.resolve();
      index = -1;
      at = 0;
      said = "";
    }

    return {
      load(personId, recId, seconds) {
        reset();
        person = personId;
        rec = recId;
        duration = seconds || 0;
        tell();
      },
      play, pause, seek,
      toggle: () => (playing ? pause() : play()),
      skip: (delta) => seek(at + delta),
      setSpeed(value) {
        speed = value;
        ready(sound);
        ready(spare);
        tell();
      },
      stop() {
        reset();
        rec = "";
        tell();
      },
      on(fn) {
        listeners.add(fn);
        fn(state());
        return () => listeners.delete(fn);
      },
      get state() { return state(); },
    };
  }

  /* ======================================================================
     Talking into a box
     ====================================================================== */

  let live = null;                      // the one dictation running

  function wavFrom(chunks, inRate) {
    let length = 0;
    for (const chunk of chunks) length += chunk.length;
    const all = new Float32Array(length);
    let at = 0;
    for (const chunk of chunks) {
      all.set(chunk, at);
      at += chunk.length;
    }
    const ratio = inRate / RATE;
    const count = Math.floor(length / ratio);
    const buffer = new ArrayBuffer(44 + count * 2);
    const view = new DataView(buffer);
    const text = (where, s) => [...s].forEach((c, i) => view.setUint8(where + i, c.charCodeAt(0)));
    text(0, "RIFF");
    view.setUint32(4, 36 + count * 2, true);
    text(8, "WAVE");
    text(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);        // PCM
    view.setUint16(22, 1, true);        // one channel
    view.setUint32(24, RATE, true);
    view.setUint32(28, RATE * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    text(36, "data");
    view.setUint32(40, count * 2, true);
    for (let i = 0; i < count; i += 1) {
      const from = Math.floor(i * ratio);
      const to = Math.max(from + 1, Math.floor((i + 1) * ratio));
      let sum = 0;
      for (let j = from; j < to; j += 1) sum += all[j] || 0;
      const value = Math.max(-1, Math.min(1, sum / (to - from)));
      view.setInt16(44 + i * 2, value < 0 ? value * 0x8000 : value * 0x7fff, true);
    }
    return { bytes: new Uint8Array(buffer), seconds: count / RATE };
  }

  /** Put the person's own words where their cursor is, so Ctrl+Z takes them out again. */
  function insertAtCaret(input, words) {
    if (!input.isConnected) {
      toast(`The box closed, so here are the words: ${words}`, true);
      return;
    }
    const before = document.activeElement;
    input.focus({ preventScroll: true });
    const start = input.selectionStart ?? input.value.length;
    const end = input.selectionEnd ?? start;
    const prior = input.value.slice(0, start);
    let text = prior && !/\s$/.test(prior) ? ` ${words}` : words;
    if (input.value.slice(end) && !/^[\s.,!?;:]/.test(input.value.slice(end))) text += " ";
    input.setSelectionRange(start, end);
    const done = document.execCommand && document.execCommand("insertText", false, text);
    if (!done) {
      input.setRangeText(text, start, end, "end");
      input.dispatchEvent(new Event("input", { bubbles: true }));
    }
    if (before && before !== input && before.matches && before.matches("input, textarea, button, select")) {
      before.focus({ preventScroll: true });
    }
  }

  async function startDictation(input, options) {
    let stream = null;
    const session = {
      input, state: "starting", chunks: [], samples: 0, queue: Promise.resolve(), sent: 0, stopped: false,
    };
    live = session;
    const tell = (state) => {
      session.state = state;
      if (options.onState) options.onState(state);
      window.dispatchEvent(new CustomEvent("stories:dictation", { detail: { input, state } }));
    };
    tell("starting");
    try {
      stream = await openMic();
    } catch (error) {
      toast(error.message, true);
      if (live === session) live = null;
      tell("off");
      return null;
    }
    const context = new AudioContext();
    const source = context.createMediaStreamSource(stream);
    const node = context.createScriptProcessor(4096, 1, 1);
    const quiet = context.createGain();
    quiet.gain.value = 0;

    const flush = () => {
      const chunks = session.chunks;
      session.chunks = [];
      session.samples = 0;
      const clip = wavFrom(chunks, context.sampleRate);
      if (clip.seconds < 0.4) return;
      session.sent += 1;
      session.queue = session.queue.then(async () => {
        const reply = await send({ do: "dictate", wav: toBase64(clip.bytes) });
        if (reply.ok && reply.words) insertAtCaret(input, reply.words);
        else toast(reply.said || "I didn't hear any words.", true);
      });
    };

    node.onaudioprocess = (event) => {
      if (session.stopped) return;
      const data = new Float32Array(event.inputBuffer.getChannelData(0));
      session.chunks.push(data);
      session.samples += data.length;
      if (session.samples >= CLIP_S * context.sampleRate) flush();
    };
    source.connect(node);
    node.connect(quiet);
    quiet.connect(context.destination);

    session.stop = async () => {
      if (session.stopped) return session.queue;
      session.stopped = true;
      node.disconnect();
      source.disconnect();
      stopTracks(stream);
      tell("working");
      flush();
      if (!session.sent) toast("That was too short. Press, say it, then press again.", true);
      await session.queue;
      await context.close();
      if (live === session) live = null;
      tell("off");
      return session.queue;
    };

    if (live !== session) {             // something else started while the microphone opened
      session.stop();
      return session;
    }
    tell("listening");
    return session;
  }

  /** The shell hands over its own "Say it" button, which then says what pressing it will do. */
  function talkOptions(button) {
    return {
      onState(state) {
        const on = state === "starting" || state === "listening";
        button.textContent = on ? "Stop" : "Say it";
        button.classList.toggle("on", on);
        button.setAttribute("aria-pressed", String(on));
      },
    };
  }

  /** Press once to start talking into `input`, press again to stop. */
  async function dictateInto(input, options = {}) {
    if (!input || input.readOnly || input.disabled) return null;
    if (options instanceof Element) options = talkOptions(options);
    if (live && live.input === input) {
      const current = live;
      if (current.stop) await current.stop();
      return null;
    }
    if (live && live.stop) await live.stop();
    return startDictation(input, options);
  }

  const dictating = (input) => !!live && live.input === input && live.state === "listening";
  const stopDictation = () => (live && live.stop ? live.stop() : Promise.resolve());

  /* ======================================================================
     Read it to me
     ====================================================================== */

  function readAloud(options) {
    const { person, page, text, manner = "story", voice = "same", real = true } = options;
    const clips = new Map();            // piece number -> promise of [{url, seconds}]
    const sound = new Audio();
    let pieces = [];
    let index = options.start || 0;
    let turn = 0;
    let paused = false;
    let stopped = false;
    let fetching = Promise.resolve();
    let gate = null;                    // resolves when un-paused

    const tell = (state, said) => options.onState && options.onState(state, said || "");

    async function fetchReal(where) {
      const out = [];
      let from = where.from;
      for (let n = 0; n < 3 && from < where.until; n += 1) {
        const reply = await get({ what: "audio", person, rec: where.rec, from });
        if (!reply.ok || !reply.wav) break;
        out.push({ url: wavUrl(reply.wav), seconds: Math.min(reply.seconds, where.until - from) });
        if (reply.last) break;
        from += reply.seconds;
      }
      return out;
    }

    async function make(i) {
      const piece = pieces[i];
      if (piece.real && real) {
        const got = await fetchReal(piece.real);
        if (got.length) return got;
      }
      const reply = await send({ do: "say", text: piece.text, voice, manner });
      if (!reply.ok || !reply.wav) throw new Error(reply.said || "There is no voice on this PC to read with.");
      return [{ url: wavUrl(reply.wav), seconds: 0 }];
    }

    function clip(i) {
      if (!clips.has(i)) {
        const made = fetching.then(() => (stopped ? [] : make(i)));
        fetching = made.catch(() => null);
        made.catch(() => clips.delete(i));
        clips.set(i, made);
      }
      return clips.get(i);
    }

    function forget(below) {
      for (const [i, made] of clips) {
        if (i < below || below === Infinity) {
          made.then((list) => list.forEach((c) => URL.revokeObjectURL(c.url))).catch(() => null);
          clips.delete(i);
        }
      }
    }

    const whenResumed = () => (paused ? new Promise((done) => { gate = done; }) : Promise.resolve());

    function playOne(part, mine) {
      return new Promise((done) => {
        const end = () => {
          clearInterval(watch);
          // Only take back our own handlers: after a jump the next piece may
          // already be playing on this element, with its own.
          if (sound.onended === end) {
            sound.onended = null;
            sound.onerror = null;
          }
          done();
        };
        const watch = setInterval(() => {
          if (mine !== turn) end();
          else if (part.seconds && sound.currentTime >= part.seconds) {
            sound.pause();
            end();
          }
        }, 40);
        sound.onended = end;
        sound.onerror = end;
        sound.src = part.url;
        if (!paused) sound.play().catch(() => null);
      });
    }

    async function run(from) {
      const mine = turn;
      for (index = from; index < pieces.length; index += 1) {
        await whenResumed();
        if (mine !== turn) return;
        if (options.onPiece) options.onPiece(index, pieces[index]);
        const made = clip(index);
        for (const n of [index + 1, index + 2]) if (n < pieces.length) clip(n).catch(() => null);
        let list;
        try {
          list = await made;
        } catch (error) {
          if (mine !== turn) return;
          stopped = true;
          tell("error", error.message);
          return;
        }
        if (mine !== turn) return;
        for (const part of list) {
          await whenResumed();
          if (mine !== turn) return;
          await playOne(part, mine);
        }
        if (mine !== turn) return;
        forget(index);
        await sleep((pieces[index].rest || 0) * 1000);
      }
      if (mine !== turn) return;
      forget(Infinity);
      tell("done");
    }

    const api = {
      get pieces() { return pieces; },
      get index() { return index; },
      get paused() { return paused; },
      pause() {
        if (paused || stopped) return;
        paused = true;
        sound.pause();
        tell("paused");
      },
      resume() {
        if (!paused || stopped) return;
        paused = false;
        if (sound.src && !sound.ended) sound.play().catch(() => null);
        if (gate) gate();
        gate = null;
        tell("reading");
      },
      jumpTo(i) {
        if (!pieces.length || i < 0 || i >= pieces.length) return;
        turn += 1;
        sound.pause();
        paused = false;
        stopped = false;
        if (gate) gate();
        gate = null;
        tell("reading");
        run(i);
      },
      stop() {
        turn += 1;
        stopped = true;
        paused = false;
        if (gate) gate();
        gate = null;
        sound.pause();
        sound.removeAttribute("src");
        forget(Infinity);
        tell("stopped");
      },
    };

    api.ready = (async () => {
      tell("preparing");
      const body = { do: "aloud", person, manner, real };
      if (typeof text === "string") body.text = text;
      else body.page = page;
      const reply = await send(body);
      if (stopped) return api;
      if (!reply.ok || !reply.pieces) {
        stopped = true;
        tell("error", reply.said || "This page could not be read.");
        return api;
      }
      pieces = reply.pieces;
      if (options.onPieces) options.onPieces(pieces);
      const first = options.startAt !== undefined
        ? Math.max(0, pieces.findIndex((p) => p.to > options.startAt))
        : index;
      tell("reading");
      run(first);
      return api;
    })();
    return api;
  }

  window.StoriesAudio = {
    recorder, uploadFile, player, dictateInto, dictating, stopDictation, readAloud, get, send, insertAtCaret,
  };
})();
