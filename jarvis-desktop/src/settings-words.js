/**
 * What a person would type in Settings search that a card does not print:
 * "bold", "dark mode", "autostart" (the owner, 2026-12-25). Read by
 * settings-search.js; the phone's list is `SettingsSearch.ROWS`.
 *
 * Keyed by `cardKey`: the card's id, else the id of the heading that names it,
 * else its heading's words. Every card needs an entry (tests/settings-words.mjs).
 *
 * A module rather than an attribute on each card, because several suites
 * match a card's opening tag exactly.
 *
 * @module settings-words
 */
export const SEARCH_WORDS = Object.freeze({
  "first-run": "setup wizard tutorial intro getting started walkthrough onboarding",
  "setup-questionnaire": "quiz questions setup preferences onboarding customize",
  "welcome-setup": "new computer install getting started scan this PC download models benchmark speed test best AI for coding study gaming GPU",
  connection: "server address token pairing QR code Tailscale Meshnet NordVPN network keep PC awake sleep",
  devices: "pair phone laptop browser paired devices remove device key clipboard sign in a browser",
  "appearance-card": "dark mode light mode theme colors colours font text size background glow floating face avatar bubble window progress box look",
  "animal-options": "animal pet face avatar animations motion frame rate fps sharpness quality battery weather sun moon sky town",
  voice: "hey Atlas wake word wake phrase always listening microphone mic voice print speaker recognition talk to type dictation interrupt barge in hands free Atlas Live strictness false wake",
  manner: "bold bullets markdown headings lists formatting layout short answers long answers length personality tone humour humor jokes style wording teaching thumbs answer buttons confidence thinking em dashes tips suggestions",
  "approval-cards": "explain more start short show everything whole card length details yes approve",
  "idle-new": "new chat new conversation context window chat full timeout idle",
  "prompt-coach": "rewrite my question better prompt",
  "hands-off": "mouse keyboard take over pause automation computer control",
  "show-where": "point highlight where to click help",
  routines: "macros shortcuts phrases saved steps automation",
  coaching: "nudges push reminders motivation suggestions pause",
  "briefing-settings": "morning briefing daily summary news time",
  calendar: "events appointments month schedule",
  notifications: "do not disturb quiet hours sounds alarm reminders alerts quotes check-ins toast popups",
  "todo-carryover": "to do tasks list next day rollover",
  "menu-visibility": "hide cards show menus declutter fold",
  "hud-window": "read aloud speak answers out loud mute silent mic button while busy HUD layout bar overlay",
  shortcuts: "hotkeys keyboard shortcut Alt Space keybinding",
  security: "password lock fingerprint face unlock PIN Windows Hello privacy screenshots screen capture chat history delete history encryption private files",
  learning: "memory remember forget saved facts learn automatically sensitive topics",
  "search-everywhere": "find old chats files notes",
  "reading-new": "what Atlas reads new changed photos background nightly quiet hours re-read forget leave out folder",
  "wifi-reconnect": "internet wireless network reconnect",
  voicestudio: "voice program clone voice studio",
  voices: "change voice male female voice speaking speed custom voice accent pronunciation text to speech TTS",
  "web-search": "internet search google DuckDuckGo SearXNG Brave Tavily Exa API key online",
  docker: "containers",
  "account-secrets": "accounts passwords credentials login keys server addresses",
  "chatbot-api-keys": "API key ChatGPT Claude Gemini chatbot cloud AI tokens",
  "focus-presets": "presets modes work coding study gaming model",
  "startup-preset": "preset to load at start-up model",
  hardware: "model graphics card GPU memory VRAM computer help measure",
  "second-card": "GPU graphics card third card VRAM model Ollama",
  "big-model": "slow large model coder colibri GPU",
  folders: "Obsidian Logseq Joplin Notion vault documents files trash access",
  protection: "block read only protected folders files programs off limits",
  spending: "money bank budget expenses transactions categories",
  "screen-look": "camera screenshot screen watch with me picture never look list",
  "browser-engine": "headless browser Obscura windowless",
  handoff: "captcha phone does not answer offer",
  "handoff-front": "captcha sign in page window front",
  pictures: "images draw generate art folder",
  backup: "backups export settings restore recovery code check permission save automatic daily cloud USB drive second PC",
  "free-space": "storage disk space clean clear temporary files cache logs",
  "atlas-status": "what is built and tested testing status features tools tried roadmap",
  updates: "upgrade new version check now release notes install",
  "tool-updates": "outdated packages dependencies tools",
  "start-jarvis": "autostart start with Windows boot launch program stop",
  "crash-notes": "logs crash hang error messages troubleshooting",
  permissions: "pause everything microphone camera recent activity unused access lockdown",
  "asks-first": "permissions approve automatically confirmations approval cards ask me first allow block",
  "action-rules": "permissions allow ask block approve automatically confirmations rules",
  reach: "smart home Home Assistant lights email calendar notes tools access",
  "skills-menu": "skills plugins add-ons Hermes creator mode",
  limits: "how often maximum frequency undo time wait quotas",
  "email-sending": "email gmail mail send drafts",
  sandbox: "Python code maths calculations script",
  handsfree: "hands free approval cards read aloud confirm deny",
  "media-index": "recordings videos transcripts search",
  about: "version licences licenses credits",
  "backend-supports": "capabilities features supported backend",
  "fd-title": "abilities commands what can Atlas do feature list help",
  "Startup and logs": "autostart start with Windows boot launch log folder",
  "bk-code-box": "recovery code backup",
});

/** The key a card's words are filed under. */
export function cardKey(card) {
  return card.id
    || card.getAttribute("aria-labelledby")
    || card.querySelector("h2")?.textContent.trim()
    || "";
}
