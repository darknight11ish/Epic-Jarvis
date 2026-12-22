/**
 * The waiting list's rules for the Jarvis bar - COPIED, line for line, from the
 * block between FQ-PURE-BEGIN and FQ-PURE-END in jarvis_hud.html, which is one
 * page with no imports. tests/mic-queue.mjs fails if the two differ.
 *
 * @module follow-up-queue
 */
const FQ_MAX_ITEMS = 5, FQ_MAX_CHARS = 4000;
const FQ_WORDS = {
  title: "Waiting to send",
  notSaved: "Kept only while this window is open.",
  full: "Five messages are already waiting. Wait for one to go, or remove one.",
  tooLong: "That message is too long to wait in line. Send it when Atlas is done.",
  onlyWords: "Only typed words can wait in line. Files go when Atlas is done.",
  paused: {
    stopped: "Paused because you pressed Stop. Nothing will send until you press Send next.",
    failed: "Paused because the last answer did not finish. Nothing was sent. Press Send next when you are ready.",
    offline: "Atlas is not connected, so the waiting messages were held. Nothing was sent."
  },
  sendingNow: "Stopped that answer to send your waiting message now."
};
function fqCreate(){
  // `jump` (2026-12-15, the owner's "send now" on each waiting message): the
  // FIRST item was moved there by the owner's tap and goes next even through a
  // hold. Only that one item: a list that was held stays held after it.
  const q = { items: [], pause: "", running: false, nextId: 1, jump: false };
  q.add = function(text, provenance){
    const words = String(text || "").trim();
    if(!words) return "empty";
    if(words.length > FQ_MAX_CHARS) return "too-long";
    if(q.items.length >= FQ_MAX_ITEMS) return "full";
    q.items.push({ id: q.nextId++, text: words, provenance: provenance || "typed" });
    return "added";
  };
  q.remove = function(id){
    const i = q.items.findIndex(x => x.id === id);
    if(i < 0) return null;
    const hit = q.items.splice(i, 1)[0];
    if(i === 0) q.jump = false;       // the message picked to go now is gone
    if(!q.items.length) q.pause = "";
    return hit;
  };
  /** The owner's "Send now": this message moves to the front and goes next. */
  q.jumpTo = function(id){
    const i = q.items.findIndex(x => x.id === id);
    if(i < 0) return false;
    q.items.unshift(q.items.splice(i, 1)[0]);
    q.jump = true;
    return true;
  };
  q.holdFor = function(why){          // pausing an empty list holds nothing back
    q.running = false;
    // The answer that "Send now" itself cut off ends as "stopped": that is not
    // the owner's Stop, so it must not hold the message they just asked for.
    if(q.jump && why === "stopped") return;
    q.jump = false;
    if(q.items.length) q.pause = why;
  };
  q.resume = function(){ q.pause = ""; };
  q.clear = function(){ q.items = []; q.pause = ""; q.running = false; q.jump = false; };
  q.beginRun = function(){
    if(q.running || !q.items.length || (q.pause && !q.jump)) return false;
    q.running = true; return true;
  };
  q.takeNext = function(){
    if(q.pause && !q.jump) return null;
    q.jump = false;
    return q.items.shift() || null;
  };
  q.endRun = function(){ q.running = false; };
  return q;
}
export { fqCreate, FQ_WORDS, FQ_MAX_ITEMS, FQ_MAX_CHARS };
