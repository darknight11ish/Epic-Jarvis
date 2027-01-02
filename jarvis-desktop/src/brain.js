/**
 * The Brain — everything Atlas knows and everything it can do.
 *
 * Six views over one Rust command. `brain_read` fans out across a fixed
 * allowlist of read-only endpoints in parallel and returns them keyed by
 * section; this window renders them. Nothing here opens a stream, polls an
 * endpoint or holds its own idea of the link state — it subscribes to the one
 * connection Rust owns, like every other surface.
 *
 * ## The rule about server text
 *
 * Almost everything rendered here was written by somebody else: repository
 * descriptions from GitHub, skill names from disk, job labels, model
 * identifiers, ledger hashes. All of it reaches the DOM through `textContent`
 * or through the `el()` helper, which uses `textContent`. There is no
 * `innerHTML` in this file that touches server data. The one place the
 * window renders model text as Markdown is a deep question's answer, in
 * deep.js, through the quickbar's own renderer (markdown.js), which escapes
 * everything before it adds any markup - see that module's note.
 *
 * @module brain
 */

import { areaStill, readMotion, systemAsksStill } from "./motion.js";
import {
  announce,
  APPROVE_WHERE,
  currentLink,
  followTheme,
  followZoom,
  linkWords,
  normaliseTheme,
  reconnect,
  THEMES,
  surfaceState,
  currentQueue,
  onEvent,
  onLink,
  onResync,
  onQueue,
  start as startLink,
  openCardInBar,
} from "./jarvis-link.js";
// Day counters wire themselves when the Habits card has their block (2026-12-12).
import "./day-counters.js";
import "./modes.js";
import { addToWiki, readWiki, renderWiki } from "./wiki.js";
import { dropDictation, isDictating, readNote, readNotesList, renderNotes, saveNote } from "./notes.js";
import { createTidy } from "./tidy.js";
import { openShareCopy, SHARE_BUTTON } from "./share-copy.js";
import { dossierBody, dossierTitle } from "./people-dossier.js";
import { mountCardLink } from "./card-link.js";
import { mountNeedsYouCard } from "./needs-you-card.js";
import { NEEDS_INPUT, mountNeedsInput } from "./needs-input.js";
import { mountViewCopy } from "./view-copy.js";
import { mountMyLists } from "./my-lists.js";
import { mountOutsideLog } from "./outside-log.js";
import { boardOn, inLane, laneCounts, renderBoard } from "./task-board.js";
import { renderHistory as renderTaskHistory, renderRunning } from "./task-page.js";
import { createMenuManager, WORDS } from "./menu-visibility.js";
import { installEditMode } from "./menu-edit.js";
import {
  buildConstellation,
  buttonLabel,
  labelFor,
  labelledNodes,
  paintConstellation,
  shapeFor,
} from "./galaxy-constellation.js";
// The flat layout presets and their switcher decisions (Phase G0 of the Galaxy
// rework, 2026-10-23). The module is pure: it returns positions and words, and
// nothing it does reads the page or the clock.
import {
  DEFAULT_PRESET,
  MORE_LOOKS_LABEL,
  PRESET_STORAGE_KEY,
  layoutFor,
  layoutIsUsable,
  lookGroups,
  presetMeta,
  presetStatus,
  storedPreset,
  switchRequest,
} from "./galaxy-presets.js";
const menuManager = createMenuManager();
import { fallbackTitle } from "./card-words.js";
// "Needs you" first, then one collapsed "Quiet / healthy" bar (2026-11-04,
// pattern 4). The predicate and the one-line summary live in that module so
// the phone's Kotlin half and this one cannot drift; this file only draws.
import { HIDE, NEEDS_YOU, SHOW, partitionJobs, quietSummary } from "./attention.js";
import { stepText } from "./step-words.js";
import { validToFromText } from "./valid-to.js";
// Whether a model can chat, and the words when it cannot (shared with the
// phone through tests/fixtures/model-chat-cases.json).
import { CANNOT_CHAT, canChat, offloadNote } from "./model-chat.js";
// The Brain Skills card's honest count line and empty state (Wave-9,
// 2026-11-07): pure words, so the misleading "or the scanner quarantined
// them all" sentence can never come back and every count is measured.
import * as Skills from "./skills-words.js";
// Brain -> Projects: its own module (projects-panel.js, projects.js).
import { readAtMs as projectsReadAt, showProjects } from "./projects-panel.js";
// Brain -> Tutorials and the FAQ: its own module (tutorials.js), its own three
// commands (brain/tutorials.rs), progress kept on this PC (JARVIS-API 114).
import { showTutorials, TUTORIALS_PLACE } from "./tutorials.js";
import { tellChatsGone, watchDelete } from "./chat-history.js";
import * as Resources from "./model-resources.js";
import * as Results from "./model-results.js";
// Brain -> History -> "Forget a time frame": its own module too.
import { openForgetRange, showForgetRange, takeAnyPlace, takePlaceExtras } from "./forget-range-panel.js";
import { BRAIN_PLACE_KEY, HISTORY_CHANGED, HISTORY_PLACE, PLACE as FORGET_RANGE_PLACE } from "./forget-range.js";
import {
  actionsOf as focusActionsOf,
  BAD_MINUTES as FOCUS_BAD_MINUTES,
  clock as focusClock,
  driftWords,
  FOCUS_MISSING,
  INTENT_HIDDEN as FOCUS_INTENT_HIDDEN,
  LABELS as FOCUS_LABELS,
  LAST_TITLE as FOCUS_LAST_TITLE,
  leftNow as focusLeftNow,
  minutesOf as focusMinutesOf,
  readFocus,
  toneOf as focusToneOf,
} from "./focus.js";
import {
  actionsOf as chatbotActionsOf,
  chatbotGroups,
  moneyLine as chatbotMoneyLine,
  usageLine as chatbotUsageLine,
  compareFormProblem,
  compareProgress,
  compareStatusLine,
  compareTalkingLine,
  memberLine as chatbotMemberLine,
  pickLine as chatbotPickLine,
  formProblem as chatbotFormProblem,
  historyLine as chatbotHistoryLine,
  limitOf as chatbotLimitOf,
  neverWords,
  POLL_MS as CHATBOT_POLL_MS,
  progressLine as chatbotProgress,
  readChatbot,
  statusLine as chatbotStatusLine,
  talkingLine as chatbotTalkingLine,
  versionLine as chatbotVersionLine,
  WORDS as CHATBOT,
} from "./chatbot.js";
import {
  actionsOf as supportActionsOf,
  detailRows as supportDetailRows,
  formProblem as supportFormProblem,
  holdingLine as supportHoldingLine,
  limitOf as supportLimitOf,
  MAX_DETAILS as SUPPORT_MAX_DETAILS,
  offerActions as supportOfferActions,
  POLL_MS as SUPPORT_POLL_MS,
  progressLine as supportProgress,
  readSupport,
  savedLine as supportSavedLine,
  statusLine as supportStatusLine,
  talkingLine as supportTalkingLine,
  versionLine as supportVersionLine,
  whoOf as supportWhoOf,
  WORDS as SUPPORT,
} from "./support.js";
import { pcLine as handoffPcLine, stuckPcLine } from "./handoff.js";
import {
  actionsOf,
  addPlaceholder,
  anyTicking,
  carryOf,
  CLEAR_LIST_LABEL,
  clearListQuestion,
  EMPTY_JOBS,
  EMPTY_TODO,
  labelOf,
  metaOf,
  HELP_LABEL,
  helpWords,
  namedLists,
  readSchedule,
  SCHEDULE_MISSING,
  SNOOZE_SECONDS,
  STANDBY_BAD_TIMES,
  standbyOf,
  standbyTimes,
  tagOf,
  titleOf,
  todoDays,
  todoItems,
  WAITING,
  WENT_OFF_ACTIONS,
  wentOffMeta,
  upcomingGroups,
} from "./coming-up.js";
/* Phase 2 (2026-10-22): the row editor's words and gate, the ONE shared table
 * with the HUD's Reminders panel (src/hud-actions.js). */
import {
  ASKED_REPEAT_WORDS,
  CANCEL_LABEL as SCHEDULE_CANCEL_LABEL,
  DOWN_LABEL,
  EDIT_LABEL,
  MOVE_TO_TODO_LABEL,
  NOTHING_CHANGED_WORDS,
  REPEAT_CARD_WORDS,
  SAVE_LABEL,
  TIMER_MINUTES_HINT,
  UP_LABEL,
  canEdit,
  rankOf,
} from "./hud-actions.js";
import {
  ACCEPT_LABEL,
  ADD_STEP_LABEL,
  BY_PLACEHOLDER,
  checkinJobFor,
  checkinLines,
  EMPTY_GOALS,
  FOLLOWS_LABEL,
  GOAL_WORDS,
  GOALS_MISSING,
  benchProjectIds,
  MEASURE_LABEL,
  MEASURE_EMPTY,
  MEASURE_NONE,
  MEASURE_UNDER,
  measureChoices,
  NEEDS_CLEANED,
  NEEDS_FULL,
  NEEDS_LABEL,
  NEEDS_NONE,
  NEEDS_UNDER,
  needChoices,
  newStep,
  openCount,
  planBody,
  planIsValid,
  readGoals,
  REACHED_TAG,
  REMOVE_STEP_LABEL,
  removeStepAt,
  setNeed,
  statusLabel,
  STEP_PLACEHOLDER,
  stepRow,
  STOP_LABEL,
  UNDO_LABEL,
  UNDO_TICKED,
  UNTICKED,
} from "./goals.js";
import { fill as goalFill } from "./projects.js";
import {
  activeCount as habitsActive,
  HABIT_GRID_EMPTY,
  HABIT_PLACEHOLDER,
  habitYearGrid,
  HABITS_DETAIL,
  HABITS_EMPTY,
  HABITS_HIDDEN,
  DEFAULT_MOOD_RANGE,
  isoDay,
  lastDays,
  monthCalendar,
  MOOD_DETAIL,
  MOOD_EMPTY,
  MOOD_GRID_EMPTY,
  MOOD_RANGES,
  MOOD_WORDS,
  moodGrid,
  MOOD_PLACEHOLDER,
  MOOD_SCALE,
  moodLine,
  moodOn,
  readHabitDays,
  readHabits,
  readMood,
  shiftMonth,
  tickedOn,
  WEEKDAY_LETTERS,
} from "./life-log.js";
import {
  byDay as workoutByDay,
  changedFields as workoutChanged,
  dayLabel as workoutDayLabel,
  entryFields as workoutEntryFields,
  FEEL_LABELS as WORKOUT_FEEL_LABELS,
  IDEAS_TITLE as WORKOUT_IDEAS_TITLE,
  LOG_CHAT_TIP as WORKOUT_LOG_CHAT_TIP,
  LOG_DAYS_SHOWN as WORKOUT_LOG_DAYS,
  LOG_EMPTY as WORKOUT_LOG_EMPTY,
  LOG_HINT as WORKOUT_LOG_HINT,
  LOG_NOTE_HINT as WORKOUT_LOG_NOTE_HINT,
  LOG_TITLE as WORKOUT_LOG_TITLE,
  PROGRESS_DAYS as WORKOUT_PROGRESS_DAYS,
  PROGRESS_EMPTY as WORKOUT_PROGRESS_EMPTY,
  PROGRESS_LABELS as WORKOUT_PROGRESS_LABELS,
  PROGRESS_TITLE as WORKOUT_PROGRESS_TITLE,
  progressHeader as workoutProgressHeader,
  progressLine as workoutProgressLine,
  readIdeas as readWorkoutIdeas,
  readLog as readWorkoutLog,
  readProgress as readWorkoutProgress,
  readProfile as readWorkout,
  restWords as workoutRestWords,
  summaryLine as workoutSummary,
  WORKOUT_AVOID_HINT,
  WORKOUT_CHAT_TIP,
  WORKOUT_DETAIL,
  WORKOUT_HIDDEN,
  WORKOUT_SAFETY,
  WORKOUT_WORDS_HINT,
} from "./workout.js";
import {
  AGAIN_EMPTY as QUIZ_AGAIN_EMPTY,
  AGAIN_HEADING as QUIZ_AGAIN_HEADING,
  ANSWER_LABEL as QUIZ_ANSWER_LABEL,
  againLine as quizAgainLine,
  ANSWER_PLACEHOLDER as QUIZ_ANSWER_PLACEHOLDER,
  CLOSE_LABEL as QUIZ_CLOSE,
  answerCount as quizAnswerCount,
  CHECKING as QUIZ_CHECKING,
  countsLine as quizCountsLine,
  crisisParagraphs as quizCrisisParagraphs,
  errorWords as quizErrorWords,
  FINISH_LABEL as QUIZ_FINISH,
  GUESS_LABEL as QUIZ_GUESS,
  isCrisis as quizIsCrisis,
  isRefusal,
  KIND_LABELS as QUIZ_KIND_LABELS,
  LIMITS as QUIZ_LIMITS,
  levelLabel as quizLevelLabel,
  nextQuestion as quizNextQuestion,
  NEXT_LABEL as QUIZ_NEXT,
  progressLine as quizProgressLine,
  readCrisis as quizReadCrisis,
  readQuiz,
  readSummary,
  SOURCE_LABEL as QUIZ_SOURCE,
  STOP_LABEL as QUIZ_STOP,
  textCount as quizTextCount,
  WRITING as QUIZ_WRITING,
  QUIZ_INTRO as QUIZ_INTRO_TEXT,
  ACCENT_ROW_LABEL as QUIZ_ACCENT_ROW,
  ACCENTS as QUIZ_ACCENTS,
  DEFAULT_EXERCISE as QUIZ_DEFAULT_EXERCISE,
  DEFAULT_LEVEL as QUIZ_DEFAULT_LEVEL,
  EXERCISES as QUIZ_EXERCISES,
  insertAtCursor as quizInsertAtCursor,
  LEVEL_IDS as QUIZ_LEVEL_IDS,
  levelLine as quizLevelLine,
  markLines as quizMarkLines,
  OLD_PC_SPANISH as QUIZ_OLD_PC_SPANISH,
  SPANISH_INTRO as QUIZ_SPANISH_INTRO,
  SPANISH_TEXT_PLACEHOLDER as QUIZ_SPANISH_PLACEHOLDER,
  SPANISH_WRITING as QUIZ_SPANISH_WRITING,
  spanishStartArgs as quizSpanishStartArgs,
  topicCount as quizTopicCount,
  OUTSIDE_LINE as QUIZ_OUTSIDE_LINE,
  YT_LABEL,
  YT_OUTSIDE,
  ytFromCaptions,
  QC_BUTTON,
  QC_CANCEL,
  QC_INTRO,
  QC_LEAVES,
  QC_POLL_SECONDS,
  QC_SENDING,
  QC_CANCELLING,
  qcGiveUpOnUnknown,
  qcIsKnown,
  qcKeepPolling,
  qcOutcome,
  qcReadInfo,
} from "./quiz.js";
import { createYoutubeBlock } from "./youtube.js";
import { createWatchBlock } from "./watch-along.js";
import * as Decks from "./decks.js";
import * as Topics from "./topics.js";
import { createRetirementCard } from "./retirement.js";
import {
  BUILDING as BRIEFING_BUILDING,
  EMPTY as BRIEFING_EMPTY,
  KEPT as BRIEFING_KEPT,
  lateLine,
  NOW_BUSY as BRIEFING_NOW_BUSY,
  NOW_LABEL as BRIEFING_NOW_LABEL,
  outsideLine as briefingOutsideLine,
  MISSED_BUSY,
  MISSED_DETAIL,
  MISSED_LABEL,
  MISSED_MISSING,
  readBriefing,
  readMissed,
} from "./briefing.js";
import {
  addArgs as todayAddArgs,
  BREAK_COPIED,
  BREAK_LABEL,
  briefingCards,
  BOARD_UNREADABLE as TODAY_BOARD_UNREADABLE,
  cardMeta as todayCardMeta,
  cardsOf,
  cardTitle as todayCardTitle,
  cockpitOf as todayCockpit,
  cockpitUnreadable as todayBoardUnreadable,
  DELETE_LABEL as TODAY_DELETE_LABEL,
  DO_THIS_COPIED,
  DO_THIS_COPY_FAILED,
  DO_THIS_LABEL,
  DUE_DETAIL as TODAY_DUE_DETAIL,
  DUE_TITLE as TODAY_DUE_TITLE,
  dueRows as todayDueRows,
  EMPTY_CARDS as TODAY_EMPTY,
  FROM_BRIEFING as TODAY_FROM_BRIEFING,
  LATER_TITLE as TODAY_LATER_TITLE,
  MISSING as TODAY_MISSING,
  NEXT_DETAIL as TODAY_NEXT_DETAIL,
  NEXT_TITLE as TODAY_NEXT_TITLE,
  nextRows as todayNextRows,
  NO_BRIEFING_TODAY,
  PROPOSALS_DETAIL as TODAY_PROPOSALS_DETAIL,
  PROPOSALS_OFF as TODAY_PROPOSALS_OFF,
  PROPOSALS_OFF_LABEL as TODAY_PROPOSALS_OFF_LABEL,
  PROPOSALS_ON_LABEL as TODAY_PROPOSALS_ON_LABEL,
  PROPOSALS_TITLE as TODAY_PROPOSALS_TITLE,
  PROPOSALS_TURNED_OFF as TODAY_PROPOSALS_TURNED_OFF,
  PROPOSALS_TURNED_ON as TODAY_PROPOSALS_TURNED_ON,
  PROPOSALS_WAITING as TODAY_PROPOSALS_WAITING,
  proposalRows as todayProposalRows,
  REMIND_LABEL as TODAY_REMIND_LABEL,
  SENSITIVE_NOTE as TODAY_SENSITIVE_NOTE,
  SNOOZE_FAILED,
  SNOOZE_LABEL,
  SNOOZED_SAID,
  TAG as TODAY_TAG,
  todayCards,
  unspokenEnabled as todayUnspokenEnabled,
} from "./today.js";
import {
  ACCENTS as WIDGETS_ACCENTS,
  ADD_LABEL as WIDGETS_ADD_LABEL,
  CONTRASTS as WIDGETS_CONTRASTS,
  DELETE_LABEL as WIDGETS_DELETE_LABEL,
  DISCARD_LABEL as WIDGETS_DISCARD_LABEL,
  draftArgs as widgetDraftArgs,
  EMPTY as WIDGETS_EMPTY,
  lookOf as widgetLookOf,
  MAKE_LABEL as WIDGETS_MAKE_LABEL,
  MAKING_LABEL as WIDGETS_MAKING_LABEL,
  MISSING as WIDGETS_MISSING,
  paint as paintWidgetBoard,
  PREVIEW_TITLE as WIDGETS_PREVIEW_TITLE,
  readList as readWidgets,
  SHADES as WIDGETS_SHADES,
} from "./widget-board.js";
import {
  CHOOSE_NOTE as PHOTO_NOTE,
  mountProposal as mountPhotoProposal,
  READING as PHOTO_READING,
  shrinkPicture,
} from "./photo-reminder.js";
import { createLooseEnds } from "./loose-ends.js";
import { renderStats } from "./voice-stats.js";
import { PROMISE_SWITCH, PROMISE_SWITCH_HINT, switchLine as promiseSwitchLine } from "./promise-offer.js";
import { HISTORY_IMPORT, mountHistoryImport } from "./history-import.js";
import {
  HISTORY_BUTTON,
  HISTORY_BUTTON_TITLE,
  hasOtherVersions,
  readFactHistory,
  renderFactHistory,
  REPLACED_MARK,
} from "./fact-history.js";
import { createGalaxyPanel } from "./galaxy-panel.js";
import {
  buildEntityGraph,
  findNames,
  findStatus,
  groupWords,
  MAX_RENDERED_NODES,
  sharedWords,
} from "./galaxy-view.js";
import {
  addPage,
  COPIED as HISTORY_COPIED,
  CONTINUE as HISTORY_CONTINUE,
  CONTINUE_TITLE as HISTORY_CONTINUE_TITLE,
  DELETE_SUPPORT,
  FILTER_LABEL as HISTORY_FILTER_LABEL,
  FILTER_NONE as HISTORY_FILTER_NONE,
  FILTERS as HISTORY_FILTERS,
  FORGET_RANGE_LINK,
  FORGET_RANGE_LINK_TITLE,
  KEEP_SUPPORT_NOTE,
  KIND_TAG,
  KIND_TITLE,
  NO_TITLE,
  chatFactsHiddenLine,
  chatFactsIntro,
  // "About this conversation": the row's own facts, one line each, and the
  // words the phone will say too (history-view.js owns them, not this file).
  chatInfoCard,
  deleteAndForgetQuestion,
  deleteChatButton,
  deleteDoneWords,
  deleteWaitingWords,
  DELETE_NOT_DONE,
  deleteQuestion,
  readChatFacts,
  DENIED_REPLY,
  deviceTag,
  FIND_LABEL,
  FIND_PLACEHOLDER,
  findCountWords,
  findMatches,
  hitsWords,
  chatFactsTaught,
  chatFactsTaughtHidden,
  keepConfirm,
  keepLabel,
  keepNeedsConfirm,
  keepReply,
  KEEP_CHOICES,
  notRecordingLine,
  OFF_REPLY,
  olderThan,
  ON_REPLY,
  PAGE as HISTORY_PAGE,
  readConversation,
  readHistory,
  readSearch,
  refreshRows,
  renderSnippet,
  renderTranscript,
  rowMeta,
  SEARCH_MIN,
  SEARCH_NONE,
  SEARCH_NOTE,
  SEARCHING,
  searchMoreWords,
  SWITCH_DETAIL,
  forkDoneWords,
  forkedRow,
  forkErrorWords,
  MARK_BUSY,
  markDoneWords,
  markErrorWords,
  readMarks,
  withForkedRow,
  SWITCH_LABEL,
  TAINT_TITLE,
  whenLine,
  whenWords,
} from "./history-view.js";
import {
  PIN_DONE, PIN_ERROR_FALLBACK, PINS_EMPTY, PINS_HIDDEN, PINS_LEAD, PINS_OPEN, UNPIN, UNPIN_DONE,
  pinCountWords, pinErrorWords, pinWho, readPinList,
} from "./message-pins.js";
// The row words the HUD's History sidebar also says, in ONE place (Gemini
// ruling, 2026-10-27): the two windows edit the same chats through the same
// routes, so they read the same table. Archiving joined it on 2026-10-29
// (the owner: "make sure i can archive and delete chats (with a confirm
// step)"): the labels, the row-action list and the archived sentences.
import {
  ACTION_LABELS,
  ARCHIVED,
  ARCHIVED_NOT_CONTINUED,
  ARCHIVE_DONE,
  UNARCHIVE_DONE,
  // `labelFor` is already the Galaxy constellation's own (imported above), so
  // the History row-action label comes in under a name that says which table
  // it reads: the shared History one, the same the HUD's sidebar uses.
  labelFor as historyLabelFor,
} from "./history-actions.js";
import {
  ADD_TAG,
  ALL as TAG_ALL,
  bannerText as tagBannerText,
  BANNER_CANCEL,
  clipTagName,
  COLOURS as TAG_COLOURS,
  deleteConfirm as tagDeleteConfirm,
  DELETE_TAG,
  errorWords as tagErrorWords,
  filedWords,
  fileUnderWords,
  groupRows,
  headerText as tagHeaderText,
  iconNode,
  ICONS as TAG_ICONS,
  isOpen as sectionIsOpen,
  MAX_TAGS,
  MOVE_DOWN,
  MOVE_PLACEHOLDER,
  MOVE_TO,
  MOVE_UP,
  NAME_LABEL,
  NO_TAG,
  NO_TAG_CHATS,
  NOT_LOADED_LINE,
  readFilePlace,
  readOpenFlags,
  readTags,
  RENAME as TAG_RENAME,
  saveOpenFlag,
  sectionLabel,
  SUGGEST_ASKING,
  SUGGEST_LABEL,
  SUGGEST_OLD_PC,
  SUGGEST_READING,
  readSuggest,
  suggestErrorWords,
  suggestStateLine,
  suggestWaitingLine,
  suggestWriteResult,
  tagById,
  TAG_CHIPS_LABEL,
  TAGS_EDITOR_NOTE,
  TAGS_TITLE,
  UNFILED_WORDS,
  UNTAGGED,
  validTagName,
} from "./history-tags.js";
import {
  addPage as addAutoPage,
  AUTO_MISSING,
  AUTO_OFF,
  CANCEL_LABEL,
  CANCEL_TITLE,
  EMPTY as AUTO_EMPTY,
  ERASE_ALSO_CHAT_CONFIRM,
  otherFactsInChat,
  ERASE_LABEL,
  ERASE_TITLE,
  ERASED,
  ERASED_AND_CHAT_DELETED,
  ERASED_NO_CHAT,
  eraseAlsoChatNamedConfirm,
  eraseSaid,
  readFactChat,
  erasedAt,
  erasedLine,
  eraseQuestion,
  factMeta,
  // 2026-11-09: the ONE learning-fault banner and its one button.
  FAULT_RETRY_LABEL,
  FAULT_RETRY_TITLE,
  FORGOTTEN,
  forgetQuestion,
  lastLineNow,
  LEARNING_OFF_NOTE,
  olderThan as olderAuto,
  PAGE as AUTO_PAGE,
  readAuto,
  readFault,
  // 2026-12-13: "Kept quiet" and "Your words".
  QUIET_EMPTY,
  QUIET_LIST_NOTE,
  QUIET_LIST_TITLE,
  QUIET_MARK,
  QUIET_MARK_TITLE,
  QUIET_MISSING,
  readQuiet,
  saidLine,
  UNQUIET_DONE,
  UNQUIET_LABEL,
  UNQUIET_TITLE,
  refreshRows as refreshAutoRows,
  rememberedLine,
  // 2026-11-02: the mark a fact in Atlas's own words carries.
  REWORDED_MARK,
  REWORDED_TITLE,
  savedIds,
  SENSITIVE_NEEDS_AUTO,
  stillOffLine,
  SWITCHES as AUTO_SWITCHES,
  VOICE_MARK,
  VOICE_TITLE,
} from "./auto-learn.js";
import {
  cardLines,
  MEMORY_CARD_ACTIONS,
  plainDateOf,
  statusRows,
  WORDS as MEMORY_WORDS,
} from "./memory-words.js";
import {
  isPinned,
  PIN_LABEL,
  PIN_TITLE,
  PINNED,
  PROFILE_DETAIL,
  PROFILE_EMPTY,
  PROFILE_MISSING,
  readProfile,
  UNPIN_LABEL,
  UNPIN_TITLE,
  UNPINNED,
  usedLine,
} from "./memory-profile.js";
import {
  ABOUT_OFF_NOTE,
  ABOUT_ON_NOTE,
  ADD_LINE,
  ADD_PLACEHOLDER,
  bySection,
  CHECK_DETAIL,
  CHECK_DONE_NOTE,
  CHECK_LATER,
  CHECK_TITLE,
  confirmedWords,
  DRAFT_ADD,
  DRAFT_REMOVE,
  DRAFT_TITLE,
  EMPTY_CARD,
  LOCAL_ONLY,
  MAKE_DRAFT,
  NOT_ANY_MORE,
  NOT_NOW,
  readAbout,
  REMOVE,
  SAID as ABOUT_SAID,
  SECTION_PLACEHOLDER,
  STILL_RIGHT,
  TURN_OFF,
  TURN_ON,
  USE_IT,
  WHY,
  WHY_HIDE,
} from "./about-card.js";
import {
  isShared,
  readShared,
  SHARE_LABEL,
  SHARE_TITLE,
  SHARED,
  SHARED_EMPTY,
  SHARED_MISSING,
  UNSHARE_LABEL,
  UNSHARE_TITLE,
  UNSHARED,
} from "./memory-shared.js";
import {
  missingLine,
  NOT_CURRENT_MARK,
  PINNED_MARK,
  readUsed,
  REMEMBERED_LINE_TITLE,
  REMEMBERED_TITLE,
  replacedLine,
  rowActions,
  SHOW_ALL,
  UNDO_CORRECTION,
  UNDO_DONE,
  UNDO_TITLE,
} from "./memory-used.js";
import {
  ABOUT_EMPTY,
  ABOUT_MAX,
  aboutTitle,
  alsoLine,
  calledLine,
  entitiesFor,
  entityById,
  LINKED_LABEL,
  MERGE_JOINED,
  MERGE_KEPT,
  MERGE_NO,
  MERGE_NO_TITLE,
  MERGE_NOTE,
  MERGE_SOURCE,
  MERGE_TAG,
  MERGE_YES,
  MERGE_YES_TITLE,
  moreLine,
  readEntities,
} from "./memory-entities.js";
import {
  askDeep,
  leadLine as deepLead,
  POLL_MS as DEEP_POLL_MS,
  readDeep,
  renderJobs as renderDeepJobs,
  RUNNING as DEEP_RUNNING,
  runningCount,
} from "./deep.js";
import { loadModelsCache, saveModelsCache } from "./models-cache.js";
// The model advisor (2026-10-28, the owner's ask): one button that looks for
// newer models, a download the owner approves on its OWN card, a benchmark
// measured here, and preset changes the owner can approve or argue with.
// `model-advisor.js` holds the words and the reading, so they can be proved
// without a browser; this window draws them.
import * as Advisor from "./model-advisor.js";
import { showPrivacy } from "./privacy-page.js";
import { RULES_NOTE, showHelp } from "./help-page.js";
import { revealInTabs, selectMarkedTab, selectTab, setTabMark, wireViewTabs } from "./view-tabs.js";
import { setFill, statusArt } from "./status-art.js";
import * as BenchChoices from "./bench-choices.js";
import { applyPreset } from "./focus-presets-bridge.js";
// The one budget every window sends its commands with. The advisor passes its
// own per-action size (see model-advisor.js BUDGETS_MS) - one command, four very
// different waits.
import { call, LATE_ACTION, LATE_READ } from "./invoke-budget.js";
import { createMineReader, stopOnStopEverything } from "./read-mine.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);

/**
 * Every view, and what the topbar says about it.
 *
 * Order here is the rail's order (see `TAB_ORDER` below), and it has to match
 * the order of the `<li>`s in brain.html: the arrow keys, `Home` and `End`
 * all count through this list, so a view named here that has no button over
 * there is a tab the keyboard walks onto and cannot land on. The everyday
 * views come first, then the four behind "Advanced" — galaxy, now (called
 * Live until 2026-09-28), trust and watch, unchanged and still fully wired,
 * just not on the rail by default. `tests/rail-tabs.mjs` holds the two lists
 * equal, and `tests/a11y.mjs` holds the roving tabindex they feed.
 */
const VIEWS = {
  memory: { title: "Memory", sub: "what Atlas has learned about you" },
  modes: { title: "Modes", sub: "one mode for this PC and your phone" },
  history: { title: "History", sub: "your conversations, kept on this PC" },
  faculties: { title: "Model", sub: "models, compute, skills, memory" },
  // "My day" (2026-12-27): Today, the morning briefing, the calendar and Coming
  // up, which used to sit among the jobs and coaches on Work.
  myday: { title: "My day", sub: "your cards, briefing, calendar, reminders and to-do list" },
  tasks: { title: "Tasks", sub: "running, scheduled, finished and approved" },
  work: { title: "Work", sub: "focus, habits, coaches and quizzes" },
  projects: { title: "Projects", sub: "what you are working on, your goals, and the numbers you track" },
  privacy: { title: "Privacy", sub: "the main privacy controls: what may leave this PC, what Atlas remembers, and what it may do" },
  // The owner's own request (2026-10-05): a skippable intro and a tutorial for
  // each major part, the same ones the phone shows, with reading progress kept
  // on this PC and shared by both apps (JARVIS-API section 114). Named for the
  // FAQ it also answers since 2026-10-08, when the Settings card "Help and FAQ"
  // was folded in here - the same words the phone's own menu carries
  // (`brain.tab.tutorials`, PR #108's retitle).
  tutorials: { title: "Help", sub: "start here, everything Atlas can do, the tutorials and FAQ, and the rules" },
  // Named in plain words (2026-11-09, the IA recommendations): "Galaxy" on
  // its own never said what the picture is. The view's key, its id and its
  // tab's id all stay `galaxy`, and the button that opens it from the HUD
  // still says "Galaxy - everything at a glance" (the owner's own wording).
  galaxy: { title: "The memory map", sub: "what Atlas remembers" },
  // "Now" - called "Live" until 2026-09-28, renamed by the owner so it is
  // not confused with Atlas Live (the voice conversation).
  now: { title: "Now", sub: "what Atlas is doing" },
  trust: { title: "Trust", sub: "the audit chain and what outside text tried" },
  watch: { title: "Watch", sub: "the GitHub watchlist" },
};

/** Views tucked behind the "Advanced" disclosure until it is opened. */
const ADVANCED_VIEWS = ["galaxy", "now", "trust", "watch"];

/** Which sections each view needs, so a switch reads only what it will show. */
const VIEW_SECTIONS = {
  // The people and things facts name (galaxy-view.js) - the same list, and
  // the same Windows Hello rule, as "About <name>" on the Memory tab. Not
  // `graph` any more: privacy finding B1 (brain/routes.rs).
  galaxy: ["memory_entities"],
  now: ["attention", "status"],
  // Modes reads its own route (modes.js).
  modes: [],
  // The model advisor's last answer, for showing it when the view opens rather
  // than a blank panel: the GET is a read of what the PC last worked out, dated
  // by its own `checked_at`. A fresh check is the POST behind the one button.
  faculties: ["models", "model_disk", "model_recommendations", "model_resources",
              "model_measured", "compute",
              "skills", "memory", "memory_pending"],
  // memory_entities: the names under each fact, for "About <name>"
  // (memory-entities.js). Hidden with the other memory lists.
  // memory_fault: the ONE learning-fault banner (2026-11-09, brain/routes.rs).
  // A read that carries the PC's own sentence, a count and times - never a
  // fact's words, and never hidden with the lists.
  memory: ["memory_facts", "memory_pending", "memory_entities", "memory_fault"],
  // Read through its own commands (brain/history.rs), not brain_read.
  history: [],
  // The Tasks page (2026-12-27): "task_run" is `/api/task`, what runs and what
  // finished; the schedule is read by its own command (brain/schedule.rs).
  tasks: ["jobs", "tasks", "gate_history", "task_run", "tool_history"],
  // "Activity" (past approvals, read-only): the same `/api/pending` the
  // stream already polls for the live queue, read again here for its
  // `history` half - see brain/routes.rs's own comment on why one more GET
  // to that route is the right way to reach it.
  work: [],
  myday: ["calendar"],
  // Read through its own command (brain/projects.rs), by projects-panel.js.
  projects: [],
  // Its rows read their own two states (privacy-page.js).
  privacy: [],
  trust: ["content_risk", "ledger"],
  watch: ["watch", "watch_report"],
};

// The theme ids come from jarvis-link.js, the one list every window shares.

const $ = (id) => document.getElementById(id);

const dom = {
  root: document.documentElement,
  title: $("view-title"),
  sub: $("view-sub"),
  banner: $("banner"),
  linkPill: $("link-pill"),
  linkText: $("link-text"),
  refresh: $("refresh"),
  reconnectLink: $("reconnect-link"),
  freshness: $("freshness"),
  rushStrip: $("rush-strip"),
  toast: $("toast"),
  themePicker: $("theme-picker"),
  rail: $("rail-nav"),
  advancedToggle: $("rail-advanced-toggle"),
  advancedLabel: $("rail-advanced-label"),
  countAdvanced: $("count-advanced"),

  canvas: $("graph-canvas"),
  // The constellation: an SVG picture with one real button per name over it
  // (galaxy-constellation.js). `canvas` above is kept as the drawing fallback
  // and because `tests/a11y.mjs` reads its label for the way in that exists.
  galaxySvg: $("graph-svg"),
  galaxyOverlay: $("graph-overlay"),
  galaxyStage: document.querySelector(".galaxy-stage"),
  graphEmpty: $("graph-empty"),
  graphEmptyText: $("graph-empty-text"),
  graphStat: $("graph-stat"),
  graphSearch: $("graph-search"),
  graphFind: $("graph-find"),
  graphEmptyActions: $("graph-empty-actions"),
  nodeActions: $("node-actions"),
  galaxyFacts: $("galaxy-facts"),
  galaxyFactsTitle: $("galaxy-facts-title"),
  galaxyFactsNote: $("galaxy-facts-note"),
  galaxyFactsList: $("galaxy-facts-list"),
  galaxyFactsCount: $("galaxy-facts-count"),
  galaxyFactsLive: $("galaxy-facts-live"),
  galaxyFactsFoot: $("galaxy-facts-foot"),
  graphRefit: $("graph-refit"),
  legend: $("legend"),
  galaxyPresets: $("graph-presets"),
  galaxyPresetStatus: $("graph-preset-status"),
  inspector: $("inspector"),
  inspectorClose: $("inspector-close"),
  nodeKind: $("node-kind"),
  nodeLabel: $("node-label"),
  nodeFacts: $("node-facts"),
  nodeLinks: $("node-links"),

  nowFace: $("now-face"),
  nowActivity: $("now-activity"),
  nowPower: $("now-power"),
  nowKv: $("now-kv"),
  budget: $("budget"),
  budgetNote: $("budget-note"),
  budgetPerDay: $("budget-per-day"),
  budgetHour: $("budget-hour"),
  budgetSetNote: $("budget-set-note"),
  trace: $("trace"),
  traceClear: $("trace-clear"),

  models: $("models"),
  resources: $("resources"),
  measured: $("measured"),
  modelDisk: $("model-disk"),
  compute: $("compute"),
  skills: $("skills"),
  memory: $("memory"),
  memoryLearning: $("memory-learning"),
  memoryProposals: $("memory-proposals"),
  memoryFacts: $("memory-facts"),
  memoryFactsFilter: $("memory-facts-filter"),
  memoryKind: $("memory-kind"),
  memoryKindPick: $("memory-kind-pick"),
  memoryAuto: $("memory-auto"),
  memoryAutoList: $("memory-auto-list"),
  memorySavedLine: $("memory-saved-line"),
  memoryProfile: $("memory-profile"),
  memoryShared: $("memory-shared"),
  memoryAboutYou: $("memory-aboutyou"),
  memoryQuiet: $("memory-quiet"),
  memoryAboutCard: $("memory-about-card"),
  memoryAboutTitle: $("memory-about-title"),
  memoryAbout: $("memory-about"),
  personDossierCard: $("person-dossier-card"),
  personDossierTitle: $("person-dossier-title"),
  personDossierBody: $("person-dossier"),
  jobs: $("jobs"),
  running: $("running"),
  taskHistory: $("task-history"),
  activity: $("activity"),
  activityFilters: $("activity-filters"),
  toolHistory: $("tool-history"),
  focus: $("focus"),
  focusForm: $("focus-form"),
  focusMinutes: $("focus-minutes"),
  focusOn: $("focus-on"),
  focusStart: $("focus-start"),
  focusReport: $("focus-report"),
  chatbot: $("chatbot"),
  chatbotLimits: $("chatbot-limits"),
  chatbotLog: $("chatbot-log"),
  chatbotVersion: $("chatbot-version"),
  chatbotForm: $("chatbot-form"),
  chatbotWhich: $("chatbot-which"),
  chatbotGoal: $("chatbot-goal"),
  chatbotMessages: $("chatbot-messages"),
  chatbotMinutes: $("chatbot-minutes"),
  chatbotNever: $("chatbot-never"),
  chatbotStart: $("chatbot-start"),
  chatbotCompare: $("chatbot-compare"),
  chatbotCompareToggle: $("chatbot-compare-toggle"),
  chatbotCompareDetail: $("chatbot-compare-detail"),
  chatbotCompareNote: $("chatbot-compare-note"),
  chatbotWhichLabel: $("chatbot-which-label"),
  chatbotMoney: $("chatbot-money"),
  chatbotSeveral: $("chatbot-several"),
  chatbotSeveralLegend: $("chatbot-several-legend"),
  chatbotSeveralList: $("chatbot-several-list"),
  support: $("support"),
  supportLog: $("support-log"),
  supportVersion: $("support-version"),
  supportForm: $("support-form"),
  supportCompany: $("support-company"),
  supportTerms: $("support-terms"),
  supportAddressLabel: $("support-address-label"),
  supportAddress: $("support-address"),
  supportGoal: $("support-goal"),
  supportRows: $("support-rows"),
  supportAdd: $("support-add"),
  supportMessages: $("support-messages"),
  supportMinutes: $("support-minutes"),
  supportQueue: $("support-queue"),
  supportStart: $("support-start"),
  comingUp: $("coming-up"),
  photoFile: $("photo-file"),
  photoChoose: $("photo-choose"),
  promiseOn: $("promise-on"),
  promiseLabel: $("promise-label"),
  promiseHint: $("promise-hint"),
  promiseState: $("promise-state"),
  photoNote: $("photo-note"),
  photoProposal: $("photo-proposal"),
  historyImportWords: $("history-import-words"),
  historyImportStart: $("history-import-start"),
  historyImportStop: $("history-import-stop"),
  historyImportHow: $("history-import-how"),
  todoList: $("todo-list"),
  todoForm: $("todo-form"),
  todoText: $("todo-text"),
  todoAdd: $("todo-add"),
  wentOffPart: $("went-off-part"),
  wentOff: $("went-off"),
  namedLists: $("named-lists"),
  listsNote: $("lists-note"),
  standbyForm: $("standby-form"),
  standbyStart: $("standby-start"),
  standbyEnd: $("standby-end"),
  standbyAdd: $("standby-add"),
  standbyIsSet: $("standby-is-set"),
  goalsList: $("goals-list"),
  goalsNewForm: $("goals-new-form"),
  goalsNewText: $("goals-new-text"),
  goalsNewAdd: $("goals-new-add"),
  habitsNote: $("habits-note"),
  habitsList: $("habits-list"),
  habitsNewForm: $("habits-new-form"),
  habitsNewText: $("habits-new-text"),
  moodNote: $("mood-note"),
  moodBody: $("mood-body"),
  trackersNote: $("trackers-note"),
  trackersBody: $("trackers-body"),
  workoutNote: $("workout-note"),
  workoutBody: $("workout-body"),
  quizStartForm: $("quiz-start-form"),
  quizText: $("quiz-text"),
  quizTextCount: $("quiz-text-count"),
  quizStart: $("quiz-start"),
  quizRun: $("quiz-run"),
  quizMode: $("quiz-mode"),
  quizSpanish: $("quiz-spanish"),
  quizNotice: $("quiz-notice"),
  quizLevel: $("quiz-level"),
  quizExercise: $("quiz-exercise"),
  quizTopic: $("quiz-topic"),
  quizTopicCount: $("quiz-topic-count"),
  quizIntro: $("quiz-intro"),
  quizOutside: $("quiz-outside"),
  decksIntro: $("decks-intro"),
  decksBody: $("decks-body"),
  today: $("today"),
  widgets: $("widgets"),
  widgetsForm: $("widgets-form"),
  widgetsWords: $("widgets-words"),
  widgetsMake: $("widgets-make"),
  todayForm: $("today-form"),
  todayText: $("today-text"),
  todayAt: $("today-at"),
  todayDays: $("today-days"),
  todayAdd: $("today-add"),
  briefing: $("briefing"),
  briefingNow: $("briefing-now"),
  briefingMissed: $("briefing-missed"),
  contentRisk: $("content-risk"),
  ledger: $("ledger"),
  watch: $("watch"),
  watchReport: $("watch-report"),

  watchForm: $("watch-form"),
  watchAddOpen: $("watch-add-open"),
  watchCancel: $("watch-cancel"),
  watchSeen: $("watch-seen"),
  countLive: $("count-now"),
  countWork: $("count-work"),
  countTrust: $("count-trust"),
  countWatch: $("count-watch"),
  countMemory: $("count-memory"),
};

const state = {
  view: "memory",
  /** Section name → last body read. */
  data: {},
  /** True while a read is in flight, so a repaint cannot stack them. */
  loading: false,
  /** Section name → `{ why, at }` for a read that failed while an older good
   *  read is still being shown. The phone keeps the last read that worked,
   *  and so does this: a failed re-read used to overwrite it. */
  failed: {},
  /** Section name → when it last read successfully (ms). */
  readAt: {},
  /** A model switch or install sent and waiting on its approval card. */
  modelAsk: null,
  /** What became of the last model request whose card left the queue
   *  without a `model` event: shown in its place until the next ask. */
  modelAskEnded: null,
  // The line about a model download (model-advisor.js downloadLine), or null.
  download: null,
  graph: null,
  trace: [],
};

/** Whether the four views behind "Advanced" are on the rail right now. */
let advancedOpen = false;

/**
 * Seeds the Model pane from disk before the first live read comes back
 * (or fails), so a cold start with Atlas not running has something to
 * paint at once instead of a blank pane while the request times out
 * (docs/OFFLINE-MODELS-DESIGN-2026-09-27.md). `state.readAt.models` is set
 * to when the cache was actually read, not to now, so the "as of" wording
 * in `renderModels` is honest from the very first paint.
 *
 * If the first live read of "models" then succeeds, `load()` overwrites
 * both in the ordinary way. If it fails, `load()`'s existing "keep the last
 * good read, mark it stale" logic (`state.failed`) takes over unchanged -
 * this cache is just that "last good read" surviving a restart.
 */
(function seedModelsFromDisk() {
  const cached = loadModelsCache();
  if (!cached) return;
  state.data.models = { available: true, ...cached.models };
  state.readAt.models = cached.at;
})();

/* "Bring in old chats" (history-import.js; JARVIS-API.md section 85): a
   ChatGPT, Claude, Gemini or DeepSeek export, picked on this PC by the Windows dialog
   in Rust, read in the background by the PC, which only PROPOSES - every
   fact waits under "Waiting for you", one card each. Mounted here, before
   the first render, so render("memory") can ask it where a run is. */
const historyImport = dom.historyImportStart && dom.historyImportStop && dom.historyImportWords
  ? mountHistoryImport({
    words: dom.historyImportWords,
    start: dom.historyImportStart,
    stop: dom.historyImportStop,
  }, {
    invoke,
    canAct: () => linkWords(currentLink()).canAct,
    showing: () => state.view === "memory" && !document.hidden,
    say: (said, tone) => toast(said, tone),
    // New cards were made: re-read "Waiting for you" (the queue itself -
    // never anything from the import).
    onWaiting: () => load(["memory_pending"], { quiet: true }).then(() => {
      if (state.view === "memory") renderProposals();
    }),
  })
  : null;
if (dom.historyImportHow) dom.historyImportHow.textContent = HISTORY_IMPORT.how;
let historyImportAt = 0;

/** Ask the PC where an import is: on opening Memory, at most every 5 s. */
function renderHistoryImport() {
  if (!historyImport || !IS_TAURI) return;
  if (Date.now() - historyImportAt < 5000) return;
  historyImportAt = Date.now();
  historyImport.refresh();
}

/* ==========================================================================
   Plumbing
   ========================================================================== */

async function invoke(command, args = {}) {
  if (!IS_TAURI) {
    console.info(`[brain] invoke("${command}") skipped — no desktop backend`);
    return null;
  }
  return TAURI.core.invoke(command, args);
}

let toastTimer = null;
function toast(message, tone = "") {
  announce(String(message), tone === "bad" ? "assertive" : "polite");
  dom.toast.textContent = String(message);
  dom.toast.dataset.tone = tone;
  dom.toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    dom.toast.hidden = true;
  }, tone === "bad" ? 9000 : 4200);
}

/** Builds an element. Text always goes in as text — see the module note. */
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function rows(container, items, render, emptyText) {
  container.replaceChildren();
  if (!items || !items.length) {
    // A node (whyNode) goes in as it is: it may carry a Retry button.
    container.append(emptyText instanceof Node ? emptyText : el("p", "empty", emptyText));
    return;
  }
  const list = el("div", "rows");
  for (const item of items) list.append(render(item));
  container.append(list);
}

/**
 * A row: a tag, a title with meta beneath it, and optional actions.
 *
 * `chosen: true` marks the ONE row that is the current choice (the model
 * running now). The state is the `.is-chosen` rectangle plus `aria-current`,
 * the same convention Settings and the HUD use (Q13, 2026-11-09); the row's
 * own tag stays the non-colour sign a reader needs, in the one word "current".
 * The class name is the contract between the three windows, and its rule is
 * in brain.css - never built at run time, which the packaged CSP refuses
 * (tests/csp.mjs).
 */
function row({ tag, state: tagState, title, meta, actions, chosen }) {
  const item = el("div", "row-item");
  if (chosen) {
    item.classList.add("is-chosen");
    item.setAttribute("aria-current", "true");
  }
  const t = el("span", "row-tag", tag || "");
  if (tagState) t.dataset.state = tagState;
  item.append(t);

  const main = el("div", "row-main");
  main.append(el("span", "row-title", title));
  for (const line of [].concat(meta || []).filter(Boolean)) {
    main.append(el("span", "row-meta", line));
  }
  item.append(main);

  const box = el("div", "row-actions");
  for (const action of actions || []) box.append(action);
  item.append(box);
  return item;
}

/** Buttons that act on the server, re-synced whenever the link changes. */
const liveButtons = new Set();

const STALE_TITLE = "Waiting for the link to catch up. Nothing can be sent until it does.";

/** Loose ends, under Coming up (loose-ends.js). */
const looseEnds = createLooseEnds({
  root: document.getElementById("loose-ends"),
  invoke,
  isTauri: IS_TAURI,
  toast,
  canAct: () => linkWords(currentLink()).canAct,
  live: {
    add: (b) => { liveButtons.add(b); syncLiveButton(b); },
    remove: (b) => { liveButtons.delete(b); },
  },
  errorText: (e) => errorText(e),
});

/** The retirement what-if (brain.work.retirement, retirement.js): the numbers
 *  typed there live in its boxes only and go when the tab, the window or the
 *  private lists go. */
const retirementCard = createRetirementCard({
  root: document.getElementById("retirement-body"),
  titleEl: document.getElementById("retirement-title"),
  invoke,
  isTauri: IS_TAURI,
  canAct: () => linkWords(currentLink()).canAct,
  live: {
    add: (b) => { liveButtons.add(b); syncLiveButton(b); },
    sync: (b) => syncLiveButton(b),
  },
  announce,
  listen: IS_TAURI && TAURI.event && TAURI.event.listen
    ? (name, fn) => TAURI.event.listen(name, fn) : null,
  view: () => state.view,
});

/** Greys a `live` button while the link cannot be confirmed (rule 4). */
function syncLiveButton(b) {
  const blocked = !linkWords(currentLink()).canAct;
  b.disabled = blocked || b.dataset.busy === "true";
  b.title = blocked ? STALE_TITLE : b.dataset.title || "";
}

function syncLiveButtons() {
  for (const b of liveButtons) {
    if (!b.isConnected) liveButtons.delete(b);
    else syncLiveButton(b);
  }
}

/**
 * `live: true` for anything that sends a decision or a change: it is greyed,
 * with the reason as its title, while the link is stale or down - the
 * phone's `canAct`. Before this every Brain button stayed clickable on a stale
 * link and failed afterwards with a toast. Rust refuses the same calls too
 * (brain.rs require_link_live); this only stops the click being offered.
 */
function button(label, onClick, { danger = false, title = "", live = false } = {}) {
  const b = el("button", `btn small${danger ? " danger" : ""}`, label);
  b.type = "button";
  if (title) b.title = title;
  b.dataset.title = title;
  if (live) {
    liveButtons.add(b);
    syncLiveButton(b);
  }
  b.addEventListener("click", async () => {
    b.disabled = true;
    b.dataset.busy = "true";
    try {
      await onClick();
    } finally {
      b.dataset.busy = "false";
      if (live) syncLiveButton(b);
      else b.disabled = false;
    }
  });
  return b;
}

/** Model files are gigabytes; "4863.7 MB" is a number nobody reads as 4.7 GB. */
const bytes = (n) => {
  const v = Number(n) || 0;
  if (v < 1024) return `${v} B`;
  if (v < 1024 ** 2) return `${(v / 1024).toFixed(1)} kB`;
  if (v < 1024 ** 3) return `${(v / 1024 ** 2).toFixed(1)} MB`;
  return `${(v / 1024 ** 3).toFixed(1)} GB`;
};

function ago(epochSeconds) {
  const t = Number(epochSeconds);
  if (!Number.isFinite(t) || t <= 0) return "";
  const s = Math.max(0, Math.round(Date.now() / 1000 - t));
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

/**
 * What is known about one section, in the phone's four states (SectionRead):
 *
 * - `reading`: nothing has come back yet.
 * - `absent`: a 404 or 503, or the backend's own `{available: false}` - this
 *   machine does not have the module. A fact, not a fault, so no Retry.
 * - `failed`: the read failed and there is nothing older to show. Amber, with
 *   a Retry.
 * - `stale`: the read failed, and the last read that worked is still shown.
 * - `data`: the last read worked.
 *
 * All four used to be one faint grey line.
 */
function sectionState(section) {
  const body = state.data[section];
  const failure = state.failed[section];
  if (!body) return failure ? { kind: "failed", why: failure.why } : { kind: "reading" };
  if (body.available === false) {
    return body.read === "failed"
      ? { kind: "failed", why: String(body.error || "no reason given") }
      : { kind: "absent" };
  }
  return failure ? { kind: "stale", why: failure.why, at: failure.at } : { kind: "data" };
}

/** The line a pane shows instead of its content, or null when it has some. */
function unavailable(section) {
  const s = sectionState(section);
  if (s.kind === "reading") return "Reading…";
  if (s.kind === "absent") return "Not on this backend.";
  if (s.kind === "failed") return `Could not read this: ${s.why}`;
  return null;
}

/** Reads one section again. Changes nothing on the server. */
function retryButton(section) {
  const b = el("button", "btn small", "Retry");
  b.type = "button";
  b.addEventListener("click", async () => {
    b.disabled = true;
    await load([section], { quiet: true });
    render(state.view);
  });
  return b;
}

/** `unavailable`, as a node: amber with a Retry for a failure, grey otherwise. */
function whyNode(section, tag = "p") {
  const s = sectionState(section);
  const node = el(tag, "empty", unavailable(section) || "");
  if (s.kind === "failed") {
    node.classList.add("failed");
    node.append(" ", retryButton(section));
  }
  return node;
}

/** Every view also reads the rush latch, so it is never out of sight. */
function sectionsFor(view) {
  const sections = VIEW_SECTIONS[view] || [];
  return sections.includes("content_risk") ? sections : [...sections, "content_risk"];
}

/* ==========================================================================
   Reading
   ========================================================================== */

async function load(sections, { quiet = false } = {}) {
  if (!IS_TAURI) {
    dom.banner.hidden = false;
    dom.banner.textContent =
      "No desktop backend — this is a browser preview, so nothing is being read.";
    return;
  }
  if (state.loading) return;
  state.loading = true;
  dom.refresh.disabled = true;
  try {
    const body = await invoke("brain_read", { sections });
    const now = Date.now();
    for (const [section, value] of Object.entries(body || {})) {
      const failedRead = value && value.available === false && value.read === "failed";
      const had = state.data[section];
      const hadGood = had && had.available !== false;
      if (failedRead && hadGood) {
        // Keep what worked last time on screen, and say it is old. The rush
        // latch above all: a latch seen a minute ago must not vanish because
        // the next check failed.
        state.failed[section] = { why: String(value.error || "no reason given"), at: now };
      } else {
        state.data[section] = value;
        // The overnight-tidy card is handed out once a day, to the first
        // read that asks for it - which may be the Faculties view's, not
        // the Memory tab's. Noted here so it is not lost either way.
        if (section === "memory_pending" && value) noteSleepOffer(value.setup);
        // Every good models read is written to disk (never on a failed or
        // "absent" one - `value.available` covers both), so the Model pane
        // has something honest to show after a restart, not only within
        // this window's lifetime. See models-cache.js for what is kept.
        if (section === "models" && value && value.available !== false) {
          saveModelsCache(value, now);
        }
        if (failedRead) {
          state.failed[section] = { why: String(value.error || "no reason given"), at: now };
        } else {
          delete state.failed[section];
          state.readAt[section] = now;
        }
      }
    }
    // One banner for the window, for FAILURES only - a module this backend
    // does not have is said in its own pane, in grey, and is not a fault.
    // Each failure gets its own Retry, which only reads again.
    const failed = sections.filter((s) => {
      const k = sectionState(s).kind;
      return k === "failed" || k === "stale";
    });
    dom.banner.hidden = failed.length === 0;
    dom.banner.replaceChildren();
    for (const s of failed) {
      const st = sectionState(s);
      const line = el(
        "span",
        "banner-item",
        st.kind === "stale"
          ? `Could not read ${s.replace(/_/g, " ")}: ${st.why}. What is shown is from the last read that worked.`
          : `Could not read ${s.replace(/_/g, " ")}: ${st.why}.`
      );
      line.append(" ", retryButton(s));
      dom.banner.append(line);
    }
  } catch (error) {
    dom.banner.hidden = false;
    dom.banner.textContent = String((error && error.message) || error);
    if (!quiet) toast(String((error && error.message) || error), "bad");
  } finally {
    state.loading = false;
    dom.refresh.disabled = false;
    paintFreshness();
  }
}

async function showView(name, { reload = true } = {}) {
  if (!VIEWS[name]) return;
  if (name === "myday") brief.at = 0; // opening My day reads the briefing again
  state.view = name;
  dom.root.dataset.view = name;
  dom.title.textContent = VIEWS[name].title;
  dom.sub.textContent = VIEWS[name].sub;

  const visible = visibleTabOrder();
  const focusedTab = visible.includes(name) ? name : (visible[0] || name);
  for (const key of Object.keys(VIEWS)) {
    const tab = $(`tab-${key}`);
    const view = $(`view-${key}`);
    if (tab) {
      tab.setAttribute("aria-selected", String(key === name));
      // Roving tabindex: exactly one tab is in the document's tab order, and
      // it is the selected one (or first visible if current is not in visible order).
      tab.tabIndex = key === focusedTab ? 0 : -1;
    }
    if (view) view.hidden = key !== name;
  }

  if (reload) await load(sectionsFor(name));
  render(name);
  if (name === "galaxy") fitCanvas();
  if (name === "memory") landOnWaitingCards();
}

/** Scrolls to a card, switching its view to the tab that holds it first. */
function scrollToCard(card, how = { block: "start" }) {
  if (!card) return;
  revealInTabs(card);
  card.scrollIntoView(how);
}

/**
 * The Memory view opens on the cards waiting for you.
 *
 * The HUD's "N memory cards waiting for you" notice is the way in to this tab
 * (the owner's report of 2026-11-03), and after this change "Waiting for you"
 * IS the first card on the page. The window keeps the scroll position it had
 * though, so a Memory tab last left halfway down its saved facts would still
 * hide the pending cards. This puts the view back on them every time it is
 * shown - which is also simply the top of the page, so nothing is lost.
 *
 * Deliberately no focus() here: the rail's tab already has it, and moving it
 * into the card would make a screen reader read the heading a second time.
 * Something that needs the owner AT a card (forget-range's own place) moves
 * focus itself, in forget-range-panel.js.
 */
function landOnWaitingCards() {
  const card = $("memory-waiting-card");
  if (!card || card.hidden) return;
  scrollToCard(card);
}

/** Paints whichever view is showing from `state.data`. */
function render(name) {
  if (name !== "work") retirementCard.leave();
  if (name !== "memory") dropDictation();
  switch (name) {
    case "galaxy":
      renderGraph();
      break;
    case "now":
      renderLive();
      break;
    case "faculties":
      renderModels();
      renderModelDisk();
      renderResources();
      renderMeasured();
      renderCompute();
      renderSkills();
      renderMemory();
      break;
    case "memory":
      renderLearning();
      renderTopics();
      renderHistoryImport();
      renderProfile();
      renderShared();
      renderAboutYou();
      renderAuto();
      renderProposals();
      renderFacts();
      renderWikiPlate();
      renderNotesPlate();
      renderDeepPlate();
      break;
    case "history":
      renderHistory();
      showForgetRange();
      break;
    case "tasks":
      renderTaskPage();
      renderComingUp();
      void looseEnds.load();
      renderJobs();
      renderActivity();
      renderToolHistory();
      break;
    case "myday":
      renderMyDayCalendar();
      renderComingUp();
      void looseEnds.load();
      renderBriefing();
      break;
    case "work":
      renderFocus();
      renderChatbot();
      renderSupport();
      renderWidgets();
      renderLifeLog();
      renderWorkout();
      renderQuiz();
      renderDecks();
      retirementCard.enter();
      break;
    case "projects":
      // Its own read; the status line is painted again once it is in.
      showProjects().then(() => paintFreshness(), () => paintFreshness());
      // Goals is drawn here since 2026-11-09 (the IA recommendations): the
      // phone has always put the goals plate under "Your projects and goals".
      // It keeps its own read (brain_goals), not this view's.
      renderGoals();
      break;
    case "trust":
      renderContentRisk();
      renderLedger();
      break;
    case "watch":
      renderWatch();
      renderWatchReport();
      break;
    case "privacy":
      showPrivacy($("privacy-root"), { invoke: IS_TAURI ? invoke : null, open: openFromPage });
      break;
    case "tutorials":
      $("help-rules-note").textContent = RULES_NOTE;
      showHelp({
        start: $("help-start-root"),
        everything: $("help-everything-root"),
        rules: $("help-rules-root"),
      }, { open: openFromPage, check: checkTheLink });
      // Its own read of the catalogue and the FAQ, and it draws itself: the
      // steps, where the owner has read to, and the search box (tutorials.js).
      // Nothing here is held on a stale link - reading a tutorial acts on
      // nothing - so there is no freshness wait before it can be shown.
      showTutorials($("tutorials-root")).catch((error) => {
        $("tutorials-root").textContent = `The tutorials could not be opened: ${error.message}`;
      });
      break;
  }
  renderRushStrip();
  renderCounts();
  paintFreshness();
}

/**
 * The rush latch, at the top of every view. The phone puts it first on Mind
 * and keeps the last latch it saw when a check fails (BrainScreen.kt); this
 * does the same. Nothing here clears a latch - Retry only reads again.
 */
function renderRushStrip() {
  const s = sectionState("content_risk");
  const risk = state.data.content_risk;
  const rush = risk && risk.available !== false ? risk.rush : null;
  dom.rushStrip.replaceChildren();
  dom.rushStrip.dataset.tone = "";
  if (rush) {
    dom.rushStrip.dataset.tone = "bad";
    const line = el(
      "span",
      "",
      "A rush latch is active: outside text tried to hurry a decision. It expires on its own."
    );
    dom.rushStrip.append(line);
    // `phrase` or `quote`: jarvis_content_risk is only on the owner's PC, the
    // phone read `quote` and this read `phrase`, so both apps read both.
    const said = rush.phrase || rush.quote;
    if (said) dom.rushStrip.append(" ", el("span", "rush-quote", `“${said}”`));
    if (s.kind === "stale") {
      const mins = Math.max(0, Math.round((Date.now() - (state.readAt.content_risk || Date.now())) / 60000));
      dom.rushStrip.append(
        " ",
        el("span", "rush-age", `Last seen ${mins} min ago — the newest check failed: ${s.why}.`),
        " ",
        retryButton("content_risk")
      );
    }
    dom.rushStrip.hidden = false;
    return;
  }
  if (s.kind === "failed" || s.kind === "stale") {
    dom.rushStrip.dataset.tone = "warn";
    dom.rushStrip.append(
      el("span", "", `Could not check for a rush latch: ${s.why}.`),
      " ",
      retryButton("content_risk")
    );
    dom.rushStrip.hidden = false;
    return;
  }
  dom.rushStrip.hidden = true;
}

/** "3 min ago" from a millisecond time. */
function agoMs(ms) {
  if (!ms) return "";
  const s = Math.max(0, Math.round((Date.now() - ms) / 1000));
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  return `${Math.round(s / 3600)} h ago`;
}

/**
 * How old the numbers on screen are - the phone's Freshness line. Reads
 * "Refreshing…" while a read runs, and says everything is last known while
 * the link is stale or down.
 */
function paintFreshness() {
  if (!dom.freshness) return;
  const sections = (VIEW_SECTIONS[state.view] || []).filter((s) => state.readAt[s]);
  let oldest = sections.length ? Math.min(...sections.map((s) => state.readAt[s])) : 0;
  // History and Projects are read through their own commands, not
  // brain_read, so VIEW_SECTIONS lists nothing for them - and the line used
  // to say "reading…" for ever (the chat audit, 2026-09-28, desktop B3).
  const own = OWN_READS[state.view];
  if (!sections.length && own) oldest = own() || 0;
  const what = (VIEWS[state.view] && VIEWS[state.view].title.toLowerCase()) || "this";
  const words = linkWords(currentLink());
  dom.freshness.dataset.tone = words.canAct ? "" : "warn";
  if (!words.canAct) {
    dom.freshness.textContent = oldest
      ? `${words.short}. Everything below is last known, read ${agoMs(oldest)}.`
      : `${words.short}. Nothing has been read yet.`;
  } else if (state.loading) {
    dom.freshness.textContent = "Refreshing…";
  } else if (oldest) {
    dom.freshness.textContent = `Link live · ${what} read ${agoMs(oldest)}`;
  } else {
    dom.freshness.textContent = "Link live · reading…";
  }
}
setInterval(paintFreshness, 15000);

/** When a view read through its own command last read successfully. */
const OWN_READS = {
  history: () => chats.readOkAt,
  projects: () => projectsReadAt(),
};

function renderCounts() {
  const set = (node, n) => {
    node.hidden = !n;
    node.textContent = String(n || "");
  };
  const jobs = (state.data.jobs && state.data.jobs.jobs) || [];
  set(
    dom.countWork,
    jobs.filter((j) => j.state === "running" || j.state === "queued").length
  );
  // Kept at 1 while the last latch seen is still on screen, even if the
  // newest check failed - a failed read is not an all-clear.
  const risk = state.data.content_risk;
  const trustCount = risk && risk.available !== false && risk.rush ? 1 : 0;
  set(dom.countTrust, trustCount);
  const watch = state.data.watch;
  const watchCount = (watch && watch.waiting_for_you) || 0;
  set(dom.countWatch, watchCount);
  const attention = currentLink().attention;
  const liveCount = attention.known ? attention.pending : 0;
  set(dom.countLive, liveCount);
  // Proposals waiting. This is the badge that matters most, because the
  // extractor fills that queue on its own - nobody asked for the thing that
  // is waiting, so nothing else would tell you it is there.
  const proposed = state.data.memory_pending;
  set(dom.countMemory, waitingCount(proposed));

  // Live, Trust and Watch carry their own badges but sit behind "Advanced"
  // by default, where nobody sees them. Rolled into one count on the
  // toggle itself while it is collapsed, so closing it cannot make
  // something waiting on the user go quiet.
  set(dom.countAdvanced, advancedOpen ? 0 : liveCount + trustCount + watchCount);
}

/* ==========================================================================
   Faculties
   ========================================================================== */

/** Shown when there is no data at all - never a good read this session,
 *  and nothing cached from an earlier one either. Not "Could not read
 *  this": that would read as a fault on a machine that has simply never
 *  once been connected to Atlas while it was running. */
const MODELS_NEVER_CONNECTED =
  "There's nothing to show yet — open this once while Atlas is running on your PC.";

/** The offline banner's "as of" time, in the same short form the rest of
 *  the window uses for a moment in the past (not a duration - the owner
 *  asked for a real time here, not "3h ago", since it may be days old). */
function asOfWords(atMs) {
  if (!atMs) return "an earlier connection";
  try {
    return new Date(atMs).toLocaleString(undefined, {
      day: "numeric",
      month: "short",
      hour: "numeric",
      minute: "2-digit",
    });
  } catch {
    return "an earlier connection";
  }
}

function renderModels() {
  const live = sectionState("models");
  const body = state.data.models;
  // A body of `{available: false, ...}` (never read, or read but failed
  // with nothing older to show, or an explicit "this backend does not have
  // it") counts the same as no body at all here: none of them are data to
  // draw the pane from. Checking `body` alone would treat a failed read's
  // own `{available: false}` shape as "there is something to show" - it
  // very nearly did.
  const haveGoodData = Boolean(body) && body.available !== false;

  if (!haveGoodData) {
    // The backend itself says it has no models module (a 404/503, not "no
    // answer at all") - a fact about this machine, not a stale read, so the
    // cache (if load() kept one) is not shown in its place.
    if (live.kind === "absent") return rows(dom.models, [], null, whyNode("models"));
    // 'reading' or 'failed', and there is nothing to fall back to - not
    // even a disk cache: never a good read, this session or any earlier
    // one on this PC. Saying "could not read" would blame a fault where
    // there has simply never once been a connection.
    const node = el("p", "empty", live.kind === "reading" ? "Reading…" : MODELS_NEVER_CONNECTED);
    if (live.kind === "failed") node.append(" ", retryButton("models"));
    return rows(dom.models, [], null, node);
  }

  // The most recent read failed and this is the last one that worked -
  // whether that was earlier this session or, via models-cache.js, from
  // before the app last restarted. Either way it must never be painted as
  // if it were live: rule 4, and the design doc's whole point.
  const stale = live.kind === "stale";

  const current = body.current || body.active || "";
  const previous = body.previous || "";
  const installed = Array.isArray(body.installed) ? body.installed : [];

  const items = installed.length
    ? installed.map((m) => (typeof m === "string" ? { ref: m } : m))
    : current
      ? [{ ref: current }]
      : [];

  rows(
    dom.models,
    items,
    (m) => {
      const ref = String(m.ref || m.name || m.model || "");
      // Which model is current is honestly cacheable, but only labelled as
      // of the cache's own time, never drawn as "this is running now" -
      // that claim needs a live read (docs/OFFLINE-MODELS-DESIGN-2026-09-27.md
      // section 5). The quieter note below the list carries it while stale.
      const isCurrent = ref && ref === current;
      const showAsLiveCurrent = isCurrent && !stale;
      const chats = canChat(m, ref);
      const actions = [];
      if (ref && !isCurrent && chats) {
        actions.push(
          button("Use", () => modelAction("switch", ref), {
            title: `Switches at once, with no card. Roll back to the model you were on is one click.`,
            live: true,
          })
        );
      }
      // The model running now is the chosen row: the one `.is-chosen`
      // rectangle (never a suffix on its name), with the tag word "current" as
      // the non-colour sign - the plain word Q13 puts on this state.
      return row({
        tag: showAsLiveCurrent ? "current" : "installed",
        state: showAsLiveCurrent ? "present" : "",
        chosen: showAsLiveCurrent,
        title: ref || "(unnamed)",
        meta: [
          m.size ? bytes(m.size) : "",
          m.family || "",
          ref && ref === previous ? "the previous model" : "",
          // Said rather than a greyed-out button: why there is no "Use".
          chats ? "" : CANNOT_CHAT,
        ],
        actions,
      });
    },
    "No models reported."
  );

  if (stale) {
    // The one clearly-labelled sentence this whole feature is for: what is
    // shown below is old, roughly how old, and what is deliberately not
    // shown because only a running Atlas could know it.
    dom.models.prepend(
      el(
        "p",
        "banner models-offline",
        `Atlas isn't running right now, so this list is from the last time it was: ` +
          `${asOfWords(state.readAt.models)}. Sizes and names are probably still right. ` +
          `What's actually loaded right now isn't shown, since only a running Atlas knows that.`
      )
    );
    if (current) {
      dom.models.append(
        el("p", "note", `As of that last connection, ${current} was the one in use.`)
      );
    }
  }

  // Is the model actually ON the graphics card, and how fast have answers
  // been? Both are live measurements of what Ollama is doing right now, not
  // facts about a file on disk - shown stale they would read as "this is
  // happening now" and be wrong, so they are skipped outright while stale
  // rather than guessed at (docs/OFFLINE-MODELS-DESIGN-2026-09-27.md section
  // 5). `speed` is also never written to the disk cache in the first place
  // (models-cache.js), so there would be nothing to show here even for a
  // read this window never actually saw fail.
  const speed = stale ? { line: "", slowdown: "", lastSwitch: "", lastAnswer: "" } : modelSpeed(body.speed, current);
  if (!stale) {
    // llama.cpp spills layers to the CPU silently and Ollama still reports
    // the model as loaded and healthy, so the only symptom is that
    // everything got slow - and the owner blames Atlas rather than the fit.
    //
    // Prepended after `rows()` rather than composed before it, because
    // `rows()` calls replaceChildren on whatever it is given, and the
    // rollback button below appends to the same element.
    const off = body.offload || {};
    const spill = offloadNote(off.note || "The model is not on the graphics card.");
    if (spill && (off.status === "cpu" || off.status === "partial")) {
      dom.models.prepend(el("p", "banner", spill));
    }

    // How fast answers have been (speed-record.patch). docs/JARVIS-API.md
    // says show exactly three things: one line for the current model, the
    // backend's own note only when it got slower, and its own old-vs-new
    // sentence beside the rollback button. The phone does the same
    // (ApiModels.kt ModelSpeed); this window ignored the block entirely.
    if (speed.line) dom.models.append(el("p", "model-speed", speed.line));
    if (speed.lastAnswer) dom.models.append(el("p", "model-speed", speed.lastAnswer));
    if (speed.slowdown) dom.models.append(el("p", "banner", speed.slowdown));
  }
  dom.models.append(voiceStatsBlock());

  if (previous && previous !== current) {
    if (speed.lastSwitch) dom.models.append(el("p", "model-speed", speed.lastSwitch));
    const back = el("div", "row-actions");
    back.style.paddingTop = "10px";
    back.append(
      button(`Roll back to ${previous}`, () => modelAction("rollback"), {
        title: "Goes back to the previous model at once. Rollback never waits for approval.",
        live: true,
      })
    );
    dom.models.append(back);
  }

  // A switch or install that raised a card and is waiting on it. Said here
  // until the next `model` event or until its card leaves the queue,
  // because the toast is gone in seconds and "switched" was never true - the
  // server only raised an approval card (JARVIS-API: tier `ask`, "success
  // means a card was raised").
  if (state.modelAsk) {
    dom.models.append(
      el(
        "p",
        "banner model-ask",
        state.modelAsk.action === "install"
          ? `Waiting for your approval: installing ${state.modelAsk.ref}. Approve it ${APPROVE_WHERE} — nothing downloads until you do.`
          : `Waiting for your approval: switching to ${state.modelAsk.ref}. Approve it ${APPROVE_WHERE} — nothing changes until you do.`
      )
    );
  } else if (state.modelAskEnded) {
    // Its card left the queue without the model changing: what happened,
    // in the words the phone uses, instead of a line that silently vanished
    // (or, before this, one that kept claiming a card was waiting).
    dom.models.append(el("p", "banner model-ask-ended", state.modelAskEnded));
  }

  if (state.download) dom.models.append(downloadBanner(state.download));

  dom.models.append(installForm());

  // "Check for new models" (2026-10-28, the owner's ask): the candidates, the
  // benchmark measured here, and the preset changes to approve or argue with.
  dom.models.append(advisorPanel());
  // Lane 3's "what this PC should run" panel (Wave-9 Lane 2b, 2026-11-07),
  // beside the model advisor through that ONE render seam. It rides the same
  // GET /api/models/recommendations read as an OPTIONAL `recommender` key; a
  // PC without the module simply draws no section here.
  const recPanel = advisorRecommenderPanel();
  if (recPanel) dom.models.append(advisorRecommenderSection(recPanel));

  const comp = state.data.compute || {};
  const compPlan = comp.plan && typeof comp.plan === "object" ? comp.plan : comp;
  const devices = Array.isArray(compPlan.devices) ? compPlan.devices : [];
  const firstMb = Number(devices[0]?.total_mb ?? compPlan.total_mb ?? comp.total_mb ?? 0);
  if (firstMb >= 15360 && firstMb <= 35000) {
    dom.models.append(
      el("p", "note model-preset-suggestion", "Your card can hold the 14B at 32K — try the Smartest preset in Settings > Hardware and models.")
    );
  }
}

/** A download's line, and "Continue" after it stopped (a new approval card). */
function downloadBanner(line) {
  const wrap = el("div", "model-download");
  // The orb fills with the line's own percentage (status-art.js).
  const pct = /(\d+)%/.exec(line.text);
  if (/^Downloading /.test(line.text)) {
    const art = statusArt("fill", { size: 24 });
    setFill(art, pct ? Number(pct[1]) / 100 : null);
    wrap.append(art);
  }
  wrap.append(el("p", "banner model-download-line", line.text));
  if (line.canContinue) {
    const go = button("Continue", () => modelAction("install", line.ref), {
      title: `Ask to carry on downloading. You approve it ${APPROVE_WHERE}.`,
      live: true,
    });
    go.id = "model-download-continue";
    wrap.append(go);
  }
  return wrap;
}

/**
 * "Install a model": the name typed by hand, the way it would be given to
 * Ollama (`ollama pull <name>`). No catalogue, no list of what could be
 * installed - the same shape the phone has (BrainScreen.kt ModelsPlate) and
 * the owner's 2026-09-20 rule. Posting it only raises an approval card
 * (tier `ask`); nothing downloads until that is approved.
 */
function installForm() {
  const wrap = el("div", "model-install");
  wrap.append(
    el(
      "p",
      "model-speed",
      "Install a model this computer does not have yet. Type its name the way you " +
        "would give it to Ollama, for example llama3.1:8b. This only asks: nothing " +
        `downloads until you approve its card ${APPROVE_WHERE}.`
    )
  );
  const line = el("div", "row-actions");
  const input = el("input", "field");
  input.id = "model-install-ref";
  input.type = "text";
  input.placeholder = "model:tag";
  input.spellcheck = false;
  input.autocomplete = "off";
  input.setAttribute("aria-label", "Model to install");
  const go = button(
    "Install",
    async () => {
      const ref = input.value.trim();
      if (!ref) {
        toast("Type the model's name first, for example llama3.1:8b.", "bad");
        return;
      }
      await modelAction("install", ref);
    },
    { title: `Ask to install this model. You approve it ${APPROVE_WHERE}.`, live: true }
  );
  go.id = "model-install";
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") go.click();
  });
  line.append(input, go);
  wrap.append(line);
  return wrap;
}

/**
 * The model advisor's own state, for this window's lifetime only.
 *
 * NOTHING HERE IS WRITTEN TO DISK, on purpose. A check's answer is a list of
 * models that fitted the graphics cards at one moment, and a benchmark is a
 * measurement of this PC on one day; painting either as current after a restart
 * would be the same mistake `models-cache.js` exists to prevent for the model
 * list. The PC's own `checked_at` is what dates the answer, and it is shown.
 */
const advisor = {
  /** idle | looking | done | failed - only the check has a "looking" state. */
  phase: "idle",
  /** The last answer shown, and which question produced it. */
  payload: null,
  source: "", // "check" | "recommend" | "opinion" | "read"
  /** When THIS window received a POST answer (the PC may not date it). */
  at: 0,
  /** The PC's own words for the last failure - never replaced with a generic. */
  error: "",
  /** ref -> the PC's benchmark answer, and the ref being measured right now. */
  benchmarks: {},
  benchmarking: "",
  /** The opinion last sent, and whether the shown advice came back from one. */
  opinion: "",
  revised: false,
  /** What is in the "Tell Atlas what you think" box, kept across re-renders. */
  opinionDraft: "",
  /** A preset apply asked for and waiting on the PC's card; and any refusal. */
  presetAsk: null,
  presetError: "",
  /** The explicit "ask for preset recommendations" action (no card, no apply). */
  recommend: { phase: "idle", error: "" },
  /** The owner's model filter bar (Q4, 2026-11-07). Session-only: a filter is a
   *  way of looking at this answer, not a setting the PC owns. */
  filters: Advisor.freshFilters(),
  /** Whether the filter row is unfolded (owner, 2026-11-08: the long row ran
   *  off the right edge, so it can be folded away). Session-only, like the
   *  filters themselves. */
  filtersOpen: true,
};

/** The one bridge call, with the action's own wait and the right late sentence. */
async function advisorAsk(action, options = {}) {
  if (!IS_TAURI) return { ok: false, why: "No desktop backend — this is a browser preview." };
  try {
    const answer = await call(
      Advisor.ADVISOR_COMMAND,
      Advisor.advisorArgs(action, options),
      action === Advisor.ACTION_BENCHMARK || action === Advisor.ACTION_OPINION ? "action" : "read",
      Advisor.BUDGETS_MS[action]
    );
    return { ok: true, answer };
  } catch (error) {
    return { ok: false, why: advisorFailure(error, action) };
  }
}

/**
 * The PC's own failure, except for the budget module's two generic sentences:
 * they are written for Settings ("this part of Settings may be out of date"), and
 * a benchmark that timed out needs a different, more careful sentence - the
 * measurement may still be running on the PC, and pressing again too soon would
 * measure it twice.
 */
function advisorFailure(error, action) {
  const message = typeof error === "string" ? error : (error && error.message) || "";
  if (message === LATE_READ || message === LATE_ACTION) {
    if (action === Advisor.ACTION_BENCHMARK) {
      return "Atlas has not answered yet. The benchmark may still be running on the PC — " +
        "look again in a minute before measuring it twice.";
    }
    if (action === Advisor.ACTION_OPINION) {
      return "Atlas has not answered yet, so whether it read your note is not known. " +
        "Try again in a moment.";
    }
    return "Atlas has not answered yet. Nothing has changed — try again in a moment.";
  }
  return Advisor.advisorFailureWords(error);
}

/** The answer the panel should draw: a fresh POST first, else the PC's last read. */
function advisorAnswer() {
  if (advisor.payload) return { payload: advisor.payload, source: advisor.source };
  const live = sectionState("model_recommendations");
  const body = state.data.model_recommendations;
  if (body && body.available !== false) return { payload: body, source: "read", live };
  return null;
}

/** "Checked …" for the panel: this window's own moment, or the PC's own stamp. */
function advisorCheckedLine(payload, source) {
  // A POST answer we just received can be dated by us, because we watched it
  // arrive; a stored read can only be dated by the PC's own `checked_at`.
  const own = source === "read" ? 0 : advisor.at;
  const words = Advisor.checkedWords((payload && payload.checked_at) || 0)
    || (own ? Advisor.checkedWords(own) : "");
  return words;
}

/** Is the model really installed, and can this window read the list right now? */
function installedNow() {
  const live = sectionState("models");
  const body = state.data.models;
  if (live.kind !== "data" || !body || body.available === false) {
    return { known: false, refs: new Set() };
  }
  return { known: true, refs: Advisor.installedRefs(body) };
}

/** Why a benchmark button cannot be pressed for `ref`, or "" when it can. */
function benchmarkWhyNot(ref) {
  const installed = installedNow();
  if (!installed.known) {
    return "Atlas cannot say which models are installed right now, so there is nothing it could measure.";
  }
  if (!Advisor.isInstalled(ref, installed.refs)) return Advisor.NOT_INSTALLED;
  return "";
}

/** The PC's own benchmark sentence for `ref`, once it has answered. */
function measuredLine(ref) {
  const result = advisor.benchmarks[Advisor.bareRef(ref)] || advisor.benchmarks[ref];
  return Advisor.benchmarkLine(result);
}

/**
 * Has ANYTHING on screen been measured on this PC - either in the PC's own
 * benchmark index, or by a benchmark this window just ran? The note under the
 * list must never say "nothing here has been measured" while a row above it
 * carries the measured label.
 */
function anyMeasuredNow(payload) {
  if (Advisor.anyMeasured(payload)) return true;
  return Object.values(advisor.benchmarks).some((row) => Advisor.benchmarkWords(row).measured);
}

/** The check itself: one POST, then the answer (or the PC's refusal) on screen. */
async function checkForModels() {
  if (advisor.phase === "looking") return;
  advisor.phase = "looking";
  advisor.error = "";
  renderModels();
  announce("Looking through the public model libraries.");
  const out = await advisorAsk(Advisor.ACTION_CHECK);
  advisor.at = Date.now();
  if (!out.ok) {
    advisor.phase = "failed";
    advisor.error = out.why;
    announce(out.why, "assertive");
  } else if (!Advisor.looksLikeAnswer(out.answer)) {
    advisor.phase = "failed";
    advisor.error = Advisor.UNREADABLE;
    announce(Advisor.UNREADABLE, "assertive");
  } else {
    advisor.phase = "done";
    advisor.payload = out.answer;
    advisor.source = "check";
    advisor.revised = false;
    advisor.presetAsk = null;
    advisor.presetError = "";
    const count = Advisor.candidateRows(out.answer).length;
    announce(count ? `Found ${count} model${count === 1 ? "" : "s"}.` : Advisor.NO_CANDIDATES);
  }
  if (state.view === "faculties") renderModels();
}

/** Ask again for preset changes only (no card, no apply, no download). */
async function askPresetRecommendations() {
  if (advisor.recommend.phase === "thinking") return;
  advisor.recommend = { phase: "thinking", error: "" };
  renderModels();
  const out = await advisorAsk(Advisor.ACTION_RECOMMEND);
  if (!out.ok) {
    advisor.recommend = { phase: "failed", error: out.why };
  } else if (!Advisor.looksLikeAnswer(out.answer)) {
    advisor.recommend = { phase: "failed", error: Advisor.UNREADABLE };
  } else {
    advisor.recommend = { phase: "idle", error: "" };
    advisor.payload = out.answer;
    advisor.source = "recommend";
    advisor.at = Date.now();
    advisor.revised = false;
    advisor.presetAsk = null;
    advisor.presetError = "";
  }
  if (state.view === "faculties") renderModels();
}

/** Send the owner's own note and show the advice that comes back. */
async function sendOpinion() {
  const problem = Advisor.opinionProblem(advisor.opinionDraft);
  if (problem) {
    toast(problem, "bad");
    return;
  }
  if (advisor.recommend.phase === "thinking") return;
  const words = advisor.opinionDraft.trim();
  advisor.recommend = { phase: "thinking", error: "" };
  renderModels();
  const out = await advisorAsk(Advisor.ACTION_OPINION, { text: words });
  if (!out.ok) {
    advisor.recommend = { phase: "failed", error: out.why };
    announce(out.why, "assertive");
  } else if (!Advisor.looksLikeAnswer(out.answer)) {
    advisor.recommend = { phase: "failed", error: Advisor.UNREADABLE };
  } else {
    advisor.recommend = { phase: "idle", error: "" };
    advisor.payload = out.answer;
    advisor.source = "opinion";
    advisor.at = Date.now();
    advisor.opinion = words;
    advisor.revised = true;
    advisor.presetAsk = null;
    advisor.presetError = "";
    announce("Atlas revised its recommendation. Nothing has changed yet.");
  }
  if (state.view === "faculties") renderModels();
}

/**
 * "Approve changes": the EXISTING carded preset apply (`apply_focus_preset` ->
 * `POST /api/work/apply`). It approves nothing itself - the PC raises its own
 * switch_model card, and the recommendation stays a recommendation until that
 * card is answered. Nothing here marks a preset as applied.
 */
async function approvePresetChanges(preset) {
  if (!IS_TAURI) {
    toast("No desktop backend — this is a browser preview.", "bad");
    return;
  }
  advisor.presetError = "";
  try {
    const answer = await applyPreset(preset);
    advisor.presetAsk = { preset, answer };
    announce(`Waiting for your approval to apply the ${preset} preset.`);
  } catch (error) {
    advisor.presetAsk = null;
    advisor.presetError = advisorFailure(error, "apply");
    announce(advisor.presetError, "assertive");
  }
  if (state.view === "faculties") renderModels();
}

/** "Benchmark on this PC" for one installed model. Nothing is downloaded. */
async function benchmarkModel(ref) {
  const whyNot = benchmarkWhyNot(ref);
  if (whyNot) {
    toast(whyNot, "bad");
    return;
  }
  const key = Advisor.bareRef(ref);
  if (advisor.benchmarking) return;
  advisor.benchmarking = key;
  renderModels();
  const out = await advisorAsk(Advisor.ACTION_BENCHMARK, { ref });
  advisor.benchmarking = "";
  advisor.benchmarks[key] = out.ok
    ? out.answer
    : { available: false, why: out.why };
  const line = Advisor.benchmarkLine(advisor.benchmarks[key]);
  announce(line || (advisor.benchmarks[key] && advisor.benchmarks[key].why) || "The benchmark did not answer.");
  if (state.view === "faculties") renderModels();
}

/** One candidate row: what the PC said about it, and the one action it allows. */
function advisorCandidateRow(candidate) {
  const item = el("div", "row-item advisor-candidate");
  const tag = el("span", "row-tag", candidate.fitLabel);
  if (candidate.fitState) tag.dataset.state = candidate.fitState;
  item.append(tag);

  const main = el("div", "row-main");
  main.append(el("span", "row-title", candidate.name));
  for (const line of Advisor.candidateMeta(candidate)) main.append(el("span", "row-meta", line));
  const installed = installedNow();
  const isHere = installed.known && Advisor.isInstalled(candidate.ref, installed.refs);
  if (isHere) main.append(el("span", "row-meta", "Already installed on this PC."));
  const measured = measuredLine(candidate.ref);
  if (measured) main.append(el("span", "row-meta model-advisor-measured", measured));
  if (advisor.benchmarking && advisor.benchmarking === Advisor.bareRef(candidate.ref)) {
    main.append(el("span", "row-meta model-advisor-measured", "Measuring on this PC…"));
  } else if (!measured) {
    // A benchmark the PC answered but could not do: its OWN reason, on the row
    // whose button was pressed. Never silence, and never the measured label.
    const answer = advisor.benchmarks[Advisor.bareRef(candidate.ref)];
    const why = answer ? Advisor.benchmarkWords(answer).why : "";
    if (why) main.append(el("span", "row-meta", why));
  }
  if (!installed.known) {
    main.append(
      el(
        "span",
        "row-meta",
        "Atlas cannot tell whether this is already installed right now, so Download is the only thing it can offer."
      )
    );
  }
  if (candidate.sourceUrl) {
    // A plain sentence, never a link: this window has no permission to open an
    // address, and a stray link in a webview could navigate the window away.
    // The provider words come from the row (or its host), so a row linking to
    // ollama.com can never be labelled Hugging Face - the 2026-10-28 field
    // test found exactly that mismatch.
    main.append(
      el("span", "row-meta", `On ${Advisor.providerWords(candidate)}: ${candidate.sourceUrl}`)
    );
  }
  item.append(main);

  const actions = el("div", "row-actions");
  if (isHere) {
    const whyNot = benchmarkWhyNot(candidate.ref);
    if (whyNot) {
      // Said rather than a greyed-out button, the same way a model that cannot
      // chat loses its "Use" and gets a line instead (see renderModels above).
      main.append(el("span", "row-meta", whyNot));
    } else {
      actions.append(
        button(
          advisor.benchmarking === Advisor.bareRef(candidate.ref) ? "Measuring…" : "Benchmark on this PC",
          () => benchmarkModel(candidate.ref),
          {
            title: "Loads this model on the PC and measures it. Nothing is downloaded or changed.",
            live: true,
          }
        )
      );
    }
  } else if (Advisor.mayDownload(candidate)) {
    actions.append(
      button("Download", () => modelAction("install", candidate.ref), {
        title: `Ask to install this model. You approve it ${APPROVE_WHERE} — nothing downloads until you do.`,
        live: true,
      })
    );
  } else {
    // THE OWNER'S COMPLAINT, fixed (Q4, 2026-11-07): a model that cannot run
    // here is never offered for download. It is shown view-only, with the
    // PC's own numbers for why, and the Download control is visibly disabled.
    main.append(
      el("span", "row-meta model-advisor-viewonly",
         "View-only: it does not fit this PC, so no download is offered.")
    );
    main.append(el("span", "row-meta model-advisor-fit-why", Advisor.nonFittingWhy(candidate)));
    const denied = button("Download", () => {}, {
      title: "This model does not fit this PC, so it cannot be downloaded here. It is shown so you can check the fit - never offered as a suggestion.",
    });
    denied.disabled = true;
    denied.id = `advisor-download-disabled-${Advisor.bareRef(candidate.ref).replace(/[^a-z0-9]+/gi, "-")}`;
    actions.append(denied);
  }
  item.append(actions);
  return item;
}

/* ── The model filter bar (owner's Q4 ruling, 2026-11-07) ─────────────────── */

/** One labelled select for the filter bar. */
function advisorFilterSelect(id, label, options, value, onChange) {
  const select = el("select", "field advisor-filter");
  select.id = id;
  select.setAttribute("aria-label", label);
  for (const option of options) {
    const node = el("option", "", option.label);
    node.value = option.value;
    if (String(option.value) === String(value)) node.selected = true;
    select.append(node);
  }
  select.addEventListener("change", () => onChange(select.value));
  const box = el("label", "advisor-filter-field", label);
  box.setAttribute("for", id);
  box.append(select);
  return box;
}

/** One labelled text/number box for the filter bar. */
function advisorFilterNumber(id, label, value, onChange, placeholder) {
  const input = el("input", "field advisor-filter");
  input.id = id;
  input.type = "number";
  input.min = "0";
  input.step = "1";
  input.value = value ? String(value) : "";
  input.placeholder = placeholder;
  input.setAttribute("aria-label", label);
  input.addEventListener("change", () => onChange(Number(input.value) || 0));
  const box = el("label", "advisor-filter-field", label);
  box.setAttribute("for", id);
  box.append(input);
  return box;
}

/** One capability-tag checkbox. */
function advisorFilterTag(tag) {
  const input = el("input", "advisor-filter-tag");
  input.id = `advisor-filter-tag-${tag}`;
  input.type = "checkbox";
  input.checked = advisor.filters.capabilities.includes(tag);
  input.addEventListener("change", () => {
    const tags = new Set(advisor.filters.capabilities);
    if (input.checked) tags.add(tag);
    else tags.delete(tag);
    advisor.filters.capabilities = [...tags];
    renderModels();
  });
  const box = el("label", "advisor-filter-tag-box");
  box.setAttribute("for", input.id);
  box.append(input, el("span", "", tag));
  return box;
}

/**
 * The full filter bar the owner chose (Q4, 2026-11-07): hardware fit, size cap,
 * quantization, context, licence, capability tags, parameter range, source and
 * sort. Every control writes `advisor.filters` and redraws; nothing here reads
 * the network or changes a model. The summary under it is `filterWords`, which
 * counts what is hidden - so "non-fitting hidden by default" is said on screen,
 * not left to be inferred from a shorter list.
 */
function advisorFilterBar(allRows, benchmarked) {
  const wrap = el("div", "model-filters");
  wrap.id = "advisor-filters";
  const bar = el("div", "row-actions model-filter-controls");
  const options = Advisor.filterOptions(allRows);
  const onFit = (value) => {
    advisor.filters.fit = value;
    renderModels();
    announce(Advisor.filterWords(advisor.filters, allRows,
      Advisor.filterCandidates(allRows, advisor.filters, benchmarked)));
  };
  bar.append(advisorFilterSelect(
    "advisor-filter-fit", "Hardware fit",
    Advisor.FIT_MODES.map((mode) => ({ value: mode.id, label: mode.label })),
    advisor.filters.fit, onFit));
  bar.append(advisorFilterNumber(
    "advisor-filter-size", "Size cap (GB)", advisor.filters.sizeCap,
    (value) => { advisor.filters.sizeCap = Math.max(0, value); renderModels(); },
    "any"));
  bar.append(advisorFilterSelect(
    "advisor-filter-quant", "Quantization",
    [{ value: "", label: "Any quantization" }]
      .concat(options.quants.map((q) => ({ value: q, label: q }))),
    advisor.filters.quant, (value) => { advisor.filters.quant = value; renderModels(); }));
  bar.append(advisorFilterSelect(
    "advisor-filter-context", "Context window",
    Advisor.CONTEXT_OPTIONS.map((option) => ({ value: option.value, label: option.label })),
    advisor.filters.contextMin,
    (value) => { advisor.filters.contextMin = Number(value) || 0; renderModels(); }));
  bar.append(advisorFilterSelect(
    "advisor-filter-licence", "Licence",
    [{ value: "", label: "Any licence" }]
      .concat(options.licences.map((licence) => ({ value: licence, label: licence }))),
    advisor.filters.licence, (value) => { advisor.filters.licence = value; renderModels(); }));
  bar.append(advisorFilterSelect(
    "advisor-filter-params", "Parameters",
    [{ value: "", label: "Any size" }]
      .concat(Advisor.PARAM_RANGES.map((range) => ({ value: range.id, label: range.label }))),
    advisor.filters.params, (value) => { advisor.filters.params = value; renderModels(); }));
  bar.append(advisorFilterSelect(
    "advisor-filter-source", "Source",
    [{ value: "", label: "Any source" }]
      .concat(options.sources.map((source) => ({ value: source, label: source }))),
    advisor.filters.source, (value) => { advisor.filters.source = value; renderModels(); }));
  bar.append(advisorFilterSelect(
    "advisor-filter-sort", "Sort",
    Advisor.SORT_MODES.map((mode) => ({ value: mode.id, label: mode.label })),
    advisor.filters.sort, (value) => { advisor.filters.sort = value; renderModels(); }));
  const tags = el("div", "row-actions advisor-filter-tags");
  tags.append(el("span", "advisor-filter-label", "Capabilities"));
  for (const tag of Advisor.CAPABILITY_TAGS) tags.append(advisorFilterTag(tag));

  const foot = el("div", "row-actions advisor-filter-foot");
  const clear = button("Clear filters", () => {
    advisor.filters = Advisor.freshFilters();
    renderModels();
    announce("Filters cleared. Showing every model that fits this PC.");
  }, { title: "Back to the default view: every newer model that fits this PC." });
  clear.id = "advisor-filter-clear";
  if (Advisor.activeFilterCount(advisor.filters) > 0) foot.append(clear);
  const summary = el("p", "note model-filters-summary",
    Advisor.filterWords(advisor.filters, allRows,
      Advisor.filterCandidates(allRows, advisor.filters, benchmarked)));
  summary.id = "advisor-filter-summary";
  foot.append(summary);

  // The owner asked on 2026-11-08 for this long row to be hideable, and for
  // the controls to wrap instead of running off the right edge. A disclosure
  // is the smallest honest shape: every control stays, and one press folds
  // the row away. Folded or not, the filters keep working and the summary
  // line inside still says how many models are hidden.
  const fold = el("details", "model-filters-fold");
  fold.id = "advisor-filters-fold";
  fold.open = advisor.filtersOpen !== false;
  const title = el("summary", "model-filters-fold-title");
  title.id = "advisor-filters-fold-title";
  const paintTitle = () => {
    title.textContent = fold.open ? "Hide filters" : "Filters";
  };
  fold.addEventListener("toggle", () => {
    advisor.filtersOpen = fold.open;
    paintTitle();
  });
  fold.append(title);
  const body = el("div", "model-filters-body");
  body.append(bar, tags, foot);
  fold.append(body);
  wrap.append(fold);
  paintTitle();
  return wrap;
}

/** One recommended preset, its rows' changes, its evidence, and Approve. */
function advisorPresetBlock(recommendation) {
  const block = el("div", "advisor-preset");
  block.append(el("p", "advisor-preset-name", `Preset: ${recommendation.preset}`));
  if (recommendation.changes.length) {
    const list = el("ul", "advisor-changes");
    for (const change of recommendation.changes) {
      const line = el("li", "");
      line.append(el("span", "advisor-change", Advisor.changeWords(change)));
      if (change.why) line.append(el("span", "advisor-change-why", change.why));
      list.append(line);
    }
    block.append(list);
  } else {
    block.append(el("p", "note", "The PC gave no row-by-row change for this preset."));
  }
  if (recommendation.evidence) {
    block.append(el("p", "note advisor-evidence", `Evidence: ${recommendation.evidence}`));
  }
  block.append(
    button(`Approve changes to ${recommendation.preset}`, () => approvePresetChanges(recommendation.preset), {
      title: `Asks the PC to apply this preset on its usual approval card. Nothing changes until you approve that card.`,
      live: true,
    })
  );
  return block;
}

/**
 * The advisor panel: the one button, the candidates, and the preset advice with
 * its two doors (approve on the PC's card, or say what you think and see the
 * advice change). Every state says something - never silence.
 */
function advisorPanel() {
  const wrap = el("section", "model-advisor");
  wrap.id = "model-advisor";
  const title = el("h3", "model-advisor-title", "Newer models");
  title.id = "model-advisor-title";
  wrap.append(title);
  wrap.append(
    el(
      "p",
      "model-advisor-lede",
      "Ask Atlas to look through the public model libraries (Hugging Face and " +
        "Ollama's library) for newer local models that fit this computer's " +
        "graphics cards. It is a suggestion, not an upgrade: a model is only " +
        "better here once it has been measured here."
    )
  );

  const actions = el("div", "row-actions");
  const check = button("Check for new models", checkForModels, {
    title: "Asks your PC to look through the public model libraries (Hugging Face and Ollama's library) for newer models that fit its graphics cards. Nothing downloads.",
  });
  check.id = "model-check";
  if (advisor.phase === "looking") {
    check.disabled = true;
    check.textContent = "Looking…";
  }
  actions.append(check);
  wrap.append(actions);

  if (advisor.phase === "looking") {
    const status = el(
      "p",
      "model-advisor-status",
      "Looking through the public model libraries. This can take a moment, and nothing is downloading."
    );
    status.setAttribute("role", "status");
    wrap.append(status);
    // The box that will hold the answer keeps its place, so the panel does not
    // jump when the answer lands.
    wrap.append(el("p", "note", "Waiting for your PC's answer…"));
    return wrap;
  }

  if (advisor.phase === "failed") {
    wrap.append(el("p", "banner model-advisor-failed", advisor.error));
    return wrap;
  }

  // The last stored answer, for a window that has not pressed the button yet.
  const answer = advisorAnswer();
  const stored = sectionState("model_recommendations");
  if (!answer) {
    if (stored.kind === "reading") {
      wrap.append(el("p", "note", "Reading what the PC last worked out…"));
    } else if (stored.kind === "absent") {
      wrap.append(el("p", "banner model-advisor-missing", Advisor.MISSING_MODULE));
    } else if (stored.kind === "failed") {
      wrap.append(el("p", "banner model-advisor-failed", `Could not read this: ${stored.why || "no reason given"}`));
    } else {
      wrap.append(el("p", "note", Advisor.NOT_CHECKED_YET));
    }
    return wrap;
  }

  const payload = answer.payload;
  if (stored.kind === "stale" && answer.source === "read") {
    // The read failed and this is the last one that worked. It carries the PC's
    // own checked_at, so it is shown dated rather than painted as live.
    wrap.append(
      el(
        "p",
        "banner models-offline",
        `Atlas isn't answering right now, so this is the last answer it gave: ${stored.why || "the read failed"}.`
      )
    );
  }

  const checked = advisorCheckedLine(payload, answer.source);
  wrap.append(
    el(
      "p",
      "note model-advisor-when",
      checked
        ? `${checked}.`
        : "The PC did not say when it checked, so this may be from an earlier run."
    )
  );

  const gpus = Advisor.gpuWords(payload.gpus);
  if (gpus.length) {
    wrap.append(el("p", "note", `Graphics cards it measured against: ${gpus.join(", ")}.`));
  }

  const candidates = Advisor.candidateRows(payload);
  // THE OWNER'S DEFAULT VIEW (Q4, 2026-11-07): only the models that fit this
  // PC. `candidates` stays the whole answer, so the summary can say how many
  // were hidden as non-fitting rather than silently shortening the list.
  const shown = Advisor.filterCandidates(candidates, advisor.filters, payload.benchmarked);
  // Rows the PC could not judge are explained, not silently dropped: the count
  // is the PC's own, and it says the public listing gave no download size.
  const notJudged = Advisor.notJudgedNote(payload);
  // A real check is the only thing that may say "found nothing": an answer with
  // no `checked_at` has simply never been checked, and NO_CANDIDATES would be a
  // claim about a lookup nobody ran.
  const everChecked = Boolean((payload && payload.checked_at) || (answer.source !== "read" && advisor.at));
  if (candidates.length) {
    wrap.append(advisorFilterBar(candidates, payload.benchmarked));
    if (shown.length) {
      const list = el("div", "rows");
      for (const candidate of shown) list.append(advisorCandidateRow(candidate));
      wrap.append(list);
    } else {
      const empty = el("p", "note advisor-filter-empty",
        "No newer model matches these filters. Clear a filter to see the rest.");
      empty.id = "advisor-filter-empty";
      wrap.append(empty);
    }
    wrap.append(el("p", "note", anyMeasuredNow(payload) ? Advisor.MEASURED_SOMEWHERE : Advisor.NOT_MEASURED));
    wrap.append(el("p", "note", Advisor.NO_HASH));
    wrap.append(el("p", "note", Advisor.DOWNLOAD_IS_CARDED));
    if (notJudged) wrap.append(el("p", "note model-advisor-not-judged", notJudged));
  } else if (everChecked) {
    wrap.append(el("p", "note", Advisor.NO_CANDIDATES));
    if (notJudged) wrap.append(el("p", "note model-advisor-not-judged", notJudged));
  } else {
    wrap.append(el("p", "note", Advisor.NOT_CHECKED_YET));
  }

  wrap.append(advisorPresetPanel(payload, everChecked));
  return wrap;
}

/** The preset recommendation: the changes, their evidence, Approve, and the box. */
function advisorPresetPanel(payload, everChecked) {
  const wrap = el("section", "model-advisor-presets");
  const heading = el("h4", "", "Preset recommendation");
  wrap.append(heading);

  const rows = Advisor.recommendationRows(payload);
  if (advisor.revised && advisor.opinion) {
    wrap.append(
      el("p", "note advisor-revised", `Revised from what you said: “${advisor.opinion}”`)
    );
  }
  if (advisor.recommend.phase === "thinking") {
    const status = el("p", "model-advisor-status", "Asking the PC, with your note…");
    status.setAttribute("role", "status");
    wrap.append(status);
  }
  if (advisor.recommend.phase === "failed") {
    wrap.append(el("p", "banner model-advisor-failed", advisor.recommend.error));
  }

  if (rows.length) {
    for (const recommendation of rows) wrap.append(advisorPresetBlock(recommendation));
    wrap.append(
      el(
        "p",
        "note",
        "Approve changes asks the PC to apply that preset on its usual approval card. " +
          "Nothing changes until you approve the card."
      )
    );
  } else if (everChecked) {
    wrap.append(el("p", "note", "The PC has no preset change to suggest from this answer."));
    const again = button("Ask for preset recommendations", askPresetRecommendations, {
      title: "Asks the PC what it would change in its presets. It changes nothing and raises no card.",
    });
    again.id = "model-recommend";
    if (advisor.recommend.phase === "thinking") again.disabled = true;
    const box = el("div", "row-actions");
    box.append(again);
    wrap.append(box);
  } else {
    wrap.append(
      el("p", "note", "Preset changes appear here after a check, worked out from this PC's graphics cards.")
    );
  }

  if (advisor.presetAsk) {
    wrap.append(
      el(
        "p",
        "banner model-ask",
        `Waiting for your approval: applying the ${advisor.presetAsk.preset} preset. ` +
          `Approve it ${APPROVE_WHERE} — nothing changes until you do.`
      )
    );
  }
  if (advisor.presetError) {
    wrap.append(el("p", "banner model-advisor-failed", advisor.presetError));
  }

  // The opinion box. Its draft lives in `advisor` so a re-render (a benchmark,
  // a refusal, the answer itself) cannot silently eat what the owner typed.
  const label = el("label", "advisor-opinion-label", "Tell Atlas what you think");
  label.setAttribute("for", "model-opinion-text");
  wrap.append(label);
  const box = el("textarea", "field advisor-opinion");
  box.id = "model-opinion-text";
  box.rows = 3;
  box.value = advisor.opinionDraft;
  box.placeholder = "For example: keep voice on the fast card, and let chat use the bigger one";
  box.setAttribute("aria-label", "Tell Atlas what you think about the preset recommendation");
  box.addEventListener("input", () => {
    advisor.opinionDraft = box.value;
  });
  wrap.append(box);
  const opinionActions = el("div", "row-actions");
  const tell = button(
    "Tell Atlas what you think",
    sendOpinion,
    {
      title:
        "Sends your note to the PC, which may revise its recommendation. Nothing is applied and no card is raised.",
    }
  );
  tell.id = "model-opinion";
  if (advisor.recommend.phase === "thinking") tell.disabled = true;
  opinionActions.append(tell);
  wrap.append(opinionActions);
  wrap.append(
    el("p", "note", "Atlas reads your note and revises its suggestion. You still approve it afterwards.")
  );
  return wrap;
}

/**
 * The `speed` block of /api/models, in the same three pieces the phone shows
 * (ApiModels.kt ModelSpeed.from, ported line for line). Numbers only - the
 * block carries no conversation text.
 */
function modelSpeed(speed, current) {
  const out = { line: "", slowdown: "", lastSwitch: "", lastAnswer: "" };
  if (!speed || typeof speed !== "object" || speed.available === false) return out;
  const num = (v) => (typeof v === "number" && Number.isFinite(v) && v >= 0 ? v : null);
  const text = (v) => (typeof v === "string" && v.trim() ? v : "");
  const byModel = speed.by_model && typeof speed.by_model === "object" ? speed.by_model : {};
  const bare = (name) => String(name || "").replace(/:latest$/, "");
  const key = current && (byModel[current] ? current
    : Object.keys(byModel).find((k) => bare(k) === bare(current)));
  const mine = key ? byModel[key] : null;
  if (mine && typeof mine === "object") {
    const parts = [];
    const wps = num(mine.median_words_per_s);
    const firstMs = num(mine.median_first_word_ms);
    if (wps !== null) parts.push(`about ${Math.round(wps)} words a second`);
    if (firstMs !== null) {
      const tenths = Math.round(firstMs / 100);
      parts.push(`first word after ${Math.floor(tenths / 10)}.${tenths % 10} s`);
    }
    // Milestone 7: the share of the conversation Ollama already had read
    // from the last question and did not read again (its prompt cache;
    // jarvis_speed.reused_percent). Missing on older rows and older Ollamas.
    const reused = num(mine.median_reused_percent);
    if (reused !== null) {
      parts.push(`${Math.round(Math.min(100, reused))}% of the conversation reused, not read again`);
    }
    if (parts.length) {
      const n = num(mine.answers);
      const over = n ? ` (middle of the last ${Math.round(n)} answers)` : "";
      out.line = `Recent answers: ${parts.join(", ")}${over}.`;
    }
  }
  out.lastAnswer = text(speed.last_answer_note);
  if (speed.slowdown && speed.slowdown.slower === true) out.slowdown = text(speed.note);
  if (speed.last_switch && typeof speed.last_switch === "object") {
    out.lastSwitch = text(speed.last_switch_note);
  }
  return out;
}

/** "How Atlas is doing" (voice-stats.js): the button under the speed lines,
 *  and the page it opens. The page is kept between redraws of the models. */
const voiceStats = { open: false, box: null };

function voiceStatsBlock() {
  const block = el("div");
  const toggle = button(voiceStats.open ? "Close: How Atlas is doing" : "How Atlas is doing", async () => {
    voiceStats.open = !voiceStats.open;
    renderModels();
    if (voiceStats.open) await loadVoiceStats();
  });
  block.append(toggle);
  voiceStats.box = voiceStats.box || el("div", "stats-page");
  if (voiceStats.open) block.append(voiceStats.box);
  return block;
}

async function loadVoiceStats() {
  const box = voiceStats.box;
  const draw = (view) =>
    renderStats(box, view, {
      el,
      button,
      onRecording: async (enabled) => {
        try {
          const done = await invoke("set_voice_stats_recording", { enabled });
          toast((done && done.message) || (enabled ? "Waiting for your approval." : "Usage history is off."));
        } catch (error) {
          toast(String(error));
        }
        await loadVoiceStats();
      },
      onDelete: async () => {
        try {
          const done = await invoke("delete_voice_stats");
          toast((done && done.said) || "The timing history is deleted.");
        } catch (error) {
          toast(String(error));
        }
        await loadVoiceStats();
      },
    });
  box.replaceChildren(el("p", "empty", "Reading…"));
  try {
    draw(await invoke("get_voice_stats"));
  } catch (error) {
    draw({ available: false, why: String(error) });
  }
}

/**
 * How long a model request whose card has left the queue waits for the
 * `model` event an approval brings, before saying it was not approved. An
 * approval on the phone reaches this window only as the card disappearing,
 * a moment before the `model` event - so "gone" alone is not "denied".
 */
const MODEL_ASK_GRACE_MS = 3000;

/** The card raised by the ask, found by difference like the phone's
 *  `noteModelRequest`: the one waiting now that was not waiting before.
 *  Anything other than exactly one new card is `null` - the line then lasts
 *  until the next `model` event, as it always did. */
async function findNewCard(waitingBefore) {
  try {
    const payload = await invoke("get_pending_approvals");
    const items = Array.isArray(payload && payload.items) ? payload.items : [];
    const fresh = items
      .map((row) => (row && row.id !== undefined && row.id !== null ? String(row.id) : ""))
      .filter((id) => id && !waitingBefore.has(id));
    return fresh.length === 1 ? fresh[0] : null;
  } catch (error) {
    return null;
  }
}

/** The model line's words once its card is no longer waiting. */
function modelAskEndedWords(ask, outcome) {
  const what = ask.action === "install" ? `installing ${ask.ref}` : `switching to ${ask.ref}`;
  if (outcome === "denied") {
    return `You denied ${what}. Nothing changed.`;
  }
  return `The request for ${what} is no longer waiting: it was denied or ran out of time. Nothing changed.`;
}

/** Its card left the queue: settle the "Waiting for your approval" line. */
function modelCardGone(ask) {
  if (state.modelAsk !== ask || ask.gone) return;
  ask.gone = true;
  if (ask.decided === "denied") {
    state.modelAsk = null;
    state.modelAskEnded = modelAskEndedWords(ask, "denied");
    if (state.view === "faculties") renderModels();
    return;
  }
  // Approved here, or decided elsewhere, or expired: an approval brings a
  // `model` event, which clears the line on its own. Only when none comes
  // is it said that the request was not approved.
  setTimeout(() => {
    if (state.modelAsk !== ask) return;
    state.modelAsk = null;
    if (ask.decided !== "approved") state.modelAskEnded = modelAskEndedWords(ask, "gone");
    if (state.view === "faculties") renderModels();
  }, MODEL_ASK_GRACE_MS);
}

/** Whether the approval queue holds a card to turn learning on, wherever it
 *  was raised (`learning_enable`, docs/JARVIS-API.md `/api/memory/learning`). */
function learningCardWaiting(queue = currentQueue()) {
  const items = (queue && Array.isArray(queue.items)) ? queue.items : [];
  return items.some((item) => item && item.action === "learning_enable");
}
let learningCardSeen = false;
/** The task board's chosen lane (task-board.js), and the waiting cards it counts. */
let boardLane = null;
let boardCards = 0;
onQueue((queue) => {
  const items = (queue && Array.isArray(queue.items)) ? queue.items : [];
  if (items.length === boardCards) return;
  boardCards = items.length;
  if (boardOn() && dom.jobs && state.data && state.data.jobs) renderJobs();
});
window.addEventListener("storage", (e) => {
  if (e.key === "jarvis.taskBoard" && dom.jobs && state.data && state.data.jobs) renderJobs();
});

/** The learning card left the queue: read the switch after the backend has
 *  had a moment to apply an approval. On: the line goes (renderLearning).
 *  Since 2026-11-09 this page raises no learning card of its own - the
 *  switch lives in Settings, Learning - so there is no "our own ask" to
 *  follow; the waiting line is simply the queue's answer. */
onQueue((queue) => {
  // A learning card raised elsewhere (the phone, or Settings) came or went:
  // the waiting line follows it, as History's does.
  const waitingNow = learningCardWaiting(queue);
  if (waitingNow !== learningCardSeen) {
    learningCardSeen = waitingNow;
    if (state.view === "memory") renderLearning();
  }
});

onQueue((queue) => {
  const ask = state.modelAsk;
  if (!ask || !ask.cardId) return;
  const items = (queue && Array.isArray(queue.items)) ? queue.items : [];
  if (!items.some((item) => item && item.id === ask.cardId)) modelCardGone(ask);
});

// Decided on THIS PC (the Atlas bar or the widget): Rust says which way
// the moment it is accepted, so "denied" can be said as a fact rather than
// as "denied or ran out of time".
if (IS_TAURI && TAURI.event && TAURI.event.listen) {
  TAURI.event.listen("approval-resolved", (event) => {
    const resolved = (event && event.payload) || {};
    const ask = state.modelAsk;
    if (!ask || !ask.cardId || String(resolved.id) !== ask.cardId) return;
    ask.decided = resolved.approved ? "approved" : "denied";
    modelCardGone(ask);
  });
}

async function modelAction(action, reference) {
  const waitingBefore = new Set(
    (currentQueue().items || []).map((item) => item && item.id).filter(Boolean)
  );
  try {
    const out = await invoke("brain_model", { action, reference: reference || null });
    // Switch and install are tier `ask`: success means an approval card was
    // raised, not that anything changed. This used to toast "Model
    // switched." Rollback is tier `auto` and really has happened.
    state.modelAskEnded = null;
    if (action === "rollback") {
      toast("Rolled back.", "ok");
    } else {
      const ask = { action, ref: String(reference || ""), cardId: null };
      state.modelAsk = ask;
      ask.cardId = await findNewCard(waitingBefore);
      toast(
        action === "install"
          ? `Waiting for your approval. Approve it ${APPROVE_WHERE} — nothing downloads until you do.`
          : `Waiting for your approval. Approve it ${APPROVE_WHERE} — nothing changes until you do.`,
        "ok"
      );
    }
    if (out) await load(["models"], { quiet: true });
    render("faculties");
  } catch (error) {
    toast(String((error && error.message) || error), "bad");
  }
}

/**
 * Disk space (2026-12-21): every installed model with its size, the presets
 * that use it, and Remove. The words come from the PC (`/api/models/disk`);
 * Remove asks "are you sure?" here and then raises ONE approval card on the PC,
 * which is what actually deletes. A model that is loaded or in use has no
 * button, and the row says why.
 */
function renderModelDisk() {
  const live = sectionState("model_disk");
  const body = state.data.model_disk;
  dom.modelDisk.replaceChildren();
  if (!body || body.available === false || !Array.isArray(body.models)) {
    const node = el("p", "empty",
      live.kind === "reading" ? "Reading…" : "This PC has not reported its model sizes.");
    if (live.kind === "failed") node.append(" ", retryButton("model_disk"));
    dom.modelDisk.append(node);
    return;
  }
  const total = [`Models take ${body.total_words}.`];
  if (body.free_words) total.push(`${body.drive || "The model drive"} has ${body.free_words} free.`);
  dom.modelDisk.append(el("p", "note", total.join(" ")));
  if (body.pending && body.pending.length) {
    dom.modelDisk.append(el("p", "note",
      `Waiting for your approval to remove ${body.pending.join(", ")}.`));
  } else if (body.last && body.last.said) {
    dom.modelDisk.append(el("p", "note", body.last.said));
  }
  const dl = el("dl", "kv");
  for (const m of body.models) {
    const dt = el("dt", "", `${m.name} - ${m.size_words}`);
    const dd = el("dd");
    const facts = [m.presets.length ? `Used by ${m.presets.join(", ")}.` : "No preset uses it."];
    if (m.last_seen) {
      facts.push(`Last seen in memory ${new Date(m.last_seen * 1000).toLocaleDateString()}.`);
    }
    if (m.why_not) facts.push(m.why_not);
    dd.append(el("span", "", facts.join(" ")));
    if (m.removable) {
      const button = el("button", "", "Remove");
      button.type = "button";
      button.disabled = Boolean(body.pending && body.pending.length);
      button.addEventListener("click", () => removeModel(m));
      dd.append(" ", button);
    }
    dl.append(dt, dd);
  }
  dom.modelDisk.append(dl);
}

async function removeModel(m) {
  const losing = m.presets.length
    ? `\n\nThese presets will stop working until you download it again: ${m.presets.join(", ")}.`
    : "";
  if (!window.confirm(
    `Are you sure you want to remove ${m.name} (${m.size_words})?${losing}\n\n`
    + "This cannot be undone except by downloading it again."
  )) return;
  try {
    await invoke("brain_model", { action: "remove", reference: m.name });
    toast(`Waiting for your approval. Approve it ${APPROVE_WHERE}: nothing is removed until you do.`, "ok");
    await load(["model_disk"], { quiet: true });
    render("faculties");
  } catch (error) {
    toast(String((error && error.message) || error), "bad");
  }
}

/**
 * "Loaded now / Resources" (owner's ask, 2026-11-08): what is loaded into
 * Atlas right now - the model, its lane, its context size, its spill and the
 * cards carrying it - plus each graphics card's free memory and Atlas's own
 * RAM/processor use. The words live in `model-resources.js` so they are proved
 * without a browser; this function only draws them, and never invents a
 * number: an unreachable lane or an unreadable process says so.
 */
function renderResources() {
  const live = sectionState("model_resources");
  const body = state.data.model_resources;
  dom.resources.replaceChildren();
  if (!body || body.available === false) {
    const why = String((body && body.why) || "");
    const reading = live.kind === "reading";
    const node = el("p", "empty", reading ? "Reading…" : (why || "This PC has not said what is loaded right now."));
    if (live.kind === "failed") node.append(" ", retryButton("model_resources"));
    dom.resources.append(node);
    return;
  }
  const plate = Resources.plateModel(body);
  const dl = el("dl", "kv");
  const add = (k, v) => {
    if (v === undefined || v === null || v === "") return;
    dl.append(el("dt", "", k), el("dd", "", String(v)));
  };
  const active = body.active_lane || {};
  add("Chat lane", active.words || "");
  if (plate.lanes.length) {
    for (const lane of plate.lanes) {
      if (lane.state === "loaded") add("Loaded on " + lane.title, lane.words);
    }
    const quiet = plate.lanes.filter((lane) => lane.state !== "loaded");
    if (quiet.length) {
      add("Other lanes", quiet.map((lane) => `${lane.title}: ${lane.words}`).join("; "));
    }
  }
  if (!plate.lanes.some((lane) => lane.state === "loaded")) {
    add("Loaded now", "Nothing is loaded into Atlas right now.");
  }
  for (const line of plate.gpus) add("Card", line);
  for (const line of plate.share) add("Atlas's models", line);
  add("Atlas itself", plate.jarvis);
  if (plate.readAt) add("Read at", `${plate.readAt} (this read)`);
  if (dl.childElementCount) dom.resources.append(dl);
  for (const warning of plate.warnings) {
    dom.resources.append(el("p", "banner", warning));
  }
  dom.resources.append(
    el("p", "note", "Read-only: this plate only looked. Nothing here loads, switches or starts a model.")
  );
}

/**
 * "Measured results" (2026-11-09): the benchmarks that are ALREADY stored on
 * this PC - the speed runs and the five-suite scorecards - from the same two
 * stores the chat answer reads (`jarvis_bench.BenchLog` and `ScoreLog`;
 * docs/JARVIS-API.md section 205). The words live in `model-results.js` so they
 * are proved without a browser; this function only draws them. Every number on
 * screen is a stored field, and each row keeps the sentence the benchmark
 * itself wrote when it measured it: a spilled run is never re-worded as a fast
 * one here, and an empty list keeps the backend's own reason for being empty.
 */
function renderMeasured() {
  const live = sectionState("model_measured");
  const body = state.data.model_measured;
  dom.measured.replaceChildren();
  if (!body || body.available === false) {
    const why = String((body && body.why) || "");
    const reading = live.kind === "reading";
    const node = el("p", "empty",
      reading ? "Reading…" : (why || Results.NEVER_REPORTED));
    if (live.kind === "failed") node.append(" ", retryButton("model_measured"));
    dom.measured.append(node);
    return;
  }
  const card = Results.measuredModel(body);
  const part = (title, items, emptyLine, countLine) => {
    const wrap = el("div", "measured-part");
    wrap.append(el("h3", "subhead", title));
    if (countLine) wrap.append(el("p", "note", countLine));
    if (!items.length) {
      wrap.append(el("p", "empty", emptyLine));
      return wrap;
    }
    const dl = el("dl", "kv");
    for (const item of items) {
      const dt = el("dt", "", item.title);
      if (item.meta) dt.append(el("span", "measured-meta", ` - ${item.meta}`));
      dl.append(dt, el("dd", "", item.words));
    }
    wrap.append(dl);
    return wrap;
  };
  dom.measured.append(part(
    "Speed runs", card.runs, card.empty.runs,
    Results.countWords("speed runs", card.shown.runs, card.counts.runs)
  ));
  dom.measured.append(part(
    "Five-suite scorecards", card.scorecards, card.empty.scorecards,
    Results.countWords("scorecards", card.shown.scorecards, card.counts.scorecards)
  ));
  if (card.note) dom.measured.append(el("p", "note", card.note));
  if (card.readAt) dom.measured.append(el("p", "note", `Read at ${card.readAt}.`));
  dom.measured.append(el("p", "note", card.source));
}

/**
 * The benchmark choices box (2026-12-16; the owner: "Add to the PR now"): pick
 * which suites to run and at which sizes, and the box puts ONE chat sentence
 * in the chat box for the owner to read and send. It sends nothing and starts
 * nothing; the PC's chat door checks every size when the sentence is sent, so
 * one run at a time and no run while Atlas is answering still hold. Drawn
 * once: the picks are the owner's, and a data refresh must not reset them.
 */
const benchPick = { ...BenchChoices.DEFAULTS, suites: [...BenchChoices.DEFAULTS.suites] };

function renderBenchChoices() {
  const host = $("bench-choices");
  if (!host) return;
  host.replaceChildren();
  host.append(el("h3", "subhead", "Benchmark choices"));
  host.append(el("p", "note",
    "Pick what to measure. This puts the request in the chat box for you to read and " +
    "send; nothing runs until you send it, and Atlas checks every size against this PC."));
  const suites = el("div", "bench-suites");
  for (const suite of BenchChoices.SUITES) {
    const label = el("label", "lbl check");
    const box = el("input");
    box.type = "checkbox";
    box.checked = benchPick.suites.includes(suite.id);
    box.addEventListener("change", () => {
      benchPick.suites = BenchChoices.SUITES.map((x) => x.id).filter((id) =>
        id === suite.id ? box.checked : benchPick.suites.includes(id));
      sync();
    });
    label.append(box, ` ${suite.label}`);
    suites.append(label);
  }
  host.append(suites);
  const dials = el("div", "bench-dials");
  host.append(dials);
  const speedOnly = [];
  const select = (title, key, values, words, speed) => {
    const label = el("label", "lbl");
    label.append(el("span", "", title));
    const sel = el("select", "field");
    for (const v of values) {
      const opt = el("option", "", words(v));
      opt.value = String(v);
      opt.selected = v === benchPick[key];
      sel.append(opt);
    }
    sel.addEventListener("change", () => { benchPick[key] = Number(sel.value); sync(); });
    label.append(sel);
    if (speed) speedOnly.push(sel);
    dials.append(label);
  };
  select("Window size", "num_ctx", BenchChoices.NUM_CTX,
    (v) => BenchChoices.sizeLabel(v), false);
  select("Prompt length (Speed)", "prefill_tokens", BenchChoices.PREFILL_TOKENS,
    (v) => BenchChoices.sizeLabel(v), true);
  select("Answer length (Speed)", "num_predict", BenchChoices.NUM_PREDICT,
    (v) => BenchChoices.sizeLabel(v), true);
  select("Repeats (Speed)", "repeats", BenchChoices.REPEATS, (v) => String(v), true);
  const said = el("p", "note bench-sentence");
  const put = button("Put in the chat box", async () => {
    const text = BenchChoices.benchSentence(benchPick);
    if (!text) return;
    try {
      await invoke("brain_bench_in_chat", { text });
    } catch (error) {
      toast(errorText(error), "bad");
    }
  });
  host.append(said, put);
  function sync() {
    const text = BenchChoices.benchSentence(benchPick);
    said.textContent = text ? `Atlas will be asked: "${text}"` : "Pick at least one suite.";
    put.disabled = !text;
    const speed = benchPick.suites.includes("speed");
    for (const sel of speedOnly) sel.disabled = !speed;
  }
  sync();
}

/**
 * The compute plan. Reads the keys `jarvis_compute.Plan.as_dict()` really
 * sends - text_model, text_on, vision_resident, tts_resident, simulated,
 * prefer, devices[], why, total_mb (backend/rebuilt/jarvis_compute.py) -
 * checked by backend/test_connection_contract.py. It used to read only
 * plan/mode/gpu/vram_total_mb/gpu_layers/context/note, none of which that
 * module sends, so this pane always said "No compute plan reported." The old
 * names are still read as a fallback for a differently-built backend, and a
 * body wrapped as {plan: {...}} is unwrapped.
 */
function renderCompute() {
  const raw = state.data.compute || {};
  const body = raw.plan && typeof raw.plan === "object" ? raw.plan : raw;
  const why = unavailable("compute");
  dom.compute.replaceChildren();
  if (why) return dom.compute.append(whyNode("compute"));

  const dl = el("dl", "kv");
  const add = (k, v) => {
    if (v === undefined || v === null || v === "") return;
    dl.append(el("dt", "", k), el("dd", "", String(v)));
  };
  const gb = (mb) => `${(Number(mb) / 1024).toFixed(1)} GB`;
  const yesNo = (v) => (v === true ? "kept loaded" : v === false ? "loaded when needed" : undefined);
  const where = (on) => {
    if (typeof on !== "string" || !on) return on;
    if (on === "cpu") return "the processor (no graphics card in use)";
    return on.replace(/cuda:(\d+)/g, "graphics card $1").replace(/\+/g, " + ");
  };

  // The truth first (2026-11-09). The owner saw "Runs on graphics card 2" while
  // the Coding preset's pooled lane held the coder across all three cards: the
  // plan's one `cuda:N` is a layout, never what is loaded now. When the PC's
  // own resources read answers, IT names the loaded model, its context, its
  // spill and the cards - and the plan's rows are labelled as the plan.
  const truth = Resources.computeModel(state.data.model_resources);
  if (truth.available && truth.loaded.length) {
    for (const line of truth.loaded) {
      add("Loaded now", `${line.model} on ${line.cards}`);
      add("Context", line.context);
      if (Number.isFinite(line.percent)) {
        const spill = line.spill == null ? null : Number(line.spill);
        add("Video memory", spill && spill > 0
          ? `${line.percent}% on the cards; ${Math.round(spill / (1024 ** 2)).toLocaleString("en-US")} MiB spilled into system RAM`
          : `${line.percent}% on the cards, nothing spilled into system RAM`);
      }
    }
    for (const line of truth.gpus) add("Card", line);
    for (const line of truth.share) add("Atlas's models", line);
    add("Atlas itself", truth.jarvis);
    add("Read at", truth.readAt ? `${truth.readAt} (this read)` : "");
  } else if (truth.available) {
    add("Loaded now", "Nothing is loaded into Atlas right now.");
    for (const line of truth.gpus) add("Card", line);
    add("Read at", truth.readAt ? `${truth.readAt} (this read)` : "");
  }

  // The plan's own rows. With no resources answer (an older backend) the plan
  // is all there is, and it says so; with one, every plan row is labelled
  // "Plan" so a layout can never be read as the loaded truth again.
  const planPrefix = truth.available ? "Plan: " : "";
  add(planPrefix + "model", body.text_model);
  add(planPrefix + (truth.available ? "layout" : "Runs on"), where(body.text_on));
  add(planPrefix + "picture model", yesNo(body.vision_resident));
  add(planPrefix + "voice model", yesNo(body.tts_resident));
  add(planPrefix + "aims for", body.prefer === "speed" ? "speed" : body.prefer === "capability"
    ? "capability (spread over every card)" : body.prefer);
  const devices = Array.isArray(body.devices) ? body.devices : [];
  if (!truth.available) {
    devices.forEach((d) => {
      if (!d || typeof d !== "object") return;
      const free = d.free_mb != null ? `${gb(d.free_mb)} free of ` : "";
      add(`Card ${d.index ?? ""}`.trim(),
        `${d.name || "graphics card"} - ${free}${d.total_mb != null ? gb(d.total_mb) : "?"}`);
    });
    if (!devices.length && Number(body.total_mb) > 0) add("Graphics memory", gb(body.total_mb));
  }
  add(planPrefix + "why", body.why);
  if (body.simulated === true) {
    add("Plan measured?", "No - no graphics card could be asked, so this is a guess");
  }
  if (!truth.available) {
    add("Read at", state.readAt.compute ? asOfWords(state.readAt.compute) : "");
    // Older / other backends: the old names stay readable, labelled as a plan.
    add("Plan", body.mode || body.strategy);
    add("GPU", body.gpu || body.device);
    add("VRAM", body.vram_total_mb
      ? `${((body.vram_used_mb || 0) / 1024).toFixed(1)} / ${(body.vram_total_mb / 1024).toFixed(1)} GB`
      : body.vram);
    add("Layers on GPU", body.gpu_layers ?? body.n_gpu_layers);
    add("Context", body.context ?? body.n_ctx);
    add("Note", body.note || body.reason);
  }
  if (!dl.childElementCount) {
    return dom.compute.append(el("p", "empty", "No compute plan reported."));
  }
  dom.compute.append(dl);
  const firstMb = Number(devices[0]?.total_mb ?? body.total_mb ?? 0);
  if (!truth.available && firstMb >= 15360 && firstMb <= 35000) {
    dom.compute.append(
      el("p", "note model-preset-suggestion", "Your card can hold the 14B at 32K — try the Smartest preset in Settings > Hardware and models.")
    );
  }
}


/* ── "What this PC should run" (Lane 3's recommender; Wave-9 Lane 2b) ──────
 *
 * The owner's Q6 ruling: combine both tiers with strict provenance labels -
 * MEASURED ON THIS PC (a local benchmark record matching this hardware) and
 * the estimate for an unmeasured model - and never dress an estimate as a
 * measurement. `jarvis_model_recommender.panel()` builds the facts; this is
 * the ONE render seam for it, beside the model filter bar, and the words come
 * from `model-advisor.js`'s pure block so they are proved without a browser.
 *
 * It is OPTIONAL by construction: the GET answer carries `recommender` only
 * when that shipped module is present (Lane 2b's backend change). A PC without
 * it draws NO section - no error, no invented table.
 */

/** The panel for this render: the current answer first, else the stored read.
 *  The POST check's answer does not carry the recommender, so the tab's own
 *  GET read (which does) is the fallback; it says its own date. */
function advisorRecommenderPanel() {
  const answer = advisorAnswer();
  const fromAnswer = Advisor.recommenderPanel(answer && answer.payload);
  if (fromAnswer) return fromAnswer;
  const body = state.data.model_recommendations;
  if (body && body.available !== false) {
    return Advisor.recommenderPanel(body);
  }
  return null;
}

/** One row: the provenance tag, the model, the measured line and any warning. */
function advisorRecommenderRow(row) {
  const item = el("div", "row-item model-recommender-row");
  const tag = el("span", "row-tag", row.provenanceLabel);
  if (row.provenanceState) tag.dataset.state = row.provenanceState;
  item.append(tag);
  const main = el("div", "row-main");
  main.append(el("span", "row-title", row.label));
  for (const line of row.meta) main.append(el("span", "row-meta", line));
  if (row.measuredLine) {
    main.append(el("span", "row-meta model-advisor-measured", row.measuredLine));
  }
  if (row.warning) {
    const warning = el("p", "banner model-recommender-warning", `Warning: ${row.warning}`);
    warning.id = `model-recommender-warning-${row.model.replace(/[^a-z0-9]+/gi, "-")}`;
    main.append(warning);
  }
  item.append(main);
  return item;
}

/** The whole section, exactly as the owner's ruling describes it. */
function advisorRecommenderSection(panel) {
  const wrap = el("section", "model-recommender");
  wrap.id = "model-recommender";
  const title = el("h4", "", panel.title);
  title.id = "model-recommender-title";
  wrap.append(title);
  // ONE hardware sentence, one tier: the panel's hardwareWords already ends
  // "It is the <tier label> tier: <tier words>." - printing the tier again as
  // its own paragraph was the duplicate the owner photographed (Wave 11).
  if (panel.hardwareWords) {
    const words = el("p", "note model-recommender-hardware", panel.hardwareWords);
    words.id = "model-recommender-hardware";
    wrap.append(words);
  }
  if (panel.rows.length) {
    const list = el("div", "rows");
    for (const row of panel.rows) list.append(advisorRecommenderRow(row));
    wrap.append(list);
  } else {
    wrap.append(el("p", "note", "No model on the known list fits this PC."));
  }
  const notShown = Advisor.recommenderNotShownLine(panel);
  if (notShown) {
    const line = el("p", "note model-recommender-not-shown", notShown);
    line.id = "model-recommender-not-shown";
    wrap.append(line);
  }
  for (const note of panel.notes) wrap.append(el("p", "note model-recommender-note", note));
  const when = Advisor.recommenderWhen(panel);
  if (when) wrap.append(el("p", "note", when));
  return wrap;
}

function renderSkills() {
  const body = state.data.skills || {};
  const why = unavailable("skills");
  if (why) return rows(dom.skills, [], null, whyNode("skills"));
  const list = Array.isArray(body.skills) ? body.skills : Array.isArray(body) ? body : [];

  // Read-only since 2026-11-09 (Brain IA audit, recommendation 1). Settings,
  // Skills is the ONE control page: it installs from a folder or a .zip,
  // imports the Hermes skills, turns one off and back on, edits one and
  // removes one, each behind the one card the PC raises. A Remove here was a
  // second door to that same action, and the audit named it as one of the
  // controls that made this window read as a second Settings. So this window
  // lists what is installed and links; it writes nothing.
  rows(
    dom.skills,
    list,
    (s) => {
      const name = String(s.name || s.id || "(unnamed)");
      const verdict = String(s.verdict || s.scan || (s.ok === false ? "flagged" : "clean"));
      // skill-notes.patch sends each skill's notes: short lines Atlas wrote
      // for itself about the skill, which go into the model's context with
      // the skill every time it is used. Anything that steers an answer has
      // to be readable here. Strings, or objects carrying the words in
      // `note`/`text` - whichever the backend's jarvis_skills.py stores.
      const notes = (Array.isArray(s.notes) ? s.notes : [])
        .map((n) => (typeof n === "string" ? n : n && (n.note || n.text)))
        .filter((n) => typeof n === "string" && n.trim())
        .map((n) => `Atlas's note: “${n.trim()}”`);
      return row({
        tag: verdict,
        state: /clean|ok|pass/i.test(verdict) ? "ok" : "warn",
        title: name,
        meta: [s.description || s.summary || "", s.path || "", ...notes],
        actions: [],
      });
    },
    ""
  );
  // The measured state (Wave-9, 2026-11-07). The old empty sentence joined two
  // different facts with "or" and guessed at the second; the PC's own
  // `/api/skills` carries `stats.installed` and `stats.quarantined`, so both
  // are shown when reported and said to be unreported when not.
  const summary = Skills.summaryLine(body);
  if (list.length) {
    if (summary) dom.skills.prepend(el("p", "note skills-count-line", summary));
    return;
  }
  const honest = Skills.emptyWords(body);
  dom.skills.replaceChildren();
  const line = el("p", "empty skills-count-line", honest.line);
  line.id = "skills-count-line";
  dom.skills.append(line);
  dom.skills.append(el("p", "note", honest.means));
  dom.skills.append(el("p", "note", honest.arrives));
}

function renderMemory() {
  const body = state.data.memory || {};
  const pending = state.data.memory_pending || {};
  dom.memory.replaceChildren();
  const why = unavailable("memory");
  if (why) return dom.memory.append(whyNode("memory"));

  const dl = el("dl", "kv");
  const add = (k, v) => {
    if (v === undefined || v === null || v === "") return;
    dl.append(el("dt", "", k), el("dd", "", v));
  };
  // The names jarvis_memory's MemoryStore.status() really sends (checked by
  // backend/test_memory_honesty.py against the real store). This used to
  // read path/model/documents/chunks, which status() never sends, so Store
  // and Embedding never showed - and "Facts" was the total, retired ones
  // included, while the pane said nothing about how many were retired.
  // The rows are memory-words.js's statusRows, the phone's
  // MemoryCounts.fields word for word (one fixture holds both, the memory
  // review's I8): the re-ranker's state and "Said again" are among them.
  // The store's file path is the PC's own, so only this window shows it.
  for (const [k, v] of statusRows(body)) add(k, v);
  if (typeof body.db === "string") add("Store", body.db);
  if (dl.childElementCount) dom.memory.append(dl);
  // The overnight tidy (2026-09-28, backend/jarvis_tidy.py): once it is on,
  // turning it off is one tap, at once - it only makes Atlas ask less, so
  // it is not held on a stale link (brain.rs brain_memory_sleep_time).
  // Turning it ON stays the daily offer's Enable.
  if (body.sleep_time && body.sleep_time.enabled === true) {
    const box = el("div", "row-actions");
    box.append(button("Turn off overnight tidying", async () => {
      await memoryWrite("brain_memory_sleep_time", { enabled: false }, OVERNIGHT_OFF_SAID);
      if (state.data.memory && state.data.memory.sleep_time) {
        state.data.memory.sleep_time.enabled = false;
      }
      renderMemory();
    }, { title: "No more \u201cStill true?\u201d or \u201cWhich is true now?\u201d cards. "
               + "Cards already waiting stay until you answer them." }));
    dom.memory.append(box);
  }

  const proposed = Array.isArray(pending.pending) ? pending.pending : [];
  if (pending.hidden === true && waitingCount(pending)) {
    dom.memory.append(el("h3", "inspector-sub", "Proposed facts"));
    dom.memory.append(el("p", "note",
      `${waitingCount(pending)} waiting, hidden. Press Show on the Memory tab to see them.`));
  }
  if (proposed.length) {
    dom.memory.append(el("h3", "inspector-sub", "Proposed facts"));
    const list = el("div", "rows");
    for (const p of proposed.slice(0, 12)) {
      list.append(
        row({
          tag: "proposed",
          state: "warn",
          // Decided in the Memory tab, one card at a time, where each card
          // shows what it would replace and any warning. This pane says a
          // decision is waiting; it does not offer to make it.
          title: String(p.text || "(no text)"),
          meta: [p.source ? `from ${p.source}` : "", ago(p.created)],
          actions: [],
        })
      );
    }
    dom.memory.append(list);
    dom.memory.append(
      el(
        "p",
        "note",
        // This used to say "decided in the approval gate, one at a time - not
        // from here", which sent the owner somewhere that can never hold the
        // item: memory proposals live in jarvis_extract's table and never
        // enter jarvis_gate's queue. The Memory tab of this window is where
        // they are decided (the HUD only points there); this pane cannot.
        "Decide these in the Memory tab, one at a time. The approval gate " +
          "never sees them — memory proposals live in their own queue."
      )
    );
  }
  if (!dom.memory.childElementCount) {
    dom.memory.append(el("p", "empty", "The memory store reported nothing."));
  }
}

/* ==========================================================================
   Memory — what Atlas has learned, and every way to change it

   Every write here is one fact and one decision. There is no select-all, no
   "keep the rest", no bulk anything, and that is not an omission: the server
   takes a single integer id per call and forgetting cannot be undone.
   ========================================================================== */

/* The "as of" view.
 *
 * `null` means the normal, live pane. A number is epoch seconds, and while it
 * is set the facts list shows what Atlas BELIEVED then rather than what is
 * true now, with every editing control gone — the past is not editable, and a
 * Forget button that silently acted on today's store would be a trap.
 *
 * Held here rather than in `state.data` because it is a question this window
 * is asking, not an answer the server sent, and `load()` overwrites the
 * latter on every refresh. */
let memoryAsOf = null;
let memoryAsOfRows = null;

/**
 * The daily overnight-tidy card, cached client-side once seen.
 *
 * The server marks the day's offer as made the moment this window reads
 * `/api/memory/pending?...&sleep_offer=1` (routes.rs) - not when the owner
 * acts on it - so a second read the same day, from ANY write on this pane
 * refreshing the section, comes back with the card already gone. (Only
 * clients that show the card send `sleep_offer=1`; the HUD page does not,
 * so it no longer uses the offer up.) `load()` notes it whichever view read
 * the section. Without this cache the card would flash once
 * and vanish the instant the owner clicked Keep or Discard on an unrelated
 * proposal, before they had a chance to read it.
 *
 * `dismissed` is a second, separate flag rather than just clearing the cache:
 * `state.data` can still be holding the very same non-null offer from the
 * last real fetch (nothing forced a re-read since), so a plain
 * `cachedSleepOffer = null` followed by this function's own re-render would
 * immediately re-adopt the exact offer just turned down. Both flags reset
 * only on a fresh launch of this window - matching what "not now" and "stop
 * asking" actually promise, which is today, not forever.
 */
let cachedSleepOffer = null;
let sleepOfferDismissed = false;

/** What turning the overnight tidy on and off says (2026-09-28): the
 *  phone's MemoryWords.OVERNIGHT_ON_SAID / OVERNIGHT_OFF_SAID, word for word. */
const OVERNIGHT_ON_SAID = "Overnight tidying is on. Once a day Atlas may ask about facts that "
  + "look out of date, with review cards. Nothing changes without your yes.";
const OVERNIGHT_OFF_SAID = "Overnight tidying is off. No more cards from it.";

function noteSleepOffer(setup) {
  if (setup && setup.sleep_time_offer && !cachedSleepOffer && !sleepOfferDismissed) {
    cachedSleepOffer = setup.sleep_time_offer;
  }
}

function dismissSleepOffer() {
  cachedSleepOffer = null;
  sleepOfferDismissed = true;
}

/**
 * Asks, optionally, for the date a fact stopped being true — the bi-temporal
 * correction `jarvis_memory.retire()` has supported since `bitemporal.patch`
 * but that neither Reword nor Forget had any way to ask for until now.
 *
 * Returns a unix-seconds timestamp, `null` for "just now" (the field left
 * blank — the common case, and identical to the old behaviour), or
 * `undefined` if the owner cancelled. `undefined` is a distinct answer from
 * `null` on purpose: the caller must abort the whole action on a cancel,
 * not quietly fall back to "just now" for a date the owner never confirmed.
 *
 * An answer that is not a usable date ("last week", a day next month) asks
 * again, with the reason above the question and the typed words kept. It
 * used to show an error and return `undefined` - so a Forget the owner had
 * already confirmed was dropped without a word (play tester, 2026-09-27).
 * What counts as a date is `validToFromText` (valid-to.js).
 */
function promptValidTo(message) {
  let typed = "";
  let problem = "";
  for (;;) {
    const raw = window.prompt(problem ? `${problem}\n\n${message}` : message, typed);
    if (raw === null) return undefined;
    const answer = validToFromText(raw);
    if (!("error" in answer)) return answer.seconds;
    typed = raw;
    problem = answer.error;
  }
}

/** Dates before this are refused by "What did you know on…". The server
 * ignores a moment before September 2001 and answers with today's facts
 * instead; no Atlas existed then anyway. The phone uses the same year. */
const AS_OF_EARLIEST_YEAR = 2002;

/**
 * "What did Atlas know on YYYY-MM-DD?" as the moment to ask the server
 * about: the LAST second of that day, local time, so "the 1st" includes
 * everything learned on the 1st - or null for a date that cannot be asked
 * (not a real date, before AS_OF_EARLIEST_YEAR, or after today).
 *
 * `new Date("2026-06-01")` would be UTC midnight - the START of the day, in
 * the wrong zone. The phone's `MemoryDates.knownAt` (net/Learning.kt) is the
 * same rule, and backend/test_memory_honesty.py runs this function against
 * the numbers the phone's unit test pins, so the same typed date means the
 * same moment on both apps.
 */
function asOfSeconds(typed, now) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(typed == null ? "" : typed).trim());
  if (!m) return null;
  const y = Number(m[1]);
  const mo = Number(m[2]);
  const d = Number(m[3]);
  const end = new Date(y, mo - 1, d, 23, 59, 59);
  // new Date() quietly rolls 31 February into March; a date that does not
  // exist is refused instead. (And years 0-99 into the 1900s.)
  if (end.getFullYear() !== y || end.getMonth() !== mo - 1 || end.getDate() !== d) return null;
  if (y < AS_OF_EARLIEST_YEAR) return null;
  const today = now instanceof Date ? now : new Date();
  const lastOfToday = new Date(today.getFullYear(), today.getMonth(), today.getDate(), 23, 59, 59);
  if (end.getTime() > lastOfToday.getTime()) return null;
  return Math.floor(end.getTime() / 1000);
}

/** Re-read the pane's own sections and repaint. Used after every write. */
async function refreshMemory() {
  // The "Saved automatically" list is read through its own command
  // (brain/auto_learn.rs), next to the pane's sections: a Forget or a
  // decision changes it too.
  await Promise.all([load(VIEW_SECTIONS.memory, { quiet: true }), loadAuto(), loadProfile(),
    loadShared(), loadAboutYou(), loadQuiet(), loadSavedFacts(), loadTopics()]);
  render("memory");
  reloadShown();
}

/** Turn a write into a toast, so no handler swallows a failure silently. */
async function memoryWrite(command, args, okText) {
  // Nothing may be written while the pane is showing a past moment. Every
  // caller already hides its buttons in that state, so reaching here means a
  // code path was added that forgot to — which is exactly when a guard earns
  // its keep, because the write would have landed on TODAY'S store while the
  // owner was looking at last June.
  if (memoryAsOf !== null) {
    toast("This is what Atlas believed then. Return to now to change anything.", "bad");
    return null;
  }
  try {
    const out = await invoke(command, args);
    // The server can refuse while still answering 200 — the learning switch
    // does exactly that when JARVIS_EXTRACT is off in the environment. Render
    // what came back, never what was asked for.
    if (out && out.ok === false) {
      toast(String(out.error || out.reason || "Refused."), "bad");
    } else {
      toast(typeof okText === "function" ? okText(out) : okText, "ok");
      // Forgotten, reworded or erased, from either list: no longer current, so not
      // "saved automatically" any more - even on a page "Load older" brought
      // in, which the re-read below does not replace.
      if (command === "brain_memory_forget" || command === "brain_memory_edit"
          || command === "brain_memory_erase") {
        autoL.rows = autoL.rows.filter((r) => r.id !== args.id);
      }
    }
    await refreshMemory();
    return out;
  } catch (error) {
    toast(String((error && error.message) || error), "bad");
    return null;
  }
}

/* ==========================================================================
   Private answers - Settings' "Windows Hello for memory lists and chat history"

   While it is on, brain_read hands the two memory lists back EMPTY, with
   `hidden: true` and how many there were (lock.rs redact_private). The
   entries never reach this page until Show has passed Windows Hello, so
   nothing here can be read round: this only draws the count and the button.
   ========================================================================== */

/** How many proposals are waiting, whether or not they are shown. */
function waitingCount(pending) {
  if (!pending) return 0;
  if (pending.hidden === true) return Number(pending.hidden_count) || 0;
  return (Array.isArray(pending.pending) && pending.pending.length) || 0;
}

function hiddenNode(count, what) {
  const n = Number(count) || 0;
  const box = el("div", "private-hidden");
  box.append(el("p", "empty", n
    ? `${n} ${what === "facts" ? (n === 1 ? "fact" : "facts") : "waiting"}, hidden until Windows Hello confirms it is you.`
    : "Hidden until Windows Hello confirms it is you."));
  box.append(button("Show", revealPrivate,
    { title: "Asks Windows Hello - your PIN, fingerprint or face - then shows this list." }));
  return box;
}

async function revealPrivate() {
  try {
    await invoke("reveal_private_answers");
  } catch (error) {
    toast(String((error && error.message) || error), "bad");
    return;
  }
  await refreshMemory();
  // The deep questions, on the Memory tab, come back with the lists.
  deep.at = 0;
  fx.at = 0;
  cb.at = 0;
  if (state.view !== "memory") render(state.view);
  else loadDeep();
}

// Settings changed, or the owner was away long enough that a Show ended:
// read the lists again - Rust decides whether they come back hidden.
if (IS_TAURI && TAURI.event && TAURI.event.listen) {
  const reread = async () => {
    // The chatbot card's goal and conversation are hidden with the lists too,
    // and the support chat's goal, details and transcript.
    cb.at = 0;
    sp.at = 0;
    await load(VIEW_SECTIONS.memory, { quiet: true });
    render(state.view);
  };
  TAURI.event.listen("security-changed", reread);
  TAURI.event.listen("private-hidden", reread);
}

function renderLearning() {
  const facts = state.data.memory_facts || {};
  const pending = state.data.memory_pending || {};
  dom.memoryLearning.replaceChildren();
  const why = unavailable("memory_facts");
  if (why) return dom.memoryLearning.append(whyNode("memory_facts"));

  // A past view's rows came from a Show; hidden again, it goes back to now.
  if (facts.hidden === true) {
    memoryAsOf = null;
    memoryAsOfRows = null;
  }
  const on = facts.learning === true;
  const setup = pending.setup || {};
  noteSleepOffer(setup);

  if (cachedSleepOffer) {
    const offer = cachedSleepOffer;
    const list = el("div", "rows");
    list.append(
      row({
        tag: "offer",
        state: "warn",
        title: String(offer.title || "Overnight memory tidying"),
        meta: [String(offer.body || "")],
        actions: [
          // Dismissed BEFORE the write, not after: `memoryWrite`'s own
          // success path calls `refreshMemory()` internally, before this
          // handler gets a chance to run anything of its own, and that
          // re-render has to see `sleepOfferDismissed` already set - or
          // `noteSleepOffer` re-adopts the very offer this click is
          // answering, from whatever `pending.setup` that fetch still holds.
          // Rolled back below only if the write actually fails, so a network
          // hiccup never costs the owner their only way to act on this until
          // tomorrow's offer. The immediate `render("memory")` also closes
          // the double-click window that dismissing-after left open: the
          // card leaves the DOM right away, taking its buttons with it,
          // instead of staying clickable for the length of the write.
          button("Enable", async () => {
            const answered = cachedSleepOffer;
            dismissSleepOffer();
            render("memory");
            // The truth, which is short (2026-09-28, backend/jarvis_tidy.py):
            // it only ASKS, with review cards, and changes nothing by itself.
            const out = await memoryWrite("brain_memory_sleep_time", { enabled: true },
              OVERNIGHT_ON_SAID);
            if (!out || out.ok === false) {
              cachedSleepOffer = answered;
              sleepOfferDismissed = false;
              render("memory");
            }
          }, { title: "Once a day, Atlas may ask you about facts that look out of date, "
                     + "with review cards - at most five a night. No fact changes without "
                     + "your yes on that one fact.", live: true }),
          button("Not now", async () => {
            dismissSleepOffer();
            render("memory");
            // A real answer since 2026-09-25 (jarvis_backoff.py): the PC keeps
            // this offer quiet for a day, then a week, then a month. Not held
            // on a stale link - it only makes Atlas quieter - and a failure
            // only means the offer may come back tomorrow, as before.
            try {
              const out = await invoke("brain_memory_sleep_time", { notNow: true });
              if (out && out.said) toast(String(out.said), "ok");
            } catch {
              /* dismissed here either way */
            }
          }, { title: "Not now. Atlas waits a day before offering this again, then a week, "
                     + "then a month. Turning it on stays one tap away." }),
          button("Stop asking", async () => {
            const answered = cachedSleepOffer;
            dismissSleepOffer();
            render("memory");
            const out = await memoryWrite("brain_memory_sleep_time", { remind: false },
              "Won't ask again.");
            if (!out || out.ok === false) {
              cachedSleepOffer = answered;
              sleepOfferDismissed = false;
              render("memory");
            }
          }, { title: "Never offer this again. (The choice is saved in sleep_time.json "
                     + "in Atlas's config folder; deleting that file brings the offer back.)",
               live: true }),
        ],
      })
    );
    dom.memoryLearning.append(list);
  }

  const dl = el("dl", "kv");
  dl.append(el("dt", "", "Background learning"), el("dd", "", on ? "on" : "off"));
  dl.append(el("dt", "", "Waiting"), el("dd", "",
    String(facts.pending ?? waitingCount(pending))));
  if (setup.note) dl.append(el("dt", "", "Note"), el("dd", "", String(setup.note)));
  // memory-intake.patch: why the last "Remember:" did NOT become a card (a
  // queued one is already a card, marked "your own words"), or that it was
  // saved without one (`auto_saved`, JARVIS-API.md section 19), and how many
  // repeat cards were dropped - the backend's own sentences, as the phone's
  // MemoryCards.setupNotes shows them.
  const last = setup.remember_last;
  if (last && (last.queued === false || last.auto_saved === true) && last.note) {
    dl.append(el("dt", "", "Last “Remember:”"), el("dd", "", String(last.note)));
  }
  if (setup.near_duplicates_note) {
    dl.append(el("dt", "", MEMORY_WORDS.repeats),
      el("dd", "", String(setup.near_duplicates_note)));
  }
  dom.memoryLearning.append(dl);

  // A card raised elsewhere (the phone, or the Settings card) still shows
  // here - the history switch's rule (`chats.ask || v.waiting`), read from the
  // queue. This page raises no card of its own since 2026-11-09: the switch
  // that does lives in Settings, Learning (Brain IA audit, recommendation 1).
  if (!on && learningCardWaiting()) {
    dom.memoryLearning.append(el("p", "hint learning-waiting",
      `Waiting for your approval to turn background learning on. Approve it ${APPROVE_WHERE}.`));
  }
  const box = el("div", "row-actions");
  box.append(
    button("Export everything", async () => {
      try {
        // To a file the owner picks, never the clipboard. Windows can sync
        // the clipboard to other devices ("Sync across your devices"), so a
        // clipboard copy of everything Atlas knows about the owner could
        // leave this machine with nobody deciding that it should. The save
        // dialog is opened by the app itself (brain.rs); this window gets no
        // file access of its own.
        const out = await invoke("brain_memory_export");
        if (!out || out.cancelled) return;
        const n = Number(out.facts) || 0;
        toast(`Saved ${n} fact${n === 1 ? "" : "s"} to ${out.saved}. `
          + "Keep that file private: it holds everything Atlas knows about you.", "ok");
      } catch (error) {
        toast(String((error && error.message) || error), "bad");
      }
    }, { title: "Save every fact, current and retired, to a file you choose. "
        + "Nothing is sent anywhere." })
  );
  box.append(
    button(memoryAsOf === null ? "What did you know on\u2026" : "Back to now", async () => {
      if (memoryAsOf !== null) {
        memoryAsOf = null;
        memoryAsOfRows = null;
        render("memory");
        return;
      }
      // A date, not a datetime. Nobody remembers the hour they told their
      // assistant something, and asking for one would make the feature feel
      // like a database console.
      const typed = window.prompt(
        "What did Atlas know on this date?\n\nYYYY-MM-DD",
        new Date(Date.now() - 30 * 86400_000).toISOString().slice(0, 10)
      );
      if (typed === null) return;
      const day = typed.trim();
      if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) {
        toast("A date like 2026-06-01.", "bad");
        return;
      }
      const when = asOfSeconds(day, new Date());
      if (when === null) {
        toast(`Pick a real date from ${AS_OF_EARLIEST_YEAR} up to today.`, "bad");
        return;
      }
      try {
        const out = await invoke("brain_memory_as_of", { when });
        // The server answers a date it cannot use with TODAY's facts and no
        // `known_at` - which this screen would then have labelled "what
        // Atlas believed on" the typed date. Refused instead.
        if (!out || typeof out.known_at !== "number") {
          toast("Atlas answered without using that date, so nothing is shown "
            + "rather than today's facts under the wrong heading.", "bad");
          return;
        }
        memoryAsOf = when;
        memoryAsOfRows = Array.isArray(out && out.facts) ? out.facts : [];
        render("memory");
      } catch (error) {
        toast(String((error && error.message) || error), "bad");
      }
    }, { title: memoryAsOf === null
        ? "Show what Atlas believed on a past date, including things it has since stopped believing. Read-only."
        : "Go back to what is true now." })
  );
  dom.memoryLearning.append(box);
}

/* ==========================================================================
   One learning-fault banner (2026-11-09; the memory-card research's measured
   finding). A batch check that fails is a fault, not a decision: the PC
   records one fault, leaves the cards it parked out of the pending read, and
   both apps draw ITS own sentence with one button, "Retry now".

   The banner sits at the top of "Waiting for you", where those cards would
   have been. Nothing here approves, saves or decides: the retry asks the PC
   to re-run the check it uses, and the PC's own `outcome` is shown. While a
   retry is in flight the button says so; when it clears the fault the banner
   keeps the PC's sentence, with no button, rather than vanishing silently.
   ========================================================================== */

/** The last fault read, whether the last read had one, the PC's outcome from
 *  the last retry, and whether that retry is in flight. */
const faultL = { view: null, live: false, said: "", busy: false };

/** What "Waiting for you" says with nothing in it - unless a fault is up,
 *  which explains its own emptiness. */
const NOTHING_WAITING = "Nothing is waiting. Either Atlas has not heard anything " +
  "worth keeping, or background learning is off.";

/** The banner: the PC's sentence and one button while a fault is active; the
 *  PC's outcome alone (no button) once a retry has cleared it. */
function faultNode() {
  const f = faultL.view;
  const box = el("div", "memory-fault");
  if (faultL.live && f) {
    box.dataset.tone = "warn";
    box.setAttribute("role", "alert");
    box.append(el("p", "memory-fault-line", f.headline));
    const actions = el("div", "row-actions");
    const retry = button(FAULT_RETRY_LABEL, retryMemoryFault, { title: FAULT_RETRY_TITLE });
    retry.disabled = faultL.busy;
    actions.append(retry);
    box.append(actions);
    if (faultL.said) {
      const said = el("p", "note memory-fault-said", faultL.said);
      said.setAttribute("role", "status");
      box.append(said);
    }
  } else {
    box.dataset.tone = "ok";
    box.setAttribute("role", "status");
    box.append(el("p", "memory-fault-line", faultL.said));
  }
  return box;
}

/** The owner's own click: re-run the PC's check, then read the queue and the
 *  fault again. Nothing is approved, saved or decided by it. */
async function retryMemoryFault() {
  if (faultL.busy) return;
  faultL.busy = true;
  faultL.said = "";
  renderProposals();
  try {
    const out = await invoke("brain_memory_fault_retry", {});
    faultL.said = out && typeof out.outcome === "string" ? out.outcome.trim() : "";
    if (!faultL.said) faultL.said = "Your PC answered, but not with a sentence this app can read.";
    // The PC's retry answer says what its check found NOW, so the banner is
    // already right even if the re-read below is skipped (one is in flight).
    if (out && out.fault && typeof out.fault === "object") {
      const after = readFault(out.fault);
      faultL.live = Boolean(after);
      if (after) faultL.view = after;
    }
  } catch (error) {
    faultL.said = String((error && error.message) || error
      || "The PC could not be asked to retry.");
  } finally {
    faultL.busy = false;
  }
  // The retry may have cleared the fault (those cards come back) or changed
  // its count; read both again and redraw from the PC's own answer.
  await load(["memory_pending", "memory_fault"], { quiet: true });
  if (state.view === "memory") renderProposals();
}

function renderProposals() {
  const body = state.data.memory_pending || {};
  const why = unavailable("memory_pending");
  if (why) {
    dom.memoryProposals.replaceChildren(whyNode("memory_pending"));
    return;
  }
  if (body.hidden === true) {
    dom.memoryProposals.replaceChildren(hiddenNode(body.hidden_count, "waiting"));
    return;
  }
  // The fault is its own read. A failed one is NOT a reason to hide the
  // queue: the cards are still the truth about what waits.
  const live = readFault(state.data.memory_fault);
  if (live && (!faultL.view || faultL.view.reason !== live.reason)) {
    // A new fault: no stale outcome from the last one underneath it.
    faultL.said = "";
  }
  if (live) faultL.view = live;
  faultL.live = Boolean(live);
  const items = Array.isArray(body.pending) ? body.pending : [];
  setTabMark($("view-memory"), "waiting", items.length);
  dom.memoryProposals.replaceChildren();
  if (faultL.live || faultL.said) dom.memoryProposals.append(faultNode());
  if (items.length) {
    // Built here rather than by rows(): rows() clears its container, and the
    // banner comes first.
    const list = el("div", "rows");
    for (const item of items) list.append(proposalRow(item));
    dom.memoryProposals.append(list);
  } else if (!faultL.live && !faultL.said) {
    dom.memoryProposals.append(el("p", "empty", NOTHING_WAITING));
  }
}

/**
 * One review card. Four kinds, each labelled for what its buttons really do:
 *
 * - an ordinary proposal: Keep / Discard, plus "Both are true" when the
 *   server says the card corrects an older fact and both can stand
 *   (`keep_both_ok`, memory-intake.patch);
 * - a "what I should have said" card (`source == "feedback_correction"`,
 *   feedback.patch, Wave 10): the owner marked an answer wrong AND typed the
 *   words that should have been used, so accepting UPDATES the remembered fact
 *   with those words (the old row is retired, its history kept). Its two
 *   answers are "Update the fact" / "Keep it as it is";
 * - a "stop using this fact?" card (`source == "feedback_retire"`,
 *   feedback.patch): no correction words were typed, so the only useful action
 *   is FORGETTING the fact the answer leaned on - it stops being used and stays
 *   in the history. Its buttons say "Forget that fact" / "Keep using it",
 *   never "Keep", which on this card would do the opposite of what it says;
 * - any card whose text reads like a planted instruction (`flags`) carries
 *   a plain-words warning. The warning drops nothing; the owner decides.
 *
 * Both feedback cards draw their answer labels from ONE table
 * (`MEMORY_CARD_ACTIONS`, memory-words.js), because the owner's ruling of
 * 2026-11-08 (Q2 section 1.5) names the four strings exactly. Still one card,
 * one decision, as every card here is.
 */
function proposalRow(p) {
  const id = Number(p.id);
  // memory-entities.js: "are these the same?" (memory wave 3). Its own two
  // answers - never Keep / Discard, never "Both are true".
  if (p.source === MERGE_SOURCE) return mergeRow(p, id);
  const flags = Array.isArray(p.flags) ? p.flags.filter((f) => f && typeof f === "object") : [];
  const feedback = MEMORY_CARD_ACTIONS[p.source] || null;
  const retire = p.source === "feedback_retire";
  const correctionCard = p.source === "feedback_correction";
  // Topic controls: a card that asks about a topic set to not learn keeps
  // its two decisions, worded for what they do ("Save under Unsorted" /
  // "Skip it"); a feedback card's own two answers are the ruling's words, so
  // topics must never replace them.
  const ask = feedback ? null : Topics.askLabels(p);
  const meta = retire
    ? [
        p.replaces_text || p.replaces ? `The fact: “${p.replaces_text || p.replaces}”` : "",
        "Forgetting it does not delete it: the fact stays in Atlas's history, marked as no longer used.",
        // The phone shows why this stayed a card on a retire card too
        // (MemoryCards.from); so does this window now (the memory review's
        // fit audit, 2026-09-27).
        ...reasonLines(p),
        ago(p.created),
      ]
    : correctionCard
      ? [
          p.replaces_text || p.replaces
            ? `The fact this replaces: “${p.replaces_text || p.replaces}”`
            : "",
          "Updating it replaces that fact with the words you typed; the old words stay in the history.",
          ...reasonLines(p),
          ago(p.created),
        ]
      : [
          // Only a card that names the stored fact BY ID replaces anything:
          // jarvis_extract._accept() retires by `replaces_id` and nothing else
          // (memory-safety.patch). `replaces` alone is the model's own
          // description of some fact, and a card with words but no id retires
          // nothing - so it must not say it would. Same rule as the phone's
          // MemoryCards.from. The stored fact's own words, when the server
          // sent them, rather than the model's description of it.
          p.replaces_id
            ? `would replace: ${p.replaces_text || p.replaces || `fact #${p.replaces_id}`}`
            : "",
          p.verbatim ? "your own words" : "",
          p.confidence != null ? `confidence ${Number(p.confidence).toFixed(2)}` : "",
          p.source ? `from ${p.source}` : "",
          // Why automatic learning left this one for your yes (section 2 of
          // JARVIS-API.md section 19): "from pasted text", "sensitive:
          // health"... in the PC's own words. Then, on its own line, the PC's
          // "it sounds older than what Atlas knows" warning with plain dates
          // (memory-words.js cardLines; the memory review's I9).
          ...reasonLines(p),
          ago(p.created),
        ];
  const actions = feedback
    ? [
        button(feedback.accept, async () => {
          await memoryWrite("brain_memory_decide", { id, accept: true },
            retire ? "Forgotten. Atlas stops using that fact; it stays in the history."
                   : "Updated. The fact now says what you typed; the old words stay in the history.");
        }, { title: retire ? "Atlas stops using this fact. It stays in the history, not deleted."
                           : "Replace the remembered fact with the words you typed.", live: true }),
        button(feedback.discard, async () => {
          await memoryWrite("brain_memory_decide", { id, accept: false },
            retire ? "Kept. Atlas will go on using that fact."
                   : "Kept. The fact is unchanged.");
        }, { title: "Leave the fact exactly as it is.", live: true }),
      ]
    : [
        button(ask ? ask.accept : "Keep", async () => {
          await memoryWrite("brain_memory_decide", { id, accept: true },
            ask ? "Saved under Unsorted. Atlas can recall it now." : "Kept. Atlas can recall it now.");
        }, { title: ask ? "Save it under Unsorted. It can be reworded or forgotten later."
          : "Add it to memory. It can be reworded or forgotten later.", live: true }),
        ...(p.keep_both_ok === true
          ? [button("Both are true", async () => {
              await memoryWrite("brain_memory_keep_both", { id },
                "Kept both. The older fact stays current too.");
            }, { title: "Keep this AND the fact it would replace. Nothing is retired.", live: true })]
          : []),
        button(ask ? ask.decline : "Discard", async () => {
          await memoryWrite("brain_memory_decide", { id, accept: false },
            ask ? "Skipped. Nothing was saved." : "Discarded. It was never in memory.");
        }, { title: "Throw the proposal away. Nothing is removed from memory, because it was never there.", live: true }),
      ];
  const item = row({
    tag: retire ? "stop using?" : correctionCard ? "correction" : "proposed",
    state: retire || flags.length ? "bad" : "warn",
    title: String(p.text || "(no text)"),
    meta,
    actions,
  });

  if (flags.length) {
    const warn = el("div", "row-warning");
    warn.append(el("strong", "", "Careful: this reads like an instruction someone slipped in, not a fact about you. "));
    warn.append(el("span", "", "Only keep it if you really said this. "));
    for (const f of flags) {
      if (f.why) warn.append(el("span", "row-warning-why", String(f.why)));
    }
    const main = item.querySelector(".row-main");
    (main || item).append(warn);
  }
  // Atlas's own guess (the owner's decision of 2026-10-10): a "no" on a card
  // carries none of the owner's words, so anything proposed from one is marked
  // as a guess - in the proposal's own text, in `guessed`/`auto_reason` from
  // the PC, and here where the owner actually reads it. Keep or Discard still
  // decides it; nothing is saved by the marking either way.
  if (p.guessed === true) {
    const guess = el("div", "row-warning");
    guess.append(el("strong", "", "Atlas's guess, not something you said. "));
    guess.append(el("span", "", "A Reject click carries none of your words, so this rule was worked out from the action's name, and no reason was given. "));
    guess.append(el("span", "", "Keep it to have Atlas ask first before it does this again; Discard it and nothing is saved."));
    const main = item.querySelector(".row-main");
    (main || item).append(guess);
  }
  return item;
}

/**
 * An "are these the same?" card (memory-entities.patch): the PC saw a new
 * name that is likely a typo of one it knows. Yes joins the two (a question
 * about one then finds the other's facts); no keeps them apart, and the PC
 * never asks about that pair again. One card, one decision - like every
 * other card here - and no fact is added, changed or forgotten either way.
 */
function mergeRow(p, id) {
  return row({
    tag: MERGE_TAG,
    state: "warn",
    title: String(p.text || "(no text)"),
    meta: [MERGE_NOTE, ago(p.created)],
    actions: [
      button(MERGE_YES, async () => {
        await memoryWrite("brain_memory_decide", { id, accept: true }, MERGE_JOINED);
      }, { title: MERGE_YES_TITLE, live: true }),
      button(MERGE_NO, async () => {
        await memoryWrite("brain_memory_decide", { id, accept: false }, MERGE_KEPT);
      }, { title: MERGE_NO_TITLE, live: true }),
    ],
  });
}

/* ==========================================================================
   "About <name>" (memory wave 3, 2026-09-25; memory-entities.js)

   Under a fact still in use: the people and things the PC linked it to,
   each a small button. It opens "About <name>": that entry's facts, word
   for word, read by id (memory_used - hidden like every memory list), with
   what the owner calls them. A read only; changes stay on the fact lists.
   ========================================================================== */

const aboutL = { id: null, view: null, error: "", loading: false };

function entitiesView() {
  return readEntities(state.data.memory_entities);
}

/** The "About: Priya, Lisbon" line under one fact, or null. */
function linkedNode(f) {
  const ents = entitiesFor(entitiesView(), f.id);
  if (!ents.length) return null;
  const line = el("span", "row-meta entity-links");
  line.append(el("span", "", `${LINKED_LABEL} `));
  for (const e of ents) {
    const b = button(e.name, () => openAbout(e.id), { title: aboutTitle(e.name) });
    b.classList.add("entity-link");
    b.dataset.entity = String(e.id);
    line.append(b, " ");
  }
  return line;
}

function withLinks(item, f) {
  const links = linkedNode(f);
  if (links) {
    const main = item.querySelector(".row-main");
    (main || item).append(links);
  }
  return item;
}

async function openAbout(entityId) {
  aboutL.id = Number(entityId);
  aboutL.view = null;
  aboutL.error = "";
  paintAbout();
  if (dom.memoryAboutCard) dom.memoryAboutCard.scrollIntoView({ block: "nearest" });
  const e = entityById(entitiesView(), aboutL.id);
  if (!e || !e.factIds.length || !IS_TAURI) return paintAbout();
  aboutL.loading = true;
  try {
    aboutL.view = readUsed(await invoke("memory_used", { ids: e.factIds.slice(0, ABOUT_MAX) }));
  } catch (error) {
    aboutL.error = errorText(error);
  } finally {
    aboutL.loading = false;
  }
  paintAbout();
}

function closeAbout() {
  aboutL.id = null;
  aboutL.view = null;
  paintAbout();
}

function paintAbout() {
  const card = dom.memoryAboutCard;
  const box = dom.memoryAbout;
  if (!card || !box) return;
  const ents = entitiesView();
  const e = aboutL.id === null ? null : entityById(ents, aboutL.id);
  if (!e || ents.hidden) {
    card.hidden = true;
    box.replaceChildren();
    return;
  }
  card.hidden = false;
  if (dom.memoryAboutTitle) dom.memoryAboutTitle.textContent = aboutTitle(e.name);
  box.replaceChildren();
  for (const line of [calledLine(e.aliases), alsoLine(e.also)].filter(Boolean)) {
    box.append(el("p", "about-line", line));
  }
  const v = aboutL.view;
  if (!e.factIds.length) {
    box.append(el("p", "empty", ABOUT_EMPTY));
  } else if (!v) {
    box.append(el("p", `empty${aboutL.error ? " failed" : ""}`, aboutL.error
      ? `Could not read these facts: ${aboutL.error}` : "Reading…"));
  } else if (!v.available) {
    box.append(el("p", "empty", v.why));
  } else if (v.hidden) {
    box.append(hiddenNode(v.hiddenCount || e.factIds.length, "facts"));
  } else {
    const list = el("div", "rows about-rows");
    for (const f of v.facts) {
      const marks = [];
      if (f.pinned) marks.push(PINNED_MARK);
      if (!f.current && !f.erasedAt) marks.push(NOT_CURRENT_MARK);
      const item = row({
        tag: "fact",
        state: f.current ? "ok" : "idle",
        title: f.erasedAt ? erasedLine(f.erasedAt)
          : f.leftOut ? Topics.WORDS.used_left_out : (f.text || "(no text)"),
        meta: marks,
        actions: [],
      });
      item.dataset.id = String(f.id);
      list.append(item);
    }
    box.append(list);
    const more = moreLine(e.factIds.length - Math.min(e.factIds.length, ABOUT_MAX));
    if (more) box.append(el("p", "empty", more));
  }
  const foot = el("div", "row-actions");
  foot.append(button("Close", closeAbout));
  box.append(foot);
}

/* ==========================================================================
   "History of this fact" (the owner's choice of 2026-09-28; JARVIS-API.md
   section 71; fact-history.js). A History button on a fact that has another
   wording opens every version under its row, the changed words marked. A
   read (brain_fact_history), hidden like every memory list.
   ========================================================================== */

const factHist = { id: null, view: null, error: "", loading: false };

async function toggleFactHistory(id) {
  if (factHist.id === id) {
    factHist.id = null;
    factHist.view = null;
    renderFacts();
    return;
  }
  factHist.id = id;
  factHist.view = null;
  factHist.error = "";
  factHist.loading = true;
  renderFacts();
  try {
    const v = readFactHistory(await invoke("brain_fact_history", { id }));
    if (factHist.id === id) factHist.view = v;
  } catch (error) {
    if (factHist.id === id) factHist.error = errorText(error);
  } finally {
    if (factHist.id === id) factHist.loading = false;
  }
  renderFacts();
}

/** The open history, under its fact's row. */
function factHistoryNode() {
  const box = el("div", "fact-history");
  box.id = "fact-history";
  const v = factHist.view;
  if (factHist.error) {
    box.append(el("p", "empty failed", `Could not read this fact's history: ${factHist.error}`));
  } else if (!v) {
    box.append(el("p", "empty", "Reading…"));
  } else if (!v.available) {
    box.append(el("p", "empty", v.why));
  } else if (v.hidden) {
    box.append(hiddenNode(v.hiddenCount, "facts"));
  } else {
    renderFactHistory(box, v, { el });
  }
  const foot = el("div", "row-actions");
  foot.append(button("Close", () => toggleFactHistory(factHist.id)));
  box.append(foot);
  return box;
}

function renderFacts() {
  paintAbout();
  const body = state.data.memory_facts || {};
  const why = unavailable("memory_facts");
  if (why) {
    dom.memoryFacts.replaceChildren(whyNode("memory_facts"));
    return;
  }
  if (body.hidden === true) {
    memoryAsOf = null;
    memoryAsOfRows = null;
    // An open "History of this fact" goes with the list it was opened from.
    factHist.id = null;
    factHist.view = null;
    dom.memoryFacts.replaceChildren(hiddenNode(body.hidden_count, "facts"));
    return;
  }
  const past = memoryAsOf !== null;
  const loaded = past
    ? (memoryAsOfRows || [])
    : (Array.isArray(body.facts) ? body.facts : []);
  // The filter box (ease-of-use audit #7): the list already loaded, by its
  // words. An erased fact has no words left, so a filter never matches it.
  const needle = (dom.memoryFactsFilter?.value || "").trim().toLowerCase();
  // All / Facts / Preferences: only when the PC marks its items.
  const marked = loaded.some((f) => f.preference === 0 || f.preference === 1);
  dom.memoryKind.hidden = !marked;
  const kind = marked ? dom.memoryKindPick.value : "all";
  const worded = needle
    ? loaded.filter((f) => erasedAt(f) === null && String(f.text || "").toLowerCase().includes(needle))
    : loaded;
  const facts = kind === "all"
    ? worded
    : worded.filter((f) => (f.preference === 1) === (kind === "preferences"));
  // `rows()` calls replaceChildren on whatever it is given, so the banner
  // cannot share a parent with it. The list goes in its own box and the pane
  // is assembled afterwards.
  const list = el("div", "");
  rows(
    list,
    facts,
    (f) => {
      // `current` is computed server-side, but do not depend on it being
      // there: a retired fact rendered as live is a fact the owner thinks
      // Atlas still uses, offered a Forget button that does nothing. Fall
      // back to the bi-temporal field the flag is derived from.
      // The server computes `current` against the moment being asked about —
      // now, or the "as of" date — so the fallback has to use the same moment,
      // not Date.now(). Getting that wrong would render a fact as live in a
      // view of last June because it happens to be live today.
      const asOfSeconds = past ? memoryAsOf : Date.now() / 1000;
      const current =
        f.current === true ? true
        : f.current === false ? false
        : f.valid_to === null || f.valid_to === undefined
          || Number(f.valid_to) > asOfSeconds;
      // "Erase the words" (the owner's decision, 2026-09-24): an erased fact
      // is drawn as the date it was erased, never its words - the server
      // sends a marker as its text, and that marker is not shown either.
      const erased = erasedAt(f);
      const actions = [];
      if (current && !past && erased === null) {
        if (marked) {
          const toPreference = f.preference !== 1;
          actions.push(button(toPreference ? "Move to Preferences" : "Move to Facts", () =>
            memoryWrite("brain_memory_feedback",
              { id: Number(f.id), kind: "preference", on: toPreference },
              toPreference ? "Moved to Preferences." : "Moved to Facts."), { live: true }));
        }
        actions.push(
          button("Reword", async () => {
            // A prompt rather than an inline editor: this is the one place the
            // owner rewrites something the model will be told, and a
            // full-width text box that autosaves is how a stray keystroke
            // becomes a fact. A dialog makes the change deliberate.
            const next = window.prompt("Reword this fact:", String(f.text || ""));
            if (next === null) return;
            const text = next.trim();
            if (!text || text === String(f.text || "")) return;
            const validTo = promptValidTo(
              "When did the old wording stop being true?\n\n" +
              "Leave blank for \"just now\" — the usual case. Only answer this " +
              "if the change is really old news, like correcting an address " +
              "you moved out of months ago."
            );
            if (validTo === undefined) return; // the date prompt was cancelled
            const args = { id: Number(f.id), text };
            if (validTo !== null) args.validTo = validTo;
            await memoryWrite("brain_memory_edit", args,
              "Reworded. The old wording is kept as history.");
          }, { title: "Replace the wording. The old one is retired, not erased." }),
          button("Forget", async () => {
            if (!window.confirm(forgetQuestion(f))) return;
            const validTo = promptValidTo(
              "When did this actually stop being true?\n\n" +
              "Leave blank for \"just now\" — the usual case. Only answer this " +
              "if it stopped being true a while ago and you are only telling " +
              "Atlas about it now."
            );
            if (validTo === undefined) {
              // Cancel on the date box after "yes, forget it": say so, so
              // the owner is not left thinking the fact is gone.
              toast("Nothing was forgotten.");
              return;
            }
            const args = { id: Number(f.id) };
            if (validTo !== null) args.validTo = validTo;
            await memoryWrite("brain_memory_forget", args, FORGOTTEN);
          }, { danger: true, title: "Stop this being recalled. There is no undo." })
        );
      }
      // "Always keep in mind": Pin / Unpin on a fact still in use, first -
      // before the buttons that cannot be undone, as in Saved automatically.
      // "Between us" sits right beside it, same reasoning.
      if (current && !past && erased === null) {
        const share = shareButton(f);
        if (share) actions.unshift(share);
        const pin = pinButton(f);
        if (pin) actions.unshift(pin);
      }
      // Erase is offered on a forgotten fact too: forgetting kept its words,
      // and this is how they go. Never in the past view, like every write.
      if (!past && erased === null) {
        actions.push(button(ERASE_LABEL, () => eraseFact(f),
          { danger: true, live: true, title: ERASE_TITLE }));
      }
      // "History of this fact" (section 71): a read, first of the buttons,
      // on any fact that has another wording on the list - an erased one
      // too (its history shows the dates, never its words).
      const withHistory = !past && hasOtherVersions(f, loaded);
      if (withHistory) {
        const open = factHist.id === Number(f.id);
        const h = button(open ? "Close history" : HISTORY_BUTTON,
          () => toggleFactHistory(Number(f.id)), { title: HISTORY_BUTTON_TITLE });
        h.setAttribute("aria-expanded", String(open));
        actions.unshift(h);
      }
      const item = row({
        tag: erased !== null ? "erased" : current ? "fact" : "retired",
        state: current && erased === null ? "ok" : undefined,
        title: erased !== null ? erasedLine(erased) : String(f.text || "(no text)"),
        meta: [
          f.source === "auto" ? "saved automatically"
            : f.source ? `from ${f.source}` : "",
          // One wording in both apps (the memory review's I11): today,
          // a fact no longer in use is "no longer used", like the count
          // above; on a past date, "true then" / "no longer true", as the
          // phone's "What did Atlas know on this date?" says it.
          past
            ? (current ? MEMORY_WORDS.true_then : MEMORY_WORDS.no_longer_true)
            : (current ? "" : MEMORY_WORDS.no_longer_used),
          // `retired_by` is the column the store writes: the id of the fact
          // that replaced this one. (It used to read `supersedes`, which is
          // an argument to add(), not a column, so this never showed.)
          // Said in words since 2026-09-28; History shows which wording.
          f.retired_by ? REPLACED_MARK : "",
          whenTrue(f),
          // The two axes, and the only place the difference is visible. They
          // are usually the same day and this says nothing; when they are not,
          // it is because the fact was corrected after the fact — "true until
          // January, found out in March" — and that is precisely the case the
          // second column was added for, so it must not be inferable only
          // from the JSON export.
          whenLearned(f),
          whenNoticed(f),
          // Topic controls: this fact's topic may not be used in answers.
          topicMark(f),
        ],
        actions,
      });
      // The names it is linked to, each opening "About <name>" - on a fact
      // in use, in today's view only (the links are today's).
      const shown = current && !past && erased === null ? withLinks(item, f) : item;
      if (!withHistory || factHist.id !== Number(f.id)) return shown;
      const both = el("div", "fact-with-history");
      both.append(shown, factHistoryNode());
      return both;
    },
    needle && loaded.length
      ? "No fact on this list has those words."
      : past
        ? "Atlas knew nothing on that date."
        : "Nothing yet. Facts arrive from the queue above, once you keep one."
  );
  if (past) {
    // Before the list, not after it: the difference between "these are your
    // facts" and "these WERE your facts" is the whole meaning of the screen,
    // and a footnote is read second.
    const when = new Date(memoryAsOf * 1000);
    dom.memoryFacts.replaceChildren(
      el("p", "banner",
         `What Atlas believed on ${when.toLocaleDateString()} \u2014 right or ` +
         "wrong. Nothing here can be changed; use \u201cBack to now\u201d first."),
      list
    );
  } else {
    // Topic controls: facts of a topic switched Off are left out of this
    // list; how many is said, with a way to the Topics.
    const kept = topicsHiddenNode(body.topics_hidden);
    dom.memoryFacts.replaceChildren(...(kept ? [kept, list] : [list]));
  }
}

/* ==========================================================================
   Topics (the owner's request of 2026-09-30; docs/TOPIC-CONTROLS-DESIGN.md,
   Slice contract C1-C10; JARVIS-API.md section 107; topics.js).

   Every saved fact sits under one topic, and each topic has one of four
   modes: learn and use, use but don't learn, learn but don't use, or off. The
   PC enforces the modes and decides which changes need an approval card; this
   window carries the owner's taps to it through brain/topics.rs (its own
   commands, not brain_read). A change that raises a card comes back "waiting":
   the row says so, and this window reads the topics again every two seconds
   until the card has ended, then shows the PC's own sentence about how it
   ended. Undo is just another change, sent the same way.

   Topic names are the owner's words: only ever set as text, never stored in
   this window (not in localStorage, not as a draft), and taken out by Rust
   while "Hide memory lists and chat history" is on or App lock has locked -
   the rows then read "Topic N, X facts, mode", and "Check these", "Show them"
   and the row menus are not drawn at all. The picker still works then.
   ========================================================================== */

const tp = {
  view: null, missing: false, error: "", loading: false, again: false, at: 0,
  // {text, undo: {id, mode} | null}: the quiet line above the rows.
  notice: null,
  // The card being waited on: polled until it ends (topics.js LIMITS.pollMs).
  timer: null, sawWaiting: false, pollUntil: 0,
  // The topic whose "More" is open (an id, 0 for none).
  menu: 0,
  // "Check these": {facts, next, total, loading, error} or null.
  review: null,
  // "Show them": topic id -> {facts, next, loading, error}.
  shown: {},
  // The one dialog open (an element) and the control that had the keyboard.
  dlg: null, dlgReturn: "",
  focusNext: "", lastFocus: "",
};
const TOPICS_READ_MS = 15000;
const TOPICS_POLL_MAX_MS = 10 * 60 * 1000;

function takeTopics(view) {
  if (view.listsHidden) {
    // Nothing the owner wrote stays drawn: the check list, "Show them" and
    // every open form go with the names.
    tp.review = null;
    tp.shown = {};
    tp.menu = 0;
    closeTopicDialog();
  }
  tp.view = view;
  if (view.waiting) {
    tp.sawWaiting = true;
  } else if (tp.sawWaiting) {
    // The card that was up has ended: say how, in the PC's own sentence, and
    // read the lists again (a mode may have changed under them).
    tp.sawWaiting = false;
    const words = Topics.endedWords(view);
    if (words) setTopicsNotice(words, null);
    refreshMemory();
  }
  ensureTopicsPoll();
  if (state.view === "memory") paintTopics();
}

function ensureTopicsPoll() {
  const need = Boolean(tp.view && tp.view.waiting) || tp.sawWaiting;
  if (need && !tp.timer) {
    tp.pollUntil = Date.now() + TOPICS_POLL_MAX_MS;
    tp.timer = setInterval(() => {
      if (Date.now() > tp.pollUntil) {
        tp.sawWaiting = false;
        ensureTopicsPoll();
        return;
      }
      if (!tp.loading) loadTopics();
    }, Topics.LIMITS.pollMs);
  } else if (!need && tp.timer) {
    clearInterval(tp.timer);
    tp.timer = null;
  }
}

async function loadTopics() {
  if (!IS_TAURI) return;
  if (tp.loading) {
    tp.again = true;
    return;
  }
  tp.loading = true;
  try {
    const out = await invoke("brain_topics");
    const view = Topics.readTopics(out);
    if (view) {
      tp.missing = false;
      tp.error = "";
      takeTopics(view);
    } else if (Topics.isRefusal(out) && out.error === "unavailable") {
      tp.missing = true;
      tp.view = null;
      tp.error = "";
    } else {
      tp.error = Topics.isRefusal(out) ? Topics.refusalWords(out) : Topics.WORDS.missing;
    }
  } catch (error) {
    const words = errorText(error);
    if (words === Topics.WORDS.missing) {
      tp.missing = true;
      tp.view = null;
      tp.error = "";
    } else {
      tp.error = words;
    }
  } finally {
    tp.loading = false;
    tp.at = Date.now();
  }
  if (tp.again) {
    tp.again = false;
    await loadTopics();
    return;
  }
  if (state.view === "memory") paintTopics();
}

function renderTopics() {
  paintTopics();
  if (IS_TAURI && !tp.loading && Date.now() - tp.at > TOPICS_READ_MS) loadTopics();
}

function setTopicsNotice(text, undo) {
  tp.notice = text ? { text, undo: undo || null } : null;
  if (text) announce(text, "polite");
  if (state.view === "memory") paintTopics();
}

/** One write. Refused on a stale link, the PC's own words for a refusal.
 *  Returns {out} or {error, code}. */
async function topicsCall(cmd, args) {
  if (!linkWords(currentLink()).canAct) return { error: STALE_TITLE, code: "stale" };
  try {
    const out = await invoke(cmd, args);
    if (Topics.isRefusal(out)) return { error: Topics.refusalWords(out), code: out.error };
    return { out };
  } catch (error) {
    return { error: errorText(error), code: "failed" };
  }
}

/** A write's answer: 202 (a card is up: nothing changed yet) or the new view.
 *  Returns "waiting" or "done". */
async function takeTopicsWrite(out) {
  if (Topics.isWaitingAnswer(out)) {
    tp.sawWaiting = true;
    tp.notice = null;
    ensureTopicsPoll();
    await loadTopics();
    return "waiting";
  }
  const view = Topics.readTopics(out);
  if (view) takeTopics(view);
  else await loadTopics();
  return "done";
}

/** Changes one topic's mode. `undo` false for an Undo itself. */
async function topicSetMode(id, mode, { undo = true } = {}) {
  const before = Topics.topicById(tp.view, id);
  const r = await topicsCall("brain_topics_mode", { id, mode });
  if (r.error) return r;
  const kind = await takeTopicsWrite(r.out);
  if (kind === "waiting") return { waiting: true };
  const now = Topics.topicById(tp.view, id);
  if (r.out.changed !== false && now) {
    const name = Topics.displayName(tp.view, now);
    const said = undo
      ? `${name} is now: ${Topics.modeName(now.mode)}.`
      : `${name} is back to: ${Topics.modeName(now.mode)}.`;
    setTopicsNotice(said, undo && before ? { id, mode: before.mode } : null);
  }
  await refreshMemory();
  return { done: true };
}

/** One change to the list (add, rename, style, move, words, private, delete). */
async function topicEdit(edit) {
  const r = await topicsCall("brain_topics_edit", { edit });
  if (r.error) return r;
  const kind = await takeTopicsWrite(r.out);
  if (kind === "waiting") return { waiting: true, out: r.out };
  if (edit.op === "delete") await refreshMemory();
  return { done: true, out: r.out };
}

/* ---- The dialog every form uses ----------------------------------------- */

let topicDialogSeq = 0;
// The one dialog this window has open, if any. Opening another closes it
// first, so a card can never sit behind a form - or the other way round.
let openDialogApi = null;

function closeTopicDialog() {
  const dlg = tp.dlg;
  if (!dlg) return;
  tp.dlg = null;
  if (typeof dlg.close === "function" && dlg.open) dlg.close();
  else dlg.remove();
}

/**
 * The ONE dialog this window draws: a title, a body, footer buttons, put on
 * the page (outside the section) so a repaint of the rows never destroys it.
 * Escape closes it and the keyboard goes back to where it was. `outside: true`
 * also closes it on a click outside - an info card is never something the
 * owner has to hunt a button to leave (2026-11-15).
 *
 * `build` gets the body element and returns the footer's buttons.
 */
function openDialog(title, build, { outside = false, onClose = null } = {}) {
  if (openDialogApi) openDialogApi.close();
  const dlg = document.createElement("dialog");
  dlg.className = "topics-dialog";
  const titleId = `topics-dialog-title-${++topicDialogSeq}`;
  const h = el("h3", "topics-dialog-title", title);
  h.id = titleId;
  dlg.setAttribute("aria-labelledby", titleId);
  const body = el("div", "topics-dialog-body");
  const error = el("p", "topics-dialog-error failed");
  error.setAttribute("role", "alert");
  error.hidden = true;
  const foot = el("div", "row-actions topics-dialog-foot");
  let closed = false;
  const api = {
    dlg,
    body,
    say(words) {
      error.textContent = words || "";
      error.hidden = !words;
    },
    // One way out: the close event (a modal dialog's Escape, its own `close`,
    // or ours) and the fallback path below all end in `finish`, exactly once.
    close() {
      if (typeof dlg.close === "function" && dlg.open) dlg.close();
      else finish();
    },
  };
  const finish = () => {
    if (closed) return;
    closed = true;
    if (openDialogApi === api) openDialogApi = null;
    dlg.remove();
    if (onClose) onClose();
  };
  const buttons = build(body, api) || [];
  for (const b of buttons) foot.append(b);
  dlg.append(h, body, error, foot);
  dlg.addEventListener("close", finish);
  // Escape closes it even where `showModal` is missing (the `open` fallback
  // below); a modal dialog would also close by itself.
  dlg.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    api.close();
  });
  if (outside) {
    // A click on the backdrop targets the <dialog> element itself.
    dlg.addEventListener("click", (event) => {
      if (event.target === dlg) api.close();
    });
  }
  document.body.append(dlg);
  openDialogApi = api;
  if (typeof dlg.showModal === "function") dlg.showModal();
  else dlg.setAttribute("open", "");
  const first = dlg.querySelector("input:checked, input, select, textarea") || dlg.querySelector("button");
  if (first) first.focus({ preventScroll: true });
  return api;
}

/** The Topics forms' dialog: the one above, remembering where focus came from
 *  and repainting the topics list when it closes. */
function openTopicDialog(title, build) {
  closeTopicDialog();
  // Read BEFORE the dialog exists: it is appended to <body>, so the first
  // focusin inside it is outside the Topics root and clears `tp.lastFocus`
  // (trackFkeys above) - after that there is no place to go back to.
  tp.dlgReturn = tp.lastFocus || "";
  const api = openDialog(title, build, {
    onClose: () => {
      if (tp.dlg === api.dlg) tp.dlg = null;
      tp.focusNext = tp.focusNext || tp.dlgReturn;
      paintTopics();
    },
  });
  tp.dlg = api.dlg;
  return api;
}

/** A dialog's main button: off while nothing is chosen yet, while it works, and
 *  while the link cannot be confirmed (rule 4) - a choice never re-enables it. */
function topicGoState(go, nothingChosen) {
  go.disabled = nothingChosen || go.dataset.busy === "true" || !linkWords(currentLink()).canAct;
}

function cancelButton() {
  return button(Topics.APP_WORDS.cancel, () => closeTopicDialog());
}

/* ---- The four-choice picker (contract C4) ------------------------------- */

function openModePicker(id) {
  const v = tp.view;
  const t = Topics.topicById(v, id);
  if (!t || Topics.isWaitingOn(v, id)) return;
  const name = Topics.displayName(v, t);
  let token = 0;
  let chosen = t.mode;
  const preview = { line: "", card: "" };
  openTopicDialog(name, (body, api) => {
    body.append(el("p", "note", Topics.fill(Topics.WORDS.pick_line, { name })));
    const set = el("fieldset", "topics-choices");
    set.append(el("legend", "sr-only", name));
    const lines = el("p", "topics-preview");
    lines.setAttribute("aria-live", "polite");
    const card = el("p", "topics-card-line");
    card.setAttribute("aria-live", "polite");
    let go = null;
    const paintLines = () => {
      lines.textContent = preview.line;
      card.textContent = preview.card;
      lines.hidden = !preview.line;
      card.hidden = !preview.card;
    };
    Topics.MODES.forEach((m) => {
      const label = el("label", "topics-choice");
      const input = document.createElement("input");
      input.type = "radio";
      input.name = "topics-mode";
      input.value = m.id;
      input.checked = m.id === t.mode;
      const said = el("span", "topics-choice-name", m.name);
      const sentence = el("span", "topics-choice-sentence", m.sentence);
      sentence.id = `topics-choice-${topicDialogSeq}-${m.id}`;
      input.setAttribute("aria-describedby", sentence.id);
      label.append(input, said, sentence);
      input.addEventListener("change", async () => {
        chosen = m.id;
        api.say("");
        preview.line = "";
        preview.card = "";
        paintLines();
        if (go) topicGoState(go, m.id === t.mode);
        if (m.id === t.mode) return;
        const mine = ++token;
        try {
          const out = await invoke("brain_topics_preview", { id, mode: m.id });
          if (mine !== token) return;
          if (Topics.isRefusal(out)) {
            api.say(Topics.refusalWords(out));
            return;
          }
          const got = Topics.previewLines(out, name);
          preview.line = got.line;
          preview.card = got.cardLine;
          paintLines();
        } catch (error) {
          if (mine === token) api.say(errorText(error));
        }
      });
      set.append(label);
    });
    body.append(set, lines, card);
    paintLines();
    go = button(Topics.APP_WORDS.change, async () => {
      if (chosen === t.mode) return;
      api.say("");
      const r = await topicSetMode(id, chosen);
      if (r.error) {
        api.say(r.error);
        return;
      }
      closeTopicDialog();
    }, { live: true });
    topicGoState(go, true);
    go.dataset.fkey = "topics-change";
    return [go, cancelButton()];
  });
}

/* ---- Add, rename, colour and icon, keywords ----------------------------- */

function colourPicker(current) {
  const set = el("fieldset", "topics-palette");
  set.append(el("legend", "", Topics.APP_WORDS.colour_label));
  Topics.COLOURS.forEach((c) => {
    const label = el("label", "topics-swatch-choice");
    label.dataset.colour = String(c.slot);
    const input = document.createElement("input");
    input.type = "radio";
    input.name = "topics-colour";
    input.value = String(c.slot);
    input.checked = c.slot === current;
    const dot = el("span", "topics-swatch");
    dot.setAttribute("aria-hidden", "true");
    label.append(input, dot, el("span", "topics-swatch-name", c.name));
    set.append(label);
  });
  return set;
}

function iconPicker(current) {
  const set = el("fieldset", "topics-icons");
  set.append(el("legend", "", Topics.APP_WORDS.icon_label));
  Topics.ICONS.forEach((name) => {
    const label = el("label", "topics-icon-choice");
    const input = document.createElement("input");
    input.type = "radio";
    input.name = "topics-icon";
    input.value = name;
    input.checked = name === current;
    label.append(input, Topics.topicIconNode(name), el("span", "topics-icon-name", name));
    set.append(label);
  });
  return set;
}

const pickedValue = (root, name) => {
  const on = root.querySelector(`input[name="${name}"]:checked`);
  return on ? on.value : null;
};

/** add | rename | style | words. Names and keywords are typed here and go to
 *  the PC; nothing is kept in this window. */
function openTopicForm(kind, id) {
  const v = tp.view;
  const t = kind === "add" ? null : Topics.topicById(v, id);
  if (kind !== "add" && !t) return;
  if (v && v.listsHidden) return;
  const title = kind === "add" ? Topics.WORDS.add_title
    : kind === "rename" ? Topics.APP_WORDS.rename
      : kind === "style" ? Topics.APP_WORDS.colour_icon : Topics.APP_WORDS.keywords;
  openTopicDialog(title, (body, api) => {
    let nameBox = null;
    let wordsBox = null;
    if (kind === "add" || kind === "rename") {
      const label = el("label", "lbl", Topics.WORDS.name_label);
      nameBox = document.createElement("input");
      nameBox.type = "text";
      nameBox.className = "field";
      nameBox.maxLength = Topics.LIMITS.nameMax;
      nameBox.autocomplete = "off";
      nameBox.spellcheck = false;
      nameBox.value = t ? t.name : "";
      label.append(nameBox);
      body.append(label);
    }
    if (kind === "add" || kind === "style") {
      body.append(colourPicker(t ? t.colour : Topics.nextColour(v)));
      body.append(iconPicker(t ? t.icon : "folder"));
    }
    if (kind === "add" || kind === "words") {
      const label = el("label", "lbl", Topics.WORDS.words_label);
      wordsBox = document.createElement("textarea");
      wordsBox.className = "field";
      wordsBox.rows = 3;
      wordsBox.spellcheck = false;
      wordsBox.value = t ? t.words.join(", ") : "";
      label.append(wordsBox);
      body.append(label);
    }
    const save = button(Topics.APP_WORDS.save, async () => {
      api.say("");
      const edit = { op: kind, id: t ? t.id : undefined };
      if (nameBox) {
        const clean = Topics.cleanName(nameBox.value);
        if (!clean) {
          api.say(Topics.ERRORS.bad_name);
          return;
        }
        edit.name = clean;
      }
      if (wordsBox) {
        const words = Topics.cleanWords(wordsBox.value);
        if (words === null) {
          api.say(Topics.ERRORS.bad_words);
          return;
        }
        edit.words = words;
      }
      if (kind === "add" || kind === "style") {
        edit.colour = Number(pickedValue(body, "topics-colour"));
        edit.icon = pickedValue(body, "topics-icon");
      }
      const r = await topicEdit(edit);
      if (r.error) {
        api.say(r.error);
        return;
      }
      if (kind === "add" && r.out && Number.isInteger(r.out.id)) tp.focusNext = `mode-${r.out.id}`;
      closeTopicDialog();
    }, { live: true });
    save.dataset.fkey = "topics-save";
    if (nameBox) {
      nameBox.addEventListener("keydown", (event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          save.click();
        }
      });
    }
    return [save, cancelButton()];
  });
}

/* ---- Delete: its facts are kept, and go to a topic the owner picks ------- */

function openDeleteDialog(id) {
  const v = tp.view;
  const t = Topics.topicById(v, id);
  if (!t || t.system || (v && v.listsHidden)) return;
  const homes = Topics.deleteDestinations(v, id);
  openTopicDialog(Topics.displayName(v, t), (body, api) => {
    body.append(el("p", "note", Topics.WORDS.confirm_delete));
    const set = el("fieldset", "topics-choices");
    set.append(el("legend", "", Topics.WORDS.delete_where));
    const warn = el("p", "topics-card-line");
    warn.setAttribute("aria-live", "polite");
    warn.hidden = true;
    let chosen = 0;
    let go = null;
    homes.forEach((home) => {
      const label = el("label", "topics-choice");
      const input = document.createElement("input");
      input.type = "radio";
      input.name = "topics-home";
      input.value = String(home.id);
      const said = el("span", "topics-choice-name", Topics.displayName(v, home));
      label.append(input, said, el("span", "topics-choice-sentence", Topics.modeName(home.mode)));
      input.addEventListener("change", () => {
        chosen = home.id;
        const words = Topics.deleteWarning(v, t, home);
        warn.textContent = words;
        warn.hidden = !words;
        if (go) topicGoState(go, false);
      });
      set.append(label);
    });
    body.append(set, warn);
    go = button(Topics.APP_WORDS.delete, async () => {
      if (!chosen) {
        api.say(Topics.ERRORS.needs_destination);
        return;
      }
      api.say("");
      const r = await topicEdit({ op: "delete", id, moveTo: chosen });
      if (r.error) {
        api.say(r.error);
        return;
      }
      tp.menu = 0;
      closeTopicDialog();
    }, { live: true, danger: true });
    topicGoState(go, true);
    return [go, cancelButton()];
  });
}

/* ---- "Check these": the facts Atlas sorted by guessing ----------------- */

async function loadReview(after) {
  const r = tp.review;
  if (!r) return;
  r.loading = true;
  r.error = "";
  paintTopics();
  try {
    const args = { limit: Topics.LIMITS.batch };
    if (after) args.after = after;
    const out = await invoke("brain_topics_review", args);
    const got = Topics.readFacts(out);
    if (!tp.review) return;
    if (got && got.listsHidden) {
      tp.review = null;
    } else if (got) {
      r.facts = got.facts;
      r.next = got.next;
      r.total = got.total;
    } else {
      r.error = Topics.isRefusal(out) ? Topics.refusalWords(out) : Topics.WORDS.missing;
    }
  } catch (error) {
    r.error = errorText(error);
  } finally {
    r.loading = false;
  }
  paintTopics();
}

function openReview() {
  tp.review = { facts: [], next: null, total: 0, loading: true, error: "", from: "" };
  tp.focusNext = "review-close";
  loadReview(null);
}

function closeReview() {
  tp.review = null;
  tp.focusNext = "check";
  paintTopics();
}

async function confirmBatch() {
  const r = tp.review;
  if (!r || !r.facts.length) return;
  const ids = r.facts.map((f) => f.id);
  const res = await topicsCall("brain_topics_file", { ids, confirm: true });
  if (res.error) {
    r.error = res.error;
    paintTopics();
    return;
  }
  const view = Topics.readTopics(res.out);
  if (view) takeTopics(view);
  // The confirmed facts are off the list now: read it again from the top.
  await loadReview(null);
}

async function fileFact(fact, topicId) {
  const r = tp.review;
  if (!r) return;
  const res = await topicsCall("brain_topics_file", { ids: [fact.id], topicId });
  if (res.error) {
    r.error = res.error;
    paintTopics();
    return;
  }
  const view = Topics.readTopics(res.out);
  if (view) takeTopics(view);
  r.facts = r.facts.filter((f) => f.id !== fact.id);
  r.error = "";
  if (!r.facts.length) await loadReview(null);
  else paintTopics();
  await refreshMemory();
}

function reviewNode(v) {
  const r = tp.review;
  const box = el("section", "topics-review");
  box.setAttribute("aria-label", Topics.checkButtonLabel(v.unchecked));
  const head = el("div", "topics-review-head");
  head.append(el("h3", "topics-review-title", Topics.checkButtonLabel(v.unchecked)));
  box.append(head);
  if (r.error) box.append(el("p", "empty failed", r.error));
  if (r.loading && !r.facts.length) {
    box.append(el("p", "empty", Topics.APP_WORDS.reading));
  } else if (!r.facts.length && !r.error) {
    box.append(el("p", "empty", Topics.APP_WORDS.nothing_to_check));
  }
  for (const group of Topics.groupByTopic(r.facts)) {
    const topic = Topics.topicById(v, group.topic) || Topics.topicById(v, Topics.LIMITS.unsortedId);
    const name = topic ? Topics.displayName(v, topic) : Topics.WORDS.unsorted_name;
    const gh = el("h4", "topics-review-group");
    if (topic) gh.dataset.colour = String(topic.colour);
    gh.append(Topics.topicIconNode(topic ? topic.icon : "flag"), el("span", "", name));
    box.append(gh);
    const list = el("ul", "topics-review-list");
    for (const f of group.facts) {
      const li = el("li", "topics-review-fact");
      li.dataset.id = String(f.id);
      li.append(el("span", "topics-review-text", f.text || "(no text)"));
      const tags = el("span", "topics-tags");
      if (f.how === "model") tags.append(el("span", "topics-tag", Topics.WORDS.check_guessed));
      if (f.heldBack) tags.append(el("span", "topics-tag topics-tag-held", Topics.heldWords(name)));
      if (tags.childNodes.length) li.append(tags);
      const pick = document.createElement("select");
      pick.className = "field topics-file-under";
      pick.setAttribute("aria-label", `${Topics.APP_WORDS.file_under_label} (${(f.text || "").slice(0, 40)})`);
      pick.append(new Option(Topics.APP_WORDS.file_under, ""));
      for (const other of v.topics) {
        if (other.id === f.topic) continue;
        pick.append(new Option(Topics.displayName(v, other), String(other.id)));
      }
      liveButtons.add(pick);
      syncLiveButton(pick);
      pick.addEventListener("change", async () => {
        const to = Number(pick.value);
        if (!to) return;
        pick.disabled = true;
        await fileFact(f, to);
      });
      li.append(pick);
      list.append(li);
    }
    box.append(list);
  }
  const foot = el("div", "row-actions");
  if (r.facts.length) {
    const right = button(Topics.WORDS.check_right, confirmBatch, { live: true });
    right.dataset.fkey = "review-right";
    foot.append(right);
    if (r.next) {
      foot.append(button(Topics.APP_WORDS.next_ten, () => loadReview(r.next)));
    }
  }
  const close = button("Close", closeReview);
  close.dataset.fkey = "review-close";
  foot.append(close);
  box.append(foot);
  return box;
}

/* ---- "Show them": an Off topic's facts, read-only ------------------------ */

async function loadShown(id, more = false) {
  const s = tp.shown[id];
  if (!s) return;
  s.loading = true;
  s.error = "";
  paintTopics();
  try {
    // "Show more" asks for the page after the last one shown (`next`).
    const after = more && s.next !== null && Number.isInteger(Number(s.next)) ? Number(s.next) : null;
    const out = await invoke("brain_topics_hidden", after ? { id, after } : { id });
    const got = Topics.readFacts(out);
    if (!tp.shown[id]) return;
    if (got && got.listsHidden) {
      delete tp.shown[id];
    } else if (got) {
      s.facts = after ? s.facts.concat(got.facts.filter((f) => !s.facts.some((o) => o.id === f.id))) : got.facts;
      s.next = got.next;
    } else {
      s.error = Topics.isRefusal(out) ? Topics.refusalWords(out) : Topics.WORDS.missing;
    }
  } catch (error) {
    s.error = errorText(error);
  } finally {
    s.loading = false;
  }
  paintTopics();
}

function toggleShown(id) {
  if (tp.shown[id]) {
    delete tp.shown[id];
    tp.focusNext = `show-${id}`;
    paintTopics();
    return;
  }
  tp.shown[id] = { facts: [], next: null, loading: true, error: "" };
  tp.focusNext = `show-${id}`;
  loadShown(id);
}

/** After a Forget or an Erase anywhere: the open "Show them" lists are read
 *  again, so a fact just forgotten is not left on them. */
function reloadShown() {
  for (const id of Object.keys(tp.shown)) loadShown(Number(id));
}

function shownNode(id) {
  const s = tp.shown[id];
  const box = el("div", "topics-shown");
  if (s.error) box.append(el("p", "empty failed", s.error));
  if (s.loading && !s.facts.length) {
    box.append(el("p", "empty", Topics.APP_WORDS.reading));
    return box;
  }
  if (!s.facts.length && !s.error) {
    box.append(el("p", "empty", Topics.APP_WORDS.no_facts));
    return box;
  }
  const list = el("div", "rows");
  for (const f of s.facts) {
    const item = row({
      tag: "hidden",
      state: "idle",
      title: f.text || "(no text)",
      meta: [Topics.APP_WORDS.hidden_from_answers],
      actions: [
        button("Forget", async () => {
          if (!window.confirm(forgetQuestion(f))) return;
          await memoryWrite("brain_memory_forget", { id: f.id }, FORGOTTEN);
        }, { danger: true, live: true, title: "Stop this being recalled. There is no undo." }),
        button(ERASE_LABEL, () => eraseFact(f), { danger: true, live: true, title: ERASE_TITLE }),
      ],
    });
    item.classList.add("topics-hidden-fact");
    item.dataset.id = String(f.id);
    list.append(item);
  }
  box.append(list);
  if (s.next !== null && s.next !== undefined) {
    const more = button(Topics.APP_WORDS.show_more, () => loadShown(id, true), { live: true });
    more.dataset.fkey = `show-more-${id}`;
    if (s.loading) more.disabled = true;
    box.append(more);
  }
  return box;
}

/* ---- The section ---------------------------------------------------------- */

function topicRow(v, t) {
  const item = el("div", "topics-row");
  item.setAttribute("role", "listitem");
  item.dataset.colour = String(t.colour);
  item.dataset.topic = String(t.id);
  item.dataset.mode = t.mode;
  const name = Topics.displayName(v, t);

  const head = el("div", "topics-row-head");
  const mark = el("span", "topics-mark");
  mark.append(Topics.topicIconNode(t.icon));
  head.append(mark, el("span", "topics-name", name), el("span", "topics-count", Topics.factCount(t.facts)));
  item.append(head);

  const tags = el("div", "topics-tags");
  for (const tag of Topics.rowTags(t)) tags.append(el("span", `topics-tag topics-tag-${tag.kind}`, tag.text));
  if (tags.childNodes.length) item.append(tags);

  const acts = el("div", "topics-row-actions");
  if (Topics.isWaitingOn(v, t.id)) {
    const waiting = el("span", "topics-waiting", Topics.WORDS.waiting);
    waiting.setAttribute("role", "status");
    acts.append(waiting);
  } else {
    const modeBtn = button(Topics.modeName(t.mode), () => openModePicker(t.id));
    modeBtn.classList.add("topics-mode");
    modeBtn.setAttribute("aria-label", Topics.rowSpeech(v, t));
    modeBtn.dataset.fkey = `mode-${t.id}`;
    acts.append(modeBtn);
  }
  if (!v.listsHidden && t.mode === "off") {
    const open = Boolean(tp.shown[t.id]);
    const show = button(Topics.WORDS.show_them, () => toggleShown(t.id));
    show.dataset.fkey = `show-${t.id}`;
    show.setAttribute("aria-expanded", String(open));
    acts.append(show);
  }
  if (!v.listsHidden && !t.system) {
    const open = tp.menu === t.id;
    const more = button(Topics.APP_WORDS.edit, () => {
      tp.menu = open ? 0 : t.id;
      tp.focusNext = `more-${t.id}`;
      paintTopics();
    });
    more.dataset.fkey = `more-${t.id}`;
    more.setAttribute("aria-expanded", String(open));
    more.setAttribute("aria-label", `${Topics.APP_WORDS.edit}: ${name}`);
    acts.append(more);
  }
  item.append(acts);

  if (!v.listsHidden && !t.system && tp.menu === t.id) item.append(topicMenu(v, t));
  if (!v.listsHidden && t.mode === "off" && tp.shown[t.id]) item.append(shownNode(t.id));
  return item;
}

function topicMenu(v, t) {
  const menu = el("div", "topics-menu");
  menu.setAttribute("role", "group");
  menu.setAttribute("aria-label", `${Topics.APP_WORDS.edit}: ${t.name}`);
  const add = (label, fn, { title = "", danger = false, key = "" } = {}) => {
    const b = button(label, fn, { live: true, title, danger });
    if (key) b.dataset.fkey = `${key}-${t.id}`;
    menu.append(b);
    return b;
  };
  add(Topics.APP_WORDS.rename, () => openTopicForm("rename", t.id));
  add(Topics.APP_WORDS.colour_icon, () => openTopicForm("style", t.id));
  const up = Topics.moveTarget(v, t.id, -1);
  const down = Topics.moveTarget(v, t.id, 1);
  const mover = (label, before, key) => add(label, async () => {
    const r = await topicEdit({ op: "move", id: t.id, before });
    if (r.error) setTopicsNotice(r.error, null);
  }, { key });
  if (up !== undefined) mover(Topics.APP_WORDS.move_up, up, "up");
  if (down !== undefined) mover(Topics.APP_WORDS.move_down, down, "down");
  add(t.private ? Topics.APP_WORDS.not_private : Topics.APP_WORDS.mark_private, async () => {
    const r = await topicEdit({ op: "private", id: t.id, private: !t.private });
    if (r.error) setTopicsNotice(r.error, null);
  }, { title: t.private ? Topics.WORDS.private_asks : "", key: "private" });
  add(Topics.APP_WORDS.keywords, () => openTopicForm("words", t.id));
  add(Topics.APP_WORDS.delete, () => openDeleteDialog(t.id), { danger: true, key: "delete" });
  return menu;
}

function paintTopics() {
  const root = $("topics-body");
  if (!root) return;
  const intro = $("topics-intro");
  if (intro) intro.textContent = Topics.WORDS.intro;
  const key = fkeyBefore(root, tp);
  root.replaceChildren();
  const done = () => {
    fkeyAfter(root, tp.focusNext || key);
    tp.focusNext = "";
  };
  if (tp.notice) {
    const line = el("div", "topics-notice");
    line.setAttribute("role", "status");
    line.append(el("span", "", tp.notice.text));
    if (tp.notice.undo) {
      const undo = tp.notice.undo;
      const b = button(Topics.APP_WORDS.undo, async () => {
        tp.notice = null;
        const r = await topicSetMode(undo.id, undo.mode, { undo: false });
        if (r.error) setTopicsNotice(r.error, null);
      }, { live: true });
      b.dataset.fkey = "undo";
      line.append(b);
    }
    root.append(line);
  }
  if (tp.missing) {
    root.append(el("p", "empty", Topics.WORDS.missing));
    return done();
  }
  const v = tp.view;
  if (!v) {
    const line = el("p", `empty${tp.error ? " failed" : ""}`,
      tp.error ? `Could not read your topics: ${tp.error}` : Topics.APP_WORDS.reading);
    if (tp.error) line.append(" ", button("Retry", loadTopics));
    root.append(line);
    return done();
  }
  if (tp.error) root.append(el("p", "empty failed", tp.error));
  if (v.listsHidden) {
    const hid = el("div", "private-hidden");
    hid.append(el("p", "hint", Topics.APP_WORDS.hidden_note));
    hid.append(button("Show", revealPrivate,
      { title: "Asks Windows Hello - your PIN, fingerprint or face - then shows this list." }));
    root.append(hid);
  }
  const sorting = Topics.sortingLine(v);
  if (sorting) root.append(el("p", "note topics-sorting", sorting));
  const guess = Topics.sortedGuessLine(v);
  if (guess && !v.listsHidden) {
    const line = el("div", "topics-guess");
    line.append(el("p", "note", guess));
    const check = button(Topics.checkButtonLabel(v.unchecked), openReview);
    check.dataset.fkey = "check";
    line.append(check);
    root.append(line);
  }
  if (tp.review && !v.listsHidden) root.append(reviewNode(v));

  const list = el("div", "topics-rows");
  list.setAttribute("role", "list");
  for (const t of v.topics) list.append(topicRow(v, t));
  root.append(list);

  const foot = el("div", "topics-foot");
  if (!v.listsHidden) {
    const atLimit = !Topics.canAdd(v);
    const add = button(Topics.WORDS.add_button, () => openTopicForm("add"),
      { live: true, title: atLimit ? Topics.APP_WORDS.at_limit : "" });
    add.dataset.fkey = "add";
    if (atLimit) {
      add.disabled = true;
      add.dataset.busy = "true";
      add.title = Topics.APP_WORDS.at_limit;
    }
    foot.append(add);
  }
  const help = el("label", "lbl check topics-model-help");
  const box = document.createElement("input");
  box.type = "checkbox";
  box.className = "switch";
  box.checked = v.modelHelp;
  box.dataset.fkey = "model-help";
  liveButtons.add(box);
  syncLiveButton(box);
  box.addEventListener("change", async () => {
    const want = box.checked;
    box.disabled = true;
    const r = await topicsCall("brain_topics_settings", { modelHelp: want });
    if (r.error) {
      box.checked = !want;
      setTopicsNotice(r.error, null);
      return;
    }
    const view = Topics.readTopics(r.out);
    if (view) takeTopics(view);
    else await loadTopics();
    paintTopics();
  });
  help.append(box, el("span", "", Topics.WORDS.model_help));
  foot.append(help);
  root.append(foot);
  root.append(el("p", "hint topics-model-note", Topics.WORDS.model_help_note));
  root.append(el("p", "hint topics-help", Topics.WORDS.help_plain));
  done();
}

if (IS_TAURI) trackFkeys($("topics-body"), tp);

// Private answers turned on or off, or a Show ran out: read the topics again.
// Rust decides whether the names come back.
if (IS_TAURI && TAURI.event && TAURI.event.listen) {
  const rereadTopics = () => {
    tp.at = 0;
    if (state.view === "memory") loadTopics();
  };
  TAURI.event.listen("security-changed", rereadTopics);
  TAURI.event.listen("private-hidden", rereadTopics);
}

// The approvals list changed (a card was decided on this PC or the phone, or
// timed out): while one of ours waits, read the topics now rather than at the
// next tick, so the row does not say "waiting" longer than it has to.
onQueue(() => {
  if (tp.view && tp.view.waiting && !tp.loading) loadTopics();
});

/** The Atlas bar sent the owner here (`open_brain: "topics"`), maybe with a
 *  topic to open the picker for. Changes nothing until Change is tapped. */
async function goToTopics(topicId) {
  await showView("memory");
  tp.at = 0;
  await loadTopics();
  const card = $("topics-card");
  if (card) {
    scrollToCard(card);
    const h = $("topics-title");
    if (h) h.focus({ preventScroll: true });
  }
  if (topicId && Topics.topicById(tp.view, topicId)) openModePicker(topicId);
}

/** The small tag on a fact whose topic is "Learn, but don't use". */
function topicMark(f) {
  return Topics.factTag(tp.view, f && f.topic);
}

/** "3 facts kept, hidden" over the facts list, with a way to the Topics. */
function topicsHiddenNode(n) {
  const words = Topics.keptHiddenLine(n);
  if (!words) return null;
  const line = el("p", "hint topics-hidden-line", `${words} `);
  line.append(button(Topics.WORDS.title, () => {
    const card = $("topics-card");
    scrollToCard(card);
    const h = $("topics-title");
    if (h) h.focus({ preventScroll: true });
  }));
  return line;
}

/** The line on a pinned fact whose topic may not be used: names the topic the
 *  PC said (`f.topic`) and says whether it is Off or "Learn, but don't use". */
function pinPausedFor(f) {
  let t = f && Number.isInteger(f.topic) ? Topics.topicById(tp.view, f.topic) : null;
  if (!t && f) {
    // An older PC sends no topic id: fall back to the fact in a list.
    const rows = (state.data.memory_facts && state.data.memory_facts.facts) || [];
    const found = rows.find((r) => r && Number(r.id) === Number(f.id))
      || autoL.rows.find((r) => r && Number(r.id) === Number(f.id));
    t = found ? Topics.topicById(tp.view, found.topic) : null;
  }
  return Topics.pinPausedLine(t ? Topics.displayName(tp.view, t) : "this topic", t ? t.mode : "off");
}

/* ==========================================================================
   Wiki - backend/wiki.patch. Its own plate on the Memory tab, read through
   its own commands (not brain_read); the plate itself is wiki.js.
   ========================================================================== */

const wiki = { view: null, error: "", job: null, at: 0, loading: false };
/** The Memory tab repaints often; the list is re-read at most this often. */
const WIKI_READ_MS = 15000;

async function loadWiki() {
  if (wiki.loading) return;
  wiki.loading = true;
  try {
    wiki.view = readWiki(await invoke("wiki_status"));
    wiki.error = "";
  } catch (error) {
    wiki.error = String((error && error.message) || error);
  } finally {
    wiki.loading = false;
    wiki.at = Date.now();
  }
  paintWiki();
}

function paintWiki() {
  const box = $("wiki");
  if (!box) return;
  renderWiki(box, { ...wiki, onAdd: addWiki, onOpen: openWikiFolder }, { el, row, button });
}

function renderWikiPlate() {
  paintWiki();
  if (IS_TAURI && !wiki.loading && Date.now() - wiki.at > WIKI_READ_MS) loadWiki();
}

/** "Add to wiki": one card is raised on the PC; this follows it to the end. */
async function addWiki(source) {
  wiki.job = { source, said: { text: "Asking the PC…", tone: null, final: false } };
  paintWiki();
  // With the link to the PC down, polls are skipped rather than failed: the
  // job carries on there, and following it resumes when the link does.
  const last = await addToWiki(invoke, source, (said) => {
    wiki.job = { source, said };
    paintWiki();
  }, { linkDown: () => !currentLink().connected });
  announce(`${source}: ${last.text}`, last.tone === "bad" ? "assertive" : "polite");
  await loadWiki();
}

async function openWikiFolder() {
  try {
    await invoke("wiki_open_folder");
  } catch (error) {
    toast(String((error && error.message) || error), "bad");
  }
}

/* ==========================================================================
   Notes - the whole Obsidian vault, both apps (contract 2026-10-31). Its own
   plate on the Memory tab, read through its own four commands (not
   brain_read); the plate itself is notes.js. Every Save raises the ordinary
   approval card on the PC and follows it here; this window never approves
   anything and never writes without the card.
   ========================================================================== */

const notes = { view: null, listError: "", open: null, openError: "", said: null,
  saving: false, changing: false, at: 0, loading: false };
/** The Memory tab repaints often; the list is re-read at most this often. */
const NOTES_READ_MS = 15000;
/** How long the search box rests before it asks the PC again. */
const NOTES_SEARCH_MS = 300;

/** The search box's words, as the PC's `?q=`. */
function notesQuery() {
  const box = $("notes-search");
  return box ? box.value.trim() : "";
}

async function loadNotes() {
  if (notes.loading) return;
  notes.loading = true;
  const q = notesQuery();
  try {
    notes.view = readNotesList(await invoke("notes_list", q ? { q } : {}));
    notes.listError = "";
  } catch (error) {
    notes.listError = String((error && error.message) || error);
  } finally {
    notes.loading = false;
    notes.at = Date.now();
  }
  if (!isDictating()) paintNotes();
}

function paintNotes() {
  const box = $("notes");
  if (!box) return;
  renderNotes(box, {
    ...notes,
    onOpen: openNotesNote,
    onSave: saveNotesNote,
    onReload: reloadNotesNote,
    onClose: closeNotesNote,
    onRename: renameNotesNote,
    onMove: moveNotesNote,
    onShare: (path) => openShareCopy({ kind: "note", id: path, invoke, canAsk: true }),
    changing: notes.changing,
    // Formatting/toolbar edits belong to the page; a repaint must keep them.
    onDraft: (text) => {
      if (notes.open) notes.open = { ...notes.open, text };
    },
    // A vault template is read through the same notes_read command as any
    // note; the menu only inserts its words in the box, never writes a file.
    readTemplate: readNotesTemplate,
    // Dictate into the note box (2026-12-10): the push-to-talk microphone with
    // the source fixed to `dictate` on the Rust side; only on the owner's click.
    dictate: IS_TAURI ? {
      start: () => invoke("brain_dictate_start"),
      stop: async () => {
        const heard = await invoke("brain_dictate_stop");
        if (!heard || heard.silent || !heard.available || heard.tooShort || !heard.isOwner) {
          throw new Error((heard && heard.reason) || "That did not sound like you, so nothing was written.");
        }
        // `command`: the whole clip was "make it shorter" or the like.
        if (heard.command) return { command: heard.command };
        return String(heard.text || "").trim();
      },
      cancel: () => invoke("brain_dictate_cancel"),
      say: (words) => announce(words, "assertive"),
    } : null,
    // "Tidy up" on the note box (tidy.js).
    tidy: IS_TAURI ? (box, strip) => createTidy({
      invoke,
      box,
      strip,
      say: (words) => announce(words),
      onChange: () => {
        if (notes.open) notes.open = { ...notes.open, text: box.value };
      },
    }) : null,
  }, { el, row, button });
  wireNotesSearch();
}

/** The search box is static (outside the repainted plate): wire it once. */
function wireNotesSearch() {
  const box = $("notes-search");
  if (!box || box.dataset.wired === "true") return;
  box.dataset.wired = "true";
  let timer = null;
  box.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      notes.at = 0;
      loadNotes();
    }, NOTES_SEARCH_MS);
  });
}

function renderNotesPlate() {
  if (isDictating()) return;
  paintNotes();
  if (IS_TAURI && !notes.loading && Date.now() - notes.at > NOTES_READ_MS) loadNotes();
}

/** Read one vault template through the notes editor's existing read command. */
async function readNotesTemplate(path) {
  const note = readNote(await invoke("notes_read", { path }));
  return note.text;
}

/** Open one note into the editor. Opening only reads. */
async function openNotesNote(path) {
  notes.openError = "";
  notes.said = null;
  try {
    notes.open = readNote(await invoke("notes_read", { path }));
    if (!notes.open.path) notes.open.path = path;
  } catch (error) {
    notes.openError = String((error && error.message) || error);
  }
  paintNotes();
}

/** Read the open note from disk again, throwing away the box's unsaved words. */
async function reloadNotesNote() {
  const path = notes.open && notes.open.path;
  if (!path) return;
  notes.open = null;
  await openNotesNote(path);
}

/**
 * Rename or move the open note (wave 4, 2026-10-31). The PC's own route raises
 * its ONE ordinary approval card; this window only asks and follows it, never
 * approves it and never writes a file. On `saved` the new path is opened and
 * the list re-read, so the editor is looking at the note's real name.
 */
async function changeNotesNote(kind, spec) {
  const open = notes.open;
  if (!open || !open.path || notes.changing || notes.saving) return;
  notes.changing = true;
  notes.said = {
    text: kind === "rename" ? "Asking the PC to rename this note…" : "Asking the PC to move this note…",
    tone: null, final: false, state: "",
  };
  paintNotes();
  const run = kind === "rename" ? renameNote : moveNote;
  const last = await run(invoke, { path: open.path, ...spec }, (said) => {
    if (notes.said && notes.said.text === said.text && notes.said.final === said.final) return;
    notes.said = said;
    paintNotes();
  }, { linkDown: () => !currentLink().connected });
  notes.changing = false;
  announce(`${open.path}: ${last.text}`, last.tone === "bad" ? "assertive" : "polite");
  if (last.state === "saved" && last.target) {
    await openNotesNote(last.target);
    notes.said = last;
    notes.at = 0;
    await loadNotes();
    paintNotes();
    return;
  }
  paintNotes();
}

function renameNotesNote(title) {
  return changeNotesNote("rename", { title });
}

function moveNotesNote(folder, createFolder) {
  return changeNotesNote("move", { folder, createFolder: createFolder === true });
}

function closeNotesNote() {
  notes.open = null;
  notes.openError = "";
  notes.said = null;
  paintNotes();
}

/**
 * Save the box's words. One card on the PC, then this follows it: waiting,
 * saved, denied or conflict. The words stay in the box while the card waits
 * and after a conflict; only a `saved` re-reads the note from disk.
 */
async function saveNotesNote() {
  const open = notes.open;
  const box = $("notes-text");
  if (!open || !box || notes.saving) return;
  notes.saving = true;
  // The box's words are the draft from this moment; a repaint must not put
  // the old words back over them.
  notes.open = { ...open, text: box.value };
  notes.said = { text: "Asking the PC…", tone: null, final: false, state: "" };
  paintNotes();
  const last = await saveNote(invoke,
    { path: open.path, text: box.value, expectedSha256: open.sha256 },
    (said) => {
      // A poll that says the same thing again is not worth a repaint.
      if (notes.said && notes.said.text === said.text && notes.said.final === said.final) return;
      notes.said = said;
      paintNotes();
    },
    { linkDown: () => !currentLink().connected });
  notes.saving = false;
  announce(`${open.path}: ${last.text}`, last.tone === "bad" ? "assertive" : "polite");
  if (last.state === "saved") {
    // The file really changed: read it back, so the words and the hash on
    // screen are the file's, then read the list again for its new mtime. The
    // "Saved" sentence survives both reads.
    await openNotesNote(open.path);
    notes.said = last;
    notes.at = 0;
    await loadNotes();
  } else if (last.state === "denied" || last.state === "failed") {
    // Nothing was written; the open note's own words are still true.
    notes.at = 0;
    await loadNotes();
  } else {
    paintNotes();
  }
}

/* ==========================================================================
   Deep questions - backend/big-model.patch. Their own plate on the Memory
   tab, beside the wiki (the big model's other job), read through their own
   commands; the list itself is deep.js.

   Refreshed by the `deep` event (a question finished) - see the onEvent
   handler at the bottom - and, only while a question is still going, by a
   gentle poll in case that event is missed.
   ========================================================================== */

const deep = { view: null, error: "", at: 0, loading: false, openId: undefined,
  asking: false, pollTimer: null, going: new Set() };
/** The Memory tab repaints often; the list is re-read at most this often. */
const DEEP_READ_MS = 15000;

async function loadDeep() {
  if (deep.loading) return;
  deep.loading = true;
  try {
    deep.view = readDeep(await invoke("get_deep"));
    deep.error = "";
  } catch (error) {
    deep.error = String((error && error.message) || error);
  } finally {
    deep.loading = false;
    deep.at = Date.now();
  }
  // Say when one this window saw going has finished.
  if (deep.view) {
    for (const job of deep.view.jobs) {
      if (deep.going.has(job.id) && !DEEP_RUNNING.has(job.state)) {
        announce(job.state === "done" ? "A deep question has been answered."
          : `A deep question was not answered. ${job.why}`);
      }
    }
    deep.going = new Set(deep.view.jobs.filter((j) => DEEP_RUNNING.has(j.state)).map((j) => j.id));
  }
  paintDeep();
  scheduleDeepPoll();
}

function paintDeep() {
  const lead = $("deep-state");
  if (!lead) return;
  const v = deep.view;
  const ask = $("deep-ask");
  if (!v) {
    lead.textContent = deep.error ? `Could not read the deep questions: ${deep.error}` : "Reading…";
    lead.dataset.ready = "false";
    ask.hidden = true;
  } else {
    lead.textContent = deepLead(v);
    lead.dataset.ready = String(v.available);
    // Only when GET /api/deep says available; otherwise the line says why.
    ask.hidden = !v.available;
    const box = $("deep-question");
    box.maxLength = v.questionChars;
    paintDeepCount();
  }
  renderDeepJobs($("deep-jobs"), {
    view: v, error: v ? deep.error : "", openId: deep.openId,
    onToggle: (id, open) => {
      if (open) deep.openId = id;
      else if (deep.openId === id || deep.openId === undefined) deep.openId = null;
    },
  }, { el, row, hiddenNode });
}

function paintDeepCount() {
  const v = deep.view;
  const box = $("deep-question");
  const count = $("deep-count");
  if (!v || !box || !count) return;
  const n = box.value.length;
  const going = runningCount(v);
  count.textContent = `${n.toLocaleString("en-US")} / ${v.questionChars.toLocaleString("en-US")} characters` +
    (going >= v.queue ? ` · ${going} questions are already waiting or running; ask again when one has finished.` : "");
}

function renderDeepPlate() {
  paintDeep();
  if (IS_TAURI && !deep.loading && Date.now() - deep.at > DEEP_READ_MS) loadDeep();
}

/** Only while a question is going, and only while the Memory tab shows. */
function scheduleDeepPoll() {
  clearTimeout(deep.pollTimer);
  deep.pollTimer = null;
  if (!deep.view || runningCount(deep.view) === 0) return;
  deep.pollTimer = setTimeout(() => {
    deep.pollTimer = null;
    if (state.view === "memory" && !document.hidden) loadDeep();
    else scheduleDeepPoll();
  }, DEEP_POLL_MS);
}

/** "Ask slowly": one question, queued in the background. No card. */
async function askDeepNow() {
  if (deep.asking) return;
  const box = $("deep-question");
  const said = $("deep-said");
  deep.asking = true;
  said.textContent = "Asking…";
  delete said.dataset.tone;
  try {
    const out = await askDeep(invoke, box.value);
    said.textContent = out.text;
    said.dataset.tone = out.tone;
    announce(out.text, out.tone === "bad" ? "assertive" : "polite");
    if (out.queued) {
      box.value = "";
      paintDeepCount();
    }
  } finally {
    deep.asking = false;
  }
  await loadDeep();
}

function setupDeepAsk() {
  const rowBox = $("deep-ask-row");
  const box = $("deep-question");
  if (!rowBox || !box) return;
  const go = button("Ask slowly", askDeepNow, {
    live: true,
    title: "The big model answers in the background, on this PC - expect minutes. No approval " +
      "card per question: you approved the Deep questions switch.",
  });
  go.id = "deep-ask-button";
  rowBox.prepend(go);
  box.addEventListener("input", paintDeepCount);
  box.addEventListener("keydown", (event) => {
    // Ctrl+Enter asks; a plain Enter is a new line in the question.
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      if (!go.disabled) go.click();
    }
  });
}
setupDeepAsk();
renderBenchChoices();

/* ==========================================================================
   History - chat history on the PC (JARVIS-API.md section 18). Its own tab,
   next to Memory, read through its own commands (brain/history.rs), not
   brain_read; the words and the transcript are history-view.js.

   The switch is the learning switch's shape: ON raises one approval card
   and shows "Waiting for your approval" until the card leaves the queue;
   OFF is immediate. Rust holds ON (and a keep change) on a stale link, and
   the controls are greyed then. Delete is one conversation, after a
   confirm. There is no "delete all".
   ========================================================================== */

const chats = {
  /** readHistory() of the first page, or null before the first read. */
  view: null,
  /** Every conversation shown, newest first: the first page, then older. */
  rows: [],
  /** The last page was full, so there may be older ones. */
  more: false,
  error: "",
  at: 0,
  loading: false,
  older: false,
  /** A successful read's time, for the status line (paintFreshness). */
  readOkAt: 0,
  /** "Show": one kind of conversation, or "" for every kind (the chat
   *  audit, 2026-09-28 - "History can be filtered to Live sessions only"). */
  kind: "",
  /** The archived list instead of the live one (the owner's ask of
   *  2026-10-29): the SAME read with `archived=1`, never a second list. */
  archived: false,
  /** One archive/unarchive request in flight: `{ id, archived }`. */
  archiving: null,
  /** Chat tags (docs/CHAT-TAGS-DESIGN.md): the tag chip chosen ("" is All,
   *  "none" is Untagged, else a tag id as digits), the PC's tags
   *  (readTags), which sections are open on this device, the Tags editor,
   *  and an older chat being found to file (`filing`, from "label my chat
   *  about the boiler as Home"; `filingPending` waits for the names). */
  tag: "",
  tags: null,
  sectionFlags: readOpenFlags(),
  editor: { open: false, error: "", drafts: { add: { name: "", colour: 0, icon: "folder" }, names: {} } },
  filing: null,
  filingPending: null,
  /** Which tag control had the keyboard (`data-fkey` names, first choice
   *  first), so a repaint can give it back; and whether a repaint was held
   *  back because a menu or the editor was in use. */
  focus: null,
  paintPending: false,
  /** True while paintHistory paints everything: focus is given back once, at the end. */
  batch: false,
  /** The conversation open below its row, and its transcript. */
  openId: null,
  open: null,
  openError: "",
  /** "Fork from here" in flight: `{ id, idx }`, one at a time. */
  forking: null,
  /** "New section here" in flight: `{ id, idx }`, one at a time. */
  marking: null,
  /** "Suggest tags overnight" (JARVIS-API.md section 104): what the PC last
   *  said (readSuggest), whether a read or a change is running, and the one
   *  plain sentence the last change left. Nothing of it is kept on this device. */
  suggest: { state: null, loaded: false, reading: false, busy: false, said: "", isError: false },
  /** The chat a fork just made, `{ id, row }`: kept open (and drawn above the
   *  list if its row is not in it) until the owner opens or closes something. */
  forked: null,
  /** What the open chat taught (readChatFacts), or null while it is read or
   *  when this PC cannot say (the second chat audit, 2026-09-28, finding 9). */
  openFacts: null,
  /** `{ cardId, gone }` while an ON card waits (like `modelAsk`). */
  ask: null,
  /**
   * "Search what was said" (JARVIS-API.md section 71). `query` is what is
   * in the box; `view` the PC's answer (readSearch), dropped when the box
   * is cleared. Nothing of it is kept anywhere else. `oldPc` is the
   * sentence of a PC that cannot search the words - then the box narrows
   * the loaded list by title, as it did before. `seq` drops an answer
   * that arrives after a newer search was started.
   */
  search: { query: "", view: null, loading: false, error: "", seq: 0, timer: null, oldPc: "" },
  /** "Find in this chat", over the conversation open: the words, which
   *  match is current, and how many there are. Asks the PC nothing. */
  find: { needle: "", current: 0, total: 0 },
  /**
   * Deleting a chat offers to forget the facts it taught (JARVIS-API.md
   * section 79, 2026-09-28): the conversation being deleted, the facts it
   * taught (brain_conversation_facts, hidden like every memory list), and
   * the ones the owner ticked - NONE to start with. Kept here so the
   * 15-second repaint keeps the ticks.
   */
  deleting: null,
};
/** The tab repaints often; the list is re-read at most this often. */
const HISTORY_READ_MS = 15000;
/** How long typing must pause before the PC is asked to search. */
const HISTORY_SEARCH_WAIT_MS = 350;

const errorText = (error) => String((error && error.message) || error);

async function loadHistory({ background = false } = {}) {
  if (chats.loading) return;
  chats.loading = true;
  let hold = false;
  try {
    const kind = chats.kind;
    const tag = chats.tag;
    const archived = chats.archived;
    // The chats and the tags are two reads; an older PC (or app build) with
    // no tags leaves the list flat, exactly as before.
    const [listRead, tagsRead] = await Promise.allSettled([
      invoke("brain_history_list",
        { before: null, limit: HISTORY_PAGE, kind: kind || null, tag: tag || null,
          archived }),
      invoke("brain_history_tags"),
    ]);
    if (listRead.status === "rejected") throw listRead.reason;
    const v = readHistory(listRead.value);
    // The filter or the list changed while this read ran: its answer is for a
    // list that is no longer on screen (2026-10-29, the Archived filter).
    if (kind !== chats.kind || tag !== chats.tag || archived !== chats.archived) return;
    chats.tags = readTags(tagsRead.status === "fulfilled" ? tagsRead.value : { available: false });
    if (chats.tag && chats.tag !== "none" && chats.tags.available && !chats.tags.hidden
        && !tagById(chats.tags, Number(chats.tag))) {
      // The tag was deleted elsewhere: back to every chat, read again.
      chats.tag = "";
      chats.rows = [];
      chats.more = false;
      chats.tags = null;
      setTimeout(loadHistory, 0);
      return;
    }
    chats.view = v;
    chats.readOkAt = Date.now();
    paintFreshness();
    // The re-read every 15 seconds replaces the newest page only: pages
    // "Load older" brought in stay, and so does a conversation opened
    // from one of them. A hidden list (Windows Hello) keeps nothing.
    const kept = v.hidden ? { rows: v.conversations, more: false }
      : refreshRows(chats.rows, v.conversations, HISTORY_PAGE, chats.more);
    chats.rows = kept.rows;
    chats.more = kept.more;
    chats.error = "";
    if (v.enabled) chats.ask = null; // the card was approved
    // A conversation opened from the search results may be older than
    // every page loaded; it stays open while it is still a result.
    const inSearch = (chats.search.view?.conversations || []).some((c) => c.id === chats.openId);
    if (chats.forked && chats.rows.some((c) => c.id === chats.forked.id)) chats.forked = null;
    const justForked = !v.hidden && chats.forked && chats.forked.id === chats.openId;
    if (chats.openId && !justForked
        && (v.hidden || (!chats.rows.some((c) => c.id === chats.openId) && !inSearch))) {
      chats.openId = null;
      chats.open = null;
    }
    if (v.hidden) { chats.search.view = null; chats.forked = null; }
    // The 15-second re-read must not close a menu or the editor the owner
    // is using: the data is in, the repaint waits until they let go.
    hold = background && tagControlBusy();
  } catch (error) {
    chats.error = errorText(error);
  } finally {
    chats.loading = false;
    chats.at = Date.now();
  }
  if (hold) {
    chats.paintPending = true;
    return;
  }
  paintHistory();
  // The waiting-suggestions count follows the same re-read (no push).
  if (chats.suggest.loaded) refreshSuggest();
  // Pinned messages follow it too, so a pin made on the phone shows here.
  loadMessagePins();
}

async function loadOlderHistory() {
  const before = olderThan(chats.rows);
  if (before === null || chats.older) return;
  chats.older = true;
  try {
    const v = readHistory(await invoke("brain_history_list",
      { before, limit: HISTORY_PAGE, kind: chats.kind || null, tag: chats.tag || null,
        archived: chats.archived }));
    chats.rows = addPage(chats.rows, v.conversations);
    chats.more = v.conversations.length >= HISTORY_PAGE;
  } catch (error) {
    toast(errorText(error), "bad");
  } finally {
    chats.older = false;
  }
  paintHistory();
}

/**
 * Opens (or closes) one conversation below its row. `needle`: the words to
 * find in it at once - the search words, when it was opened from a search
 * result; nothing when it was opened from the list.
 */
async function toggleConversation(id, needle = "") {
  if (!(chats.forked && chats.forked.id === id)) chats.forked = null;
  if (chats.openId === id) {
    chats.openId = null;
    chats.open = null;
    chats.openFacts = null;
    paintHistory();
    return;
  }
  chats.openId = id;
  chats.open = null;
  chats.openFacts = null;
  chats.openError = "";
  chats.find = { needle: String(needle || ""), current: 0, total: 0 };
  paintHistory();
  try {
    const conv = readConversation(await invoke("brain_history_open", { id }));
    if (chats.openId === id) chats.open = conv;
  } catch (error) {
    if (chats.openId === id) chats.openError = errorText(error);
  }
  paintHistory();
  if (chats.openId === id && chats.open && CONTINUABLE_KINDS.includes(chats.open.kind)) {
    loadOpenFacts(id);
  }
}

const CONTINUABLE_KINDS = ["chat", "live"];

/** The facts an opened chat taught and Atlas still uses (section 79), read
 *  only - Delete offers to forget them, the Memory tab has Forget. */
async function loadOpenFacts(id) {
  let got = null;
  try {
    got = readChatFacts(await invoke("brain_conversation_facts", { conversationId: id }));
  } catch {
    got = null;
  }
  if (chats.openId !== id) return;
  chats.openFacts = got && got.available ? got : null;
  paintHistory();
}

/** Under an opened chat: what it taught, or that nothing it taught is in use. */
function factsTaughtNode(got) {
  const box = el("div", "history-facts-taught");
  if (got.hiddenCount) {
    box.append(el("p", "hint", chatFactsTaughtHidden(got.hiddenCount)));
    return box;
  }
  box.append(el("p", "hint", chatFactsTaught(got.facts.length)));
  if (got.facts.length) {
    const list = el("ul", "history-taught-list");
    for (const f of got.facts) list.append(el("li", "", f.text));
    box.append(list);
  }
  return box;
}

/**
 * Delete, on a conversation's row. Since 2026-09-28 (JARVIS-API.md section
 * 79) it first asks the PC which facts in use this chat taught. None, or a
 * PC that cannot say: the same "are you sure?" as before. Some: a list
 * under the row with a tick box each - none ticked - and "Delete the chat"
 * (or "... and forget 2 facts"), then the usual "are you sure?". Hidden
 * memory lists: the facts are not shown, and are kept.
 */
async function deleteConversation(c) {
  if (chats.deleting && chats.deleting.id === c.id) {
    chats.deleting = null;
    paintHistory();
    return;
  }
  // A customer-support chat's record is the owner's record of what a company
  // agreed to: it asks once more, saying so (the chat audit, 2026-09-28).
  if (c.kind === "support" && !window.confirm(DELETE_SUPPORT)) return;
  let got = null;
  try {
    got = readChatFacts(await invoke("brain_conversation_facts", { conversationId: c.id }));
  } catch {
    got = null;          // an older app build, or the PC out of reach: ask as before
  }
  if (got && got.facts.length) {
    chats.deleting = { id: c.id, facts: got.facts, ticked: new Set(), busy: false };
    paintHistory();
    return;
  }
  const note = got && got.hiddenCount ? chatFactsHiddenLine(got.hiddenCount) : "";
  if (!window.confirm(deleteQuestion(c, note, chats.view ? chats.view.undoMinutes : 0))) return;
  await finishDelete(c, []);
}

/** The list under a row being deleted: each fact with a tick box, none
 *  ticked; Delete (naming how many will be forgotten) and Cancel. */
function deletingNode(c) {
  const d = chats.deleting;
  const box = el("div", "history-delete-facts");
  box.id = "history-delete-facts";
  box.append(el("p", "hint", chatFactsIntro(d.facts.length)));
  const list = el("ul", "history-delete-list");
  for (const f of d.facts) {
    const li = el("li");
    const label = el("label", "history-delete-fact");
    const tick = document.createElement("input");
    tick.type = "checkbox";
    tick.checked = d.ticked.has(f.id);
    tick.disabled = d.busy;
    tick.dataset.factId = String(f.id);
    tick.addEventListener("change", () => {
      if (tick.checked) d.ticked.add(f.id);
      else d.ticked.delete(f.id);
      // Only the button's words change - no repaint, so the keyboard stays
      // on this tick box.
      const go = $("history-delete-go");
      if (go) go.textContent = deleteChatButton(d.ticked.size);
    });
    label.append(tick, el("span", "", f.text));
    li.append(label);
    list.append(li);
  }
  box.append(list);
  const actions = el("div", "row-actions");
  const go = button(d.busy ? "Deleting…" : deleteChatButton(d.ticked.size), async () => {
    // Read at the click, not when drawn: the ticks may have changed since.
    const chosen = d.facts.filter((f) => d.ticked.has(f.id));
    if (d.busy || !window.confirm(deleteAndForgetQuestion(c, chosen))) return;
    d.busy = true;
    paintHistory();
    await finishDelete(c, chosen.map((f) => f.id));
  }, { danger: true, live: true,
       title: "Delete this conversation from this PC, and forget only the facts ticked above." });
  go.id = "history-delete-go";
  actions.append(
    go,
    button("Cancel", () => {
      chats.deleting = null;
      paintHistory();
    }, { title: "Keep the conversation and every fact." }),
  );
  box.append(actions);
  return box;
}

/** A delete's card, followed until it is answered. Only then is the chat
 *  really gone: the bar and the main window are told, and the toast says what
 *  was forgotten. The PC does both by itself, so closing this window loses
 *  only the message. */
async function followDelete(c, factIds) {
  const got = await watchDelete(() => invoke("chat_delete_state", { id: c.id }));
  if (!got) return;
  if (got.deleted) {
    tellChatsGone([c.id]);
    autoL.rows = autoL.rows.filter((row) => !factIds.includes(row.id));
    autoL.at = 0;
    if (factIds.length) refreshMemory();
    chats.rows = chats.rows.filter((r) => r.id !== c.id);
    if (chats.search.view) {
      chats.search.view.conversations = chats.search.view.conversations.filter((r) => r.id !== c.id);
    }
    if (chats.openId === c.id) {
      chats.openId = null;
      chats.open = null;
    }
    paintHistory();
    toast(deleteDoneWords(got), got.failed ? "bad" : "ok");
  } else {
    toast(DELETE_NOT_DONE, "ok");
  }
  chats.at = 0;
  await loadHistory({ background: true });
}

/** Delete the chat and forget the ticked facts. Their ids go WITH the delete:
 *  the PC names them on its one approval card and does both after that yes,
 *  so nothing is forgotten before it, or if it is denied. (A chat that was
 *  already gone raises no card: then each ticked fact is forgotten here, ONE
 *  brain_memory_forget per fact, held on a stale link like every Forget.) */
async function finishDelete(c, factIds) {
  try {
    const out = await invoke("brain_history_delete", { id: c.id, forget: factIds });
    if (out && out.waiting === true) {
      // The PC raised its approval card; nothing is deleted until a person
      // approves it. Keep the row, forget no fact, and watch the card.
      toast(deleteWaitingWords(factIds.length), "ok");
      chats.deleting = null;
      paintHistory();
      void followDelete(c, factIds);
      return;
    }
    let forgot = 0;
    let failed = 0;
    for (const id of factIds) {
      try {
        const r = await invoke("brain_memory_forget", { id });
        if (r && r.ok === false) failed += 1;
        else {
          forgot += 1;
          autoL.rows = autoL.rows.filter((row) => row.id !== id);
        }
      } catch {
        failed += 1;
      }
    }
    toast(deleteDoneWords({ gone: Boolean(out && out.gone), forgot, failed }), failed ? "bad" : "ok");
    // The Atlas bar may be in this chat: it starts a new one, and says so.
    tellChatsGone([c.id]);
    if (factIds.length) refreshMemory();
    chats.deleting = null;
    chats.rows = chats.rows.filter((r) => r.id !== c.id);
    if (chats.search.view) {
      chats.search.view.conversations = chats.search.view.conversations.filter((r) => r.id !== c.id);
    }
    if (chats.openId === c.id) {
      chats.openId = null;
      chats.open = null;
    }
  } catch (error) {
    if (chats.deleting) chats.deleting.busy = false;
    toast(errorText(error), "bad");
  }
  paintHistory();
}

/**
 * Puts ONE conversation away, or brings it back (the owner's ask of
 * 2026-10-29: "make sure i can archive and delete chats (with a confirm
 * step)"). Archiving is REVERSIBLE, so this asks NO question and raises no
 * card; deleting still asks its own. `c.archived` is the row's own flag, and
 * the direction sent is the opposite of it.
 *
 * An archived chat is not carried on from here: it is put away on purpose, and
 * Unarchive is the one way back. So a transcript open below the row is closed
 * when its chat is archived, and an archived search result says the same.
 */
async function archiveConversation(c) {
  if (chats.archiving || !IS_TAURI) return;
  const want = c.archived !== true;
  chats.archiving = { id: c.id, archived: want };
  chats.focus = { keys: [`archive:${c.id}`, `open:${c.id}`], at: Date.now() };
  paintHistory();
  try {
    const out = await invoke("brain_history_archive", { id: c.id, archived: want });
    if (out && out.ok === false) {
      toast(String(out.message || out.error || "Refused."), "bad");
    } else {
      toast(want ? ARCHIVE_DONE : UNARCHIVE_DONE, "ok");
      if (want && chats.openId === c.id) {
        chats.openId = null;
        chats.open = null;
        chats.openFacts = null;
      }
      chats.at = 0;
      await loadHistory();
    }
  } catch (error) {
    toast(errorText(error), "bad");
  }
  chats.archiving = null;
  paintHistory();
}

/** Is this chat put away? The row says so; the opened conversation also
 *  carries the PC's own flag. Both are read, so one missing old field cannot
 *  let an archived chat be carried on by accident. */
function isArchivedChat(c) {
  if (!c || typeof c !== "object") return false;
  if (c.archived === true) return true;
  const id = c.id;
  if (!id) return false;
  return chats.rows.some((r) => r.id === id && r.archived === true)
    || (chats.search.view?.conversations || []).some((r) => r.id === id && r.archived === true);
}

async function setHistoryEnabled(on) {
  const waitingBefore = new Set(
    (currentQueue().items || []).map((item) => item && item.id).filter(Boolean)
  );
  try {
    const out = await invoke("brain_history_settings", { enabled: on, keepDays: null });
    if (out && out.ok === false) {
      toast(String(out.error || out.reason || "Refused."), "bad");
    } else if (on && out && out.waiting) {
      // Turning history ON raises an approval card: it is NOT on yet.
      chats.ask = { cardId: await findNewCard(waitingBefore) };
      toast(String(out.message || `Waiting for your approval. Approve it ${APPROVE_WHERE}.`), "ok");
    } else if (on) {
      chats.ask = null;
      toast(out && out.enabled === true ? ON_REPLY : String((out && out.message) || "Chat history is still off."),
        out && out.enabled === true ? "ok" : "bad");
    } else {
      chats.ask = null;
      toast(OFF_REPLY, "ok");
    }
  } catch (error) {
    toast(errorText(error), "bad");
  }
  chats.at = 0;
  await loadHistory();
}

async function setKeepDays(days) {
  try {
    const out = await invoke("brain_history_settings", { enabled: null, keepDays: days });
    if (out && out.ok === false) toast(String(out.error || out.reason || "Refused."), "bad");
    else toast(keepReply(days, out), "ok");
  } catch (error) {
    toast(errorText(error), "bad");
  }
  chats.at = 0;
  await loadHistory();
}

async function revealHistory() {
  try {
    await invoke("reveal_private_answers");
  } catch (error) {
    toast(errorText(error), "bad");
    return;
  }
  chats.at = 0;
  await loadHistory();
  // A search typed before the list was hidden runs again, now it may.
  if (chats.search.query.length >= SEARCH_MIN) onHistorySearch();
  // An older chat to file was waiting for the tag names to be shown.
  if (chats.filingPending) await resolveFilingPending();
}

/* ---- "Search what was said" and "Find in this chat" (section 71) -------- */

/**
 * The search box. Two letters or more: after a short pause the PC searches
 * what was said in the kept chats (brain_history_search); one letter, or a
 * PC that cannot search the words, narrows the loaded list by title, as the
 * box did before. The words are held in this window only while they are in
 * the box.
 */
function onHistorySearch() {
  const s = chats.search;
  const q = ($("history-filter")?.value || "").trim();
  clearTimeout(s.timer);
  s.query = q;
  s.seq += 1;          // an answer still on its way is for older words
  s.error = "";
  if (q.length < SEARCH_MIN || s.oldPc || !IS_TAURI || (chats.view && chats.view.hidden)) {
    s.view = null;
    s.loading = false;
    paintHistoryList();
    return;
  }
  s.loading = true;
  paintHistoryList();
  s.timer = setTimeout(() => runHistorySearch(q, s.seq), HISTORY_SEARCH_WAIT_MS);
}

async function runHistorySearch(q, seq) {
  const s = chats.search;
  let v = null;
  let error = "";
  try {
    // The kind chosen in "Show" narrows the search too, so "Live only" and
    // a typed search combine (the second chat audit, 2026-09-28, finding 8).
    v = readSearch(await invoke("brain_history_search",
      { query: q, limit: null, kind: chats.kind || null }));
  } catch (e) {
    error = errorText(e);
  }
  if (seq !== s.seq) return;
  s.loading = false;
  s.error = error;
  if (v && !v.available) {
    // An older PC: say so once, and narrow the loaded list by title.
    s.oldPc = v.why;
    s.view = null;
  } else {
    s.view = v;
  }
  paintHistoryList();
}

/** Re-draws only the open transcript and the count, so the find box keeps
 *  the keyboard while the owner types in it. */
function paintFound() {
  const box = $("history-transcript-turns");
  if (!box || !chats.open) return;
  const f = chats.find;
  const matches = f.needle.trim() ? findMatches(chats.open, f.needle) : [];
  f.total = matches.length;
  if (f.current >= matches.length) f.current = 0;
  renderTranscript(box, chats.open,
    { el, onCopy: copyOldAnswer, onReadMine: mineReader.press, onReadMinePaint: mineReader.adopt, fork: forkHelpers(chats.open), pick: pickHelpers(chats.open), mark: markHelpers(chats.open),
      pin: pinHelpers(chats.open) },
    { matches, current: f.current, needle: f.needle.trim() });
  const count = $("history-find-count");
  if (count) count.textContent = f.needle.trim() ? findCountWords(f.current, matches.length) : "";
  for (const id of ["history-find-prev", "history-find-next"]) {
    const b = $(id);
    if (b) b.disabled = matches.length < 2;
  }
}

function stepFind(delta) {
  const f = chats.find;
  if (!f.total) return;
  f.current = (f.current + delta + f.total) % f.total;
  paintFound();
  $("history-transcript-turns")?.querySelector(".find-current")?.scrollIntoView({ block: "nearest" });
}

/** "Find in this chat": a box, Previous, Next, and "2 of 7". */
function findBar() {
  const bar = el("div", "history-find");
  bar.setAttribute("role", "search");
  const input = el("input", "field search history-find-input");
  input.type = "search";
  input.id = "history-find";
  input.placeholder = FIND_PLACEHOLDER;
  input.spellcheck = false;
  input.autocomplete = "off";
  input.setAttribute("aria-label", FIND_LABEL);
  input.setAttribute("aria-describedby", "history-find-count");
  input.value = chats.find.needle;
  input.addEventListener("input", () => {
    chats.find.needle = input.value;
    chats.find.current = 0;
    paintFound();
    $("history-transcript-turns")?.querySelector(".find-current")?.scrollIntoView({ block: "nearest" });
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      stepFind(e.shiftKey ? -1 : 1);
    } else if (e.key === "Escape" && input.value) {
      e.preventDefault();
      e.stopPropagation();
      input.value = "";
      chats.find.needle = "";
      paintFound();
    }
  });
  const prev = button("Previous", () => stepFind(-1), { title: "The match before this one (Shift+Enter)." });
  prev.id = "history-find-prev";
  const next = button("Next", () => stepFind(1), { title: "The next match (Enter)." });
  next.id = "history-find-next";
  const count = el("span", "history-find-count");
  count.id = "history-find-count";
  count.setAttribute("aria-live", "polite");
  bar.append(input, prev, next, count);
  return bar;
}

/** The open conversation, below its row: the find bar, then the words. */
function transcriptNode() {
  const t = el("div", "history-transcript");
  t.id = "history-transcript";
  if (chats.openError) t.append(el("p", "empty failed", chats.openError));
  else if (!chats.open) t.append(el("p", "empty", "Reading…"));
  else {
    t.append(continueNode(chats.open));
    if (chats.open.forkWhy && !(chats.view && chats.view.hidden)) {
      t.append(el("p", "hint history-fork-why", chats.open.forkWhy));
    }
    if (chats.openFacts) t.append(factsTaughtNode(chats.openFacts));
    t.append(branchNode(chats.open));
    t.append(shareNode(chats.open));
    t.append(findBar());
    const turns = el("div", "history-transcript-turns");
    turns.id = "history-transcript-turns";
    t.append(turns);
  }
  return t;
}

/**
 * "Continue this chat" (the owner's decision, 2026-09-28): the Atlas bar
 * carries this conversation on - the same conversation id, the newest kept
 * messages that fit, its "read outside text" mark carried over by the PC.
 * A support, chatbot or comparison record cannot be, and says why.
 */
function continueNode(conv) {
  const box = el("div", "row-actions history-continue");
  // An archived chat is not carried on until it is brought back (2026-10-29):
  // reading it is fine, continuing it is not. The way on is Unarchive, in the
  // same words the HUD's sidebar uses.
  if (isArchivedChat(conv)) {
    box.append(el("p", "hint history-continue-why", ARCHIVED_NOT_CONTINUED));
    return box;
  }
  if (!conv.continuable) {
    box.append(el("p", "hint history-continue-why", conv.continueWhy));
    return box;
  }
  const go = button(HISTORY_CONTINUE, async () => {
    try {
      await invoke("brain_continue_chat", { id: conv.id });
    } catch (error) {
      toast(errorText(error), "bad");
    }
  }, { title: HISTORY_CONTINUE_TITLE });
  go.classList.add("history-continue-go");
  box.append(go);
  return box;
}

/**
 * Branch chats (JARVIS-API section 18.12): pick messages, then make a Normal,
 * Incognito or Cloud branch of them; merge a branch back, or undo that.
 * `branchState` is for the one open chat.
 */
let branchState = { id: null, picked: new Set(), question: "", busy: false };
function branchFor(conv) {
  if (branchState.id !== conv.id) branchState = { id: conv.id, picked: null, question: "", busy: false };
  return branchState;
}
function pickHelpers(conv) {
  const st = conv ? branchFor(conv) : null;
  if (!st || !st.picked || (chats.view && chats.view.hidden)) return null;
  return {
    picked: st.picked,
    onToggle: (idx, on) => {
      if (on) st.picked.add(idx);
      else st.picked.delete(idx);
    },
  };
}
async function branchCall(command, args, done) {
  if (branchState.busy) return;
  branchState.busy = true;
  try {
    const out = await invoke(command, args);
    done(out);
  } catch (error) {
    toast(errorText(error), "bad");
  }
  branchState.busy = false;
  paintHistory();
}
/** Opens a chat the PC just made or changed, the way a fork is shown. */
async function showBranched(id) {
  await loadHistory();
  chats.openId = null;
  await toggleConversation(id);
}
/** "Share a copy" (share-copy.js): only the owner's own chats with Atlas,
 *  never a support, chatbot or comparison record, and never while the
 *  private lists are hidden - the PC refuses those too. */
function shareNode(conv) {
  const box = el("div", "row-actions history-share");
  if (!CONTINUABLE_KINDS.includes(conv.kind) || (chats.view && chats.view.hidden)) return box;
  box.append(button(SHARE_BUTTON, () => openShareCopy({ kind: "chat", id: conv.id, invoke, canAsk: true }),
    { title: "Shows exactly what would leave. Atlas sends nothing." }));
  return box;
}

function branchNode(conv) {
  const box = el("div", "row-actions history-branch");
  if (!conv.forkable || (chats.view && chats.view.hidden)) return box;
  const st = branchFor(conv);
  if (conv.branchOf) {
    box.append(el("p", "hint", `Branched from "${conv.branchOf.title}". New messages here: ${conv.branchOf.fresh}.`));
    if (conv.branchOf.fresh) {
      const merge = (summary) => () => branchCall("brain_merge_back", { id: conv.id, summary }, () => {
        toast(`Added to "${conv.branchOf.title}".`, "ok");
        showBranched(conv.branchOf.id);
      });
      box.append(button("Merge back", merge(false), { title: "Add this branch's new messages to the original chat, under a divider. Can be undone." }));
      box.append(button("Merge a summary", merge(true), { title: "Add a short summary, written on this PC, instead of the messages." }));
    }
  }
  if (conv.mergedBack) {
    box.append(button("Undo merge back", () => branchCall("brain_unmerge_back", { id: conv.id }, () => {
      toast("Merge undone.", "ok");
      showBranched(conv.id);
    })));
  }
  if (!st.picked) {
    box.append(button("Branch…", () => { st.picked = new Set(); paintHistory(); },
      { title: "Pick messages to carry into a new chat." }));
    return box;
  }
  box.append(el("p", "hint", "Tick the messages to take. A question and its answer go together."));
  const start = (mode) => () => {
    const picks = [...st.picked].sort((a, b) => a - b);
    if (!picks.length) { toast("Tick at least one message first.", "bad"); return; }
    if (mode === "cloud" && !st.question.trim()) { toast("Type the question for the cloud first.", "bad"); return; }
    branchCall("brain_branch", { id: conv.id, picks, mode, question: st.question }, (out) => {
      st.picked = null;
      if (mode === "normal") {
        toast(`Branched into "${out.title}".`, "ok");
        showBranched(out.id);
      }
    });
  };
  box.append(button("New chat", start("normal")));
  box.append(button("Incognito chat", start("incognito"), { title: "Nothing from it is saved. It cannot be merged back." }));
  const ask = el("input", "history-branch-question");
  ask.type = "text";
  ask.placeholder = "Question for the cloud";
  ask.setAttribute("aria-label", "Question for the cloud");
  ask.value = st.question;
  ask.dataset.fkey = `branch-question:${conv.id}`;
  ask.addEventListener("input", () => { st.question = ask.value; });
  box.append(ask);
  box.append(button("Cloud chat", start("cloud"), { title: "Shows the exact words in the message box. Nothing is sent until you send it." }));
  box.append(button("Cancel", () => { st.picked = null; paintHistory(); }));
  return box;
}

/**
 * "Fork from here" (JARVIS-API.md section 110): what renderTranscript needs to
 * draw the button on each message of the opened chat. Nothing while the
 * private lists are hidden or when the PC did not say the chat is forkable.
 * The buttons are held (greyed, with the usual stale-link reason) while the
 * link is stale, and all wait while one fork runs.
 */
function forkHelpers(conv) {
  if (!conv || !conv.forkable || (chats.view && chats.view.hidden)) return null;
  const busy = chats.forking && chats.forking.id === conv.id ? chats.forking : null;
  return {
    forkable: true,
    busy: busy || (chats.forking ? { idx: -1 } : null),
    decorate: (b) => { liveButtons.add(b); syncLiveButton(b); },
    onFork: (idx) => forkFrom(conv.id, idx),
  };
}

/** Sends the fork, then opens the new chat (the same open as its row) and
 *  refreshes the list. A refusal leaves the original chat open, with the
 *  PC's sentence. No card: nothing leaves the PC. */
async function forkFrom(id, idx) {
  if (chats.forking || !IS_TAURI) return;
  chats.forking = { id, idx };
  chats.focus = { keys: [`fork:${id}:${idx}`, `open:${id}`], at: Date.now() };
  paintHistory();
  let made = null;
  try {
    const out = await invoke("brain_history_fork", { id, upto: idx });
    if (out && out.ok === true && typeof out.id === "string" && out.id) made = out;
    else toast(forkErrorWords(out), "bad");
  } catch (error) {
    toast(errorText(error), "bad");
  }
  chats.forking = null;
  if (!made) {
    paintHistory();
    return;
  }
  // The new chat must be visible whatever was narrowing the list: the kind
  // ("Live only"), the tag chip and the search words are cleared, and its row
  // is put in from the answer (the list read that follows replaces it).
  const clearing = !!(chats.kind || chats.tag || chats.search.query || chats.archived);
  const sourceRow = chats.rows.find((c) => c.id === id) || null;
  const row = forkedRow(made, sourceRow, Date.now() / 1000);
  clearHistoryNarrowing();
  chats.rows = withForkedRow(clearing ? [] : chats.rows, row);
  chats.forked = { id: made.id, row };
  chats.focus = { keys: [`open:${made.id}`], at: Date.now() };
  chats.at = 0;
  if (chats.openId !== made.id) await toggleConversation(made.id);
  await loadHistory();
  toast(forkDoneWords(made.title), "ok");
}

/**
 * "New section here" (JARVIS-API.md section 106): what renderTranscript needs
 * to draw the buttons and dividers of the opened chat. Nothing while the
 * private lists are hidden. Dividers stay drawn when the PC says the chat is
 * no longer markable (they can still be removed); the button only shows when
 * it is. Held (greyed, the usual stale-link reason) while the link is stale,
 * and all wait while one request runs.
 */
function markHelpers(conv) {
  if (!conv || (chats.view && chats.view.hidden)) return null;
  if (!conv.markable && !conv.marks.length) return null;
  const busy = chats.marking && chats.marking.id === conv.id ? chats.marking : null;
  return {
    markable: conv.markable,
    marks: conv.marks,
    busy: busy || (chats.marking ? { idx: -1 } : null),
    decorate: (b) => { liveButtons.add(b); syncLiveButton(b); },
    onMark: (idx, on) => markSection(conv.id, idx, on),
  };
}

/** Sends one section break (or takes it off), then draws the PC's whole list.
 *  No card: it is the owner's own layout of a chat already kept. */
async function markSection(id, idx, on) {
  if (chats.marking || !IS_TAURI) return;
  chats.marking = { id, idx };
  chats.focus = { keys: [`${on ? "unmark" : "mark"}:${id}:${idx}`, `${on ? "mark" : "unmark"}:${id}:${idx}`, `open:${id}`], at: Date.now() };
  paintHistory();
  try {
    const out = await invoke("brain_history_mark", { id, idx, on });
    if (out && out.ok === true) {
      if (chats.open && chats.open.id === id) chats.open.marks = readMarks(out.marks);
      toast(markDoneWords(typeof out.on === "boolean" ? out.on : on), "ok");
    } else {
      toast(markErrorWords(out), "bad");
    }
  } catch (error) {
    toast(errorText(error), "bad");
  }
  chats.marking = null;
  paintHistory();
}

/* ==========================================================================
   Pinned messages (JARVIS-API.md section 18.8; the owner's ask of
   2026-12-15). Pin / Unpin on each kept message of an opened chat, and one
   list of every pin, from every chat, above Conversations. The pins are kept
   on the PC with their chat (so the phone shows the same list, and deleting
   a chat takes its pins with it). No card: a pin is the owner's own bookmark
   on a chat already kept - nothing is sent, learned or acted on.
   ========================================================================== */

const pinsL = {
  /** readPinList() of the last read, or null before the first. */
  view: null,
  error: "",
  loading: false,
  /** One pin or unpin in flight: `{ id, idx }`. */
  busy: null,
};

async function loadMessagePins() {
  if (pinsL.loading || !IS_TAURI) return;
  pinsL.loading = true;
  try {
    pinsL.view = readPinList(await invoke("brain_message_pins"));
    pinsL.error = "";
  } catch (error) {
    pinsL.error = errorText(error);
  } finally {
    pinsL.loading = false;
  }
  paintMessagePins();
}

/** What renderTranscript needs for the Pin buttons of the opened chat. */
function pinHelpers(conv) {
  if (!conv || !conv.id || (chats.view && chats.view.hidden)) return null;
  const busy = pinsL.busy && pinsL.busy.id === conv.id ? pinsL.busy : null;
  return {
    pinned: conv.pinnedTurns || [],
    busy: busy || (pinsL.busy ? { idx: -1 } : null),
    decorate: (b) => { liveButtons.add(b); syncLiveButton(b); },
    onPin: (idx, on) => pinMessage(conv.id, idx, on),
  };
}

/** Pins (or unpins) one kept message by its number, then reads the list. */
async function pinMessage(id, idx, on) {
  if (pinsL.busy || !IS_TAURI) return;
  pinsL.busy = { id, idx };
  chats.focus = { keys: [`${on ? "unpin" : "pin"}:${id}:${idx}`, `${on ? "pin" : "unpin"}:${id}:${idx}`], at: Date.now() };
  paintHistory();
  try {
    const out = await invoke("brain_message_pin", { id, pinned: on, idx, text: null, role: null });
    if (out && out.ok === true) {
      const open = chats.open && chats.open.id === id ? chats.open : null;
      if (open) {
        const rest = (open.pinnedTurns || []).filter((n) => n !== idx);
        open.pinnedTurns = out.pinned ? [...rest, idx].sort((a, b) => a - b) : rest;
      }
      toast(out.pinned ? PIN_DONE : UNPIN_DONE, "ok");
    } else {
      toast(pinErrorWords(out), "bad");
    }
  } catch (error) {
    toast(errorText(error) || PIN_ERROR_FALLBACK, "bad");
  }
  pinsL.busy = null;
  paintHistory();
  loadMessagePins();
}

/** "Open chat" on a pin: the chat opens below its row and the pinned message
 *  is scrolled to. A chat older than the loaded pages gets its row put in
 *  above the list, the way a just-forked chat does. */
async function openPinnedMessage(pin) {
  if (chats.view && chats.view.hidden) return;
  // Whatever narrowed the list goes, as after a fork, so the chat is in view.
  const clearing = !!(chats.kind || chats.tag || chats.search.query || chats.archived);
  clearHistoryNarrowing();
  if (clearing) chats.rows = [];
  if (!chats.rows.some((c) => c.id === pin.id)) {
    chats.forked = {
      id: pin.id,
      row: { id: pin.id, title: pin.title, started: null, updated: pin.at, turns: null, device: "",
        hasVoice: false, tainted: false, kind: "chat", project: null, tagId: null },
    };
  }
  if (!(chats.openId === pin.id && chats.open)) await toggleConversation(pin.id);
  else paintHistory();
  const conv = chats.openId === pin.id ? chats.open : null;
  if (conv && chats.forked && chats.forked.id === pin.id) {
    // The real facts, now the chat is read.
    Object.assign(chats.forked.row, { title: conv.title, started: conv.started, updated: conv.updated,
      turns: conv.turns.length, tainted: conv.tainted, kind: conv.kind });
    paintHistory();
  }
  if (clearing) {
    chats.at = 0;
    await loadHistory();
  }
  const turn = $("history-transcript-turns")?.querySelector(`.history-turn[data-idx="${pin.idx}"]`);
  if (turn) {
    turn.classList.add("pin-target");
    turn.scrollIntoView({ block: "center" });
    setTimeout(() => turn.classList.remove("pin-target"), 2400);
  } else if (conv) {
    $("history-transcript-turns")?.scrollIntoView({ block: "start" });
  }
}

function paintMessagePins() {
  const box = $("message-pins");
  if (!box) return;
  box.replaceChildren();
  if (!IS_TAURI) {
    box.append(el("p", "note", PINS_LEAD));
    return;
  }
  const v = pinsL.view;
  if (!v) {
    box.append(el("p", "hint", pinsL.error || "Reading..."));
    return;
  }
  if (!v.available) {
    box.append(el("p", "hint", v.why || PIN_ERROR_FALLBACK));
    return;
  }
  if (v.hidden) {
    box.append(el("p", "hint", PINS_HIDDEN));
    return;
  }
  box.append(el("p", "note", PINS_LEAD));
  if (pinsL.error) box.append(el("p", "hint", pinsL.error));
  if (!v.pins.length) {
    box.append(el("p", "empty", PINS_EMPTY));
    return;
  }
  box.append(el("p", "hint", pinCountWords(v.count, v.cap)));
  const list = el("div", "rows message-pins-rows");
  for (const p of v.pins) {
    const named = p.title || NO_TITLE;
    const open = button(PINS_OPEN, () => openPinnedMessage(p));
    open.setAttribute("aria-label", `Open ${named} at this message`);
    const unpin = button(UNPIN, () => pinMessage(p.id, p.idx, false), { live: true });
    unpin.setAttribute("aria-label", `Unpin this message from ${named}`);
    const item = row({
      tag: pinWho(p.role),
      title: "",
      meta: [`${named}${whenLine(p.at) ? ` · ${whenLine(p.at)}` : ""}`],
      actions: [open, unpin],
    });
    // The pinned words themselves, kept as text.
    item.querySelector(".row-title").replaceWith(el("span", "row-title message-pin-text", p.text));
    list.append(item);
  }
  box.append(list);
}

/** Back to every chat: no kind, no tag chip, no search words and no Archived
 *  list (a fork's new chat is shown whatever the owner had narrowed the list
 *  to; a fork of an archived chat is a NEW live chat, never archived). */
function clearHistoryNarrowing() {
  const s = chats.search;
  clearTimeout(s.timer);
  s.query = "";
  s.view = null;
  s.loading = false;
  s.error = "";
  s.seq += 1;
  chats.kind = "";
  chats.tag = "";
  chats.archived = false;
  chats.more = false;
  const box = $("history-filter");
  if (box) box.value = "";
  const kind = $("history-kind");
  if (kind) kind.value = "";
}

/** "Read aloud" on the owner's own messages in History (read-mine.js). */
const mineReader = createMineReader({
  invoke: (command, args) => window.__TAURI__.core.invoke(command, args),
});
stopOnStopEverything(mineReader);

/** Copy on an opened old answer: the bar's own private copy (kept out of
 *  Windows' clipboard history), or a plain one from an older build. */
async function copyOldAnswer(text, btn) {
  try {
    await invoke("write_clipboard_private", { text });
  } catch {
    try {
      await navigator.clipboard.writeText(text);
    } catch (error) {
      toast(errorText(error), "bad");
      return;
    }
  }
  const was = btn.textContent;
  btn.textContent = HISTORY_COPIED;
  setTimeout(() => { btn.textContent = was; }, 1200);
}

/** One conversation's row, in the list or in the search results. */
function conversationRow(c, { needle = "", snippet = null } = {}) {
  const open = chats.openId === c.id;
  const device = deviceTag(c.device);
  const archived = c.archived === true;
  // Every row's buttons say WHICH chat they are for (the second chat audit,
  // 2026-09-28, desktop A1): "Open" ten times over names nothing.
  const named = c.title || NO_TITLE;
  // "About this conversation" (the owner, 2026-11-15: "does chat history have
  // ... an info menu that i can click show ... without this being
  // overwhelming"): one small quiet "i" with the row's own facts behind it.
  // It reads what the row already holds - no request, no write, no card of
  // its own - and it is drawn FIRST, so the row's three actions still read as
  // Open / Archive / Delete.
  const info = button("i", () => openChatInfo(c),
    { title: "What this PC knows about this conversation. Nothing changes." });
  info.classList.add("ghost");
  info.setAttribute("aria-label", `About ${named}`);
  info.dataset.fkey = `about:${c.id}`;
  const item = row({
    tag: device.tag,
    title: c.title || NO_TITLE,
    meta: [rowMeta(c), snippet ? hitsWords(c.hits) : ""],
    actions: [
      info,
      button(open ? "Close" : "Open", () => toggleConversation(c.id, needle),
        { title: open ? "Close the conversation." : "Read the conversation. Nothing changes." }),
      // Archive / Unarchive (the owner's ask of 2026-10-29: "make sure i can
      // archive and delete chats (with a confirm step)"). Reversible, so NO
      // question: the label comes from the shared table by what the row is,
      // and the archive command names the direction.
      button(historyLabelFor("archive", c.pinned === true, archived), () => archiveConversation(c),
        { title: archived
          ? "Put this chat back in your chats."
          : "Put this chat away. Nothing is deleted, and you can bring it back from Archived." }),
      button(ACTION_LABELS.delete, () => deleteConversation(c),
        { danger: true, live: true, title: "Delete this conversation from this PC. There is no undo." }),
    ],
  });
  item.dataset.id = c.id;
  // Chat tags: the tag pill under the title, a "Move to" menu, and - while
  // an older chat is being found to file - a button (and a tap on the row)
  // that files this one.
  const tagView = chats.tags && chats.tags.available && !chats.tags.hidden ? chats.tags : null;
  const tagOf = tagView ? tagById(tagView, c.tagId) : null;

  if (device.words) item.querySelector(".row-tag").title = device.words;
  // The info button is [0]; its aria-label is already set above, from `named`.
  const buttons = item.querySelectorAll(".row-actions button");
  if (buttons[1]) {
    buttons[1].setAttribute("aria-label", `${open ? "Close" : "Open"} ${named}`);
    buttons[1].dataset.fkey = `open:${c.id}`;
  }
  if (buttons[2]) {
    buttons[2].setAttribute("aria-label", `${historyLabelFor("archive", c.pinned === true, archived)} ${named}`);
    buttons[2].dataset.fkey = `archive:${c.id}`;
  }
  if (buttons[3]) {
    buttons[3].setAttribute("aria-label", `Delete ${named}`);
    buttons[3].dataset.fkey = `delete:${c.id}`;
  }
  const main = item.querySelector(".row-main");
  if (tagOf) main.append(tagPillNode(tagOf));
  const actionsBox = item.querySelector(".row-actions");
  if (chats.filing && tagView) {
    const go = button(fileUnderWords(chats.filing.name), () => {
      chats.focus = { keys: [`move:${c.id}`, `open:${c.id}`, "editor-toggle"], at: Date.now() };
      return fileChat(c.id, chats.filing.tagId);
    },
      { live: true, title: tagBannerText(chats.filing.name) });
    go.classList.add("history-file-here");
    // The label starts with the words on the button, so Voice Access can say them.
    go.setAttribute("aria-label", `${fileUnderWords(chats.filing.name)}: ${named}`);
    go.dataset.fkey = `file:${c.id}`;
    actionsBox.prepend(go);
    item.dataset.filing = "true";
    item.addEventListener("click", (e) => {
      if (e.target.closest("button, select, input, a, textarea")) return;
      go.click();
    });
  }
  const move = moveControl(c, tagView);
  if (move) actionsBox.insertBefore(move, actionsBox.lastElementChild);
  if (snippet) {
    const p = el("p", "search-snippet");
    renderSnippet(p, snippet, { el });
    main.append(p);
  }
  const kindTag = KIND_TAG[c.kind] || "";
  if (c.hasVoice || c.tainted || archived || (kindTag && c.kind !== "live")) {
    const marks = el("span", "history-marks");
    // What kind of conversation it is (the chat audit, 2026-09-28). A Live
    // session says so in its line ("Live · 12 min · Today 14:05").
    if (kindTag && c.kind !== "live") {
      const kind = el("span", "history-mark history-mark-kind", kindTag);
      kind.dataset.kind = c.kind;
      kind.title = KIND_TITLE[c.kind] || "";
      marks.append(kind);
    }
    if (c.hasVoice) {
      const mic = el("span", "history-mark history-mark-voice", "voice");
      mic.title = "Some of it was said aloud to Atlas.";
      marks.append(mic);
    }
    if (c.tainted) {
      const taint = el("span", "history-mark history-mark-taint", "read outside text");
      taint.title = TAINT_TITLE;
      marks.append(taint);
    }
    // Put away (2026-10-29): the row says so, and the way back is Unarchive.
    if (archived) {
      const put = el("span", "history-mark history-mark-archived", ARCHIVED);
      put.title = ARCHIVED_NOT_CONTINUED;
      marks.append(put);
    }
    main.append(marks);
  }
  return item;
}

/**
 * "About this conversation" (the owner, 2026-11-15): the facts the row already
 * holds, in the one dialog this window draws - which app it was had in, when
 * it started and was last used, how many messages, and only the marks it
 * carries. Nothing is asked of the PC, nothing is written, and it closes on
 * Escape, on Close and on a click outside.
 *
 * The words are `chatInfoCard`'s (history-view.js), so the phone says the same
 * ones; the tag's name comes from this window's own tag list, and when that
 * list may not be read (App lock / hidden memory lists) the card says nothing
 * about filing at all.
 */
function openChatInfo(c) {
  const tagView = chats.tags && chats.tags.available && !chats.tags.hidden ? chats.tags : null;
  const tagOf = tagView ? tagById(tagView, c.tagId) : null;
  const card = chatInfoCard(c, Date.now(), {
    tagName: tagOf ? tagOf.name : "",
    tagsKnown: Boolean(tagView),
  });
  openDialog(card.title, (body, api) => {
    const list = el("ul", "history-info-lines");
    for (const line of card.lines) list.append(el("li", "", line));
    body.append(list);
    return [button(card.close, () => api.close())];
  }, { outside: true });
}

/** The PC's search results, in place of the list, while words are in the box. */
function paintSearchResults(box) {
  const s = chats.search;
  box.append(el("p", "hint history-search-note", SEARCH_NOTE));
  const status = el("p", "empty history-search-status");
  status.setAttribute("role", "status");
  box.append(status);
  const v = s.view;
  if (s.error) {
    status.classList.add("failed");
    status.textContent = `Could not search: ${s.error}`;
    return;
  }
  if (!v) {
    status.textContent = SEARCHING;
    return;
  }
  if (!v.queryOk) {
    status.textContent = v.why;
    return;
  }
  if (s.loading) status.textContent = SEARCHING;
  else if (!v.conversations.length) status.textContent = v.whyNot || SEARCH_NONE;
  else {
    const n = v.conversations.length;
    status.textContent = `${n} ${n === 1 ? "conversation matches" : "conversations match"}.`;
  }
  const list = el("div", "rows history-rows history-search-rows");
  for (const c of v.conversations.filter(matchesTagChip)) {
    list.append(conversationRow(c, { needle: s.query, snippet: c.snippet }));
    if (chats.deleting && chats.deleting.id === c.id) list.append(deletingNode(c));
    if (chats.openId === c.id) list.append(transcriptNode());
  }
  box.append(list);
  const more = searchMoreWords(v);
  if (more) box.append(el("p", "empty", more));
}

/** The ON card left the queue: read the switch again after the backend has
 *  had a moment to apply an approval. Still off: it was denied or ran out
 *  of time, and that is said - the learning switch's handler, for history. */
onQueue((queue) => {
  const ask = chats.ask;
  if (!ask || !ask.cardId || ask.gone) return;
  const items = (queue && Array.isArray(queue.items)) ? queue.items : [];
  if (items.some((item) => item && item.id === ask.cardId)) return;
  ask.gone = true;
  setTimeout(async () => {
    if (chats.ask !== ask) return;
    chats.at = 0;
    await loadHistory();
    if (chats.ask === ask) {
      chats.ask = null;
      if (!(chats.view && chats.view.enabled)) toast(DENIED_REPLY, "bad");
      paintHistory();
    }
  }, MODEL_ASK_GRACE_MS);
});

// Private answers turned on or off, or a Show ran out: read the list again -
// Rust decides whether it comes back hidden.
if (IS_TAURI && TAURI.event && TAURI.event.listen) {
  const rereadHistory = () => {
    chats.at = 0;
    if (state.view === "history") loadHistory();
  };
  TAURI.event.listen("security-changed", rereadHistory);
  TAURI.event.listen("private-hidden", rereadHistory);
}

function paintHistorySettings() {
  const box = $("history-settings");
  if (!box) return;
  box.replaceChildren();
  const v = chats.view;
  if (!v) {
    const line = el("p", "empty", chats.error ? `Could not read the chat history: ${chats.error}` : "Reading…");
    if (chats.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadHistory));
    }
    box.append(line);
    return;
  }
  if (!v.available) {
    box.append(el("p", "empty", v.why));
    return;
  }

  const label = el("label", "history-switch");
  const input = document.createElement("input");
  input.type = "checkbox";
  input.id = "history-enabled";
  input.setAttribute("role", "switch");
  input.setAttribute("aria-describedby", "history-switch-detail");
  input.checked = v.enabled;
  label.append(input, el("span", "history-switch-label", SWITCH_LABEL));
  const detail = el("p", "note history-switch-detail", SWITCH_DETAIL);
  detail.id = "history-switch-detail";
  box.append(label, detail);
  // Turning it ON waits for a live link (rule 4); OFF never does.
  if (!v.enabled) {
    input.dataset.title = "Asks you first, with an approval card.";
    liveButtons.add(input);
    syncLiveButton(input);
  }
  input.addEventListener("change", async () => {
    const want = input.checked;
    // Show what the PC says, never what was clicked: ON is only a card.
    input.checked = v.enabled;
    input.disabled = true;
    input.dataset.busy = "true";
    await setHistoryEnabled(want);
  });

  if (chats.ask || v.waiting) {
    box.append(el("p", "hint learning-waiting history-waiting",
      `Waiting for your approval to turn chat history on. Approve it ${APPROVE_WHERE}.`));
  }
  const why = notRecordingLine(v);
  if (why) box.append(el("p", "history-why-not", why));

  const keep = el("label", "history-keep");
  keep.append(el("span", "history-keep-label", "Delete conversations older than"));
  const select = document.createElement("select");
  select.id = "history-keep";
  select.className = "field";
  const choices = KEEP_CHOICES.some((c) => c.days === v.keepDays)
    ? KEEP_CHOICES
    : [...KEEP_CHOICES, { days: v.keepDays, label: keepLabel(v.keepDays) }];
  for (const c of choices) {
    const option = document.createElement("option");
    option.value = String(c.days);
    option.textContent = c.label;
    select.append(option);
  }
  select.value = String(v.keepDays);
  select.dataset.title = "Older conversations are deleted from this PC. There is no undo.";
  liveButtons.add(select);
  syncLiveButton(select);
  select.addEventListener("change", async () => {
    const days = Number(select.value);
    select.value = String(v.keepDays);
    // A shorter period (or any, from "Never") deletes conversations now,
    // with no undo: asked first, the phone's question word for word.
    if (keepNeedsConfirm(v.keepDays, days)
        && !window.confirm(`${keepConfirm(days)}\n\n${KEEP_SUPPORT_NOTE}`)) return;
    select.disabled = true;
    select.dataset.busy = "true";
    await setKeepDays(days);
  });
  keep.append(select);
  box.append(keep);
}

function paintHistoryList() {
  const box = $("history-list");
  if (!box) return;
  // The find box is drawn afresh with the list (the 15-second re-read
  // repaints it): the keyboard and the caret stay where the owner left them.
  const active = document.activeElement;
  const refocus = active && active.id === "history-find"
    ? [active.selectionStart, active.selectionEnd] : null;
  rememberTagFocus();
  paintHistoryListNow(box);
  if (chats.open && $("history-transcript-turns")) paintFound();
  if (refocus) {
    const input = $("history-find");
    if (input) {
      input.focus({ preventScroll: true });
      try { input.setSelectionRange(refocus[0], refocus[1]); } catch { /* type=search may refuse */ }
    }
  }
  if (!chats.batch) giveBackTagFocus();
}

function paintHistoryListNow(box) {
  box.replaceChildren();
  const v = chats.view;
  if (!v) {
    box.append(el("p", "empty", chats.error ? "Nothing to show until the chat history can be read." : "Reading…"));
    return;
  }
  if (!v.available) {
    box.append(el("p", "empty", "Nothing to show until this PC keeps chat history."));
    return;
  }
  if (v.hidden) {
    const hidden = el("div", "private-hidden");
    const n = v.hiddenCount;
    hidden.append(el("p", "empty", n
      ? `${n} ${n === 1 ? "conversation" : "conversations"}, hidden until Windows Hello confirms it is you.`
      : "Hidden until Windows Hello confirms it is you."));
    hidden.append(button("Show", revealHistory,
      { title: "Asks Windows Hello - your PIN, fingerprint or face - then shows this list." }));
    // The search box above does nothing while the list is hidden, and used to
    // say nothing about it (the second chat audit, 2026-09-28, desktop C6).
    hidden.append(el("p", "hint", "Searching, and Continue this chat, work again after you press Show."));
    box.append(hidden);
    return;
  }
  // "Search what was said" (section 71; the owner's answer of 2026-09-27:
  // "shown on screen only; nothing saved, nothing handed to the AI"): two
  // letters or more, and the PC's results are shown instead of the list.
  const s = chats.search;
  if (s.query.length >= SEARCH_MIN && !s.oldPc && IS_TAURI) {
    paintSearchResults(box);
    return;
  }
  // A chat just forked whose row is in no list yet (the list read is still
  // on its way): its row and transcript are drawn above, as the phone does.
  const fk = chats.forked;
  if (fk && chats.openId === fk.id && !chats.rows.some((c) => c.id === fk.id)
      && !(s.view?.conversations || []).some((c) => c.id === fk.id)) {
    const top = el("div", "rows history-rows history-forked");
    top.append(conversationRow(fk.row));
    top.append(transcriptNode());
    box.append(top);
  }
  if (!chats.rows.length) {
    box.append(el("p", "empty", chats.archived
      ? "No chats are archived."
      : chats.tag ? NO_TAG_CHATS : chats.kind ? HISTORY_FILTER_NONE : v.enabled
        ? "No conversations kept yet."
        : "No conversations kept. Chat history is off."));
    return;
  }
  // One letter, or a PC that cannot search the words: the list already
  // loaded, narrowed by its title only - nothing is asked of the PC. The
  // same shape as "What Atlas knows about you"'s filter (renderFacts).
  const needle = s.query.toLowerCase();
  if (needle && s.oldPc) box.append(el("p", "hint history-search-note", s.oldPc));
  const shown = needle
    ? chats.rows.filter((c) => String(c.title || "").toLowerCase().includes(needle))
    : chats.rows;
  if (needle && !shown.length) {
    box.append(el("p", "empty", chats.more
      ? "No loaded conversations match that search. \"Load older\" may bring in more to search."
      : "No conversations match that search."));
  }
  const appendRow = (list, c) => {
    list.append(conversationRow(c));
    if (chats.deleting && chats.deleting.id === c.id) list.append(deletingNode(c));
    if (chats.openId === c.id) list.append(transcriptNode());
  };
  // The archived list (2026-10-29): one flat list with one sentence saying why
  // its rows are not carried on, rather than the live list's tag sections - an
  // archived chat is somewhere chats are put, not a filing system of its own.
  if (chats.archived) {
    box.append(el("p", "hint history-archived-note", ARCHIVED_NOT_CONTINUED));
    const list = el("div", "rows history-rows history-archived-rows");
    for (const c of shown.filter(matchesTagChip)) appendRow(list, c);
    box.append(list);
    if (chats.more) {
      const more = el("div", "row-actions history-more");
      more.append(button(chats.older ? "Loading…" : "Load older", loadOlderHistory,
        { title: "Show the next page of older conversations." }));
      box.append(more);
    }
    return;
  }
  const tagView = chats.tags && chats.tags.available && !chats.tags.hidden ? chats.tags : null;
  if (tagView && tagView.tags.length && !chats.tag) {
    // Sections, one per tag in the owner's order, "Untagged" last
    // (docs/CHAT-TAGS-DESIGN.md sections 1 and 6). Each header is a button.
    // With no tags at all the list stays flat, as on the phone.
    const exact = !chats.kind && !needle;
    for (const sec of groupRows(shown, tagView, { exact })) {
      box.append(sectionNode(sec, appendRow));
    }
  } else {
    const list = el("div", "rows history-rows");
    for (const c of shown.filter(matchesTagChip)) appendRow(list, c);
    box.append(list);
  }
  if (chats.more) {
    const more = el("div", "row-actions history-more");
    more.append(button(chats.older ? "Loading…" : "Load older", loadOlderHistory,
      { title: "Show the next page of older conversations." }));
    box.append(more);
  }
}

/* ---- Chat tags and sections (history-tags.js; docs/CHAT-TAGS-DESIGN.md) --- */

/** Whether a row belongs under the chip chosen ("" is every chat). */
function matchesTagChip(c) {
  if (!chats.tag) return true;
  if (chats.tag === "none") return c.tagId === null || c.tagId === undefined;
  return c.tagId === Number(chats.tag);
}

/** A tag's small pill: its icon and its name, in its colour. */
function tagPillNode(tag) {
  const pill = el("span", "history-tagpill");
  pill.dataset.colour = String(tag.colour);
  pill.append(iconNode(tag.icon), el("span", "", tag.name));
  pill.title = `Tag: ${tag.name}`;
  return pill;
}

/** One collapsible section: a header button (icon, name, count, chevron)
 *  and the rows below it. Open or closed is remembered on this device. */
function sectionNode(sec, appendRow) {
  const wrap = el("div", "history-section");
  wrap.dataset.key = sec.key;
  if (sec.tag) wrap.dataset.colour = String(sec.tag.colour);
  const name = sec.tag ? sec.tag.name : UNTAGGED;
  let open = sectionIsOpen(chats.sectionFlags, sec.key);
  const head = el("button", "history-section-head");
  head.type = "button";
  const bodyId = `history-section-${sec.key}`;
  head.setAttribute("aria-controls", bodyId);
  head.dataset.fkey = `sec:${sec.key}`;
  head.append(
    iconNode(sec.tag ? sec.tag.icon : "folder"),
    el("span", "history-section-name", tagHeaderText(name, sec.count)),
    el("span", "history-section-chevron"),
  );
  head.querySelector(".history-section-chevron").setAttribute("aria-hidden", "true");
  const body = el("div", "history-section-body");
  body.id = bodyId;
  if (sec.rows.length) {
    const list = el("div", "rows history-rows");
    for (const c of sec.rows) appendRow(list, c);
    body.append(list);
  } else {
    body.append(el("p", "empty", NOT_LOADED_LINE));
  }
  const apply = () => {
    head.setAttribute("aria-expanded", String(open));
    // The state is aria-expanded's to say; the label is the name and count.
    head.setAttribute("aria-label", sectionLabel(name, sec.count));
    body.hidden = !open;
  };
  apply();
  head.addEventListener("click", () => {
    open = !open;
    chats.sectionFlags = saveOpenFlag(sec.key, open);
    apply();
  });
  wrap.append(head, body);
  return wrap;
}

/** "Move to": a menu of the tags and "No tag", on a row. Null when there
 *  are no tags to move to (an older PC, or the list is hidden). */
function moveControl(c, tagView) {
  if (!tagView || !tagView.tags.length) return null;
  const select = document.createElement("select");
  select.className = "field history-move";
  select.dataset.fkey = `move:${c.id}`;
  select.setAttribute("aria-label", `${MOVE_TO}: ${c.title || NO_TITLE}`);
  const first = document.createElement("option");
  first.value = "";
  first.textContent = MOVE_PLACEHOLDER;
  select.append(first);
  for (const t of tagView.tags) {
    const o = document.createElement("option");
    o.value = String(t.id);
    o.textContent = t.name;
    o.disabled = t.id === c.tagId;
    select.append(o);
  }
  const none = document.createElement("option");
  none.value = "none";
  none.textContent = NO_TAG;
  none.disabled = c.tagId === null || c.tagId === undefined;
  select.append(none);
  select.value = "";
  select.dataset.title = `${MOVE_TO}… Files this chat under a tag, or takes its tag off. Nothing else changes.`;
  liveButtons.add(select);
  syncLiveButton(select);
  select.addEventListener("change", async () => {
    const value = select.value;
    select.value = "";
    if (!value) return;
    select.disabled = true;
    // The row moves to another section: keep the keyboard on it if it is
    // still on screen, else on the header of the section it landed under.
    chats.focus = {
      keys: [`move:${c.id}`, `sec:${value === "none" ? "none" : value}`, `open:${c.id}`,
        `chip:${chats.tag}`, "editor-toggle"],
      at: Date.now(),
    };
    await fileChat(c.id, value === "none" ? null : Number(value));
  });
  return select;
}

/** Files ONE chat under a tag (tagId a number) or takes its tag off (null).
 *  No card; Rust holds it on a stale link. Returns whether it worked. */
async function fileChat(id, tagId) {
  let ok = false;
  try {
    const out = await invoke("brain_history_tag", { id, tagId });
    if (out && out.ok === false) {
      toast(tagErrorWords(out), "bad");
    } else {
      ok = true;
      const t = tagById(chats.tags, tagId);
      toast(tagId === null ? UNFILED_WORDS : filedWords(t ? t.name : "that tag"), "ok");
      const setTag = (r) => { if (r.id === id) r.tagId = tagId; };
      chats.rows.forEach(setTag);
      if (chats.search.view) chats.search.view.conversations.forEach(setTag);
      // Filing from the banner is done: the banner goes, the search stays.
      if (chats.filing && chats.filing.tagId === tagId) chats.filing = null;
    }
  } catch (error) {
    toast(errorText(error), "bad");
  }
  chats.at = 0;
  await loadHistory();
  return ok;
}

/** The chip row, the Tags editor and the banner, above the search box. */
function paintHistoryTagBar() {
  paintTagBarNow();
  if (!chats.batch) giveBackTagFocus();
}

function paintTagBarNow() {
  const box = $("history-tagbar");
  if (!box) return;
  const v = chats.view;
  const tv = chats.tags;
  const show = Boolean(v && v.available && !v.hidden && !chats.archived
    && tv && tv.available && !tv.hidden);
  // "Suggest tags overnight" holds no chat words, so its row still shows while
  // the private lists are hidden (JARVIS-API.md section 104.4); nothing else does.
  const sg = chats.suggest;
  const rowOnly = !show && Boolean(v && v.available && tv && tv.available && tv.hidden
    && !(sg.loaded && !(sg.state && sg.state.available)));
  box.hidden = !show && !rowOnly;
  // Typing in the editor survives a repaint: the control that had the
  // keyboard is found again by its `data-fkey` (giveBackTagFocus, after paint).
  rememberTagFocus();
  box.replaceChildren();
  if (rowOnly) {
    box.append(suggestRowNode());
    if (!chats.suggest.loaded && !chats.suggest.reading) refreshSuggest();
    return;
  }
  if (!show) return;

  if (chats.filing) {
    const t = tagById(tv, chats.filing.tagId);
    const banner = el("div", "history-file-banner");
    banner.setAttribute("role", "status");
    if (t) banner.dataset.colour = String(t.colour);
    banner.append(el("p", "", tagBannerText(chats.filing.name)));
    const cancel = button(BANNER_CANCEL, () => { chats.filing = null; paintHistory(); });
    cancel.dataset.fkey = "banner-cancel";
    banner.append(cancel);
    box.append(banner);
  }

  const chips = el("div", "tag-chips");
  chips.setAttribute("role", "group");
  chips.setAttribute("aria-label", TAG_CHIPS_LABEL);
  const chip = (value, label, count, tag) => {
    const b = el("button", "tag-chip");
    b.type = "button";
    if (tag) {
      b.dataset.colour = String(tag.colour);
      b.append(iconNode(tag.icon));
    }
    b.append(el("span", "", label));
    if (count !== null) b.append(el("span", "tag-chip-count", String(count)));
    b.setAttribute("aria-pressed", String(chats.tag === value));
    b.dataset.fkey = `chip:${value}`;
    b.addEventListener("click", () => setTagChip(value));
    return b;
  };
  chips.append(chip("", TAG_ALL, null, null));
  for (const t of tv.tags) chips.append(chip(String(t.id), t.name, t.count, t));
  chips.append(chip("none", UNTAGGED, tv.untagged, null));
  const edit = el("button", "btn small tag-editor-toggle", TAGS_TITLE);
  edit.type = "button";
  edit.id = "tag-editor-toggle";
  edit.dataset.fkey = "editor-toggle";
  edit.setAttribute("aria-expanded", String(chats.editor.open));
  edit.setAttribute("aria-controls", "tag-editor");
  edit.addEventListener("click", () => {
    chats.editor.open = !chats.editor.open;
    chats.editor.error = "";
    paintHistoryTagBar();
    // The switch's state is read when the editor opens (no push).
    if (chats.editor.open) refreshSuggest();
  });
  chips.append(edit);
  box.append(chips);
  if (chats.editor.open) box.append(tagEditorNode(tv));
}

/* ---- Keeping the keyboard where it was (docs/CHAT-TAGS-DESIGN.md section 10) ----
 *
 * Every interactive tag control carries a stable `data-fkey` (chip:3, sec:none,
 * move:<chat id>, up:<tag id>...). The list and the tag bar are drawn afresh
 * on each repaint, so the control that had the keyboard is remembered by that
 * key and found again afterwards - even when pressing it disabled it for a
 * moment (which drops focus). A control that is gone hands the keyboard to a
 * named neighbour (a moved row to the header it landed under). */

const FOCUS_KEEP_MS = 30_000;

/** The keys to try after `key`, in order, when the control itself is gone. */
function focusFallbacks(key) {
  const [kind, id] = [key.slice(0, key.indexOf(":")), key.slice(key.indexOf(":") + 1)];
  switch (kind) {
    case "up": return [`down:${id}`, `name:${id}`];
    case "down": return [`up:${id}`, `name:${id}`];
    case "del": return ["add-name", "editor-toggle"];
    case "rename": return [`name:${id}`];
    case "move": return [`open:${id}`];
    case "file": return [`move:${id}`, `open:${id}`];
    case "fork": return [`open:${id.slice(0, id.lastIndexOf(":"))}`];
    case "chip": return ["chip:"];
    default: return key === "add-btn" ? ["add-name"] : [];
  }
}

function inTagBoxes(node) {
  return Boolean(node && node.closest && node.closest("#history-tagbar, #history-list"));
}

/** Notes which tag control has the keyboard (and its caret). */
function noteTagFocus(node) {
  const key = node && node.dataset ? node.dataset.fkey : "";
  if (!key) return;
  const caret = typeof node.selectionStart === "number" && node.type !== "search";
  chats.focus = {
    keys: [key, ...focusFallbacks(key)],
    start: caret ? node.selectionStart : null,
    end: caret ? node.selectionEnd : null,
    at: Date.now(),
  };
}

/** Called just before a repaint: the caret has moved since the last focus event. */
function rememberTagFocus() {
  const a = document.activeElement;
  if (a && a.dataset && a.dataset.fkey && inTagBoxes(a)) noteTagFocus(a);
}

let givingBackFocus = false;

/** Called after a repaint: puts the keyboard back on the control it was on. */
function giveBackTagFocus() {
  const f = chats.focus;
  if (!f || Date.now() - f.at > FOCUS_KEEP_MS) return;
  const a = document.activeElement;
  if (a && a !== document.body && a.isConnected) return;   // the keyboard is somewhere real
  const boxes = ["history-tagbar", "history-list"].map((id) => $(id)).filter(Boolean);
  for (const [i, key] of f.keys.entries()) {
    let found = null;
    for (const box of boxes) {
      for (const n of box.querySelectorAll("[data-fkey]")) {
        if (n.dataset.fkey === key) { found = n; break; }
      }
      if (found) break;
    }
    if (!found || found.disabled || found.closest("[hidden]")) continue;
    givingBackFocus = true;
    try {
      found.focus({ preventScroll: true });
      if (i === 0 && f.start !== null && f.start !== undefined) {
        try { found.setSelectionRange(f.start, f.end); } catch { /* a select has no caret */ }
      }
    } finally {
      givingBackFocus = false;
    }
    return;
  }
}

/** A tag menu, the editor or a text box in it is in use: no repaint under the hand. */
function tagControlBusy() {
  const a = document.activeElement;
  if (!a || !a.closest) return false;
  if (a.closest("#tag-editor")) return true;
  return a.tagName === "SELECT" && inTagBoxes(a);
}

if (typeof document !== "undefined") {
  document.addEventListener("focusin", (e) => {
    if (givingBackFocus) return;
    if (inTagBoxes(e.target) && e.target.dataset && e.target.dataset.fkey) noteTagFocus(e.target);
    else chats.focus = null;
  });
  // A click on empty space (or anything that is not a tag control) lets go.
  document.addEventListener("pointerdown", (e) => {
    if (!(e.target && e.target.closest && e.target.closest("[data-fkey]"))) chats.focus = null;
  }, true);
  // A repaint held back while a menu was open happens once it is closed.
  document.addEventListener("focusout", () => {
    if (!chats.paintPending) return;
    setTimeout(() => {
      if (chats.paintPending && !tagControlBusy() && state.view === "history") paintHistory();
    }, 0);
  });
}

/** A chip was pressed: show one tag's chats (the PC filters), or all. */
function setTagChip(value) {
  chats.tag = chats.tag === value ? "" : value;
  chats.rows = [];
  chats.more = false;
  chats.openId = null;
  chats.open = null;
  chats.openFacts = null;
  chats.view = chats.view ? { ...chats.view, conversations: [] } : null;
  paintHistory();
  loadHistory();
  if (chats.search.query.length >= SEARCH_MIN) onHistorySearch();
}

/** One edit to the tags (add, rename, style, move, delete). Says the PC's
 *  refusal as one plain sentence, in the editor. */
async function editTags(args) {
  const editor = chats.editor;
  editor.error = "";
  try {
    const out = await invoke("brain_history_tags_edit", {
      op: args.op, id: args.id ?? null, name: args.name ?? null, colour: args.colour ?? null,
      icon: args.icon ?? null, before: args.before ?? null,
    });
    if (out && out.ok === false) {
      editor.error = tagErrorWords(out);
      paintHistoryTagBar();
      return false;
    }
  } catch (error) {
    editor.error = errorText(error);
    paintHistoryTagBar();
    return false;
  }
  chats.at = 0;
  await loadHistory();
  return true;
}

function optionsFor(select, items, current) {
  for (const [value, label] of items) {
    const o = document.createElement("option");
    o.value = String(value);
    o.textContent = label;
    select.append(o);
  }
  select.value = String(current);
}

/** A name box's value cut to NAME_MAX code points (never inside a surrogate
 *  pair), the caret kept. The browser's own maxLength counts UTF-16 units. */
function limitNameField(input) {
  const clipped = clipTagName(input.value);
  if (clipped !== input.value) {
    const caret = Math.min(input.selectionStart ?? clipped.length, clipped.length);
    queueMicrotask(() => { try { input.setSelectionRange(caret, caret); } catch { /* no caret */ } });
  }
  return clipped;
}

const COLOUR_ITEMS = TAG_COLOURS.map((c) => [c.slot, c.name[0].toUpperCase() + c.name.slice(1)]);
const ICON_ITEMS = TAG_ICONS.map((n) => [n, n[0].toUpperCase() + n.slice(1)]);

/** The Tags editor: add, rename, recolour, pick an icon, reorder, delete. */
function tagEditorNode(tv) {
  const editor = chats.editor;
  const box = el("div", "tag-editor");
  box.id = "tag-editor";
  box.append(el("h3", "", TAGS_TITLE), el("p", "note", TAGS_EDITOR_NOTE));
  tv.tags.forEach((t, i) => {
    const line = el("div", "tag-editor-row");
    line.dataset.colour = String(t.colour);
    line.dataset.tag = String(t.id);
    line.append(tagPillNode(t));
    const input = document.createElement("input");
    input.className = "field";
    input.id = `tag-name-${t.id}`;
    input.dataset.fkey = `name:${t.id}`;
    input.type = "text";
    input.autocomplete = "off";
    input.spellcheck = false;
    input.setAttribute("aria-label", `${NAME_LABEL}: ${t.name}`);
    input.value = editor.drafts.names[t.id] ?? t.name;
    input.addEventListener("input", () => {
      input.value = limitNameField(input);
      editor.drafts.names[t.id] = input.value;
    });
    const rename = async () => {
      const name = validTagName(input.value);
      if (name === t.name) { delete editor.drafts.names[t.id]; return; }
      if (name === null) {
        editor.error = tagErrorWords({ error: "bad_name" });
        paintHistoryTagBar();
        return;
      }
      if (await editTags({ op: "rename", id: t.id, name })) delete editor.drafts.names[t.id];
    };
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); rename(); } });
    const colour = document.createElement("select");
    colour.className = "field";
    colour.setAttribute("aria-label", `Colour for ${t.name}`);
    colour.dataset.fkey = `colour:${t.id}`;
    optionsFor(colour, COLOUR_ITEMS, t.colour);
    colour.addEventListener("change", () => editTags({ op: "style", id: t.id, colour: Number(colour.value) }));
    const icon = document.createElement("select");
    icon.className = "field";
    icon.setAttribute("aria-label", `Icon for ${t.name}`);
    icon.dataset.fkey = `icon:${t.id}`;
    optionsFor(icon, ICON_ITEMS, t.icon);
    icon.addEventListener("change", () => editTags({ op: "style", id: t.id, icon: icon.value }));
    for (const s of [colour, icon]) { liveButtons.add(s); syncLiveButton(s); }
    const up = button(MOVE_UP,
      () => (i === 0 ? null : editTags({ op: "move", id: t.id, before: tv.tags[i - 1].id })),
      { live: true, title: `${MOVE_UP}: ${t.name}` });
    up.disabled = i === 0;
    up.setAttribute("aria-label", `${MOVE_UP}: ${t.name}`);
    up.dataset.fkey = `up:${t.id}`;
    const down = button(MOVE_DOWN,
      () => editTags({ op: "move", id: t.id, before: tv.tags[i + 2] ? tv.tags[i + 2].id : null }),
      { live: true, title: `${MOVE_DOWN}: ${t.name}` });
    down.setAttribute("aria-label", `${MOVE_DOWN}: ${t.name}`);
    down.dataset.fkey = `down:${t.id}`;
    down.disabled = i === tv.tags.length - 1;
    const del = button(DELETE_TAG, async () => {
      if (!window.confirm(tagDeleteConfirm(t.name, t.count))) return;
      // If its chip was chosen, the re-read finds the tag gone and shows All.
      await editTags({ op: "delete", id: t.id });
    }, { danger: true, live: true, title: `${DELETE_TAG}: ${t.name}` });
    del.setAttribute("aria-label", `${DELETE_TAG}: ${t.name}`);
    del.dataset.fkey = `del:${t.id}`;
    const renameBtn = button(TAG_RENAME, rename, { live: true, title: `${TAG_RENAME}: ${t.name}` });
    renameBtn.setAttribute("aria-label", `${TAG_RENAME}: ${t.name}`);
    renameBtn.dataset.fkey = `rename:${t.id}`;
    line.append(input, renameBtn, colour, icon, up, down, del);
    box.append(line);
  });

  // Add a tag.
  const add = el("div", "tag-editor-row tag-editor-add");
  const draft = editor.drafts.add;
  const name = document.createElement("input");
  name.className = "field";
  name.id = "tag-add-name";
  name.dataset.fkey = "add-name";
  name.type = "text";
  name.autocomplete = "off";
  name.spellcheck = false;
  name.placeholder = ADD_TAG;
  name.setAttribute("aria-label", `${ADD_TAG}: ${NAME_LABEL}`);
  name.value = draft.name;
  name.addEventListener("input", () => {
    name.value = limitNameField(name);
    draft.name = name.value;
  });
  const colour = document.createElement("select");
  colour.className = "field";
  colour.id = "tag-add-colour";
  colour.dataset.fkey = "add-colour";
  colour.setAttribute("aria-label", `${ADD_TAG}: colour`);
  optionsFor(colour, COLOUR_ITEMS, draft.colour);
  colour.addEventListener("change", () => { draft.colour = Number(colour.value); });
  const icon = document.createElement("select");
  icon.className = "field";
  icon.id = "tag-add-icon";
  icon.dataset.fkey = "add-icon";
  icon.setAttribute("aria-label", `${ADD_TAG}: icon`);
  optionsFor(icon, ICON_ITEMS, draft.icon);
  icon.addEventListener("change", () => { draft.icon = icon.value; });
  const addNow = async () => {
    const wanted = validTagName(draft.name);
    if (!wanted) { editor.error = tagErrorWords({ error: "bad_name" }); paintHistoryTagBar(); return; }
    if (await editTags({ op: "add", name: wanted, colour: draft.colour, icon: draft.icon })) {
      draft.name = "";
      paintHistoryTagBar();
    }
  };
  name.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addNow(); } });
  const addBtn = button(ADD_TAG, addNow, { live: true, title: `${ADD_TAG}. Up to ${MAX_TAGS} tags.` });
  addBtn.disabled = tv.tags.length >= MAX_TAGS;
  addBtn.dataset.fkey = "add-btn";
  add.append(name, colour, icon, addBtn);
  liveButtons.add(colour); liveButtons.add(icon); syncLiveButton(colour); syncLiveButton(icon);
  box.append(add);
  if (tv.tags.length >= MAX_TAGS) {
    box.append(el("p", "hint", tagErrorWords({ error: "too_many_tags" })));
  }
  const err = el("p", "tag-editor-error failed", editor.error);
  err.setAttribute("role", "alert");
  err.hidden = !editor.error;
  box.append(err);
  box.append(suggestRowNode());
  if (!chats.suggest.loaded && !chats.suggest.reading) refreshSuggest();
  return box;
}

/* ---- Suggest tags overnight (JARVIS-API.md section 104; the owner, 2026-09-30) ----
 *
 * A switch, a one-line state and how many suggestion cards wait. NOTHING is
 * filed without a tap on Approve: each suggestion is an ordinary approval
 * card (action chat_tag_suggest), shown by the same approvals flow as every
 * other card, with the chat's title taken out while the private lists are
 * hidden (stream.rs hide_private_cards). Turning it ON raises ONE card on the
 * PC, so the switch stays OFF here - and says it is waiting - until a later
 * read says it is enabled; OFF is at once. Read when the editor opens and
 * after every change; there is no push. Nothing about it is kept on this
 * device. Writes wait for a live link (rule 4). */

/** Reads the switch's state from the PC and redraws the row if it moved. */
async function refreshSuggest() {
  const sg = chats.suggest;
  if (sg.reading || !IS_TAURI) return;
  sg.reading = true;
  let next = null;
  try {
    next = readSuggest(await invoke("brain_history_tag_suggest", { enabled: null }));
  } catch {
    next = readSuggest({ available: false });
  }
  sg.reading = false;
  sg.loaded = true;
  const moved = JSON.stringify(next) !== JSON.stringify(sg.state);
  sg.state = next;
  // A read that says it is on ends the "waiting for your approval" line.
  const cleared = Boolean(next.enabled && !sg.isError && sg.said);
  if (cleared) sg.said = "";
  if (moved || cleared) paintHistoryTagBar();
}

/** Turns it on (a card) or off (at once), then reads what the PC now says. */
async function setSuggest(want) {
  const sg = chats.suggest;
  if (sg.busy || !IS_TAURI) return;
  sg.busy = true;
  sg.said = "";
  sg.isError = false;
  paintHistoryTagBar();
  try {
    const w = suggestWriteResult(await invoke("brain_history_tag_suggest", { enabled: want }));
    if (!w.ok) sg.isError = true;
    sg.said = w.said;
  } catch (error) {
    sg.isError = true;
    sg.said = errorText(error);
  }
  sg.busy = false;
  sg.reading = false;
  await refreshSuggest();
  paintHistoryTagBar();
}

function suggestRowNode() {
  const sg = chats.suggest;
  const box = el("div", "tag-suggest");
  box.id = "tag-suggest";
  const s = sg.state;
  if (!sg.loaded) {
    box.append(el("p", "note", SUGGEST_READING));
    return box;
  }
  if (!s || !s.available) {
    box.append(el("p", "note", SUGGEST_OLD_PC));
    return box;
  }
  const label = el("label", "history-switch");
  const input = document.createElement("input");
  input.type = "checkbox";
  input.id = "tag-suggest-enabled";
  input.dataset.fkey = "suggest-switch";
  input.setAttribute("role", "switch");
  input.setAttribute("aria-describedby", "tag-suggest-state");
  // What the PC says, never what was clicked: ON is only a card.
  input.checked = s.enabled;
  label.append(input, el("span", "history-switch-label", SUGGEST_LABEL));
  const state = el("p", "note tag-suggest-state", sg.busy ? SUGGEST_ASKING : suggestStateLine(s));
  state.id = "tag-suggest-state";
  box.append(label, state);
  // A write, so a live link is needed either way (rule 4).
  input.dataset.title = s.enabled ? "" : "Asks you first, with an approval card.";
  liveButtons.add(input);
  syncLiveButton(input);
  if (sg.busy) input.disabled = true;
  input.addEventListener("change", () => {
    const want = input.checked;
    input.checked = s.enabled;
    setSuggest(want);
  });
  const waiting = suggestWaitingLine(s.waiting);
  if (waiting) box.append(el("p", "hint learning-waiting tag-suggest-waiting", waiting));
  if (sg.said) {
    const said = el("p", `hint tag-suggest-said${sg.isError ? " failed" : ""}`, sg.said);
    said.setAttribute("role", sg.isError ? "alert" : "status");
    box.append(said);
  }
  return box;
}

/* ---- Filing an older chat: "label my chat about the boiler as Home" ------- */

/**
 * The Atlas bar left `open_brain: "history"` with `file_under` (a tag id)
 * and `history_q` (search words). Open History with the words in the search
 * box and the banner "Tap the chat to file it under {name}."; nothing is
 * filed until the owner taps a chat.
 */
async function applyHistoryFilePlace(extras) {
  const place = readFilePlace(extras);
  if (!place) return;
  chats.filingPending = place;
  await resolveFilingPending();
}

async function resolveFilingPending() {
  const pending = chats.filingPending;
  if (!pending || !IS_TAURI) return;
  let tv = null;
  try {
    tv = readTags(await invoke("brain_history_tags"));
  } catch (error) {
    toast(errorText(error), "bad");
    chats.filingPending = null;
    return;
  }
  // The tag names are hidden with the list: wait for Show, then come back.
  if (tv.hidden) return;
  chats.filingPending = null;
  const t = tagById(tv, pending.tagId);
  if (!t) {
    toast(tagErrorWords({ error: "tag_not_found" }), "bad");
    return;
  }
  chats.tags = tv;
  chats.filing = { tagId: t.id, name: t.name };
  const box = $("history-filter");
  if (box) box.value = pending.q;
  if (chats.tag) {
    chats.tag = "";
    chats.rows = [];
    chats.more = false;
    loadHistory();
  }
  onHistorySearch();
  paintHistory();
}

/**
 * Above the list: "Show" (every kind, or Live only, and the rest), the
 * Archived list switch (the owner's ask of 2026-10-29) and a way to "Forget a
 * time frame" from the top of History - it used to be at the very bottom (the
 * chat audit, 2026-09-28).
 */
function paintHistoryTools() {
  const box = $("history-tools");
  if (!box) return;
  const v = chats.view;
  box.hidden = !v || !v.available || v.hidden;
  if (box.hidden) return;
  if (box.dataset.built === "true") {
    const select = $("history-kind");
    if (select && select.value !== chats.kind) select.value = chats.kind;
    paintHistoryArchivedToggle();
    return;
  }
  box.dataset.built = "true";
  box.replaceChildren();
  const label = el("label", "history-kind-label");
  label.append(el("span", "", HISTORY_FILTER_LABEL));
  const select = document.createElement("select");
  select.id = "history-kind";
  select.className = "field";
  for (const [value, words] of HISTORY_FILTERS) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = words;
    select.append(option);
  }
  select.value = chats.kind;
  select.addEventListener("change", () => {
    chats.kind = select.value;
    chats.rows = [];
    chats.more = false;
    chats.openId = null;
    chats.open = null;
    chats.openFacts = null;
    chats.view = chats.view ? { ...chats.view, conversations: [] } : null;
    paintHistoryList();
    loadHistory();
    // A typed search runs again for the kind now chosen.
    if (chats.search.query.length >= SEARCH_MIN) onHistorySearch();
  });
  label.append(select);
  // The archived list: ONE switch, one read (`archived=1`), no second list.
  const archiveBtn = button("", () => setArchivedList(!chats.archived));
  archiveBtn.id = "history-archived";
  archiveBtn.classList.add("history-archived-toggle");
  paintHistoryArchivedToggle();
  const link = button(FORGET_RANGE_LINK, () => openForgetRange(), { title: FORGET_RANGE_LINK_TITLE });
  link.classList.add("history-forget-range-link");
  box.append(label, archiveBtn, link);
}

/** The Archived control's own words, from the list on screen: "Archived" goes
 *  to the archived list, "Back to your chats" returns to the live one. */
function paintHistoryArchivedToggle() {
  const node = $("history-archived");
  if (!node) return;
  node.textContent = chats.archived ? "Back to your chats" : ARCHIVED;
  node.setAttribute("aria-pressed", chats.archived ? "true" : "false");
  node.title = chats.archived
    ? "Show the chats you are still using."
    : "Show the chats you have put away. They are kept, and you can bring them back.";
}

/** Switches the History tab between the live list and the archived one
 *  (2026-10-29). It is the SAME read with `archived=1`, never a second list:
 *  the rows, the pages loaded and whatever was open belong to the list being
 *  left, so they go. */
function setArchivedList(on) {
  const want = !!on;
  if (chats.archived === want) return;
  chats.archived = want;
  chats.rows = [];
  chats.more = false;
  // The archived list is not grouped by tags here, so a chip left over from
  // the live list must not silently narrow it.
  chats.tag = "";
  chats.openId = null;
  chats.open = null;
  chats.openFacts = null;
  chats.deleting = null;
  chats.at = 0;
  paintHistory();
  loadHistory();
  // "Search what was said" still searches every kept chat, archived included;
  // run it again so its results carry the new list's truth.
  if (chats.search.query.length >= SEARCH_MIN) onHistorySearch();
}

/** Chats were removed or put back somewhere else (an Undo, "Forget a time
 *  frame", "Erase the words" with its chat): read the list again now. */
function historyChanged() {
  chats.at = 0;
  if (state.view === "history") loadHistory();
}
window.addEventListener(HISTORY_CHANGED, historyChanged);

function paintHistory() {
  chats.paintPending = false;
  chats.batch = true;
  try {
    paintHistoryTools();
    paintHistoryTagBar();
    paintHistorySettings();
    paintHistoryList();
    paintMessagePins();
  } finally {
    chats.batch = false;
  }
  giveBackTagFocus();
}

// Nothing tells this window that a chat was written on the phone, so while
// the History tab is on screen the list re-reads itself, and again the moment
// the window is looked at (field test of 2026-12-21: a phone chat was still
// missing two minutes later, and the list said "read 7 h ago").
function rereadHistoryIfShowing() {
  if (state.view === "history" && !document.hidden) renderHistory();
}
setInterval(rereadHistoryIfShowing, HISTORY_READ_MS);
window.addEventListener("focus", rereadHistoryIfShowing);
document.addEventListener("visibilitychange", rereadHistoryIfShowing);

// My day is about now, so coming back to the window reads it again (field test
// of 2026-12-28: it kept old data until Refresh was pressed).
function rereadMyDayIfShowing() {
  if (state.view !== "myday" || document.hidden) return;
  brief.at = 0;
  showView("myday");
}
window.addEventListener("focus", rereadMyDayIfShowing);

function renderHistory() {
  // A tag menu or the editor in use is not repainted under the owner's hand.
  if (tagControlBusy()) chats.paintPending = true;
  else paintHistory();
  if (IS_TAURI && !chats.loading && Date.now() - chats.at > HISTORY_READ_MS) {
    loadHistory({ background: true });
  }
}

/* ==========================================================================
   Automatic learning (JARVIS-API.md section 19). On the Memory tab, next to
   the learning switch; the words are auto-learn.js, the commands
   brain/auto_learn.rs.

   The two switches are the learning switch's shape: ON raises one approval
   card and shows "Waiting for your approval" until the card leaves the
   queue - including a card raised on the phone; OFF is immediate. Rust
   holds ON on a stale link, and the switch is greyed then; OFF never is.
   While a card waits the switch is greyed too (a second ON would only ask
   for the same card), and "Cancel the request" in the waiting line sends
   OFF, which withdraws the card on the PC (FIXLIST 8, R6). Under each
   switch: how its newest card ended (`auto_last` / `sensitive_last` /
   `paraphrase_last`, in the PC's plain words when it refused), and for
   "Learn automatically" the PC's sentence when its settings file was
   damaged (`why`). The third switch (2026-11-02, "Save facts even when
   Atlas had to reword them") is the same shape again and is drawn here
   beside the other two, on both apps.
   "Saved automatically" lists what was saved without a card, newest first,
   with Forget on each (brain_memory_forget, one fact, after a confirm) and
   "Load older"; a fact saved under the third switch carries REWORDED_MARK.
   A `memory_saved` event is a quiet line that opens the list.
   ========================================================================== */

const autoL = {
  /** readAuto() of the first page, or null before the first read. */
  view: null,
  /** Every fact shown, newest first: the first page, then older ones. */
  rows: [],
  more: false,
  error: "",
  /** The list alone could not be read (the switches could). */
  listError: "",
  at: 0,
  loading: false,
  /** A read was asked for while one was in flight: read once more after. */
  again: false,
  older: false,
  /** `{ cardId, gone }` while an ON card waits, per switch. */
  ask: { auto: null, sensitive: null, paraphrase: null },
  /** Whether each switch's card was in the queue at the last look. */
  seen: { auto: false, sensitive: false, paraphrase: false },
  /** Ids of ON cards withdrawn by turning the switch OFF while they waited
   *  (R6). The PC has let go of them - approving one changes nothing - but
   *  the card stays in the queue until it is answered or runs out, so the
   *  switch must not keep saying "waiting" for it. */
  withdrawn: { auto: new Set(), sensitive: new Set(), paraphrase: new Set() },
  /** Ids from `memory_saved` events the owner has not looked at yet. */
  unseen: new Set(),
};
const AUTO_READ_MS = 15000;

async function loadAuto() {
  if (autoL.loading) {
    autoL.again = true;
    return;
  }
  autoL.loading = true;
  try {
    // The switches come from GET /api/memory/learning, the list from GET
    // /api/memory/auto; an older PC without the first is read from the
    // second (readAuto). Both failing is the one error worth a Retry.
    const [list, status] = await Promise.allSettled([
      invoke("brain_memory_auto_list", { before: null, limit: AUTO_PAGE }),
      invoke("brain_memory_learning_status"),
    ]);
    if (list.status === "rejected" && status.status === "rejected") throw list.reason;
    autoL.listError = list.status === "rejected" ? errorText(list.reason) : "";
    const v = readAuto(list.status === "fulfilled" ? list.value : null,
      status.status === "fulfilled" ? status.value : null);
    autoL.view = v;
    // Pages "Load older" brought in stay; a hidden list keeps nothing.
    const kept = v.hidden ? { rows: [], more: false }
      : refreshAutoRows(autoL.rows, v.facts, AUTO_PAGE, autoL.more);
    autoL.rows = kept.rows;
    autoL.more = kept.more;
    autoL.error = "";
    if (v.auto) autoL.ask.auto = null;           // the card was approved
    if (v.sensitive) autoL.ask.sensitive = null;
    if (v.paraphrase) autoL.ask.paraphrase = null;
  } catch (error) {
    autoL.error = errorText(error);
  } finally {
    autoL.loading = false;
    autoL.at = Date.now();
  }
  if (autoL.again) {
    autoL.again = false;
    await loadAuto();
    return;
  }
  if (state.view === "memory") paintAuto();
}

async function loadOlderAuto() {
  const before = olderAuto(autoL.rows);
  if (before === null || autoL.older) return;
  autoL.older = true;
  try {
    const v = readAuto(await invoke("brain_memory_auto_list", { before, limit: AUTO_PAGE }), null);
    autoL.rows = addAutoPage(autoL.rows, v.facts);
    autoL.more = v.facts.length >= AUTO_PAGE;
  } catch (error) {
    toast(errorText(error), "bad");
  } finally {
    autoL.older = false;
  }
  paintAuto();
}

/** Whether the approval queue holds this switch's ON card, wherever it was
 *  raised - this window, the phone, or anywhere else. */
function autoCardWaiting(which, queue = currentQueue()) {
  const items = (queue && Array.isArray(queue.items)) ? queue.items : [];
  const action = AUTO_SWITCHES[which].action;
  const gone = autoL.withdrawn[which];
  return items.some((item) => item && item.action === action && !gone.has(item.id));
}

async function setAutoSwitch(which, on) {
  const sw = AUTO_SWITCHES[which];
  const waitingBefore = new Set(
    (currentQueue().items || []).map((item) => item && item.id).filter(Boolean)
  );
  try {
    const out = await invoke(sw.command, { enabled: on });
    const said = out && typeof out.message === "string" ? out.message.trim() : "";
    if (out && out.ok === false) {
      toast(String(out.error || out.reason || "Refused."), "bad");
    } else if (on && out && out.waiting) {
      // ON raises an approval card: it is NOT on yet.
      autoL.ask[which] = { cardId: await findNewCard(waitingBefore) };
      toast(said || sw.waiting(APPROVE_WHERE), "ok");
    } else {
      autoL.ask[which] = null;
      // OFF withdraws a waiting ON card on the PC (R6): the card is not
      // counted as waiting any more, even while it is still in the queue.
      if (!on) {
        for (const item of currentQueue().items || []) {
          if (item && item.action === sw.action && item.id) autoL.withdrawn[which].add(item.id);
        }
      }
      // The PC's own sentence first, both ways (FIXLIST 5).
      toast(said || (on ? sw.on : sw.off), "ok");
    }
  } catch (error) {
    toast(errorText(error), "bad");
  }
  autoL.at = 0;
  await loadAuto();
}

/** "Erase the words" on one fact, from either list: asks first, then one
 *  brain_memory_erase for that id (held on a stale link in Rust, like
 *  Forget). An erased fact is no longer current, so it leaves "Saved
 *  automatically" too.
 *
 *  "Also delete the chat it came from" (the owner's decision, 2026-09-27):
 *  a second yes/no, asked right after the first - `window.confirm` has no
 *  room for a checkbox, so the option is its own confirm. Cancelling it
 *  still erases the fact; it only skips deleting the chat too. */
async function eraseFact(f) {
  if (!window.confirm(eraseQuestion(f))) return;
  // Since the chat audit (2026-09-28) the second question names the chat
  // (its title and when), and is not asked at all when no chat is on record
  // for this fact. A PC that cannot say asks as before.
  let chat;
  try {
    chat = readFactChat(await invoke("brain_fact_chat", { id: Number(f.id) }));
  } catch {
    chat = undefined;
  }
  const others = chat ? await otherFactsInChat(invoke, chat, f.id) : 0;
  const alsoChat = chat === undefined ? window.confirm(ERASE_ALSO_CHAT_CONFIRM)
    : chat ? window.confirm(eraseAlsoChatNamedConfirm(chat, whenLine(chat.updated), others))
      : false;
  const out = await memoryWrite(
    "brain_memory_erase",
    { id: Number(f.id), alsoDeleteConversation: alsoChat },
    // eraseSaid: when the PC could not rebuild the file it says so in `note`,
    // and THAT is what belongs on screen - not "Erased." (auto-learn.js).
    (reply) => eraseSaid(reply, reply && reply.chat_deleted ? ERASED_AND_CHAT_DELETED
      : alsoChat || chat === null ? ERASED_NO_CHAT : ERASED),
  );
  if (out && out.ok !== false) {
    autoL.rows = autoL.rows.filter((r) => r.id !== Number(f.id));
    paintAuto();
    if (out.chat_deleted) {
      window.dispatchEvent(new CustomEvent(HISTORY_CHANGED));
      if (chat) tellChatsGone([chat.id]);
    }
  }
}

async function forgetAuto(f) {
  if (!window.confirm(forgetQuestion(f))) return;
  const out = await memoryWrite("brain_memory_forget", { id: f.id }, FORGOTTEN);
  if (out && out.ok !== false) {
    autoL.rows = autoL.rows.filter((r) => r.id !== f.id);
    paintAuto();
  }
}

/** A `memory_saved` event: count what was saved, and read the list again. */
function noteMemorySaved(data) {
  const ids = savedIds(data);
  if (!ids.length) return;
  for (const id of ids) autoL.unseen.add(id);
  autoL.at = 0;
  paintSavedLine();
  if (state.view === "memory") loadAuto();
}

/** The whole "Saved automatically" list: shown and scrolled to. */
async function showSavedList() {
  if (state.view !== "memory") await showView("memory");
  const card = $("memory-auto-card");
  if (card) {
    scrollToCard(card);
    dom.memoryAutoList.focus({ preventScroll: true });
  }
}

/* "Atlas remembered 2 things" opens the facts themselves (the owner's
   decision, 2026-09-25; JARVIS-API.md section 19.5): their words read from
   the PC by id (memory-used.js, brain/used.rs memory_used - hidden like
   every memory list under Windows Hello), each with Forget and "Erase the
   words", the same one-fact commands and confirms as the list below. */
const savedFacts = { ids: [], open: false, view: null, error: "", loading: false };

async function loadSavedFacts() {
  if (!savedFacts.open || !savedFacts.ids.length || !IS_TAURI) return;
  savedFacts.loading = true;
  paintSavedLine();
  try {
    savedFacts.view = readUsed(await invoke("memory_used", { ids: savedFacts.ids }));
    savedFacts.error = "";
  } catch (error) {
    savedFacts.view = null;
    savedFacts.error = errorText(error);
  } finally {
    savedFacts.loading = false;
  }
  paintSavedLine();
}

/** The quiet line opens those facts, and the line goes - here and in
 *  Rust's copy of the count (below). */
async function openSavedList() {
  savedFacts.ids = [...autoL.unseen];
  savedFacts.open = true;
  savedFacts.view = null;
  autoL.unseen.clear();
  if (IS_TAURI) invoke("brain_memory_saved_unseen", { seen: true }).catch(() => {});
  if (state.view !== "memory") await showView("memory");
  paintSavedLine();
  await loadSavedFacts();
  scrollToCard(dom.memorySavedLine, { block: "nearest" });
}

function savedFactsNode() {
  const box = el("div", "memory-saved-facts");
  box.append(el("h3", "memory-saved-title", REMEMBERED_TITLE));
  const v = savedFacts.view;
  if (!v) {
    box.append(el("p", `empty${savedFacts.error ? " failed" : ""}`, savedFacts.error
      ? `Could not read these facts: ${savedFacts.error}` : "Reading…"));
  } else if (!v.available) {
    box.append(el("p", "empty", v.why));
  } else if (v.hidden) {
    box.append(hiddenNode(v.hiddenCount || savedFacts.ids.length, "facts"));
  } else {
    const list = el("div", "rows saved-fact-rows");
    const past = memoryAsOf !== null;
    for (const f of v.facts) {
      const acts = rowActions(f);
      const marks = [];
      if (f.pinned) marks.push(PINNED_MARK);
      if (!f.current && !f.erasedAt) marks.push(NOT_CURRENT_MARK);
      const item = row({
        tag: "auto",
        state: f.current ? "ok" : "idle",
        title: f.erasedAt ? erasedLine(f.erasedAt)
          : f.leftOut ? Topics.WORDS.used_left_out : (f.text || "(no text)"),
        meta: [replacedLine(f), ...marks].filter(Boolean),
        actions: past ? [] : [
          ...(acts.undo ? [undoCorrectionButton(f)] : []),
          ...(acts.forget ? [button("Forget", () => forgetSaved(f),
            { danger: true, live: true, title: "Stop this being recalled. There is no undo." })] : []),
          ...(acts.erase ? [button(ERASE_LABEL, () => eraseSaved(f),
            { danger: true, live: true, title: ERASE_TITLE })] : []),
        ],
      });
      item.dataset.id = String(f.id);
      list.append(item);
    }
    box.append(list);
    const gone = missingLine(v.missing.length);
    if (gone) box.append(el("p", "empty", gone));
  }
  const foot = el("div", "row-actions");
  foot.append(
    button(SHOW_ALL, showSavedList, { title: "The whole list, newest first." }),
    button("Close", () => { savedFacts.open = false; paintSavedLine(); }),
  );
  box.append(foot);
  return box;
}

async function forgetSaved(f) {
  await forgetAuto(f);
  await loadSavedFacts();
}

async function eraseSaved(f) {
  await eraseFact(f);
  await loadSavedFacts();
}

/** The ON card left the queue: read the switch again after the backend has
 *  had a moment to apply an approval. Still off: it was denied or ran out
 *  of time, and that is said - the learning switch's handler. */
onQueue((queue) => {
  let changed = false;
  for (const which of Object.keys(AUTO_SWITCHES)) {
    const waitingNow = autoCardWaiting(which, queue);
    if (waitingNow !== autoL.seen[which]) {
      autoL.seen[which] = waitingNow;
      changed = true;
    }
    const ask = autoL.ask[which];
    if (!ask || !ask.cardId || ask.gone) continue;
    const items = (queue && Array.isArray(queue.items)) ? queue.items : [];
    if (items.some((item) => item && item.id === ask.cardId)) continue;
    ask.gone = true;
    setTimeout(async () => {
      if (autoL.ask[which] !== ask) return;
      autoL.at = 0;
      await loadAuto();
      if (autoL.ask[which] === ask) {
        autoL.ask[which] = null;
        const v = autoL.view;
        // Still off: how the card ended, as the PC says it (`*_last`) -
        // never a guess that it was denied (FIXLIST 2, 28).
        if (!(v && v[AUTO_SWITCHES[which].field])) {
          toast((v && lastLineNow(which, v)) || stillOffLine(which), "bad");
        }
        if (state.view === "memory") paintAuto();
      }
    }, MODEL_ASK_GRACE_MS);
  }
  // A withdrawn card that has left the queue is forgotten.
  const ids = new Set(((queue && Array.isArray(queue.items)) ? queue.items : [])
    .map((item) => item && item.id));
  for (const gone of Object.values(autoL.withdrawn)) {
    for (const id of gone) if (!ids.has(id)) gone.delete(id);
  }
  // A card came or went: the line follows the queue at once, and the PC's
  // own `*_waiting` is read again so it does not hold the line up.
  if (changed && state.view === "memory") {
    paintAutoSettings();
    autoL.at = 0;
    loadAuto();
  }
});

// Private answers turned on or off, or a Show ran out: read the list again -
// Rust decides whether it comes back hidden.
if (IS_TAURI && TAURI.event && TAURI.event.listen) {
  const rereadAuto = () => {
    autoL.at = 0;
    if (state.view === "memory") loadAuto();
    // The facts "Atlas remembered N things" opened are a memory list too.
    loadSavedFacts();
  };
  TAURI.event.listen("security-changed", rereadAuto);
  TAURI.event.listen("private-hidden", rereadAuto);
}

// The Brain window is destroyed when it is closed, and a `memory_saved`
// that came while it was closed never reached it. Rust counts them for it
// (brain/auto_learn.rs note_saved), ids only: picked up here when the
// window opens, and cleared when the owner opens the list.
if (IS_TAURI) {
  invoke("brain_memory_saved_unseen", { seen: false }).then((out) => {
    const before = autoL.unseen.size;
    for (const id of savedIds(out)) autoL.unseen.add(id);
    if (autoL.unseen.size !== before) paintSavedLine();
  }).catch(() => {});
}

function autoSwitchNode(which, v) {
  const sw = AUTO_SWITCHES[which];
  const on = v[sw.field] === true;
  // Our own click, or a card raised elsewhere (the phone): the queue says,
  // and so does the PC (`auto_waiting` / `sensitive_waiting`).
  const waiting = !on && Boolean(autoL.ask[which] || v[sw.waitingField] || autoCardWaiting(which));
  const box = el("div", "auto-switch-box");
  const label = el("label", "history-switch auto-switch");
  const input = document.createElement("input");
  input.type = "checkbox";
  input.id = `memory-${which}-on`;
  input.setAttribute("role", "switch");
  input.setAttribute("aria-describedby", `memory-${which}-detail`);
  input.checked = on;
  label.append(input, el("span", "history-switch-label", sw.label));
  const detail = el("p", "note history-switch-detail", sw.detail);
  detail.id = `memory-${which}-detail`;
  box.append(label, detail);
  if (waiting) {
    // Greyed while its card waits (FIXLIST 8): pressing it again would only
    // ask for the same card. Turning it back OFF is the Cancel button in
    // the waiting line, which withdraws the card (R6).
    input.disabled = true;
    input.title = "A card to turn this on is waiting for your approval.";
  } else if (!on) {
    // Turning it ON waits for a live link (rule 4); OFF never does.
    input.dataset.title = "Asks you first, with an approval card.";
    liveButtons.add(input);
    syncLiveButton(input);
  }
  input.addEventListener("change", async () => {
    const want = input.checked;
    // Show what the PC says, never what was clicked: ON is only a card.
    input.checked = on;
    input.disabled = true;
    input.dataset.busy = "true";
    await setAutoSwitch(which, want);
  });
  // The settings file was damaged, so the PC treats this as off and says
  // why (FIXLIST 1).
  if (which === "auto" && v.fileWhy) {
    box.append(el("p", "history-why-not auto-file-why", v.fileWhy));
  }
  // The sensitive switch does nothing without the first (FIXLIST 3), and
  // neither does the third (2026-11-02): with "Learn automatically" off every
  // fact waits anyway.
  if (which !== "auto" && !v.auto) {
    box.append(el("p", "hint auto-needs-auto", SENSITIVE_NEEDS_AUTO));
  }
  if (waiting) {
    const line = el("p", "hint learning-waiting history-waiting auto-waiting", sw.waiting(APPROVE_WHERE));
    // OFF, so never held on a stale link.
    line.append(" ", button(CANCEL_LABEL, () => setAutoSwitch(which, false), { title: CANCEL_TITLE }));
    box.append(line);
  } else {
    // How the newest card ended, in the PC's words (FIXLIST 2).
    const words = lastLineNow(which, v);
    if (words) {
      const line = el("p", "hint auto-last", words);
      const last = v[sw.lastField];
      if (last && last.why) line.title = last.why;
      box.append(line);
    }
  }
  return box;
}

/**
 * One learning switch this window no longer changes: its state, in that
 * switch's own words, and nothing to press.
 *
 * WHY (2026-11-09, the Brain IA audit's recommendation 1). "Also remember
 * sensitive topics automatically" and "Save facts even when Atlas had to
 * reword them" are in Settings, Learning as well as here, and two doors to
 * one setting is how the Brain came to read as a second Settings. Settings,
 * Learning is the control page; this page says what the setting is doing - on
 * or off, a card waiting, how the last card ended - so the owner can read the
 * state where the facts are without a second way to change it. "Learn
 * automatically" stays a real switch (autoSwitchNode) because the Settings
 * card deliberately does not hold its write, so it is not a duplicate.
 */
function autoStateNode(which, v) {
  const sw = AUTO_SWITCHES[which];
  const on = v[sw.field] === true;
  // A card raised anywhere (the phone, Settings) is the PC's `*_waiting`, or
  // the queue itself. Nothing here is ever withdrawn by this page.
  const waiting = !on && Boolean(v[sw.waitingField] || autoCardWaiting(which));
  const box = el("div", "auto-switch-box auto-state-box");
  const state = el("p", "note auto-state");
  state.id = `memory-${which}-state`;
  state.append(el("strong", "auto-state-label", sw.label), " — ", on ? "on" : "off", ".");
  const detail = el("p", "note history-switch-detail", sw.detail);
  detail.id = `memory-${which}-detail`;
  box.append(state, detail);
  if (waiting) {
    box.append(el("p", "hint learning-waiting auto-waiting", sw.waiting(APPROVE_WHERE)));
  } else {
    // How the newest card ended, in the PC's words (FIXLIST 2) - the same
    // line the switch showed, now that the switch itself is in Settings.
    const words = lastLineNow(which, v);
    if (words) {
      const line = el("p", "hint auto-last", words);
      const last = v[sw.lastField];
      if (last && last.why) line.title = last.why;
      box.append(line);
    }
  }
  // Both switches do nothing without the first (FIXLIST 3, 2026-11-02).
  if (!v.auto) box.append(el("p", "hint auto-needs-auto", SENSITIVE_NEEDS_AUTO));
  return box;
}

function paintAutoSettings() {
  const box = dom.memoryAuto;
  if (!box) return;
  box.replaceChildren();
  const v = autoL.view;
  if (!v) {
    const line = el("p", "empty", autoL.error
      ? `Could not read automatic learning: ${autoL.error}` : "Reading…");
    if (autoL.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadAuto));
    }
    box.append(line);
    return;
  }
  if (!v.switches) {
    box.append(el("p", "empty", v.why));
    return;
  }
  // "Learn automatically" stays here: it is the one learning switch the
  // Settings card does not hold (its write is deliberately outside that
  // card's narrow permission set), so it is not a duplicate - and it belongs
  // beside the facts it saves. The other two ARE in Settings, Learning, and
  // since 2026-11-09 this window only says what they are doing (Brain IA
  // audit, recommendation 1: one control page).
  box.append(autoSwitchNode("auto", v), autoStateNode("sensitive", v),
    autoStateNode("paraphrase", v));
  // "Learn automatically" means something only while learning is on. The
  // learning route says; an older PC's answer is the facts list's flag.
  const facts = state.data.memory_facts || {};
  const learning = v.learning ?? (typeof facts.learning === "boolean" ? facts.learning : null);
  if (learning === false && v.auto) {
    box.append(el("p", "history-why-not auto-learning-off", LEARNING_OFF_NOTE));
  }
}

function paintSavedLine() {
  const box = dom.memorySavedLine;
  if (!box) return;
  box.replaceChildren();
  const words = rememberedLine(autoL.unseen.size);
  if (words) {
    const b = el("button", "btn small ghost memory-saved", words);
    b.type = "button";
    b.title = REMEMBERED_LINE_TITLE;
    b.addEventListener("click", openSavedList);
    box.append(b);
  }
  // The facts the line opened, with Forget beside each.
  if (savedFacts.open) box.append(savedFactsNode());
}

function paintAutoList() {
  const box = dom.memoryAutoList;
  if (!box) return;
  box.tabIndex = -1;
  box.replaceChildren();
  const v = autoL.view;
  if (!v) {
    box.append(el("p", "empty", autoL.error
      ? "Nothing to show until automatic learning can be read." : "Reading…"));
    return;
  }
  if (!v.available) {
    // The switches' box already says why when nothing is there at all.
    if (v.switches) box.append(el("p", "empty", AUTO_MISSING));
    return;
  }
  if (autoL.listError) {
    const line = el("p", "empty failed", `Could not read what was saved automatically: ${autoL.listError}`);
    line.append(" ", button("Retry", loadAuto));
    box.append(line);
    return;
  }
  if (v.hidden) {
    box.append(hiddenNode(v.hiddenCount, "facts"));
    return;
  }
  if (!autoL.rows.length) {
    box.append(el("p", "empty", v.auto ? AUTO_EMPTY : `${AUTO_EMPTY} ${AUTO_OFF}`));
    return;
  }
  const past = memoryAsOf !== null;
  const list = el("div", "rows auto-rows");
  for (const f of autoL.rows) {
    const item = row({
      tag: "auto",
      state: "ok",
      title: f.text || "(no text)",
      // 2026-12-13: the owner's own words it was learned from, when kept.
      meta: [factMeta(f), topicMark(f), saidLine(f), replacedLine(f)],
      // Nothing is changed while the pane shows a past moment (memoryWrite).
      actions: past ? [] : [
        ...[pinButton(f)].filter(Boolean),
        ...[shareButton(f)].filter(Boolean),
        ...(f.replaced && f.replaced.undo ? [undoCorrectionButton(f)] : []),
        ...(f.quiet ? [unquietButton(f)] : []),
        button("Forget", () => forgetAuto(f),
          { danger: true, live: true, title: "Stop this being recalled. There is no undo." }),
        button(ERASE_LABEL, () => eraseFact(f),
          { danger: true, live: true, title: ERASE_TITLE }),
      ],
    });
    item.dataset.id = String(f.id);
    if (!past) withLinks(item, f);
    if (f.provenance === "voice" || f.reworded || f.quiet) {
      const marks = el("span", "history-marks");
      // 2026-12-13: "Don't bring this up" was tapped on it under an answer.
      if (f.quiet) {
        const hush = el("span", "history-mark history-mark-quiet", QUIET_MARK);
        hush.title = QUIET_MARK_TITLE;
        marks.append(hush);
      }
      if (f.provenance === "voice") {
        const mic = el("span", "history-mark history-mark-voice", VOICE_MARK);
        mic.title = VOICE_TITLE;
        marks.append(mic);
      }
      // 2026-11-02: saved under "Save facts even when Atlas had to reword
      // them" - the words are Atlas's, not the owner's, and the mark says so
      // before the fact is read.
      if (f.reworded) {
        const own = el("span", "history-mark history-mark-reworded", REWORDED_MARK);
        own.title = REWORDED_TITLE;
        marks.append(own);
      }
      const main = item.querySelector(".row-main");
      (main || item).append(marks);
    }
    list.append(item);
  }
  box.append(list);
  if (autoL.more) {
    const more = el("div", "row-actions history-more");
    more.append(button(autoL.older ? "Loading…" : "Load older", loadOlderAuto,
      { title: "Show the next page of older facts saved automatically." }));
    box.append(more);
  }
}

function paintAuto() {
  paintAutoSettings();
  paintSavedLine();
  paintAutoList();
}

function renderAuto() {
  paintAuto();
  if (IS_TAURI && !autoL.loading && Date.now() - autoL.at > AUTO_READ_MS) loadAuto();
}

/* ==========================================================================
   "Always keep in mind" (the owner's decision, 2026-09-24; memory-profile.js)

   A short list of facts the owner pins, which Atlas reads with every
   question, word for word. Its own section, with how many of the list's
   1,200 characters are used and an Unpin on each; a Pin / Unpin on every
   fact still in use in "Saved automatically" and "What Atlas knows about
   you". One fact per call (brain_memory_pin), no card - the owner's own
   tap, like Forget - held on a stale link in Rust and greyed here. No
   event: the list is read again after every memory write, and when the
   Memory tab is shown.
   ========================================================================== */

const profileL = {
  /** readProfile() of the last read, or null before the first. */
  view: null,
  error: "",
  loading: false,
  again: false,
  at: 0,
};
const PROFILE_READ_MS = 15000;

async function loadProfile() {
  if (!IS_TAURI) return;
  if (profileL.loading) {
    profileL.again = true;
    return;
  }
  profileL.loading = true;
  try {
    profileL.view = readProfile(await invoke("brain_memory_profile"));
    profileL.error = "";
  } catch (error) {
    profileL.error = errorText(error);
  } finally {
    profileL.loading = false;
    profileL.at = Date.now();
  }
  if (profileL.again) {
    profileL.again = false;
    await loadProfile();
    return;
  }
  if (state.view === "memory") {
    // The Pin / Unpin on the fact lists follow the list.
    paintProfile();
    paintAutoList();
    renderFacts();
  }
}

/** Pin or Unpin for one fact, by what the PC last said - or nothing while
 *  that is not known (not read yet, an older PC, or the list hidden). */
function pinButton(f) {
  const v = profileL.view;
  if (!v || !v.available || v.hidden || !Number.isInteger(Number(f.id))) return null;
  const on = isPinned(v, f.id);
  return button(on ? UNPIN_LABEL : PIN_LABEL, () => setPinned(f, !on),
    { live: true, title: on ? UNPIN_TITLE : PIN_TITLE });
}

/** One fact on or off the list. memoryWrite shows the PC's refusal in its
 *  own words ("That would make the list too long - unpin something first")
 *  and reads the pane again, this list included. */
async function setPinned(f, on) {
  return memoryWrite("brain_memory_pin", { id: Number(f.id), pinned: on },
    on ? PINNED : UNPINNED);
}

function paintProfile() {
  const box = dom.memoryProfile;
  if (!box) return;
  box.replaceChildren();
  const v = profileL.view;
  if (!v) {
    const line = el("p", "empty", profileL.error
      ? `Could not read the list: ${profileL.error}` : "Reading…");
    if (profileL.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadProfile));
    }
    box.append(line);
    return;
  }
  if (!v.available) {
    box.append(el("p", "empty", v.why || PROFILE_MISSING));
    return;
  }
  if (v.hidden) {
    box.append(hiddenNode(v.hiddenCount, "facts"));
    return;
  }
  box.append(el("p", "hint profile-used", usedLine(v.chars, v.limit)));
  if (profileL.error) {
    box.append(el("p", "empty failed", `Could not read it again: ${profileL.error}`));
  }
  if (!v.facts.length) {
    box.append(el("p", "empty", PROFILE_EMPTY));
    return;
  }
  // Nothing is changed while the pane shows a past moment (memoryWrite).
  const past = memoryAsOf !== null;
  const list = el("div", "rows profile-rows");
  for (const f of v.facts) {
    const item = row({
      tag: "pinned",
      state: "ok",
      title: f.text || "(no text)",
      meta: [
        f.added ? `pinned ${ago(f.added)}` : "",
        // Topic controls: a pin in a topic that may not be used is not read.
        f.paused ? pinPausedFor(f) : "",
      ],
      actions: past ? [] : [
        button(UNPIN_LABEL, () => setPinned(f, false), { live: true, title: UNPIN_TITLE }),
      ],
    });
    item.dataset.id = String(f.id);
    list.append(item);
  }
  box.append(list);
}

function renderProfile() {
  paintProfile();
  if (IS_TAURI && !profileL.loading && Date.now() - profileL.at > PROFILE_READ_MS) loadProfile();
}

// Private answers turned on or off, or a Show ran out: read it again - Rust
// decides whether it comes back hidden.
if (IS_TAURI && TAURI.event && TAURI.event.listen) {
  const rereadProfile = () => {
    profileL.at = 0;
    if (state.view === "memory") loadProfile();
  };
  TAURI.event.listen("security-changed", rereadProfile);
  TAURI.event.listen("private-hidden", rereadProfile);
}

/* ==========================================================================
   "Between us" (the owner's decision, 2026-09-27; memory-shared.js)

   Facts the owner tagged as a shared joke or nickname - a label on an
   ordinary fact, meta.kind = "shared" - which Atlas may bring up when it
   fits, in Warm manner only (never Plain). Its own section, with a "Between
   us" toggle on every fact still in use in "Saved automatically" and "What
   Atlas knows about you". One fact per call (brain_memory_share), no card
   - the owner's own tap, like Pin - held on a stale link in Rust and greyed
   here. No event: the list is read again after every memory write, and
   when the Memory tab is shown.
   ========================================================================== */

const sharedL = {
  /** readShared() of the last read, or null before the first. */
  view: null,
  error: "",
  loading: false,
  again: false,
  at: 0,
};
const SHARED_READ_MS = 15000;

async function loadShared() {
  if (!IS_TAURI) return;
  if (sharedL.loading) {
    sharedL.again = true;
    return;
  }
  sharedL.loading = true;
  try {
    sharedL.view = readShared(await invoke("brain_memory_shared"));
    sharedL.error = "";
  } catch (error) {
    sharedL.error = errorText(error);
  } finally {
    sharedL.loading = false;
    sharedL.at = Date.now();
  }
  if (sharedL.again) {
    sharedL.again = false;
    await loadShared();
    return;
  }
  if (state.view === "memory") {
    // The "Between us" toggle on the fact lists follows the list.
    paintShared();
    paintAutoList();
    renderFacts();
  }
}

/** "Between us" / "Not between us" for one fact, by what the PC last said -
 *  or nothing while that is not known (not read yet, an older PC, or the
 *  list hidden). */
function shareButton(f) {
  const v = sharedL.view;
  if (!v || !v.available || v.hidden || !Number.isInteger(Number(f.id))) return null;
  const on = isShared(v, f.id);
  return button(on ? UNSHARE_LABEL : SHARE_LABEL, () => setShared(f, !on),
    { live: true, title: on ? UNSHARE_TITLE : SHARE_TITLE });
}

/** One fact on or off "Between us". memoryWrite shows the PC's refusal in
 *  its own words and reads the pane again, this list included. */
async function setShared(f, on) {
  return memoryWrite("brain_memory_share", { id: Number(f.id), shared: on },
    on ? SHARED : UNSHARED);
}

function paintShared() {
  const box = dom.memoryShared;
  if (!box) return;
  box.replaceChildren();
  const v = sharedL.view;
  if (!v) {
    const line = el("p", "empty", sharedL.error
      ? `Could not read the list: ${sharedL.error}` : "Reading…");
    if (sharedL.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadShared));
    }
    box.append(line);
    return;
  }
  if (!v.available) {
    box.append(el("p", "empty", v.why || SHARED_MISSING));
    return;
  }
  if (v.hidden) {
    box.append(hiddenNode(v.hiddenCount, "facts"));
    return;
  }
  if (sharedL.error) {
    box.append(el("p", "empty failed", `Could not read it again: ${sharedL.error}`));
  }
  if (!v.facts.length) {
    box.append(el("p", "empty", SHARED_EMPTY));
    return;
  }
  // Nothing is changed while the pane shows a past moment (memoryWrite).
  const past = memoryAsOf !== null;
  const list = el("div", "rows shared-rows");
  for (const f of v.facts) {
    const item = row({
      tag: "shared",
      state: "ok",
      title: f.text || "(no text)",
      meta: [f.created ? whenTrue(f) : ""],
      actions: past ? [] : [
        button(UNSHARE_LABEL, () => setShared(f, false), { live: true, title: UNSHARE_TITLE }),
        button("Forget", () => forgetAuto(f), { live: true,
          title: "Stop this being recalled. There is no undo." }),
      ],
    });
    item.dataset.id = String(f.id);
    list.append(item);
  }
  box.append(list);
}

function renderShared() {
  paintShared();
  if (IS_TAURI && !sharedL.loading && Date.now() - sharedL.at > SHARED_READ_MS) loadShared();
}

// Private answers turned on or off, or a Show ran out: read it again - Rust
// decides whether it comes back hidden.
if (IS_TAURI && TAURI.event && TAURI.event.listen) {
  const rereadShared = () => {
    sharedL.at = 0;
    if (state.view === "memory") loadShared();
  };
  TAURI.event.listen("security-changed", rereadShared);
  TAURI.event.listen("private-hidden", rereadShared);
}

/* ==========================================================================
   "About you" (the owner's choice, 2026-12-06; about-card.js)

   The short card Atlas reads before every local chat: plain lines under
   sections, each with where it came from and when it was last confirmed, a
   draft Atlas makes by fixed rules that only the owner's yes puts on the card,
   and a weekly "still right?" check (at most five lines, one tap each). One
   action per call (brain_about_act), no card - the owner's own tap - held on
   a stale link in Rust and greyed here; while Windows Hello hides the private
   lists the words are taken out in Rust and only the switch is offered.
   ========================================================================== */

const aboutYouL = {
  /** readAbout() of the last read, or null before the first. */
  view: null,
  error: "",
  loading: false,
  again: false,
  at: 0,
  /** The weekly check's lines, fixed when it first shows (the card's own
   *  order changes as lines are confirmed), and which are answered. */
  batch: [],
  answered: new Set(),
  /** The lines whose "Why?" is open. */
  why: new Set(),
};
const ABOUT_READ_MS = 15000;

async function loadAboutYou() {
  if (!IS_TAURI) return;
  if (aboutYouL.loading) {
    aboutYouL.again = true;
    return;
  }
  aboutYouL.loading = true;
  try {
    aboutYouL.view = readAbout(await invoke("brain_about"));
    aboutYouL.error = "";
  } catch (error) {
    aboutYouL.error = errorText(error);
  } finally {
    aboutYouL.loading = false;
    aboutYouL.at = Date.now();
  }
  if (aboutYouL.again) {
    aboutYouL.again = false;
    await loadAboutYou();
    return;
  }
  if (state.view === "memory") paintAboutYou();
}

/** One action on the card. memoryWrite shows the PC's refusal in its own
 *  words and reads the pane again, the card included. */
function aboutAct(args, okText) {
  return memoryWrite("brain_about_act", args, okText);
}

/** One line of the weekly check. */
async function answerCheck(item, right) {
  // Marked answered BEFORE the write, so the re-read it ends with already
  // leaves the line out; put back if the PC did not take it.
  aboutYouL.answered.add(item.text);
  const out = await aboutAct({ action: "check_answer", text: item.text, stillRight: right },
    right ? ABOUT_SAID.right : ABOUT_SAID.gone);
  if (!out || out.ok === false) {
    aboutYouL.answered.delete(item.text);
    paintAboutYou();
    return;
  }
  if (aboutYouL.answered.size >= aboutYouL.batch.length) {
    await aboutAct({ action: "check_done" }, CHECK_DONE_NOTE);
    aboutYouL.batch = [];
    aboutYouL.answered = new Set();
    paintAboutYou();
  }
}

function paintAboutYou() {
  const box = dom.memoryAboutYou;
  if (!box) return;
  box.replaceChildren();
  const v = aboutYouL.view;
  if (!v) {
    const line = el("p", "empty", aboutYouL.error
      ? `Could not read the card: ${aboutYouL.error}` : "Reading…");
    if (aboutYouL.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadAboutYou));
    }
    box.append(line);
    return;
  }
  if (!v.available) {
    box.append(el("p", "empty", v.why));
    return;
  }
  if (aboutYouL.error) {
    box.append(el("p", "empty failed", `Could not read it again: ${aboutYouL.error}`));
  }
  const past = memoryAsOf !== null;
  // The switch. Always offered, even while the words are hidden.
  const top = el("div", "row-actions about-switch");
  top.append(el("span", "note", v.enabled ? ABOUT_ON_NOTE : ABOUT_OFF_NOTE));
  if (!past) {
    top.append(button(v.enabled ? TURN_OFF : TURN_ON,
      () => aboutAct({ action: "switch", enabled: !v.enabled },
        v.enabled ? ABOUT_SAID.off : ABOUT_SAID.on), { live: true }));
  }
  box.append(top);
  if (v.hidden) {
    box.append(hiddenNode(v.hiddenCount, "facts"));
    return;
  }

  // The weekly "still right?" check.
  if (v.enabled && v.check.due && !past) {
    if (!aboutYouL.batch.length) {
      aboutYouL.batch = v.check.items.map((i) => i.text);
      aboutYouL.answered = new Set();
    }
    const open = aboutYouL.batch.filter((t) => !aboutYouL.answered.has(t));
    const asking = open.map((t) => v.lines.find((l) => l.text === t)).filter(Boolean);
    if (asking.length) {
      const card = el("div", "about-check");
      card.append(el("h3", "", CHECK_TITLE), el("p", "note", CHECK_DETAIL));
      for (const line of asking) {
        card.append(row({
          tag: line.section,
          state: "ok",
          title: line.text,
          actions: [
            button(STILL_RIGHT, () => answerCheck(line, true), { live: true }),
            button(NOT_ANY_MORE, () => answerCheck(line, false), { live: true, danger: true }),
          ],
        }));
      }
      card.append(button(CHECK_LATER,
        async () => {
          await aboutAct({ action: "check_later" }, ABOUT_SAID.later);
          aboutYouL.batch = [];
          aboutYouL.answered = new Set();
          paintAboutYou();
        }, { live: true }));
      box.append(card);
    }
  } else {
    aboutYouL.batch = [];
    aboutYouL.answered = new Set();
  }

  // A draft that waits for the owner's yes.
  if (v.draft && !past) {
    const card = el("div", "about-draft");
    card.append(el("h3", "", DRAFT_TITLE));
    const changes = el("ul", "about-changes");
    for (const t of v.draft.added) changes.append(el("li", "", DRAFT_ADD + t));
    for (const t of v.draft.removed) changes.append(el("li", "", DRAFT_REMOVE + t));
    card.append(changes);
    const acts = el("div", "row-actions");
    acts.append(
      button(USE_IT, () => aboutAct({ action: "approve" }, ABOUT_SAID.approved), { live: true }),
      button(NOT_NOW, () => aboutAct({ action: "reject" }, ABOUT_SAID.rejected), { live: true }));
    card.append(acts);
    box.append(card);
  }

  // The card, by section.
  if (!v.lines.length) {
    box.append(el("p", "empty", EMPTY_CARD));
  }
  for (const group of bySection(v)) {
    box.append(el("h3", "about-section", group.name));
    const rowsBox = el("div", "rows about-rows");
    for (const line of group.lines) {
      const open = aboutYouL.why.has(line.text);
      const meta = [confirmedWords(line.confirmed), line.localOnly ? LOCAL_ONLY : "",
        open ? line.why : ""];
      rowsBox.append(row({
        tag: line.by === "you" ? "you" : "fact",
        state: "ok",
        title: line.text,
        meta,
        actions: past ? [] : [
          button(open ? WHY_HIDE : WHY, () => {
            if (open) aboutYouL.why.delete(line.text); else aboutYouL.why.add(line.text);
            paintAboutYou();
          }),
          button(REMOVE, () => aboutAct({ action: "remove", text: line.text }, ABOUT_SAID.removed),
            { live: true, title: "Takes this line off the card. The fact itself stays." }),
        ],
      }));
    }
    box.append(rowsBox);
  }

  if (past) return;
  if (v.enabled) {
    box.append(button(MAKE_DRAFT, () => aboutAct({ action: "propose" },
      (out) => (out && out.changed ? ABOUT_SAID.draftMade : ABOUT_SAID.draftNone)),
    { live: true }));
  }
  // Write a line yourself.
  const line = el("div", "row-actions about-add");
  const text = el("input", "field");
  text.type = "text";
  text.placeholder = ADD_PLACEHOLDER;
  text.maxLength = 240;
  text.setAttribute("aria-label", ADD_PLACEHOLDER);
  const section = el("input", "field");
  section.type = "text";
  section.placeholder = SECTION_PLACEHOLDER;
  section.maxLength = 40;
  section.setAttribute("aria-label", SECTION_PLACEHOLDER);
  const add = button(ADD_LINE, async () => {
    const words = text.value.trim();
    if (!words) {
      toast("Type the line first.", "bad");
      return;
    }
    await aboutAct({ action: "add", text: words, section: section.value.trim() || null },
      ABOUT_SAID.added);
  }, { live: true });
  text.addEventListener("keydown", (event) => {
    if (event.key === "Enter") add.click();
  });
  line.append(text, section, add);
  box.append(line);
}

function renderAboutYou() {
  paintAboutYou();
  if (IS_TAURI && !aboutYouL.loading && Date.now() - aboutYouL.at > ABOUT_READ_MS) loadAboutYou();
  renderQuiet();
}

/* ==========================================================================
   "Kept quiet" (2026-12-13; JARVIS-API.md section 19)

   Every current fact the owner marked "Don't bring this up" under an answer
   (memory-used.js), whatever saved it, with "Bring it up again" beside each:
   the same feedback call with `on: false`. Drawn inside "About you", which
   that tap's own title points to. A read of brain_memory_auto_list with
   `quiet: true`; an older PC answers without `quiet_list` and the list says
   it cannot be shown (readQuiet). Hidden with the other memory lists.
   ========================================================================== */

const quietL = { view: null, error: "", loading: false, again: false, at: 0 };

async function loadQuiet() {
  if (!IS_TAURI) return;
  if (quietL.loading) {
    quietL.again = true;
    return;
  }
  quietL.loading = true;
  try {
    quietL.view = readQuiet(await invoke("brain_memory_auto_list",
      { before: null, limit: null, quiet: true }));
    quietL.error = "";
  } catch (error) {
    quietL.error = errorText(error);
  } finally {
    quietL.loading = false;
    quietL.at = Date.now();
  }
  if (quietL.again) {
    quietL.again = false;
    await loadQuiet();
    return;
  }
  if (state.view === "memory") paintQuiet();
}

/** Undo a correction Atlas made at once: the old fact comes back. */
function undoCorrectionButton(f) {
  return button(UNDO_LABEL,
    () => memoryWrite("brain_memory_feedback", { id: Number(f.id), kind: UNDO_CORRECTION },
      UNDO_DONE),
    { live: true, title: UNDO_TITLE });
}

/** "Bring it up again": one fact, the owner's own tap, like Pin. */
function unquietButton(f) {
  return button(UNQUIET_LABEL,
    () => memoryWrite("brain_memory_feedback", { id: Number(f.id), kind: "quiet", on: false },
      UNQUIET_DONE),
    { live: true, title: UNQUIET_TITLE });
}

function paintQuiet() {
  const box = dom.memoryQuiet;
  if (!box) return;
  box.replaceChildren();
  box.append(el("h3", "subhead", QUIET_LIST_TITLE), el("p", "note", QUIET_LIST_NOTE));
  const v = quietL.view;
  if (!v) {
    const line = el("p", "empty", quietL.error
      ? `Could not read this list: ${quietL.error}` : "Reading…");
    if (quietL.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadQuiet));
    }
    box.append(line);
    return;
  }
  if (!v.available) {
    box.append(el("p", "empty", QUIET_MISSING));
    return;
  }
  if (v.hidden) {
    box.append(hiddenNode(v.hiddenCount, "facts"));
    return;
  }
  if (!v.facts.length) {
    box.append(el("p", "empty", QUIET_EMPTY));
    return;
  }
  const past = memoryAsOf !== null;
  const list = el("div", "rows quiet-rows");
  for (const f of v.facts) {
    const item = row({
      tag: "quiet",
      state: "ok",
      title: f.text || "(no text)",
      meta: [factMeta(f), saidLine(f)],
      actions: past ? [] : [unquietButton(f)],
    });
    item.dataset.id = String(f.id);
    list.append(item);
  }
  box.append(list);
}

function renderQuiet() {
  paintQuiet();
  if (IS_TAURI && !quietL.loading && Date.now() - quietL.at > ABOUT_READ_MS) loadQuiet();
}

// Private answers turned on or off, or a Show ran out: read it again - Rust
// decides whether the words come back.
if (IS_TAURI && TAURI.event && TAURI.event.listen) {
  const rereadAbout = () => {
    aboutYouL.at = 0;
    quietL.at = 0;
    if (state.view === "memory") {
      loadAboutYou();
      loadQuiet();
    }
  };
  TAURI.event.listen("security-changed", rereadAbout);
  TAURI.event.listen("private-hidden", rereadAbout);
}

/**
 * When a fact became true, in words: "true from 1 January 2021" when that is
 * more than a day away from when Atlas learned it (the owner's words gave a
 * date, or history was recorded), else "saved 3 h ago" / "saved 12 Sept
 * 2026". This used to be a bare `ago(valid_from)` - "2825d ago" on a fact
 * true since 2019, with nothing saying what the number was (the memory
 * review's I10).
 */
function whenTrue(f) {
  const learned = Number(f.created);
  const from = Number(f.valid_from);
  const has = (v) => Number.isFinite(v) && v > 0;
  if (has(from) && (!has(learned) || Math.abs(learned - from) >= 86400)) {
    const day = plainDateOf(from);
    return day ? `${MEMORY_WORDS.true_from} ${day}` : "";
  }
  const saved = whenWords(has(learned) ? learned : from);
  return saved ? `saved ${saved}` : "";
}

/** "learned 12 September 2026" only when that differs from when the fact
 *  became true.
 *
 * valid_from and created are stamped together for anything typed or accepted
 * in the moment, so saying both every time would be noise on every row. A gap
 * of more than a day means someone recorded history, and that is worth a line.
 */
function whenLearned(f) {
  const learned = Number(f.created);
  const from = Number(f.valid_from);
  if (!Number.isFinite(learned) || !Number.isFinite(from)) return "";
  if (Math.abs(learned - from) < 86400) return "";
  const day = plainDateOf(learned);
  return day ? `learned ${day}` : "";
}

/** The same gap at the other end: stopped being true then, found out later.
 *
 * "I moved in January" told in March gives valid_to = January and
 * retired_at = March. Facts retired before the retired_at column existed have
 * it backfilled equal to valid_to, so they correctly say nothing here.
 */
function whenNoticed(f) {
  const until = Number(f.valid_to);
  const noticed = Number(f.retired_at);
  if (!Number.isFinite(until) || !Number.isFinite(noticed)) return "";
  if (Math.abs(noticed - until) < 86400) return "";
  const a = plainDateOf(until);
  const b = plainDateOf(noticed);
  return a && b ? `true until ${a}, noticed ${b}` : "";
}

/** A review card's reason and older-news lines, whichever there are. */
function reasonLines(p) {
  const { reason, older } = cardLines(p);
  return [reason || "", older || ""];
}

/* ==========================================================================
   Work
   ========================================================================== */

/* ==========================================================================
   Focus session (the owner's decision of 2026-09-25; JARVIS-API.md section
   26; focus.js, brain/focus.rs).

   Start one (minutes, and optionally what it is on), then the countdown -
   counted down here once a second from what the PC last said - the PC's own
   line, the drift count, and Pause / Resume, +10 minutes and Stop: ONE
   thing per tap, no card. Start, Resume and +10 minutes are held on a stale
   link (greyed here, refused in Rust); Pause and Stop are not. After a
   session, its report card. The PC never sends what was in front. The
   `focus` event (a state word, or a callout's number) reads it again.
   ========================================================================== */

const fx = { view: null, error: "", loading: false, again: false, at: 0, readAt: 0, timer: null };
const FOCUS_READ_MS = 15000;

async function loadFocus() {
  if (!IS_TAURI) return;
  if (fx.loading) {
    fx.again = true;
    return;
  }
  fx.loading = true;
  try {
    fx.view = readFocus(await invoke("focus_status"));
    fx.error = "";
    fx.readAt = Date.now();
  } catch (error) {
    fx.error = errorText(error);
  } finally {
    fx.loading = false;
    fx.at = Date.now();
  }
  if (fx.again) {
    fx.again = false;
    await loadFocus();
    return;
  }
  if (state.view === "work") paintFocus();
}

async function focusAct(action) {
  try {
    const out = await invoke("focus_act", { action, minutes: null });
    toast(String((out && out.said) || "Done."), "ok");
  } catch (error) {
    toast(errorText(error), "bad");
  }
  await loadFocus();
}

async function focusStart() {
  const minutes = focusMinutesOf(dom.focusMinutes && dom.focusMinutes.value);
  if (minutes === null) {
    toast(FOCUS_BAD_MINUTES, "bad");
    return;
  }
  if (!linkWords(currentLink()).canAct) {
    toast(STALE_TITLE, "bad");
    return;
  }
  try {
    const out = await invoke("focus_start", { minutes, on: dom.focusOn ? dom.focusOn.value : "" });
    toast(String((out && out.said) || "Started."), "ok");
    if (dom.focusOn) dom.focusOn.value = "";
  } catch (error) {
    toast(errorText(error), "bad");
  }
  await loadFocus();
}

function focusTick() {
  if (state.view !== "work" || !fx.view || !fx.view.on || fx.view.paused) return;
  const clockNode = dom.focus && dom.focus.querySelector(".focus-clock");
  if (!clockNode) return;
  const left = focusLeftNow(fx.view, Date.now() - fx.readAt);
  clockNode.textContent = focusClock(left);
  // The PC says when it ended; read again once the count reaches zero.
  if (left <= 0 && !fx.loading && Date.now() - fx.at > 2000) loadFocus();
}

function paintFocus() {
  const box = dom.focus;
  if (!box) return;
  const v = fx.view;
  if (dom.focusReport) dom.focusReport.replaceChildren();
  if (!v) {
    const line = el("p", "empty", fx.error ? `Could not read the focus session: ${fx.error}` : "Reading…");
    if (fx.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadFocus));
    }
    box.replaceChildren(line);
    if (dom.focusForm) dom.focusForm.hidden = true;
    return;
  }
  if (!v.available) {
    box.replaceChildren(el("p", "empty", v.why || FOCUS_MISSING));
    if (dom.focusForm) dom.focusForm.hidden = true;
    return;
  }
  if (dom.focusForm) dom.focusForm.hidden = v.on;
  if (!v.on) {
    box.replaceChildren(el("p", "empty", v.line || "No focus session."));
    if (v.report && dom.focusReport) {
      const card = el("div", "focus-report");
      card.append(el("h3", "subhead", FOCUS_LAST_TITLE));
      const title = el("p", "focus-report-title", v.report.title);
      if (v.report.clean) title.dataset.state = "ok";
      card.append(title);
      for (const line of v.report.lines) card.append(el("p", "note", line));
      dom.focusReport.replaceChildren(card);
    }
  } else {
    const wrap = el("div", "focus-now");
    wrap.dataset.tone = focusToneOf(v);
    wrap.append(el("span", "focus-clock mono", focusClock(focusLeftNow(v, Date.now() - fx.readAt))));
    if (v.intent) wrap.append(el("p", "note", `On: ${v.intent}`));
    else if (v.intentHidden) wrap.append(el("p", "note", FOCUS_INTENT_HIDDEN));
    wrap.append(el("p", "focus-line", v.line));
    wrap.append(el("p", "note", driftWords(v.drifts)));
    if (v.note) wrap.append(el("p", "note", v.note));
    const actions = el("div", "row-actions");
    for (const a of focusActionsOf(v, "brain")) {
      actions.append(button(FOCUS_LABELS[a], () => focusAct(a),
        { live: a === "resume" || a === "extend", danger: a === "stop" }));
    }
    wrap.append(actions);
    box.replaceChildren(wrap);
  }
  if (fx.error) box.prepend(el("p", "empty failed", `Could not read it again: ${fx.error}`));
  const ticking = v.on && !v.paused;
  if (ticking && !fx.timer) fx.timer = setInterval(focusTick, 1000);
  if (!ticking && fx.timer) {
    clearInterval(fx.timer);
    fx.timer = null;
  }
}

function renderFocus() {
  paintFocus();
  if (IS_TAURI && !fx.loading && Date.now() - fx.at > FOCUS_READ_MS) loadFocus();
}

if (dom.focusForm) {
  dom.focusForm.addEventListener("submit", (event) => {
    event.preventDefault();
    focusStart();
  });
}
if (dom.focusStart) {
  liveButtons.add(dom.focusStart);
  syncLiveButton(dom.focusStart);
}

/* ==========================================================================
   Talk to a chatbot for me (the owner's decisions of 2026-09-27 and
   2026-09-28; JARVIS-API.md section 87; chatbot.js, brain/chatbot.rs).

   The form (which chatbot, the goal - "these words will be sent" - the
   most messages and minutes within the version's caps, never-send words)
   asks the PC for ONE approval card; nothing is sent before a yes. Then the
   conversation: its state in the PC's words, the counts, Pause / Resume /
   Stop, Change limits (a NEW card), the transcript with the chatbot's words
   in the outside-text style, and at the end the summary - kept on screen,
   never read aloud (nothing in this window speaks). There is no event of
   its own: it is read again every few seconds while a conversation is
   live, and on every activity event. The last conversation's id is kept
   here so its summary stays on screen after it ends.

   "Ask several and compare" (jarvis_chatbot_compare.py): the same form with
   a tick box per chatbot asks the PC for ONE card listing every one. While
   it runs: each chatbot's line, Pause / Resume / Stop for the whole
   comparison, each conversation under its chatbot's name, and at the end
   ONE summary - where they agree and disagree (who said what), the sources
   each gave (not checked by Atlas), who dropped out and why - kept on
   screen in the outside-text style, never read aloud.
   ========================================================================== */

const cb = { view: null, error: "", loading: false, again: false, at: 0, id: "", gone: false,
  timer: null, filled: false, starting: false, limitsKey: "", logKey: "", limitsInFlight: false,
  cmpId: "", cmpGone: false, lastKind: "", several: new Set(), severalKey: "" };
const CHATBOT_READ_MS = 15000;

/* The last conversation's and comparison's ids outlive this window (the
   chat audit, 2026-09-28, desktop B2: a finished summary vanished when the
   Brain was closed, because the ids lived in the page alone). The ids only -
   never a goal, a message or a summary - in this app's own storage; the PC
   still answers "gone" once it restarts, and the finished conversation is
   then in History. */
const CHATBOT_LAST_KEY = "jarvis.chatbot.last";
try {
  const left = JSON.parse(localStorage.getItem(CHATBOT_LAST_KEY) || "null");
  if (left && typeof left.id === "string") cb.id = left.id;
  if (left && typeof left.cmp === "string") cb.cmpId = left.cmp;
} catch {
  /* no storage: the summary shows while this window is open, as before */
}

function keepChatbotIds() {
  try {
    if (cb.id || cb.cmpId) {
      localStorage.setItem(CHATBOT_LAST_KEY, JSON.stringify({ id: cb.id, cmp: cb.cmpId }));
    } else {
      localStorage.removeItem(CHATBOT_LAST_KEY);
    }
  } catch {
    /* no storage */
  }
}

async function loadChatbot() {
  if (!IS_TAURI) return;
  if (cb.loading) {
    cb.again = true;
    return;
  }
  cb.loading = true;
  try {
    // The latest live conversation first (it may have been started on the
    // phone); else the one this window last showed, for its summary.
    let view = readChatbot(await invoke("chatbot_status", { id: null, compare: null }));
    cb.gone = false;
    cb.cmpGone = false;
    if (view.available && !view.session && cb.id) {
      const named = readChatbot(await invoke("chatbot_status", { id: cb.id, compare: null }));
      if (named.available && named.session) view = { ...view, session: named.session, limits: named.limits };
      else if (named.available) {
        cb.gone = true;
        cb.id = "";
      }
    }
    // The same for a comparison: the latest one still going, else the one
    // this window last showed, for its summary.
    if (view.available && !view.compare && cb.cmpId) {
      const named = readChatbot(await invoke("chatbot_status", { id: null, compare: cb.cmpId }));
      if (named.available && named.compare) view = { ...view, compare: named.compare };
      else if (named.available) {
        cb.cmpGone = true;
        cb.cmpId = "";
      }
    }
    if (view.available && view.session) cb.id = view.session.id;
    if (view.available && view.compare) cb.cmpId = view.compare.id;
    keepChatbotIds();
    if (view.available && view.session && view.session.live) cb.lastKind = "session";
    if (view.available && view.compare && view.compare.live) cb.lastKind = "compare";
    cb.view = view;
    cb.error = "";
  } catch (error) {
    cb.error = errorText(error);
  } finally {
    cb.loading = false;
    cb.at = Date.now();
  }
  if (cb.again) {
    cb.again = false;
    await loadChatbot();
    return;
  }
  if (state.view === "work") paintChatbot();
}

/** The PC's refusals are sometimes lower-case fragments ("nothing is running"). */
function asSentence(text) {
  const t = String(text || "").trim();
  if (!t) return "Not changed.";
  const s = t[0].toUpperCase() + t.slice(1);
  return /[.!?]$/.test(s) ? s : `${s}.`;
}

async function chatbotAct(cmd, args = {}) {
  try {
    const out = await invoke(cmd, args);
    const said = out && (out.message || out.said);
    toast(asSentence(said || "Done."), "ok");
  } catch (error) {
    toast(asSentence(errorText(error)), "bad");
  }
  await loadChatbot();
}

/** "Ask several and compare" is ticked. */
function compareMode() {
  return Boolean(dom.chatbotCompare && dom.chatbotCompare.checked
    && dom.chatbotCompareToggle && !dom.chatbotCompareToggle.hidden);
}

async function chatbotStart() {
  const v = cb.view;
  const several = compareMode();
  const form = {
    chatbot: dom.chatbotWhich ? dom.chatbotWhich.value : "",
    // Ticked, in the order the list shows them (grouped by kind).
    chatbots: v && v.available ? chatbotGroups(v).flatMap((g) => g.chatbots).filter((c) => cb.several.has(c.id)).map((c) => c.id) : [],
    goal: dom.chatbotGoal ? dom.chatbotGoal.value : "",
    messages: dom.chatbotMessages ? dom.chatbotMessages.value : "",
    minutes: dom.chatbotMinutes ? dom.chatbotMinutes.value : "",
  };
  if (cb.starting) return;
  const problem = several ? compareFormProblem(v, form) : chatbotFormProblem(v, form);
  if (problem) {
    toast(problem, "bad");
    return;
  }
  if (!linkWords(currentLink()).canAct) {
    toast(STALE_TITLE, "bad");
    return;
  }
  // One start at a time: a double press must not ask the PC twice.
  cb.starting = true;
  if (dom.chatbotStart) {
    dom.chatbotStart.dataset.busy = "true";
    syncLiveButton(dom.chatbotStart);
  }
  try {
    const limits = {
      goal: form.goal,
      maxMessages: chatbotLimitOf(form.messages, v.tier.turnsMax),
      maxMinutes: chatbotLimitOf(form.minutes, v.tier.minutesMax),
      neverSend: neverWords(dom.chatbotNever ? dom.chatbotNever.value : ""),
    };
    let out;
    if (several) {
      out = await invoke("chatbot_compare_start", { chatbots: form.chatbots, ...limits });
      if (out && out.compare) cb.cmpId = out.compare;
      cb.lastKind = "compare";
    } else {
      out = await invoke("chatbot_start", { chatbot: form.chatbot, ...limits });
      if (out && out.session) cb.id = out.session;
      cb.lastKind = "session";
    }
    toast(asSentence((out && out.message) || CHATBOT.start_note), "ok");
    if (dom.chatbotGoal) dom.chatbotGoal.value = "";
  } catch (error) {
    toast(asSentence(errorText(error)), "bad");
  } finally {
    cb.starting = false;
  }
  await loadChatbot();
  // paintChatbotForm sets busy again only when nothing is built.
  if (dom.chatbotStart && cb.view && cb.view.available) paintChatbotForm(cb.view);
}

function chatbotTurn(t, name) {
  const item = el("div", `chatbot-turn${t.outside ? " chatbot-outside" : ""}`);
  item.dataset.who = t.who;
  const head = el("div", "chatbot-turn-head");
  head.append(el("span", "chatbot-who", t.who === "jarvis" ? `Atlas, message ${t.n}` : name));
  if (t.outside) head.append(el("span", "history-mark history-mark-taint", "outside text"));
  item.append(head);
  item.append(el("p", "chatbot-text", t.text));
  if (t.cutOff) item.append(el("p", "note chatbot-cut-off", CHATBOT.cut_off));
  return item;
}

/** "Kept in your encrypted chat history" - or why not - and, when kept, a
 *  way to it (the second chat audit, 2026-09-28, desktop C5). Nothing when
 *  the PC did not say. */
function historyNote(h) {
  const line = chatbotHistoryLine(h);
  if (!line) return null;
  const p = el("p", "note chatbot-history-line", line);
  if (h && h.kept) {
    p.append(" ", button(CHATBOT.history_open, () => showView("history"),
      { title: CHATBOT.history_open_title }));
  }
  return p;
}

function chatbotSummary(s) {
  const box = el("div", "chatbot-summary chatbot-outside");
  const head = el("div", "chatbot-turn-head");
  head.append(el("h3", "subhead", CHATBOT.summary_title));
  head.append(el("span", "history-mark history-mark-taint", "outside text"));
  box.append(head);
  box.append(el("p", "note", CHATBOT.summary_note));
  const kept = historyNote(s.history);
  if (kept) box.append(kept);
  if (s.summary.answer) box.append(el("p", "chatbot-text", s.summary.answer));
  if (s.summary.claims.length) {
    const list = el("ul", "chatbot-claims");
    for (const c of s.summary.claims) {
      list.append(el("li", "", `${c.claim} - ${c.sourced ? CHATBOT.claim_sourced : CHATBOT.claim_unsourced}`));
    }
    box.append(list);
  }
  if (s.summary.open.length) {
    box.append(el("p", "note", CHATBOT.open_title));
    const list = el("ul", "chatbot-open");
    for (const o of s.summary.open) list.append(el("li", "", o));
    box.append(list);
  }
  return box;
}

function chatbotLimitsRow(v, s) {
  const wrap = el("div", "");
  const row = el("div", "row");
  const field = (label, value, max, id) => {
    const lab = el("label", "lbl", label);
    const input = el("input", "field");
    input.type = "number";
    input.min = "1";
    input.max = String(max);
    input.value = String(value);
    input.id = id;
    lab.append(input);
    row.append(lab);
    return input;
  };
  const msgs = field(CHATBOT.messages_label, s.max, v.tier.turnsMax, "chatbot-new-messages");
  const mins = field(CHATBOT.minutes_label, s.maxMinutes, v.tier.minutesMax, "chatbot-new-minutes");
  wrap.append(row);
  const neverLab = el("label", "lbl", CHATBOT.never_label);
  const never = el("input", "field");
  never.type = "text";
  never.id = "chatbot-new-never";
  never.value = s.never.join(", ");
  never.disabled = s.hidden;
  neverLab.append(never);
  wrap.append(neverLab);
  const go = button(CHATBOT.change_limits, async () => {
    const m = chatbotLimitOf(msgs.value, v.tier.turnsMax);
    const n = chatbotLimitOf(mins.value, v.tier.minutesMax);
    if (m === null || n === null) {
      toast(`Most messages: 1 to ${v.tier.turnsMax}; most minutes: 1 to ${v.tier.minutesMax}.`, "bad");
      return;
    }
    cb.limitsInFlight = true;
    try {
      await chatbotAct("chatbot_limits", {
        id: s.id, maxMessages: m, maxMinutes: n,
        // While the words are hidden the box shows none: keep the PC's list.
        neverSend: s.hidden ? null : neverWords(never.value),
      });
    } finally {
      cb.limitsInFlight = false;
    }
  }, { live: true });
  go.id = "chatbot-limits-go";
  wrap.append(go);
  wrap.append(el("p", "note", CHATBOT.limits_note));
  wrap.append(el("p", "note chatbot-limits-said"));
  return wrap;
}

/**
 * The limits row: rebuilt only when the conversation, its limits or what may
 * be shown change - never by the 4-second re-read, which would wipe numbers
 * being typed and take the focus away. Its last line is updated each time.
 */
function paintChatbotLimits(v, s) {
  const box = dom.chatbotLimits;
  if (!box) return;
  const show = Boolean(s && (s.state === "running" || s.state === "paused"));
  box.hidden = !show;
  if (!show) {
    box.replaceChildren();
    cb.limitsKey = "";
    return;
  }
  const key = JSON.stringify([s.id, s.max, s.maxMinutes, s.never, s.hidden, v.tier.turnsMax,
    v.tier.minutesMax]);
  if (key !== cb.limitsKey) {
    box.replaceChildren(chatbotLimitsRow(v, s));
    cb.limitsKey = key;
  }
  // Greyed while a card for new limits waits; its own click greys it while
  // the request is on its way (button()), and that is left alone here.
  const go = box.querySelector("#chatbot-limits-go");
  if (go && !cb.limitsInFlight) {
    go.dataset.busy = v.limits.waiting ? "true" : "false";
    syncLiveButton(go);
  }
  const said = box.querySelector(".chatbot-limits-said");
  if (said) {
    said.textContent = v.limits.waiting ? "A card for new limits is waiting for your answer."
      : v.limits.said;
  }
}

/** The summary and the transcript: rebuilt only when they change. */
function paintChatbotLog(s) {
  const box = dom.chatbotLog;
  if (!box) return;
  const shown = s && !s.hidden ? s : null;
  const key = shown ? "s" + JSON.stringify([shown.id, shown.summary, shown.transcript, shown.history]) : "";
  if (key === cb.logKey) return;
  cb.logKey = key;
  const out = [];
  if (shown && shown.summary) out.push(chatbotSummary(shown));
  if (shown && shown.transcript.length) {
    const tr = el("div", "chatbot-transcript");
    tr.append(el("h3", "subhead", CHATBOT.transcript_title));
    tr.append(el("p", "note", CHATBOT.outside_note));
    for (const t of shown.transcript) tr.append(chatbotTurn(t, shown.name));
    out.push(tr);
  }
  box.replaceChildren(...out);
}

/** A list under a small heading, for the comparison's summary. */
function summaryList(box, title, items, cls) {
  if (!items.length) return;
  box.append(el("p", "note", title));
  const list = el("ul", cls);
  for (const item of items) list.append(typeof item === "string" ? el("li", "", item) : item);
  box.append(list);
}

function compareSummary(c) {
  const sm = c.summary;
  const box = el("div", "chatbot-summary chatbot-outside chatbot-compare-summary");
  const head = el("div", "chatbot-turn-head");
  head.append(el("h3", "subhead", CHATBOT.compare_summary_title));
  head.append(el("span", "history-mark history-mark-taint", "outside text"));
  box.append(head);
  box.append(el("p", "note", CHATBOT.compare_summary_note));
  const kept = historyNote(c.history);
  if (kept) box.append(kept);
  if (sm.answer) box.append(el("p", "chatbot-text", sm.answer));
  summaryList(box, CHATBOT.agree_title, sm.agree, "chatbot-agree");
  summaryList(box, CHATBOT.disagree_title, sm.disagree.map((d) => {
    const li = el("li", "", d.point);
    const views = el("ul", "");
    for (const v of d.views) views.append(el("li", "", `${v.who}: ${v.said}`));
    li.append(views);
    return li;
  }), "chatbot-disagree");
  summaryList(box, CHATBOT.sources_title, sm.sources.map((x) => `${x.who}: ${x.items.join("; ")}`),
    "chatbot-sources");
  summaryList(box, CHATBOT.dropped_title, sm.dropped.map((x) => `${x.who} - ${x.why}`),
    "chatbot-dropped");
  summaryList(box, CHATBOT.open_title, sm.open, "chatbot-open");
  return box;
}

/** The comparison's summary and each conversation: rebuilt only when they change. */
function paintCompareLog(c) {
  const box = dom.chatbotLog;
  if (!box) return;
  const shown = c && !c.hidden ? c : null;
  const key = shown ? "c" + JSON.stringify([shown.id, shown.summary, shown.history,
    shown.members.map((m) => m.transcript)]) : "";
  if (key === cb.logKey) return;
  cb.logKey = key;
  const out = [];
  if (shown && shown.summary) out.push(compareSummary(shown));
  const talked = shown ? shown.members.filter((m) => m.transcript.length) : [];
  if (talked.length) {
    const tr = el("div", "chatbot-transcript");
    tr.append(el("h3", "subhead", CHATBOT.conversations_title));
    tr.append(el("p", "note", CHATBOT.outside_note));
    for (const m of talked) {
      const part = el("div", "chatbot-member-log");
      part.dataset.chatbot = m.chatbot;
      part.append(el("h4", "subhead", m.name));
      for (const t of m.transcript) part.append(chatbotTurn(t, m.name));
      tr.append(part);
    }
    out.push(tr);
  }
  box.replaceChildren(...out);
}

function hiddenBlock(title, words = CHATBOT.hidden) {
  const hid = el("div", "private-hidden");
  hid.append(el("p", "empty", words));
  hid.append(button("Show", revealPrivate, { title }));
  return hid;
}

function compareNow(c) {
  const now = el("div", "chatbot-now chatbot-compare-now");
  now.dataset.state = c.state;
  now.append(el("p", "chatbot-head", c.live ? compareTalkingLine(c)
    : `${CHATBOT.compare_title}: ${compareStatusLine(c)}`));
  if (c.live) now.append(el("p", "chatbot-line", compareStatusLine(c)));
  if (c.state !== "refused") now.append(el("p", "note", compareProgress(c)));
  if (c.tierName) now.append(el("p", "note", `${CHATBOT.version}: ${c.tierName}`));
  if (c.hidden) {
    now.append(hiddenBlock("Asks Windows Hello - your PIN, fingerprint or face - then shows the comparison."));
  } else if (c.goal) {
    now.append(el("p", "note", `Your goal (sent word for word to each): ${c.goal}`));
  }
  if (c.members.length) {
    const list = el("ul", "chatbot-members");
    for (const m of c.members) {
      const li = el("li", "", chatbotMemberLine(m, c));
      li.dataset.state = m.state;
      // An API conversation's counts, per chatbot.
      if (m.usage) li.append(el("p", "note chatbot-usage", chatbotUsageLine(m.usage)));
      list.append(li);
    }
    now.append(list);
  }
  for (const m of c.hidden ? [] : c.members) {
    if (!m.question) continue;
    const q = el("div", "chatbot-question chatbot-outside");
    q.append(el("p", "subhead", `${CHATBOT.question_title}: ${m.name}`));
    q.append(el("p", "chatbot-text", m.question));
    q.append(el("p", "note", CHATBOT.question_note));
    now.append(q);
  }
  const actions = el("div", "row-actions");
  for (const a of chatbotActionsOf(c)) {
    if (a === "pause") actions.append(button(CHATBOT.pause, () => chatbotAct("chatbot_pause")));
    if (a === "resume") actions.append(button(CHATBOT.resume, () => chatbotAct("chatbot_resume"), { live: true }));
    if (a === "stop") actions.append(button(CHATBOT.stop, () => chatbotAct("chatbot_compare_stop", { id: c.id }), { danger: true }));
  }
  if (actions.childElementCount) now.append(actions);
  return now;
}

/**
 * The "Chats for me" tab's mark: a chat that stopped for the owner (a captcha
 * or a sign-in page, a question, a support offer). A count only.
 */
function markChats() {
  const stopped = (kind, v, s) => Boolean(s && s.state === "paused"
    && (handoffPcLine(v.handoff, kind, s.id) || stuckPcLine(v.handoff, kind, s.id)));
  let waiting = 0;
  const bot = cb.view?.session;
  if (bot && ((bot.live && bot.question) || stopped("chatbot", cb.view, bot))) waiting += 1;
  const compare = cb.view?.compare;
  if (compare?.live && compare.members.some((m) => m.question)) waiting += 1;
  const help = sp.view?.chat;
  if (help && ((help.live && (help.offer || help.question)) || stopped("support", sp.view, help))) {
    waiting += 1;
  }
  markWorkTab("chats", waiting);
}

function paintChatbot() {
  const box = dom.chatbot;
  if (!box) return;
  markChats();
  const v = cb.view;
  if (dom.chatbotVersion) dom.chatbotVersion.textContent = v ? chatbotVersionLine(v) : "";
  if (!v) {
    const line = el("p", "empty", cb.error ? `Could not read it: ${cb.error}` : "Reading…");
    if (cb.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadChatbot));
    }
    box.replaceChildren(line);
    if (dom.chatbotForm) dom.chatbotForm.hidden = true;
    paintChatbotLimits(null, null);
    paintChatbotLog(null);
    return;
  }
  if (!v.available) {
    box.replaceChildren(el("p", "empty", v.why || CHATBOT.missing));
    if (dom.chatbotForm) dom.chatbotForm.hidden = true;
    paintChatbotLimits(null, null);
    paintChatbotLog(null);
    return;
  }
  const c = v.compare;
  // A comparison going is shown; else the one this window started last.
  const showCompare = Boolean(c && (c.live || (!(v.session && v.session.live)
    && (cb.lastKind === "compare" || !v.session))));
  const s = showCompare ? null : v.session;
  const out = [];
  if (cb.error) out.push(el("p", "empty failed", `Could not read it again: ${cb.error}`));
  if (!v.anyBuilt) out.push(el("p", "note chatbot-none", CHATBOT.none_built));
  if (cb.gone && !showCompare) out.push(el("p", "note", CHATBOT.gone));
  if (cb.cmpGone && !s) out.push(el("p", "note", CHATBOT.compare_gone));
  if (showCompare) {
    out.push(compareNow(c));
  } else if (s) {
    const now = el("div", "chatbot-now");
    now.dataset.state = s.state;
    now.append(el("p", "chatbot-head", s.live ? chatbotTalkingLine(s) : `${s.name}: ${chatbotStatusLine(s)}`));
    if (s.live) now.append(el("p", "chatbot-line", chatbotStatusLine(s)));
    // "Solve it here" (handoff.js): paused at a captcha, a sign-in page or
    // an "unusual activity" page - the window is right here on the PC.
    const waitsForYou = s.state === "paused" ? handoffPcLine(v.handoff, "chatbot", s.id) : null;
    if (waitsForYou) now.append(handoffAlert(waitsForYou));
    // "Stop early" (the owner's setting of 2026-10-08, handoff.js
    // stuckLine): the hand-off ended because nobody was looking, so the PC
    // says plainly which window Atlas is stuck on - the owner solves it here.
    const stuckHere = s.state === "paused" ? stuckPcLine(v.handoff, "chatbot", s.id) : null;
    if (stuckHere) now.append(handoffAlert(stuckHere, "stuck"));
    if (s.state !== "refused") now.append(el("p", "note", chatbotProgress(s)));
    if (s.usage) now.append(el("p", "note chatbot-usage", chatbotUsageLine(s.usage)));
    if (s.tierName) now.append(el("p", "note", `${CHATBOT.version}: ${s.tierName}`));
    if (s.hidden) {
      now.append(hiddenBlock("Asks Windows Hello - your PIN, fingerprint or face - then shows the conversation."));
    } else if (s.goal) {
      now.append(el("p", "note", `Your goal (sent word for word): ${s.goal}`));
    }
    if (s.question) {
      const q = el("div", "chatbot-question chatbot-outside");
      q.append(el("p", "subhead", CHATBOT.question_title));
      q.append(el("p", "chatbot-text", s.question));
      q.append(el("p", "note", CHATBOT.question_note));
      now.append(q);
    }
    const actions = el("div", "row-actions");
    for (const a of chatbotActionsOf(s)) {
      if (a === "pause") actions.append(button(CHATBOT.pause, () => chatbotAct("chatbot_pause")));
      if (a === "resume") actions.append(button(CHATBOT.resume, () => chatbotAct("chatbot_resume"), { live: true }));
      if (a === "stop") actions.append(button(CHATBOT.stop, () => chatbotAct("chatbot_stop", { id: s.id }), { danger: true }));
    }
    if (actions.childElementCount) now.append(actions);
    out.push(now);
  } else if (v.anyBuilt) {
    out.push(el("p", "empty", "No conversation yet."));
  }
  // The poll repaints this box every few seconds while a conversation runs;
  // a keyboard user sitting on Pause or Stop was thrown back to the page each
  // time. Note which button had focus and give it back (bug audit 2026-09-29).
  const focusedLabel = box.contains(document.activeElement)
    && document.activeElement.closest(".row-actions")
    ? document.activeElement.textContent : null;
  box.replaceChildren(...out);
  if (focusedLabel) {
    const again = [...box.querySelectorAll(".row-actions button")]
      .find((b) => b.textContent === focusedLabel);
    if (again) again.focus();
  }
  paintChatbotLimits(v, s);
  if (showCompare) paintCompareLog(c);
  else paintChatbotLog(s);
  paintChatbotForm(v);
  const live = Boolean((v.session && v.session.live) || (c && c.live));
  if (live && !cb.timer) {
    cb.timer = setInterval(() => {
      if (state.view === "work" && !cb.loading) loadChatbot();
    }, CHATBOT_POLL_MS);
  }
  if (!live && cb.timer) {
    clearInterval(cb.timer);
    cb.timer = null;
  }
}

/** The tick boxes, one per chatbot: rebuilt only when the list changes. */
function paintChatbotSeveral(v) {
  if (dom.chatbotSeveralLegend) {
    dom.chatbotSeveralLegend.textContent = v.canCompare ? chatbotPickLine(v) : CHATBOT.compare_not_enough;
  }
  const list = dom.chatbotSeveralList;
  if (!list) return;
  const key = JSON.stringify(v.chatbots);
  if (key === cb.severalKey) return;
  cb.severalKey = key;
  for (const id of [...cb.several]) {
    if (!v.chatbots.some((c) => c.id === id && c.built)) cb.several.delete(id);
  }
  // Grouped by how each is reached, like the single chooser; a chatbot
  // that cannot be used yet says why under its name.
  const rows = [];
  for (const g of chatbotGroups(v)) {
    if (g.title) rows.push(el("p", "note chatbot-kind", g.title));
    for (const c of g.chatbots) {
      const lab = el("label", "");
      const box = el("input", "");
      box.type = "checkbox";
      box.value = c.id;
      box.disabled = !c.built;
      box.checked = c.built && cb.several.has(c.id);
      box.addEventListener("change", () => {
        if (box.checked) cb.several.add(c.id);
        else cb.several.delete(c.id);
      });
      lab.append(box, ` ${c.name}`);
      rows.push(lab);
      if (!c.built) rows.push(el("p", "note chatbot-not-ready", c.note || "Not built yet."));
      // An API service: how much of its monthly money limit is left.
      const money = chatbotMoneyLine(c);
      if (money) rows.push(el("p", "note chatbot-money-line", money));
    }
    if (g.kind === "api") rows.push(el("p", "note chatbot-money-note", CHATBOT.money_pc_only));
  }
  list.replaceChildren(...rows);
}

/**
 * Under the single chooser: the chosen API service's money left this month
 * (the PC's own amounts), and that limits and prices are set on the PC.
 * Hidden for a website or the second AI on this PC.
 */
function paintChatbotMoney(v) {
  const box = dom.chatbotMoney;
  if (!box) return;
  const id = dom.chatbotWhich ? dom.chatbotWhich.value : "";
  const bot = v && v.available ? v.chatbots.find((c) => c.id === id) : null;
  const several = compareMode();
  if (!bot || bot.kind !== "api" || several) {
    box.hidden = true;
    box.textContent = "";
    return;
  }
  box.textContent = [chatbotMoneyLine(bot), CHATBOT.money_pc_only].filter(Boolean).join(" ");
  box.hidden = false;
}

function paintChatbotForm(v) {
  const form = dom.chatbotForm;
  if (!form) return;
  form.hidden = Boolean((v.session && v.session.live) || (v.compare && v.compare.live));
  if (form.hidden) return;
  // An older PC has no comparisons: no tick box then.
  if (dom.chatbotCompareToggle) dom.chatbotCompareToggle.hidden = !(v.tier.compareMax > 0);
  const several = compareMode();
  if (dom.chatbotCompareDetail) dom.chatbotCompareDetail.hidden = !several;
  if (dom.chatbotCompareNote) dom.chatbotCompareNote.hidden = !several;
  if (dom.chatbotWhichLabel) dom.chatbotWhichLabel.hidden = several;
  if (dom.chatbotSeveral) dom.chatbotSeveral.hidden = !several;
  if (several) paintChatbotSeveral(v);
  const which = dom.chatbotWhich;
  if (which) {
    const was = which.value;
    // Grouped by how each is reached: websites, with a key, on this PC.
    const option = (c) => {
      const o = el("option", "", c.built ? c.name : `${c.name} - ${c.note || "Not built yet."}`);
      o.value = c.id;
      o.disabled = !c.built;
      return o;
    };
    which.replaceChildren(...chatbotGroups(v).map((g) => {
      if (!g.title) return g.chatbots.map(option);
      const group = el("optgroup", "");
      group.label = g.title;
      group.append(...g.chatbots.map(option));
      return [group];
    }).flat());
    // The first usable one as the list shows it (grouped), not as the PC sent it.
    const shown = chatbotGroups(v).flatMap((g) => g.chatbots);
    const pick = shown.find((c) => c.id === was && c.built) || shown.find((c) => c.built)
      || shown[0];
    if (pick) which.value = pick.id;
  }
  paintChatbotMoney(v);
  if (dom.chatbotMessages) dom.chatbotMessages.max = String(v.tier.turnsMax);
  if (dom.chatbotMinutes) dom.chatbotMinutes.max = String(v.tier.minutesMax);
  if (!cb.filled) {
    if (dom.chatbotMessages) dom.chatbotMessages.value = String(v.tier.turnsDefault);
    if (dom.chatbotMinutes) dom.chatbotMinutes.value = String(v.tier.minutesDefault);
    cb.filled = true;
  }
  if (dom.chatbotStart) {
    // Nothing built: Start stays greyed, with the reason as its title.
    dom.chatbotStart.dataset.title = v.anyBuilt ? "" : CHATBOT.none_built;
    dom.chatbotStart.dataset.busy = v.anyBuilt ? "false" : "true";
    syncLiveButton(dom.chatbotStart);
    if (!v.anyBuilt) dom.chatbotStart.title = CHATBOT.none_built;
  }
}

function renderChatbot() {
  paintChatbot();
  if (IS_TAURI && !cb.loading && Date.now() - cb.at > CHATBOT_READ_MS) loadChatbot();
}

if (dom.chatbotForm) {
  dom.chatbotForm.addEventListener("submit", (event) => {
    event.preventDefault();
    chatbotStart();
  });
}
if (dom.chatbotCompare) {
  dom.chatbotCompare.addEventListener("change", () => {
    if (cb.view && cb.view.available) paintChatbotForm(cb.view);
  });
}
if (dom.chatbotWhich) {
  dom.chatbotWhich.addEventListener("change", () => {
    if (cb.view && cb.view.available) paintChatbotMoney(cb.view);
  });
}
if (dom.chatbotStart) {
  liveButtons.add(dom.chatbotStart);
  syncLiveButton(dom.chatbotStart);
}

/* ==========================================================================
   Chat with customer support for me (the owner's decisions of 2026-09-28;
   JARVIS-API.md section 65; support.js, brain/support.rs).

   The form (the company - Groupon, or another company's help page typed by
   the owner - its terms risk, the goal, the details Atlas may give as
   name-and-value rows, and the limits) asks the PC for ONE approval card;
   nothing is sent before a yes. Then the chat: its state in the PC's words
   (waiting for the owner to open the chat in the window, the queue, the
   agent's name), Take over / Resume / Stop, a waiting offer with its words
   and the exact reply its card would send (accepting is ONLY that card;
   here: Decline, Say something else, Take over), a question handed to the
   owner, the transcript with the company's words marked outside text, and
   at the end the summary, the reference number, whether it was kept in the
   encrypted history, and "Export transcript" (a file the owner picks). Kept
   on screen, never read aloud (nothing in this window speaks). Read again
   every few seconds while a chat is going, and on every activity event.
   ========================================================================== */

const sp = { view: null, error: "", loading: false, again: false, at: 0, id: "", gone: false,
  timer: null, filled: false, starting: false, logKey: "", rows: [{ name: "", value: "" }],
  rowsKey: "", sayOpen: false, companiesKey: "" };
const SUPPORT_READ_MS = 15000;

async function loadSupport() {
  if (!IS_TAURI) return;
  if (sp.loading) {
    sp.again = true;
    return;
  }
  sp.loading = true;
  try {
    let view = readSupport(await invoke("support_status", { id: null }));
    sp.gone = false;
    // The latest chat still going first (it may have been started on the
    // phone); else the one this window last showed, for its summary.
    if (view.available && !view.chat && sp.id) {
      const named = readSupport(await invoke("support_status", { id: sp.id }));
      if (named.available && named.chat) view = { ...view, chat: named.chat };
      else if (named.available) {
        sp.gone = true;
        sp.id = "";
      }
    }
    if (view.available && view.chat) sp.id = view.chat.id;
    sp.view = view;
    sp.error = "";
  } catch (error) {
    sp.error = errorText(error);
  } finally {
    sp.loading = false;
    sp.at = Date.now();
  }
  if (sp.again) {
    sp.again = false;
    await loadSupport();
    return;
  }
  if (state.view === "work") paintSupport();
}

async function supportAct(cmd, args = {}) {
  try {
    const out = await invoke(cmd, args);
    const said = out && (out.message || out.said);
    if (out && out.cancelled) toast("Not saved.", "ok");
    else if (out && out.saved) toast(`Saved to ${out.saved}. ${SUPPORT.export_note}`, "ok");
    else toast(asSentence(said || "Done."), "ok");
  } catch (error) {
    toast(asSentence(errorText(error)), "bad");
  }
  await loadSupport();
}

async function supportStart() {
  const v = sp.view;
  const form = {
    company: dom.supportCompany ? dom.supportCompany.value : "",
    address: dom.supportAddress ? dom.supportAddress.value : "",
    goal: dom.supportGoal ? dom.supportGoal.value : "",
    rows: sp.rows,
    messages: dom.supportMessages ? dom.supportMessages.value : "",
    minutes: dom.supportMinutes ? dom.supportMinutes.value : "",
    queue: dom.supportQueue ? dom.supportQueue.value : "",
  };
  if (sp.starting) return;
  const problem = supportFormProblem(v, form);
  if (problem) {
    toast(problem, "bad");
    return;
  }
  if (!linkWords(currentLink()).canAct) {
    toast(STALE_TITLE, "bad");
    return;
  }
  sp.starting = true;
  if (dom.supportStart) {
    dom.supportStart.dataset.busy = "true";
    syncLiveButton(dom.supportStart);
  }
  try {
    const typed = v.companies.find((c) => c.id === form.company);
    const out = await invoke("support_start", {
      company: form.company,
      address: typed && typed.typed ? form.address.trim() : null,
      goal: form.goal,
      details: supportDetailRows(form.rows),
      maxMessages: supportLimitOf(form.messages, v.tier.messagesMax),
      maxMinutes: supportLimitOf(form.minutes, v.tier.minutesMax),
      maxQueueMinutes: supportLimitOf(form.queue, v.tier.queueMax),
    });
    if (out && out.support) sp.id = out.support;
    toast(asSentence((out && out.message) || SUPPORT.start_note), "ok");
    if (dom.supportGoal) dom.supportGoal.value = "";
    sp.rows = [{ name: "", value: "" }];
    sp.rowsKey = "";
  } catch (error) {
    toast(asSentence(errorText(error)), "bad");
  } finally {
    sp.starting = false;
    if (dom.supportStart) {
      dom.supportStart.dataset.busy = "false";
      syncLiveButton(dom.supportStart);
    }
  }
  await loadSupport();
}

/** The details rows: rebuilt only when rows are added or removed, so typing is kept. */
function paintSupportRows() {
  const box = dom.supportRows;
  if (!box) return;
  const key = String(sp.rows.length);
  if (key === sp.rowsKey) return;
  sp.rowsKey = key;
  const out = sp.rows.map((r, i) => {
    const line = el("div", "row support-row");
    const name = el("input", "field");
    name.type = "text";
    name.maxLength = 40;
    name.value = r.name;
    name.placeholder = SUPPORT.detail_name;
    name.setAttribute("aria-label", `${SUPPORT.detail_name}, row ${i + 1}`);
    name.addEventListener("input", () => { sp.rows[i].name = name.value; });
    const value = el("input", "field");
    value.type = "text";
    value.maxLength = 200;
    value.spellcheck = false;
    value.value = r.value;
    value.placeholder = SUPPORT.detail_value;
    value.setAttribute("aria-label", `${SUPPORT.detail_value}, row ${i + 1}`);
    value.addEventListener("input", () => { sp.rows[i].value = value.value; });
    const remove = button(SUPPORT.remove_detail, () => {
      sp.rows.splice(i, 1);
      if (!sp.rows.length) sp.rows.push({ name: "", value: "" });
      sp.rowsKey = "";
      paintSupportRows();
    });
    remove.setAttribute("aria-label", `${SUPPORT.remove_detail} row ${i + 1}`);
    line.append(name, value, remove);
    return line;
  });
  box.replaceChildren(...out);
}

function paintSupportForm(v) {
  const form = dom.supportForm;
  if (!form) return;
  form.hidden = Boolean(v.chat && v.chat.live);
  if (form.hidden) return;
  const which = dom.supportCompany;
  if (which) {
    const key = JSON.stringify(v.companies.map((c) => [c.id, c.name]));
    if (key !== sp.companiesKey) {
      const was = which.value;
      which.replaceChildren(...v.companies.map((c) => {
        const o = el("option", "", c.name);
        o.value = c.id;
        return o;
      }));
      which.value = v.companies.some((c) => c.id === was) ? was : (v.companies[0] || {}).id || "";
      sp.companiesKey = key;
    }
  }
  const co = v.companies.find((c) => c.id === (which ? which.value : ""));
  if (dom.supportTerms) {
    dom.supportTerms.textContent = co && co.terms ? `${SUPPORT.terms_title}: ${co.terms}` : "";
  }
  if (dom.supportAddressLabel) dom.supportAddressLabel.hidden = !(co && co.typed);
  if (dom.supportMessages) dom.supportMessages.max = String(v.tier.messagesMax);
  if (dom.supportMinutes) dom.supportMinutes.max = String(v.tier.minutesMax);
  if (dom.supportQueue) dom.supportQueue.max = String(v.tier.queueMax);
  if (!sp.filled) {
    if (dom.supportMessages) dom.supportMessages.value = String(v.tier.messagesDefault);
    if (dom.supportMinutes) dom.supportMinutes.value = String(v.tier.minutesDefault);
    if (dom.supportQueue) dom.supportQueue.value = String(v.tier.queueDefault);
    sp.filled = true;
  }
  paintSupportRows();
}

function supportTurn(t, c) {
  const item = el("div", `chatbot-turn${t.outside ? " chatbot-outside" : ""}`);
  item.dataset.who = t.who;
  const head = el("div", "chatbot-turn-head");
  head.append(el("span", "chatbot-who", supportWhoOf(t, c)));
  if (t.outside) head.append(el("span", "history-mark history-mark-taint", "outside text"));
  item.append(head);
  item.append(el("p", t.who === "note" ? "note" : "chatbot-text", t.text));
  return item;
}

function supportSummaryBox(c) {
  const sm = c.summary;
  const box = el("div", "chatbot-summary chatbot-outside");
  const head = el("div", "chatbot-turn-head");
  head.append(el("h3", "subhead", SUPPORT.summary_title));
  head.append(el("span", "history-mark history-mark-taint", "outside text"));
  box.append(head);
  box.append(el("p", "note", SUPPORT.summary_note));
  if (sm.answer) box.append(el("p", "chatbot-text", sm.answer));
  summaryList(box, SUPPORT.agreed_title, sm.agreed, "support-agreed");
  summaryList(box, SUPPORT.open_title, sm.open, "chatbot-open");
  return box;
}

/** The summary and the transcript: rebuilt only when they change. */
function paintSupportLog(c) {
  const box = dom.supportLog;
  if (!box) return;
  const shown = c && !c.hidden ? c : null;
  const key = shown ? JSON.stringify([shown.id, shown.summary, shown.transcript, shown.reference,
    shown.saved, shown.live]) : "";
  if (key === sp.logKey) return;
  sp.logKey = key;
  const out = [];
  if (shown && shown.summary) out.push(supportSummaryBox(shown));
  if (shown && !shown.live) {
    if (shown.reference) {
      out.push(el("p", "note support-reference",
        SUPPORT.reference_line.replace("{reference}", shown.reference)));
    }
    const saved = supportSavedLine(shown);
    if (saved) {
      const p = el("p", "note support-saved", saved);
      // Kept: a way to it (the second chat audit, 2026-09-28, desktop C5).
      if (shown.saved === "yes") {
        p.append(" ", button(CHATBOT.history_open, () => showView("history"),
          { title: CHATBOT.history_open_title }));
      }
      out.push(p);
    }
  }
  if (shown && shown.transcript.length) {
    const tr = el("div", "chatbot-transcript");
    tr.append(el("h3", "subhead", SUPPORT.transcript_title));
    tr.append(el("p", "note", SUPPORT.outside_note));
    for (const t of shown.transcript) tr.append(supportTurn(t, shown));
    const ex = button(SUPPORT.export, () => supportAct("support_export", { id: shown.id }));
    ex.id = "support-export";
    tr.append(ex, el("p", "note", SUPPORT.export_note));
    out.push(tr);
  }
  box.replaceChildren(...out);
}

/** The waiting offer: its words, the exact reply its card would send, the owner's other choices. */
function supportOfferBox(c) {
  const o = c.offer;
  const box = el("div", "chatbot-question chatbot-outside support-offer");
  box.append(el("p", "subhead", SUPPORT.offer_title));
  box.append(el("p", "chatbot-text", o.words));
  box.append(el("p", "note", `If you approve the card, Atlas sends: "${o.reply}"`));
  box.append(el("p", "note", SUPPORT.offer_note));
  if (o.card === "no") box.append(el("p", "note support-card-no", SUPPORT.offer_card_no));
  const hold = supportHoldingLine(c);
  if (hold) box.append(el("p", "note", hold));
  if (o.said) box.append(el("p", "note failed", o.said));
  const actions = el("div", "row-actions");
  for (const a of supportOfferActions(c)) {
    if (a === "decline") {
      actions.append(button(SUPPORT.decline, () => supportAct("support_answer", {
        id: c.id, offer: o.id, choice: "decline", text: null }), { live: true }));
    }
    if (a === "say_else") {
      actions.append(button(SUPPORT.say_else, () => {
        sp.sayOpen = !sp.sayOpen;
        paintSupport();
      }));
    }
    if (a === "take_over") {
      actions.append(button(SUPPORT.take_over, () => supportAct("support_answer", {
        id: c.id, offer: o.id, choice: "takeover", text: null })));
    }
  }
  box.append(actions);
  if (sp.sayOpen) {
    const lab = el("label", "lbl", SUPPORT.say_else);
    const input = el("input", "field");
    input.type = "text";
    input.maxLength = 1200;
    input.id = "support-say";
    lab.append(input);
    const send = button(SUPPORT.say_send, async () => {
      await supportAct("support_answer", { id: c.id, offer: o.id, choice: "say",
        text: input.value });
      sp.sayOpen = false;
    }, { live: true });
    send.id = "support-say-send";
    box.append(lab, send, el("p", "note", SUPPORT.say_note));
  }
  return box;
}

/**
 * "Solve it here" on the PC: the same alert the phone gets, pointing at the
 * browser window on this PC (handoff.js). Only a site and a reason - never
 * a picture or a word from the page. `tone` "stuck" marks the PC's line for a
 * hand-off that already ended the "Stop early" way (the owner's setting of
 * 2026-10-08): same box, same fixed words, a different colour.
 */
function handoffAlert(line, tone) {
  const box = el("div", "chatbot-handoff");
  box.setAttribute("role", "status");
  if (tone) box.dataset.tone = tone;
  box.append(el("p", "subhead", line.title), el("p", "note", line.text));
  return box;
}

function paintSupport() {
  const box = dom.support;
  if (!box) return;
  markChats();
  const v = sp.view;
  if (dom.supportVersion) dom.supportVersion.textContent = v ? supportVersionLine(v) : "";
  if (!v) {
    const line = el("p", "empty", sp.error ? `Could not read it: ${sp.error}` : "Reading…");
    if (sp.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadSupport));
    }
    box.replaceChildren(line);
    if (dom.supportForm) dom.supportForm.hidden = true;
    paintSupportLog(null);
    return;
  }
  if (!v.available) {
    box.replaceChildren(el("p", "empty", v.why || SUPPORT.missing));
    if (dom.supportForm) dom.supportForm.hidden = true;
    paintSupportLog(null);
    return;
  }
  const c = v.chat;
  const out = [];
  if (sp.error) out.push(el("p", "empty failed", `Could not read it again: ${sp.error}`));
  if (sp.gone) out.push(el("p", "note", SUPPORT.gone));
  if (c) {
    const now = el("div", "chatbot-now support-now");
    now.dataset.state = c.state;
    now.append(el("p", "chatbot-head", c.live ? supportTalkingLine(c)
      : `${c.companyName}: ${supportStatusLine(c)}`));
    if (c.live) now.append(el("p", "chatbot-line", supportStatusLine(c)));
    const waitsForYou = c.state === "paused" ? handoffPcLine(v.handoff, "support", c.id) : null;
    if (waitsForYou) now.append(handoffAlert(waitsForYou));
    // "Stop early": the hand-off ended because nobody was looking, so the PC
    // names the window Atlas is stuck on (handoff.js stuckPcLine).
    const stuckHere = c.state === "paused" ? stuckPcLine(v.handoff, "support", c.id) : null;
    if (stuckHere) now.append(handoffAlert(stuckHere, "stuck"));
    if (c.state !== "refused") now.append(el("p", "note", supportProgress(c)));
    if (c.tierName) now.append(el("p", "note", `${SUPPORT.version}: ${c.tierName}`));
    if (c.hidden) {
      now.append(hiddenBlock("Asks Windows Hello - your PIN, fingerprint or face - then shows the chat.",
        SUPPORT.hidden));
    } else {
      if (c.goal) now.append(el("p", "note", `Your goal: ${c.goal}`));
      if (c.details.length) {
        now.append(el("p", "note support-details-line", "Atlas may give: "
          + c.details.map((d) => `${d.name}: ${d.value}`).join("; ")));
      }
      if (c.question) {
        const q = el("div", "chatbot-question chatbot-outside");
        q.append(el("p", "subhead", SUPPORT.question_title));
        q.append(el("p", "chatbot-text", c.question));
        q.append(el("p", "note", SUPPORT.question_note));
        now.append(q);
      }
      if (c.offer) now.append(supportOfferBox(c));
    }
    const actions = el("div", "row-actions");
    for (const a of supportActionsOf(c)) {
      if (a === "take_over") {
        const b = button(SUPPORT.take_over, () => supportAct("support_takeover", { id: c.id }));
        b.title = SUPPORT.take_over_note;
        actions.append(b);
      }
      if (a === "resume") actions.append(button(SUPPORT.resume, () => supportAct("chatbot_resume"), { live: true }));
      if (a === "stop") actions.append(button(SUPPORT.stop, () => supportAct("support_stop", { id: c.id }), { danger: true }));
    }
    if (actions.childElementCount) now.append(actions);
    out.push(now);
  } else {
    out.push(el("p", "empty", "No support chat yet."));
  }
  box.replaceChildren(...out);
  paintSupportLog(c);
  paintSupportForm(v);
  const live = Boolean(c && c.live);
  if (!live) sp.sayOpen = false;
  if (live && !sp.timer) {
    sp.timer = setInterval(() => {
      if (state.view === "work" && !sp.loading) loadSupport();
    }, SUPPORT_POLL_MS);
  }
  if (!live && sp.timer) {
    clearInterval(sp.timer);
    sp.timer = null;
  }
}

function renderSupport() {
  paintSupport();
  if (IS_TAURI && !sp.loading && Date.now() - sp.at > SUPPORT_READ_MS) loadSupport();
}

if (dom.supportForm) {
  dom.supportForm.addEventListener("submit", (event) => {
    event.preventDefault();
    supportStart();
  });
}
if (dom.supportCompany) {
  dom.supportCompany.addEventListener("change", () => {
    if (sp.view && sp.view.available) paintSupportForm(sp.view);
  });
}
if (dom.supportAdd) {
  dom.supportAdd.addEventListener("click", () => {
    if (sp.rows.length >= SUPPORT_MAX_DETAILS) {
      toast(`At most ${SUPPORT_MAX_DETAILS} details.`, "bad");
      return;
    }
    sp.rows.push({ name: "", value: "" });
    sp.rowsKey = "";
    paintSupportRows();
  });
}
if (dom.supportStart) {
  liveButtons.add(dom.supportStart);
  syncLiveButton(dom.supportStart);
}

/* ==========================================================================
   The Tasks page (2026-12-27; task-page.js): "Running now" and "History".
   The other two parts are the cards Work had: Coming up, Background jobs and
   past approvals. One part shows at a time.
   ========================================================================== */

function showsSchedule() {
  return state.view === "myday" || state.view === "tasks";
}

function renderTaskPage() {
  if (!dom.running || !dom.taskHistory) return;
  const why = unavailable("task_run");
  if (why) {
    dom.running.replaceChildren(whyNode("task_run"));
    dom.taskHistory.replaceChildren(whyNode("task_run"));
    return;
  }
  const task = state.data.task_run || {};
  renderRunning(dom.running, task, { button, act: taskControl });
  renderTaskHistory(dom.taskHistory, task, {
    schedule: upL.view,
    jobs: (state.data.jobs || {}).jobs,
    nowSeconds: Date.now() / 1000,
  });
}

/** Stop, Pause or Continue: the Atlas bar's own commands, nothing new. */
async function taskControl(name) {
  try {
    const out = await invoke(name);
    toast(String((out && out.message) || "Done."), "ok");
  } catch (error) {
    toast(errorText(error), "bad");
  }
  await refreshTaskRun();
}

/**
 * `/api/task` again, on its own. Not `load()`: that repaints the window's
 * one failure banner from the sections it was asked for, so a read of this
 * alone would hide another card's failure.
 */
async function refreshTaskRun() {
  try {
    const body = await invoke("brain_read", { sections: ["task_run"] });
    const value = body && body.task_run;
    if (!value || (value.available === false && value.read === "failed")) return;
    state.data.task_run = value;
    state.readAt.task_run = Date.now();
    delete state.failed.task_run;
  } catch {
    return; // the last good answer stays on screen
  }
  if (state.view === "tasks") renderTaskPage();
}

/** Which of the four parts shows. */
function showTaskPart(part) {
  const view = $("view-tasks");
  if (!view) return;
  view.dataset.part = part;
  for (const b of view.querySelectorAll("[data-part-pick]")) {
    b.setAttribute("aria-pressed", String(b.dataset.partPick === part));
  }
}

$("tasks-open-myday")?.addEventListener("click", () => showView("myday"));

for (const b of document.querySelectorAll("#view-tasks [data-part-pick]")) {
  b.addEventListener("click", () => showTaskPart(b.dataset.partPick));
}

// While the page is up, what runs is read again every few seconds: a step
// count moves without any event the window is told about.
const TASK_READ_MS = 5000;
setInterval(async () => {
  if (!IS_TAURI || state.view !== "tasks" || document.hidden || state.loading) return;
  await refreshTaskRun();
}, TASK_READ_MS);

/* ==========================================================================
   Coming up - timers, alarms, reminders and the to-do list (the owner's
   decisions of 2026-09-25; JARVIS-API.md section 21; coming-up.js).

   Read through its own command (brain/schedule.rs), not brain_read: while
   the private lists are hidden Rust takes the words out. Every change is
   ONE job (Pause / Resume / Delete / Done) or one new to-do item, held on a
   stale link, with no card - none of them can make Atlas do more. There is
   no "delete all". The `schedule` event (ids and the kind only) reads the
   list again; a running timer counts down here once a second from what the
   PC last said.
   ========================================================================== */

const upL = { view: null, error: "", loading: false, again: false, at: 0,
  readAt: 0, upcoming: null };
const SCHEDULE_READ_MS = 15000;
/** id -> {span, job} for the countdowns the ticker repaints. */
const ticking = new Map();
let tickTimer = null;

async function loadComingUp() {
  if (!IS_TAURI) return;
  if (upL.loading) {
    upL.again = true;
    return;
  }
  upL.loading = true;
  try {
    upL.view = readSchedule(await invoke("brain_schedule"));
    upL.error = "";
    upL.readAt = Date.now();
    // The PC's ONE grouping (2026-11-30, PR-S2): one more GET, never a
    // second copy of the today/tomorrow arithmetic here. A read that fails
    // leaves the old groups alone rather than inventing an empty day.
    try {
      upL.upcoming = await invoke("brain_schedule_upcoming");
    } catch (error) {
      upL.upcoming = null;
    }
  } catch (error) {
    upL.error = errorText(error);
  } finally {
    upL.loading = false;
    upL.at = Date.now();
  }
  if (upL.again) {
    upL.again = false;
    await loadComingUp();
    return;
  }
  if (showsSchedule()) paintComingUp();
  if (state.view === "tasks") renderTaskPage();
  // A goal's weekly check-in lives on this very list (goals.js's own module
  // doc says why) - repaint Goals too, so its "waiting"/"paused"/next note
  // stays in step with Coming up rather than needing its own read. Goals is
  // drawn on the Projects tab since 2026-11-09 (the IA recommendations), so
  // the repaint follows where the card really is; `paintComingUp` above stays
  // inside Work, where the list itself is drawn.
  if (state.view === "projects") paintGoals();
}

async function scheduleAct(job, action, change) {
  let failed = false;
  let waiting = false;
  const asked = Boolean(change && change.repeat);
  if (asked) toast(ASKED_REPEAT_WORDS, "ok");
  try {
    // Snooze says how long (10 minutes), so the PC and this button agree.
    const args = action === "snooze" ? { id: job.id, action, seconds: SNOOZE_SECONDS }
      : { id: job.id, action };
    if (change) args.change = change;
    const out = await invoke("brain_schedule_act", args);
    if (out && out.waiting === true) {
      waiting = true;
      toast(String(out.said || ASKED_REPEAT_WORDS), "ok");
    } else if (out && out.ok === false) {
      failed = true;
      toast(String(out.error || "Refused."), "bad");
    } else {
      toast(String((out && out.said) || "Done."), "ok");
    }
  } catch (error) {
    failed = true;
    toast(errorText(error), "bad");
  }
  await loadComingUp();
  return { ok: !failed, waiting };
}

/**
 * Phase 2 (2026-10-22, the owner's Reminders request): the ONE row editor in
 * Coming up. Fields by kind, prefilled from the PC's own read; Save sends ONE
 * `brain_schedule_act` with a typed `change` and the PC's answer decides the
 * outcome (a repeat change waits on its ONE card and says so first). The words
 * and the gate are the shared table (hud-actions.js via coming-up.js).
 */
function scheduleEditorField(job, name, value) {
  const wrap = el("div", "schedule-editor-field");
  const label = el("label", "", name);
  let input;
  if (name === "Repeat" || name === "List") {
    input = el("select");
    const options = name === "Repeat"
      ? [["day", "Every day"], ["weekday", "Every weekday"], ["custom", "Custom days"]]
      : [["todo", MOVE_TO_TODO_LABEL]].concat(
        (upL.view && upL.view.lists ? upL.view.lists : [])
          .map((l) => [l.name, l.title || l.name]));
    // A rule the three choices cannot say (every month, every 6 months, every
    // year, every few hours) keeps its own choice, "As it is now", so opening
    // the editor never quietly turns a yearly reminder into a daily one.
    if (name === "Repeat" && value && !options.some(([v]) => v === value)) {
      options.push([String(value), "As it is now"]);
    }
    for (const [valueOf, words] of options) {
      const option = el("option", "", words);
      option.value = valueOf;
      input.append(option);
    }
    input.value = value === null || value === undefined ? "" : String(value);
  } else {
    input = el("input");
    input.type = name === "Date" ? "date" : name === "Time" ? "time" : "text";
    input.value = value === null || value === undefined ? "" : String(value);
  }
  input.dataset.field = name;
  wrap.append(label, input);
  return wrap;
}

function sameScheduleRule(a, b) {
  if (!a || typeof a !== "object" || !b || typeof b !== "object") return false;
  if (String(a.every || "") !== String(b.every || "")) return false;
  if (String(a.at || "") !== String(b.at || "")) return false;
  const days = (rule) => (Array.isArray(rule.days) ? rule.days.slice().sort((x, y) => x - y).join(",") : "");
  return days(a) === days(b);
}

function changeFromEditor(job, form) {
  const value = (name) => {
    const node = form.querySelector(`[data-field="${name}"]`);
    return node ? String(node.value).trim() : "";
  };
  const out = {};
  const text = value("What");
  if (text && text !== job.text) out.text = text;
  if (job.kind === "timer") {
    const mins = parseInt(value("Minutes"), 10);
    if (!(mins >= 1 && mins <= 1440)) { toast(TIMER_MINUTES_HINT, "bad"); return null; }
    const old = Math.max(1, Math.round((job.duration || job.left || 600) / 60));
    if (mins !== old) out.seconds = mins * 60;
  } else if (job.kind === "todo") {
    const list = value("List");
    const current = job.list || "todo";
    if (list && list !== current) out.list = list === "todo" ? "todo" : list;
    // Only a note the owner changed is sent; an emptied box sends "" and the
    // PC clears the note.
    const note = value("Note");
    if (note !== (job.note || "")) out.note = note;
  } else if (!job.repeats) {
    // Only a field the owner actually changed goes to the PC (review 737 #5).
    const date = value("Date");
    const at = value("Time");
    if (!date || !at) { toast("Give the date and the time.", "bad"); return null; }
    const due = job.due && Number.isFinite(job.due) ? new Date(job.due * 1000) : null;
    const pad = (n) => (n < 10 ? `0${n}` : String(n));
    const oldDate = due ? `${due.getFullYear()}-${pad(due.getMonth() + 1)}-${pad(due.getDate())}` : "";
    const oldTime = due ? `${pad(due.getHours())}:${pad(due.getMinutes())}` : "";
    if (date !== oldDate) out.date = date;
    if (at !== oldTime) out.time = at;
  } else {
    const every = value("Repeat");
    const at = value("Time");
    if (!at) { toast("Write the time as HH:MM, like 07:30.", "bad"); return null; }
    let rule;
    if (every === "custom") {
      // The owner's own days, never a Mon-Fri guess (review 737 #1).
      const days = [...form.querySelectorAll("[data-day]:checked")].map((n) => parseInt(n.value, 10));
      if (!days.length) { toast("Pick at least one day.", "bad"); return null; }
      rule = { every: "week", at, days };
    } else if (every === "weekday") {
      rule = { every: "weekday", at };
    } else if (every === "day") {
      rule = { every: "day", at };
    } else {
      // "As it is now": the same rule, only the time may change. A rule with
      // several times a day is changed by asking in chat, not here.
      const old = job.rule && typeof job.rule === "object" ? job.rule : {};
      if (at === (old.at || "")) return out;
      if (Array.isArray(old.times) && old.times.length > 1) {
        toast("This one has several times a day. Ask Atlas in chat to change it.", "bad");
        return null;
      }
      rule = Object.assign({}, old, { at });
      delete rule.times;
    }
    // ONLY a rule that changed is sent: an unchanged repeat would raise the ONE
    // card for nothing (review 737 #2).
    if (!sameScheduleRule(rule, job.rule)) out.repeat = rule;
  }
  return out;
}

function openScheduleEditor(job, item, groupJobs) {
  if (item.querySelector(".schedule-editor")) return;
  const actions = item.querySelector(".row-actions");
  if (actions) actions.hidden = true;
  const form = el("form", "schedule-editor");
  form.autocomplete = "off";
  const grid = el("div", "schedule-editor-grid");
  const due = job.due && Number.isFinite(job.due) ? new Date(job.due * 1000) : null;
  const pad = (n) => (n < 10 ? `0${n}` : String(n));
  if (job.kind !== "timer" || job.text) grid.append(scheduleEditorField(job, "What", job.text));
  if (job.kind === "timer") {
    grid.append(scheduleEditorField(job, "Minutes",
      Math.max(1, Math.round((job.duration || job.left || 600) / 60))));
  } else if (!job.repeats && (job.kind === "alarm" || job.kind === "reminder")) {
    grid.append(scheduleEditorField(job, "Date", due ? `${due.getFullYear()}-${pad(due.getMonth() + 1)}-${pad(due.getDate())}` : ""));
    grid.append(scheduleEditorField(job, "Time", due ? `${pad(due.getHours())}:${pad(due.getMinutes())}` : ""));
  } else if (job.repeats) {
    const rule = job.rule && typeof job.rule === "object" ? job.rule : {};
    const custom = rule.every === "week" || (Array.isArray(rule.days) && rule.days.length
      && rule.every !== "day" && rule.every !== "weekday");
    grid.append(scheduleEditorField(job, "Repeat", custom ? "custom" : (rule.every || "day")));
    grid.append(scheduleEditorField(job, "Time", rule.at || ""));
    const daysBox = el("div", "schedule-editor-days");
    daysBox.hidden = !custom;
    ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].forEach((name, d) => {
      const label = el("label", "", name);
      const box = el("input");
      box.type = "checkbox";
      box.value = String(d);
      box.dataset.day = "1";
      box.checked = Array.isArray(rule.days) && rule.days.includes(d);
      label.prepend(box);
      daysBox.append(label);
    });
    grid.append(daysBox);
    const repeatSelect = grid.querySelector('[data-field="Repeat"]');
    if (repeatSelect) repeatSelect.addEventListener("change", () => { daysBox.hidden = repeatSelect.value !== "custom"; });
    form.append(el("p", "schedule-editor-note", REPEAT_CARD_WORDS));
  } else if (job.kind === "todo") {
    grid.append(scheduleEditorField(job, "List", job.list || "todo"));
    // The owner's reason for the item (2026-12-15): "because Sam liked it".
    // Cleared by emptying the box.
    grid.append(scheduleEditorField(job, "Note", job.note || ""));
  }
  form.append(grid);
  const buttons = el("div", "schedule-editor-buttons");
  const save = el("button", "btn small", SAVE_LABEL);
  save.type = "submit";
  const cancel = el("button", "btn small", SCHEDULE_CANCEL_LABEL);
  cancel.type = "button";
  cancel.addEventListener("click", () => {
    form.remove();
    if (actions) actions.hidden = false;
  });
  buttons.append(save, cancel);
  form.append(buttons);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const change = changeFromEditor(job, form);
    if (change === null) return;
    if (!Object.keys(change).length) { toast(NOTHING_CHANGED_WORDS, "ok"); return; }
    const result = await scheduleAct(job, "edit", change);
    if (result.ok) form.remove();
  });
  item.append(form);
  const first = form.querySelector("input");
  if (first) first.focus();
}


/**
 * One new item, on the to-do list or (with `list`) a named list - the
 * list's own Add box. Held on a stale link.
 */
async function addTodo(input = dom.todoText, list = null, title = "To-do list") {
  const words = input ? input.value.trim() : "";
  if (!words) return;
  if (!linkWords(currentLink()).canAct) {
    toast(STALE_TITLE, "bad");
    return;
  }
  const where = title.charAt(0).toLowerCase() + title.slice(1);
  try {
    const out = await invoke("brain_schedule_add_todo", list ? { text: words, list } : { text: words });
    if (out && out.ok === false) {
      toast(String(out.error || "Refused."), "bad");
    } else {
      toast(out && out.job && out.job.already ? `That is already on your ${where}.`
        : `Added to your ${where}.`, "ok");
      input.value = "";
    }
  } catch (error) {
    toast(errorText(error), "bad");
  }
  await loadComingUp();
}

/**
 * "Clear list" under a NAMED list: "are you sure?" first, like Forget, then
 * ONE request naming the list and how many items this page showed - the PC
 * clears nothing if that number is no longer right. Held on a stale link.
 */
async function clearList(l) {
  if (!window.confirm(clearListQuestion(l.title, l.items.length))) return;
  try {
    const out = await invoke("brain_schedule_clear_list", { list: l.name, count: l.items.length });
    if (out && out.ok === false) toast(String(out.error || "Refused."), "bad");
    else toast(String((out && out.said) || "Cleared."), "ok");
  } catch (error) {
    toast(errorText(error), "bad");
  }
  await loadComingUp();
}

/**
 * Something that went off in the last 24 hours: its words, when, Snooze, and
 * Delete - the same delete every other row offers, which reaches a fired job
 * since 2026-10-13 (DEF-008; coming-up.js WENT_OFF_ACTIONS says why it is
 * worded "Delete" and not "Clear this"). `danger` marks it like the other
 * Delete buttons; neither button asks anything first.
 */
function wentOffRow(job) {
  const item = row({
    tag: tagOf(job),
    state: "warn",
    title: titleOf(job),
    meta: wentOffMeta(job),
    actions: WENT_OFF_ACTIONS.map((a) =>
      button(labelOf(a), () => scheduleAct(job, a), { live: true, danger: a === "delete" })),
  });
  item.dataset.id = job.id;
  return item;
}

/**
 * The named lists, each under its own heading: its items (Done / Delete),
 * an Add box, and Clear list. While the private lists are hidden the names
 * and words are gone (Rust took them out) and nothing is offered but Show.
 */
/**
 * The to-do list in "Day by day" (2026-11-02; JARVIS-API section 179): the
 * SAME open items, grouped under the heading of the day the PC says each was
 * written ("Today", "Yesterday", "Friday (3d ago)", "Oct 26"). Nothing is
 * moved, copied or re-ordered by this - it is the rollover list's own rows,
 * drawn in their own days - so switching the mode back and forth loses
 * nothing. The day is already on the heading, so each row keeps its words and
 * grows no second tag.
 */
function paintTodoDays(v, todo) {
  const days = todoDays(v);
  if (!days.length) {
    dom.todoList.replaceChildren(el("p", "empty", EMPTY_TODO));
    return;
  }
  const out = [];
  for (const d of days) {
    const part = el("div", "todo-day");
    part.dataset.date = d.date;
    part.append(el("h3", "subhead", d.label));
    const list = el("div", "rows");
    for (const j of d.items) list.append(scheduleRow(j, todo));
    part.append(list);
    out.push(part);
  }
  dom.todoList.replaceChildren(...out);
}

function paintNamedLists(v) {
  const box = dom.namedLists;
  if (!box) return;
  const out = [];
  for (const l of namedLists(v)) {
    const part = el("div", "named-list");
    part.dataset.list = l.name;
    part.append(el("h3", "subhead", l.title));
    const list = el("div", "rows");
    for (const j of l.items) list.append(scheduleRow(j, l.items, carryOf(j)));
    part.append(list);
    if (!v.hidden) {
      const form = el("form", "todo-form");
      form.autocomplete = "off";
      const input = el("input", "field todo-text");
      input.type = "text";
      input.maxLength = 300;
      input.placeholder = addPlaceholder(l.title);
      input.setAttribute("aria-label", addPlaceholder(l.title));
      const add = el("button", "btn small", "Add");
      add.type = "submit";
      liveButtons.add(add);
      syncLiveButton(add);
      form.append(input, add);
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        addTodo(input, l.name, l.title);
      });
      part.append(form);
      const actions = el("div", "row");
      actions.append(button(CLEAR_LIST_LABEL, () => clearList(l), { live: true, danger: true }));
      part.append(actions);
    }
    out.push(part);
  }
  box.replaceChildren(...out);
}

/**
 * The standby schedule: two times, set up at once on the PC with no card
 * (since 2026-09-26; the PC's answer says the next night). It then sits in
 * the list above like any repeating job. Held on a stale link, like every
 * change here; Rust refuses it too.
 */
async function addStandby() {
  const times = standbyTimes(dom.standbyStart && dom.standbyStart.value,
    dom.standbyEnd && dom.standbyEnd.value);
  if (!times) {
    toast(STANDBY_BAD_TIMES, "bad");
    return;
  }
  if (!linkWords(currentLink()).canAct) {
    toast(STALE_TITLE, "bad");
    return;
  }
  try {
    const out = await invoke("brain_schedule_add_standby", { start: times.at, end: times.until });
    if (out && out.ok === false) toast(String(out.error || "Refused."), "bad");
    else toast(String((out && out.said) || "Done."), "ok");
  } catch (error) {
    toast(errorText(error), "bad");
  }
  await loadComingUp();
}

async function helpWithTodo(job) {
  try {
    await invoke("brain_help_with_todo", { text: String(job.text || "") });
  } catch (error) {
    toast(errorText(error), "bad");
  }
}

/** A scheduled search's past results, folded away. Web text: plain text only,
 *  nothing here is a link that opens by itself. */
function pastResults(job) {
  const box = el("details", "past-results");
  box.append(el("summary", "", `Past results (${job.results.length})`));
  for (const r of job.results) {
    const line = el("div", "past-result");
    const day = r.found ? new Date(r.found * 1000).toLocaleDateString() : "";
    line.append(el("div", "", [day, r.title || "(no title)"].filter(Boolean).join(" \u2013 ")));
    line.append(el("div", "past-result-url", r.url));
    box.append(line);
  }
  return box;
}

/**
 * What a task was approved ahead for, and what may differ (2026-12-27): the
 * PC's lines, then one control per allowance. Looser raises a card on the PC;
 * stricter is at once. The PC decides which.
 */
function approvalBlock(job) {
  const wrap = el("div", "row-controls");
  for (const line of job.approval.lines) wrap.append(el("div", "row-meta", line));
  for (const option of job.approval.options) {
    const change = (value) => scheduleAct(job, "allow", { key: option.key, value });
    if (typeof option.value === "boolean") {
      const b = button(`${option.label}: ${option.value ? "on" : "off"}`,
        () => change(!option.value), { live: true });
      b.setAttribute("aria-pressed", String(option.value));
      wrap.append(b);
      continue;
    }
    const label = el("label", "", `${option.label} `);
    const select = el("select");
    for (const choice of option.choices) {
      const o = el("option", "", choice.label);
      o.value = String(choice.value);
      select.append(o);
    }
    select.value = String(option.value);
    select.addEventListener("change", () => change(Number(select.value)));
    label.append(select);
    wrap.append(label);
  }
  return wrap;
}

function scheduleRow(job, groupJobs, carry = "") {
  const since = Date.now() - upL.readAt;
  const item = row({
    tag: tagOf(job),
    state: job.state === "waiting" ? "warn" : job.state === "paused" ? "" : "ok",
    title: titleOf(job),
    meta: metaOf(job, since, carry),
    actions: actionsOf(job).map((a) =>
      button(labelOf(a), () => scheduleAct(job, a), { live: true, danger: a === "delete" })),
  });
  item.dataset.id = job.id;
  if (job.approval && !job.hidden) item.append(approvalBlock(job));
  if (job.results.length && !job.hidden) item.append(pastResults(job));
  // Phase 2: ONE Edit control (and, on a to-do inside its list, Up/Down),
  // drawn only when the PC's read says the backend can do it.
  if (canEdit(job, { phase2: Boolean(upL.view && upL.view.phase2),
                     hidden: Boolean(upL.view && upL.view.hidden) })) {
    const controls = el("div", "row-controls");
    controls.append(button(EDIT_LABEL, () => openScheduleEditor(job, item, groupJobs)));
    if (job.kind === "todo" && Array.isArray(groupJobs)) {
      const rank = rankOf(job, groupJobs.indexOf(job));
      const up = button("\u2191", () => scheduleAct(job, "reorder", { rank: rank - 1 }),
        { live: true, title: UP_LABEL });
      liveButtons.add(up);
      syncLiveButton(up);
      up.setAttribute("aria-label", UP_LABEL);
      up.disabled = rank <= 0;
      const down = button("\u2193", () => scheduleAct(job, "reorder", { rank: rank + 1 }),
        { live: true, title: DOWN_LABEL });
      liveButtons.add(down);
      syncLiveButton(down);
      down.setAttribute("aria-label", DOWN_LABEL);
      down.disabled = rank >= groupJobs.length - 1;
      controls.append(up, down);
    }
    item.append(controls);
  }
  // "Help with this" (2026-12-02): a to-do still to do puts itself in the chat
  // box as a question; the owner reads it and sends it. Nothing is sent here.
  if (job.kind === "todo" && job.state !== "done" && helpWords(job)) {
    let controls = item.querySelector(".row-controls");
    if (!controls) {
      controls = el("div", "row-controls");
      item.append(controls);
    }
    controls.append(button(HELP_LABEL, () => helpWithTodo(job)));
  }
  if (job.kind === "timer" && job.state === "active") {
    const span = item.querySelector(".row-meta");
    if (span) {
      span.classList.add("countdown");
      ticking.set(job.id, { span, job });
    }
  }
  return item;
}

function tick() {
  if (!showsSchedule() || !ticking.size) return;
  const since = Date.now() - upL.readAt;
  let finished = false;
  for (const [id, { span, job }] of ticking) {
    if (!span.isConnected) {
      ticking.delete(id);
      continue;
    }
    span.textContent = metaOf(job, since)[0] || "";
    if (job.left !== null && job.left - since / 1000 <= 0) finished = true;
  }
  // The PC says when it went off; read again once the count reaches zero.
  if (finished && !upL.loading && Date.now() - upL.at > 2000) loadComingUp();
}

function paintComingUp() {
  paintToday();
  const box = dom.comingUp;
  if (!box) return;
  ticking.clear();
  const v = upL.view;
  if (!v) {
    const line = el("p", "empty", upL.error ? `Could not read Coming up: ${upL.error}` : "Reading…");
    if (upL.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadComingUp));
    }
    box.replaceChildren(line);
    if (dom.todoList) dom.todoList.replaceChildren();
    return;
  }
  if (!v.available) {
    box.replaceChildren(el("p", "empty", v.why || SCHEDULE_MISSING));
    if (dom.todoList) dom.todoList.replaceChildren();
    if (dom.namedLists) dom.namedLists.replaceChildren();
    if (dom.wentOffPart) dom.wentOffPart.hidden = true;
    if (dom.listsNote) dom.listsNote.hidden = true;
    if (dom.todoForm) dom.todoForm.hidden = true;
    if (dom.standbyForm) dom.standbyForm.hidden = true;
    if (dom.standbyIsSet) dom.standbyIsSet.hidden = true;
    return;
  }
  if (dom.todoForm) dom.todoForm.hidden = false;
  // One standby schedule at most: the form while there is none, a pointer
  // to its row while there is.
  const hasStandby = Boolean(standbyOf(v));
  if (dom.standbyForm) dom.standbyForm.hidden = hasStandby;
  if (dom.standbyIsSet) dom.standbyIsSet.hidden = !hasStandby;
  // The PC's own groups first (PR-S2): overdue / today / tomorrow / this week,
  // drawn exactly as the PC sent them. No grouping arithmetic lives here.
  for (const [title, list] of upcomingGroups(upL.upcoming)) {
    box.append(el("p", "empty", title));
    for (const r of list) {
      const line = el("p", r.overdue ? "empty failed" : "empty",
        (r.text || r.kind) + (r.when ? ` - ${r.when}` : ""));
      box.append(line);
    }
  }
  rows(box, v.jobs, scheduleRow, EMPTY_JOBS);
  if (upL.error) box.prepend(el("p", "empty failed", `Could not read it again: ${upL.error}`));
  // Just went off (the last 24 hours): Snooze and Delete (WENT_OFF_ACTIONS),
  // ONE job per tap.
  if (dom.wentOffPart) dom.wentOffPart.hidden = !v.wentOff.length;
  if (dom.wentOff) rows(dom.wentOff, v.wentOff, wentOffRow, "");
  if (dom.todoList) {
    const todo = todoItems(v);
    if (v.todoMode === "day") {
      paintTodoDays(v, todo);
    } else {
      rows(dom.todoList, todo, (j) => scheduleRow(j, todo, carryOf(j)), EMPTY_TODO);
    }
  }
  paintNamedLists(v);
  // Its example says "milk": nothing of that shape shows while hidden.
  if (dom.listsNote) dom.listsNote.hidden = v.hidden;
  if (v.hidden) {
    box.append(hiddenNode(0, "words"));
  }
  if (anyTicking(v) && !tickTimer) tickTimer = setInterval(tick, 1000);
  if (!anyTicking(v) && tickTimer) {
    clearInterval(tickTimer);
    tickTimer = null;
  }
}

/* ==========================================================================
   Widgets (widget-board.js; JARVIS-API.md section 86; brain/widgets.rs)

   The owner's words become a PREVIEW on the PC (its AI model makes a small
   description from a fixed menu, never code, and the PC checks it); Add
   keeps it exactly as shown, Discard drops it, Delete removes a widget at
   once. No approval card - the PC's own `no_card` sentence says why. Add
   and Delete are held on a stale link; making a preview is not (it adds
   nothing). Words pasted into the box are sent as pasted, which the PC
   refuses: only the owner's own typed or spoken words make a widget.
   ========================================================================== */

const wid = { view: null, error: "", loading: false, at: 0, making: false, pasted: false };
const WIDGETS_READ_MS = 15000;

async function loadWidgets() {
  if (!IS_TAURI || wid.loading) return;
  wid.loading = true;
  try {
    wid.view = readWidgets(await invoke("brain_widgets"));
    wid.error = "";
  } catch (error) {
    wid.error = errorText(error);
  } finally {
    wid.loading = false;
    wid.at = Date.now();
  }
  if (state.view === "work") paintWidgets();
}

/* The look the owner is choosing for one preview (widget-board.js ACCENTS,
   SHADES, CONTRASTS and applyLook, 2026-11-14). The look is a colour and an
   alpha, so it CAN be chosen per widget - unlike the arrangement - and the
   owner sees it before Add.

   Kept per draft id in this page only: a read every 15 seconds must not undo a
   choice the owner just made, and the choice is not saved anywhere until Add
   sends it. It starts at the draft's own look, which is the default when the
   owner never said a colour. */
const widLooks = new Map();

/** The look showing for one draft row: the owner's choice, else the draft's. */
function widLookOf(w) {
  return widLooks.get(w.id) || widgetLookOf(w.view);
}

/** One picker: its label, and one of the PC's closed lists, in its own words. */
function widgetLookPicker(w, key, label, table, repaint) {
  const id = `widgets-look-${key}-${w.id}`;
  const box = el("label", "widgets-look-pick");
  box.setAttribute("for", id);
  box.append(el("span", "board-pick-label", label));
  const pick = document.createElement("select");
  pick.className = "board-pick";
  pick.id = id;
  const showing = widLookOf(w)[key];
  for (const [choice, entry] of Object.entries(table)) {
    pick.append(new Option(entry.label, choice, false, choice === showing));
  }
  pick.addEventListener("change", () => {
    widLooks.set(w.id, { ...widLookOf(w), [key]: pick.value });
    repaint();
  });
  box.append(pick);
  return box;
}

/**
 * A preview's look, under the preview: the widget itself drawn through the
 * ONE `paint()` the widget window uses (so the preview cannot promise a colour
 * the desktop does not draw), and three pickers that repaint it as they
 * change. Its buttons are drawn disabled: this is a picture, and pressing one
 * here would be pressing a widget that is not on your desktop yet.
 */
function widgetLookBlock(w) {
  const wrap = el("div", "widgets-preview-block");
  const card = el("div", "board-blocks widgets-preview");
  wrap.append(card);
  const picks = el("div", "widgets-look");
  const shown = [];
  const repaint = () => {
    paintWidgetBoard(card, { ...w.view, ...widLookOf(w) }, { canPress: () => false });
    for (const [key, pick] of shown) pick.value = widLookOf(w)[key];
  };
  for (const [key, label, table] of [
    ["accent", "Colour", WIDGETS_ACCENTS],
    ["shade", "See-through", WIDGETS_SHADES],
    ["contrast", "Contrast", WIDGETS_CONTRASTS],
  ]) {
    const picker = widgetLookPicker(w, key, label, table, repaint);
    picks.append(picker);
    shown.push([key, picker.querySelector("select")]);
  }
  wrap.append(picks);
  repaint();
  return wrap;
}

function widgetRow(w, draft) {
  const actions = draft
    ? [button(WIDGETS_DISCARD_LABEL, () => widgetAct("brain_widgets_discard", { draft: w.id })),
      button(WIDGETS_ADD_LABEL, () => widgetAct("brain_widgets_add",
        { draft: w.id, ...widLookOf(w) }),
        { live: true })]
    : [button(WIDGETS_DELETE_LABEL, () => widgetAct("brain_widgets_delete", { id: w.id }),
      { live: true, danger: true })];
  const item = row({
    tag: draft ? "preview" : "widget",
    state: draft ? "warn" : "ok",
    title: w.name || (wid.view && wid.view.hidden ? "(hidden) widget" : "Widget"),
    meta: [w.said, ...w.parts],
    actions,
  });
  // The preview and its pickers, only where there is a shape to show: the PC
  // sends the draft's own blocks, and while the private lists are hidden it
  // blanks them, so a hidden row stays a sentence and nothing more.
  if (draft && w.view && !(wid.view && wid.view.hidden)) item.append(widgetLookBlock(w));
  item.dataset.id = w.id;
  return item;
}

function paintWidgets() {
  const box = dom.widgets;
  if (!box) return;
  const v = wid.view;
  const out = [];
  if (!v) {
    const line = el("p", "empty", wid.error ? `Could not read Widgets: ${wid.error}` : "Reading…");
    if (wid.error) line.append(" ", button("Retry", loadWidgets));
    out.push(line);
  } else if (!v.available) {
    out.push(el("p", "empty", v.why || WIDGETS_MISSING));
  } else {
    if (v.drafts.length) {
      out.push(el("h3", "subhead", WIDGETS_PREVIEW_TITLE));
      const list = el("div", "rows");
      for (const d of v.drafts) list.append(widgetRow(d, true));
      out.push(list);
      if (v.noCard) out.push(el("p", "note", v.noCard));
    }
    const list = el("div", "rows");
    for (const w of v.widgets) list.append(widgetRow(w, false));
    out.push(v.widgets.length ? list : el("p", "empty", WIDGETS_EMPTY));
    if (v.hidden) out.push(hiddenNode(0, "words"));
  }
  if (dom.widgetsForm) dom.widgetsForm.hidden = Boolean(v && !v.available);
  if (dom.widgetsMake) {
    dom.widgetsMake.disabled = wid.making;
    dom.widgetsMake.textContent = wid.making ? WIDGETS_MAKING_LABEL : WIDGETS_MAKE_LABEL;
  }
  // The preview's three pickers live in here, and a read every 15 seconds
  // rebuilds this card. Without this, a picker the owner has open would close
  // under their hands - the same hazard the menu switches had (2026-10-09,
  // tests/a11y-forced-colors-and-focus.mjs), and the same fix: put the
  // keyboard back on the control it was on.
  const focused = document.activeElement && box.contains(document.activeElement)
    ? document.activeElement.id : "";
  box.replaceChildren(...out);
  if (focused) {
    const again = document.getElementById(focused);
    if (again && again.isConnected) again.focus();
  }
}

async function widgetAct(command, args) {
  if (command !== "brain_widgets_discard" && !linkWords(currentLink()).canAct) {
    toast(STALE_TITLE, "bad");
    return;
  }
  try {
    const out = await invoke(command, args);
    if (out && out.said) toast(String(out.said), "ok");
  } catch (error) {
    toast(errorText(error), "bad");
  }
  await loadWidgets();
}

async function makeWidget() {
  if (wid.making) return;
  const args = widgetDraftArgs(dom.widgetsWords && dom.widgetsWords.value, wid.pasted);
  if (args.error) {
    toast(args.error, "bad");
    return;
  }
  wid.making = true;
  paintWidgets();
  try {
    const out = await invoke("brain_widgets_draft", args);
    toast(String((out && out.said) || "Preview made."), "ok");
    if (dom.widgetsWords) dom.widgetsWords.value = "";
    wid.pasted = false;
  } catch (error) {
    toast(errorText(error), "bad");
  } finally {
    wid.making = false;
  }
  await loadWidgets();
}

if (dom.widgetsForm) {
  dom.widgetsForm.addEventListener("submit", (event) => {
    event.preventDefault();
    makeWidget();
  });
}
if (dom.widgetsWords) {
  // Pasted words are not the owner's own (ARCHITECTURE section 3): said to
  // the PC as pasted, which refuses them. Emptying the box starts again.
  dom.widgetsWords.addEventListener("paste", () => { wid.pasted = true; });
  dom.widgetsWords.addEventListener("input", () => {
    if (!dom.widgetsWords.value) wid.pasted = false;
  });
}

/** The widgets card, on Work. */
function renderWidgets() {
  paintWidgets();
  if (IS_TAURI && !wid.loading && Date.now() - wid.at > WIDGETS_READ_MS) loadWidgets();
}

function renderComingUp() {
  paintComingUp();
  if (IS_TAURI && !upL.loading && Date.now() - upL.at > SCHEDULE_READ_MS) loadComingUp();
}

/* "Photo to reminder" (photo-reminder.js; JARVIS-API.md section 83): a
   picture file, shrunk here to a screen capture's limits, goes to the PC,
   which reads its words and PROPOSES a reminder. Nothing is set up until
   "Add an Atlas reminder" (ONE photo_add_reminder, held on a stale link).
   The picture and its words live only in this page's memory, and go when
   the proposal is closed. */
let photoView = null;

async function findDateInFile(file) {
  if (!dom.photoProposal) return;
  if (photoView) photoView.close();
  photoView = null;
  dom.photoProposal.hidden = false;
  dom.photoProposal.textContent = PHOTO_READING;
  dom.photoChoose.disabled = true;
  let out;
  try {
    const image = await shrinkPicture(file, window);
    out = await invoke("photo_scan", { image });
  } catch (error) {
    dom.photoProposal.textContent = errorText(error);
    return;
  } finally {
    dom.photoChoose.disabled = false;
  }
  photoView = mountPhotoProposal(dom.photoProposal, out, {
    invoke,
    canAct: () => linkWords(currentLink()).canAct,
    say: (said) => toast(said, "ok"),
    onDone: () => loadComingUp(),
    onClose: () => { photoView = null; },
  });
}

/* Reminder offers for promises (promise-offer.js; JARVIS-API.md section
   243): the switch, read from the PC when Coming up opens. Turning it either
   way is immediate and raises no card - it only decides whether the Atlas
   bar asks "Want a reminder ...?" after a typed promise. */
async function loadPromiseSwitch() {
  if (!dom.promiseOn || !IS_TAURI) return;
  try {
    const st = await invoke("promise_status");
    dom.promiseOn.checked = st.on === true;
    dom.promiseOn.disabled = typeof st.why === "string" && st.why !== "";
    dom.promiseState.textContent = promiseSwitchLine(st);
  } catch (error) {
    dom.promiseOn.disabled = true;
    dom.promiseState.textContent = errorText(error);
  }
}

if (dom.promiseOn) {
  if (dom.promiseLabel) dom.promiseLabel.textContent = PROMISE_SWITCH;
  if (dom.promiseHint) dom.promiseHint.textContent = PROMISE_SWITCH_HINT;
  dom.promiseOn.addEventListener("change", async () => {
    const on = dom.promiseOn.checked;
    dom.promiseOn.disabled = true;
    try {
      const out = await invoke("set_promise_offers", { on });
      if (out && out.said) toast(out.said, "ok");
    } catch (error) {
      dom.promiseOn.checked = !on;
      toast(errorText(error), "error");
    }
    await loadPromiseSwitch();
  });
  void loadPromiseSwitch();
}

if (dom.photoNote) dom.photoNote.textContent = PHOTO_NOTE;
if (dom.photoChoose && dom.photoFile) {
  dom.photoChoose.addEventListener("click", () => dom.photoFile.click());
  dom.photoFile.addEventListener("change", () => {
    const file = dom.photoFile.files && dom.photoFile.files[0];
    // Cleared at once, so the same file can be chosen again and no
    // reference to it is left on the input.
    dom.photoFile.value = "";
    if (file) findDateInFile(file);
  });
}

if (dom.todoForm) {
  dom.todoForm.addEventListener("submit", (event) => {
    event.preventDefault();
    addTodo();
  });
}
if (dom.todoAdd) {
  liveButtons.add(dom.todoAdd);
  syncLiveButton(dom.todoAdd);
}
if (dom.standbyForm) {
  dom.standbyForm.addEventListener("submit", (event) => {
    event.preventDefault();
    addStandby();
  });
}
if (dom.standbyAdd) {
  liveButtons.add(dom.standbyAdd);
  syncLiveButton(dom.standbyAdd);
}

/* ==========================================================================
   Habits and Mood (2026-12-10; JARVIS-API.md section 180; life-log.js;
   brain/life_log.rs). Two small cards on Work, drawn from the same stores chat
   writes. Rows only: no score, streak, percentage or average, no approval card,
   nothing learned. Every write is held on a stale link, and the owner's words
   come back blank while the private lists are hidden (the numbers and ticks
   stay, so the cards still work).
   ========================================================================== */

const hb = { view: null, error: "", loading: false, again: false, at: 0, cal: {} };
const md = { view: null, error: "", loading: false, again: false, at: 0, words: "", range: DEFAULT_MOOD_RANGE };
const LIFE_LOG_READ_MS = 20000;
const tk = { view: null, error: "", loading: false, again: false, at: 0 };
const TRACKERS_DETAIL = "Your own numbers, like gas money or sleep. You can also say "
  + "\"log 40 dollars of gas\" or \"I slept 7 hours\" in chat or Atlas Live. "
  + "A total is just the sum of what you logged.";
const TRACKERS_EMPTY = "No trackers yet. Start one below, or say \"keep track of how much I spend on gas\".";

async function loadHabits() {
  if (!IS_TAURI) return;
  if (hb.loading) {
    hb.again = true;
    return;
  }
  hb.loading = true;
  try {
    hb.view = readHabits(await invoke("brain_habits"));
    hb.error = "";
    // A tick or an undo may have changed a day: re-read each open calendar.
    for (const c of Object.values(hb.cal)) c.stale = true;
  } catch (error) {
    hb.error = errorText(error);
  } finally {
    hb.loading = false;
    hb.at = Date.now();
  }
  if (hb.again) {
    hb.again = false;
    await loadHabits();
    return;
  }
  if (state.view === "work") paintHabits();
}

async function loadMood() {
  if (!IS_TAURI) return;
  if (md.loading) {
    md.again = true;
    return;
  }
  md.loading = true;
  try {
    md.view = readMood(await invoke("brain_mood"));
    md.error = "";
  } catch (error) {
    md.error = errorText(error);
  } finally {
    md.loading = false;
    md.at = Date.now();
  }
  if (md.again) {
    md.again = false;
    await loadMood();
    return;
  }
  if (state.view === "work") paintMood();
}

/** One write: held on a stale link, the PC's own sentence on a refusal. */
async function lifeLogWrite(command, args, okText) {
  if (!linkWords(currentLink()).canAct) {
    toast(STALE_TITLE, "bad");
    return false;
  }
  try {
    const out = await invoke(command, args);
    if (out && out.ok === false) {
      toast(String(out.error || "Refused."), "bad");
      return false;
    }
    if (okText) toast(okText, "ok");
    return true;
  } catch (error) {
    toast(errorText(error), "bad");
    return false;
  }
}

function habitDots(habit) {
  const today = isoDay(new Date());
  const box = el("div", "habit-dots");
  box.setAttribute("role", "img");
  const days = lastDays();
  const done = days.filter((d) => habit.days.get(d) === "done").length;
  box.setAttribute("aria-label", `Ticked on ${done} of the last ${days.length} days.`);
  for (const day of days) {
    const mark = habit.days.get(day) === "done" ? "done" : "none";
    const dot = el("span", "habit-dot", mark === "done" ? "\u25CF" : "\u25CB");
    dot.dataset.state = mark;
    dot.title = `${day}${day === today ? " (today)" : ""}: ${mark === "done" ? "ticked" : "not ticked"}`;
    box.append(dot);
  }
  return box;
}

/** One habit's calendar state: closed until the owner opens it. */
function habitCal(id) {
  if (!hb.cal[id]) {
    const now = new Date();
    hb.cal[id] = { open: false, days: null, error: "", loading: false, stale: false,
      year: now.getFullYear(), month: now.getMonth() };
  }
  return hb.cal[id];
}

async function loadHabitDays(id) {
  const cal = habitCal(id);
  if (cal.loading) return;
  cal.loading = true;
  try {
    const got = readHabitDays(await invoke("brain_habit_days", { id }));
    if (got.available) { cal.days = got.days; cal.error = ""; } else { cal.error = got.why; }
  } catch (error) {
    cal.error = errorText(error);
  } finally {
    cal.loading = false;
    cal.stale = false;
  }
  if (state.view === "work") paintHabits();
}

/** The year grid (one square per day) and a month calendar for one habit. */
function habitCalendarBox(habit, cal, hidden) {
  const box = el("div", "habit-cal");
  if (!cal.days) {
    box.append(el("p", cal.error ? "note failed" : "note", cal.error || "Reading\u2026"));
    return box;
  }
  if (cal.error) box.append(el("p", "note failed", cal.error));
  const now = new Date();
  const today = isoDay(now);
  const grid = habitYearGrid(cal.days, now);
  const label = hidden ? "this habit" : habit.text;
  const year = el("div", "habit-year");
  year.setAttribute("role", "img");
  year.setAttribute("aria-label", `${label}: ticked on ${grid.ticked} of the last ${grid.cells.length} days.`);
  for (let i = 0; i < grid.lead; i += 1) year.append(el("span", "habit-cell pad"));
  for (const c of grid.cells) {
    const cell = el("span", "habit-cell");
    cell.dataset.day = c.day;
    cell.dataset.state = c.state;
    if (c.day === today) cell.classList.add("today");
    cell.title = `${c.day}${c.day === today ? " (today)" : ""}: ${c.state === "done" ? "ticked" : c.state === "missed" ? "marked not done" : "not ticked"}`;
    year.append(cell);
  }
  const scroller = el("div", "habit-year-scroll");
  scroller.append(year);
  box.append(el("p", "note", `Ticked on ${grid.ticked} of the last ${grid.cells.length} days.`), scroller);

  const m = monthCalendar(cal.days, cal.year, cal.month, now);
  const nav = el("div", "habit-month-nav");
  const go = (delta) => () => {
    const t = shiftMonth(cal.year, cal.month, delta);
    cal.year = t.year; cal.month = t.month;
    paintHabits();
  };
  const prev = button("\u2039 Earlier", go(-1), { title: "Show the month before." });
  const next = button("Later \u203A", go(1), { title: "Show the month after." });
  const title = el("span", "habit-month-title", m.title);
  title.setAttribute("aria-live", "polite");
  nav.append(prev, title, next);
  const table = el("div", "habit-month");
  table.setAttribute("role", "grid");
  table.setAttribute("aria-label", `${m.title}: ticked on ${m.ticked} days.`);
  for (const w of WEEKDAY_LETTERS) table.append(el("span", "habit-month-head", w));
  for (const week of m.weeks) {
    for (const c of week) {
      if (!c) { table.append(el("span", "habit-day pad")); continue; }
      const cell = el("span", "habit-day", c.state === "done" ? `${c.date} \u2713` : String(c.date));
      cell.dataset.day = c.day;
      cell.dataset.state = c.state;
      if (c.day === today) cell.classList.add("today");
      cell.title = `${c.day}: ${c.state === "done" ? "ticked" : c.state === "missed" ? "marked not done" : c.state === "future" ? "not here yet" : "not ticked"}`;
      table.append(cell);
    }
  }
  box.append(nav, table, el("p", "note", `${HABIT_GRID_EMPTY} A tick shows a \u2713 and a filled square.`));
  return box;
}

function habitBlock(habit, hidden) {
  const today = isoDay(new Date());
  const block = el("div", "habit-block");
  block.dataset.habit = habit.id;
  const head = el("div", "habit-head");
  head.append(el("span", "habit-title", hidden ? "A habit" : habit.text));
  if (!habit.active) head.append(el("span", "tag", "stopped"));
  block.append(head, habitDots(habit));
  const cal = habitCal(habit.id);
  if (cal.open && (!cal.days || cal.stale) && !cal.loading) loadHabitDays(habit.id);
  if (habit.active) {
    const actions = el("div", "habit-actions");
    const done = tickedOn(habit, today);
    if (done) {
      actions.append(el("span", "note", "Ticked today."));
      actions.append(button("Undo", async () => {
        if (await lifeLogWrite("brain_habits_untick", { id: habit.id }, "Tick taken back.")) await loadHabits();
      }, { live: true, title: "Takes back today's tick." }));
    } else {
      actions.append(button("Done today", async () => {
        if (await lifeLogWrite("brain_habits_tick", { id: habit.id }, "Ticked.")) await loadHabits();
      }, { live: true, title: "Ticks this habit for today. No approval card." }));
    }
    actions.append(button("Stop tracking", async () => {
      if (await lifeLogWrite("brain_habits_stop", { id: habit.id },
        "Stopped. Every tick stays on your list.")) await loadHabits();
    }, { danger: true, live: true, title: "Stops asking. Every tick stays." }));
    block.append(actions);
  }
  const calBar = el("div", "habit-actions");
  const toggle = button(cal.open ? "Hide calendar" : "Calendar", () => {
    cal.open = !cal.open;
    paintHabits();
  }, { title: "The whole year as squares, and one month at a time." });
  toggle.setAttribute("aria-expanded", cal.open ? "true" : "false");
  calBar.append(toggle);
  block.append(calBar);
  if (cal.open) block.append(habitCalendarBox(habit, cal, hidden));
  return block;
}

function paintHabits() {
  const box = dom.habitsList;
  if (!box) return;
  if (dom.habitsNote) dom.habitsNote.textContent = HABITS_DETAIL;
  const v = hb.view;
  if (!v) {
    const line = el("p", "empty", hb.error ? `Could not read Habits: ${hb.error}` : "Reading\u2026");
    if (hb.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadHabits));
    }
    box.replaceChildren(line);
    return;
  }
  if (!v.available) {
    box.replaceChildren(el("p", "empty", v.why));
    if (dom.habitsNewForm) dom.habitsNewForm.hidden = true;
    return;
  }
  const full = habitsActive(v) >= v.limits.habits;
  if (dom.habitsNewForm) dom.habitsNewForm.hidden = full || v.hidden === true;
  // Stopped habits stay listed (every tick stays), after the active ones.
  const ordered = [...v.habits.filter((h) => h.active), ...v.habits.filter((h) => !h.active)];
  if (!ordered.length) box.replaceChildren(el("p", "empty", HABITS_EMPTY));
  else box.replaceChildren(...ordered.map((h) => habitBlock(h, v.hidden === true)));
  if (v.hidden) box.append(el("p", "empty", HABITS_HIDDEN));
  if (full) {
    box.append(el("p", "empty",
      `${v.limits.habits} habits are already being tracked - stop one before adding another.`));
  }
}

function moodGridBox(v, today) {
  const wrap = el("div", "mood-grid-wrap");
  const switcher = el("div", "mood-range");
  switcher.setAttribute("role", "group");
  switcher.setAttribute("aria-label", "How much of the mood log to show");
  for (const r of MOOD_RANGES) {
    const b = button(r.label, () => { md.range = r.id; paintMood(); }, { title: `Show the last ${r.days} days.` });
    b.setAttribute("aria-pressed", md.range === r.id ? "true" : "false");
    b.dataset.range = r.id;
    switcher.append(b);
  }
  const grid = moodGrid(v, md.range);
  const box = el("div", "mood-grid");
  box.dataset.range = grid.range.id;
  box.setAttribute("role", "img");
  const logged = grid.days.filter((c) => c.value !== null).length;
  box.setAttribute("aria-label",
    `Mood for the last ${grid.days.length} days: ${logged} days have a number, the rest are blank.`);
  for (let i = 0; i < grid.lead; i += 1) box.append(el("span", "mood-cell pad"));
  for (const c of grid.days) {
    const cell = el("span", "mood-cell", c.value === null ? "" : String(c.value));
    cell.dataset.day = c.day;
    cell.dataset.value = c.value === null ? "none" : String(c.value);
    if (c.day === today) cell.classList.add("today");
    const word = c.value === null ? "nothing logged" : `${c.value} of ${v.limits.max}, ${MOOD_WORDS[c.value] || ""}`.replace(/, $/, "");
    cell.title = `${c.day}${c.day === today ? " (today)" : ""}: ${word}`;
    box.append(cell);
  }
  const legend = el("div", "mood-legend");
  legend.setAttribute("aria-label", "What each square means");
  for (const n of MOOD_SCALE.filter((x) => x >= v.limits.min && x <= v.limits.max)) {
    const item = el("span", "mood-legend-item");
    const sw = el("span", "mood-cell", String(n));
    sw.dataset.value = String(n);
    item.append(sw, ` ${MOOD_WORDS[n] || ""}`);
    legend.append(item);
  }
  const none = el("span", "mood-legend-item");
  const nsw = el("span", "mood-cell");
  nsw.dataset.value = "none";
  none.append(nsw, " nothing logged");
  legend.append(none);
  const scroller = el("div", "mood-grid-scroll");
  scroller.append(box);
  wrap.append(switcher, scroller, legend, el("p", "note", MOOD_GRID_EMPTY));
  return wrap;
}

function paintMood() {
  const box = dom.moodBody;
  if (!box) return;
  if (dom.moodNote) dom.moodNote.textContent = MOOD_DETAIL;
  const v = md.view;
  if (!v) {
    const line = el("p", "empty", md.error ? `Could not read Mood: ${md.error}` : "Reading\u2026");
    if (md.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadMood));
    }
    box.replaceChildren(line);
    return;
  }
  if (!v.available) {
    box.replaceChildren(el("p", "empty", v.why));
    return;
  }
  const today = isoDay(new Date());
  const entry = moodOn(v, today);
  const kids = [el("p", "note", moodLine(entry, v.limits))];
  const scale = el("div", "mood-scale");
  scale.setAttribute("role", "group");
  scale.setAttribute("aria-label", `Today's mood, ${v.limits.min} to ${v.limits.max}`);
  for (const n of MOOD_SCALE.filter((x) => x >= v.limits.min && x <= v.limits.max)) {
    const b = button(String(n), async () => {
      if (await lifeLogWrite("brain_mood_set", { value: n, words: md.words || null }, "Saved for today.")) {
        md.words = "";
        await loadMood();
      }
    }, { live: true, title: `Log today as ${n} of ${v.limits.max}. No approval card.` });
    b.setAttribute("aria-pressed", entry && entry.value === n ? "true" : "false");
    scale.append(b);
  }
  kids.push(scale);
  kids.push(moodGridBox(v, today));
  if (!v.hidden) {
    const words = el("input", "field todo-text");
    words.type = "text";
    words.maxLength = v.limits.words;
    words.placeholder = MOOD_PLACEHOLDER;
    words.value = md.words;
    words.setAttribute("aria-label", "A few words about today (optional)");
    words.addEventListener("input", () => { md.words = words.value; });
    kids.push(words);
  }
  if (entry) {
    kids.push(button("Clear today", async () => {
      if (await lifeLogWrite("brain_mood_clear", {}, "Removed.")) await loadMood();
    }, { live: true, title: "Removes today's entry." }));
  }
  const rows = v.history.filter((r) => r.day !== today).slice(0, 7);
  if (rows.length) {
    const list = el("ul", "mood-days");
    for (const r of rows) {
      list.append(el("li", "", r.words && !v.hidden
        ? `${r.day}: ${r.value} of ${v.limits.max} - ${r.words}`
        : `${r.day}: ${r.value} of ${v.limits.max}`));
    }
    kids.push(list);
  } else if (!entry) {
    kids.push(el("p", "empty", MOOD_EMPTY));
  }
  if (v.hidden) kids.push(el("p", "empty", HABITS_HIDDEN));
  box.replaceChildren(...kids);
}

async function loadTrackers() {
  if (!IS_TAURI) return;
  if (tk.loading) {
    tk.again = true;
    return;
  }
  tk.loading = true;
  try {
    tk.view = await invoke("brain_trackers");
    tk.error = "";
  } catch (error) {
    tk.error = errorText(error);
  } finally {
    tk.loading = false;
    tk.at = Date.now();
  }
  if (tk.again) {
    tk.again = false;
    await loadTrackers();
    return;
  }
  if (state.view === "work") paintTrackers();
}

/** ONE tracker change, then a fresh read. */
async function trackerChange(change, okText) {
  if (await lifeLogWrite("brain_trackers_act", { change }, okText)) {
    await loadTrackers();
    return true;
  }
  return false;
}

function trackerField(placeholder, label, { type = "text", max = 0, value = "" } = {}) {
  const input = el("input", "field todo-text");
  input.type = type;
  if (type === "number") input.step = "any";
  if (max) input.maxLength = max;
  input.placeholder = placeholder;
  input.value = value;
  input.setAttribute("aria-label", label);
  return input;
}

function trackerAmount(value, unit, said) {
  if (typeof said === "string" && said) return said;
  if (unit === "$") return `$${value}`;
  return `${value}${unit ? ` ${unit}` : ""}`;
}

function trackerRow(t, v) {
  const item = el("li", "tracker");
  item.dataset.tracker = t.key;
  const unit = t.unit ? ` (${t.unit})` : "";
  item.append(el("h3", "", `${t.title}${unit}`));
  const count = t.month_count;
  item.append(el("p", "note", count
    ? `This month: ${t.month_said} over ${count} entr${count === 1 ? "y" : "ies"}.`
    : "Nothing logged this month."));
  const form = el("form", "todo-form");
  form.autocomplete = "off";
  const amount = trackerField("Number", `A number for ${t.title}`, { type: "number" });
  amount.dataset.field = "amount";
  const note = v.hidden ? null
    : trackerField("Note (optional)", `A note for this ${t.title} entry`, { max: v.limits.note });
  if (note) note.dataset.field = "note";
  const add = el("button", "btn small", "Log");
  add.type = "submit";
  form.append(...[amount, note, add].filter(Boolean));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const n = Number(amount.value);
    if (amount.value.trim() === "" || !Number.isFinite(n)) {
      toast("Type the number to log.", "bad");
      return;
    }
    const change = { do: "log", name: t.key, value: n };
    if (note && note.value.trim()) change.note = note.value.trim();
    await trackerChange(change, null);
  });
  item.append(form);
  if (t.recent && t.recent.length) {
    const list = el("ul", "tracker-entries");
    for (const r of t.recent) {
      const said = trackerAmount(r.value, r.unit, r.said);
      const words = r.note && !v.hidden ? `${r.day}: ${said} - ${r.note}` : `${r.day}: ${said}`;
      const row = el("li", "", words);
      row.append(" ", button("Remove", () => trackerChange({ do: "remove", id: r.id }, "Removed."),
        { live: true, title: "Removes this one entry." }));
      list.append(row);
    }
    item.append(list);
  }
  const tools = el("div", "row-actions");
  tools.append(button("Rename", async () => {
    const to = window.prompt(`A new name for your ${t.title} tracker:`, t.title);
    if (to && to.trim() && to.trim().toLowerCase() !== t.key) {
      await trackerChange({ do: "rename", name: t.key, to: to.trim() }, "Renamed.");
    }
  }, { live: true }));
  tools.append(button("Delete", async () => {
    const n = t.entries;
    const ask = `Delete your ${t.title} tracker and its ${n} entr${n === 1 ? "y" : "ies"}? `
      + "This cannot be undone.";
    if (!window.confirm(ask)) return;
    await trackerChange({ do: "delete", name: t.key }, "Deleted.");
  }, { live: true, danger: true }));
  item.append(tools);
  return item;
}

function paintTrackers() {
  const box = dom.trackersBody;
  if (!box) return;
  if (dom.trackersNote) dom.trackersNote.textContent = TRACKERS_DETAIL;
  const v = tk.view;
  if (!v) {
    const line = el("p", "empty", tk.error ? `Could not read Trackers: ${tk.error}` : "Reading…");
    if (tk.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadTrackers));
    }
    box.replaceChildren(line);
    return;
  }
  if (v.available === false) {
    box.replaceChildren(el("p", "empty", v.why));
    return;
  }
  const kids = [];
  if (!v.trackers.length) kids.push(el("p", "empty", TRACKERS_EMPTY));
  if (v.trackers.length) {
    const list = el("ul", "trackers");
    for (const t of v.trackers) list.append(trackerRow(t, v));
    kids.push(list);
  }
  const form = el("form", "todo-form");
  form.autocomplete = "off";
  const name = trackerField("A new tracker, like gas", "A new tracker's name", { max: v.limits.name });
  name.dataset.field = "new-name";
  const unit = trackerField("Unit (optional), like dollars or hours", "The new tracker's unit");
  unit.dataset.field = "new-unit";
  const start = el("button", "btn small", "Start");
  start.type = "submit";
  form.append(name, unit, start);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!name.value.trim()) return;
    const change = { do: "create", name: name.value.trim() };
    if (unit.value.trim()) change.unit = unit.value.trim();
    await trackerChange(change, "Started.");
  });
  kids.push(form);
  if (v.hidden) kids.push(el("p", "empty", HABITS_HIDDEN));
  box.replaceChildren(...kids);
}

function renderLifeLog() {
  paintHabits();
  paintMood();
  paintTrackers();
  if (!IS_TAURI) return;
  if (!hb.loading && Date.now() - hb.at > LIFE_LOG_READ_MS) loadHabits();
  if (!md.loading && Date.now() - md.at > LIFE_LOG_READ_MS) loadMood();
  if (!tk.loading && Date.now() - tk.at > LIFE_LOG_READ_MS) loadTrackers();
}

if (dom.habitsNewText) dom.habitsNewText.placeholder = HABIT_PLACEHOLDER;
if (dom.habitsNewForm) {
  dom.habitsNewForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const words = dom.habitsNewText ? dom.habitsNewText.value.trim() : "";
    if (!words) return;
    if (await lifeLogWrite("brain_habits_create", { text: words }, "Added.")) {
      dom.habitsNewText.value = "";
      await loadHabits();
    }
  });
}

/* ==========================================================================
   The workout coach, step 1 (2026-12-12; JARVIS-API.md section 243;
   workout.js; brain/workout.rs). The owner's own training style in their own
   words, plus the few settings the coach reads. No built-in plan, no approval
   card, nothing learned. Every write is held on a stale link, and the owner's
   words come back blank while the private lists are hidden (the settings stay).
   ========================================================================== */

const wk = { view: null, error: "", loading: false, again: false, at: 0, draft: null };

async function loadWorkout() {
  if (!IS_TAURI) return;
  if (wk.loading) {
    wk.again = true;
    return;
  }
  wk.loading = true;
  try {
    wk.view = readWorkout(await invoke("brain_workout"));
    wk.error = "";
    wk.draft = null;
  } catch (error) {
    wk.error = errorText(error);
  } finally {
    wk.loading = false;
    wk.at = Date.now();
  }
  if (wk.again) {
    wk.again = false;
    await loadWorkout();
    return;
  }
  if (state.view === "work") paintWorkout();
}

function workoutSelect(label, options, value, onChange) {
  const wrap = el("label", "workout-field");
  wrap.append(el("span", "workout-label", label));
  const sel = el("select", "field");
  for (const [v, text] of options) {
    const o = el("option", "", text);
    o.value = v;
    if (v === value) o.selected = true;
    sel.append(o);
  }
  sel.addEventListener("change", () => onChange(sel.value));
  wrap.append(sel);
  return wrap;
}

function paintWorkout() {
  const box = dom.workoutBody;
  if (!box) return;
  if (dom.workoutNote) dom.workoutNote.textContent = WORKOUT_DETAIL;
  const v = wk.view;
  if (!v) {
    const line = el("p", "empty", wk.error ? `Could not read the workout coach: ${wk.error}` : "Reading\u2026");
    if (wk.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadWorkout));
    }
    box.replaceChildren(line);
    return;
  }
  if (!v.available) {
    box.replaceChildren(el("p", "empty", v.why));
    return;
  }
  const p = v.profile;
  if (!wk.draft) {
    wk.draft = {
      words: p.words, avoid: p.avoid, units: p.units,
      days_per_week: p.days_per_week === null ? "" : String(p.days_per_week),
      rest_seconds: String(p.rest_seconds), progress: p.progress,
    };
  }
  const d = wk.draft;
  const kids = [el("p", "note", workoutSummary(v))];
  if (!v.hidden) {
    const words = el("textarea", "field workout-words");
    words.rows = 4;
    words.maxLength = v.limits.words;
    words.placeholder = WORKOUT_WORDS_HINT;
    words.value = d.words;
    words.setAttribute("aria-label", WORKOUT_WORDS_HINT);
    words.addEventListener("input", () => { d.words = words.value; });
    kids.push(words);
  }
  const row = el("div", "workout-row");
  row.append(workoutSelect("Weights in", v.limits.units.map((u) => [u, u]), d.units,
    (x) => { d.units = x; }));
  const dayOptions = [["", "Not set"]];
  for (let n = 0; n <= 7; n += 1) dayOptions.push([String(n), `${n} a week`]);
  row.append(workoutSelect("Days", dayOptions, d.days_per_week, (x) => { d.days_per_week = x; }));
  const restOptions = [];
  for (const s of [30, 45, 60, 90, 120, 150, 180, 240, 300]) {
    if (s >= v.limits.rest_min && s <= v.limits.rest_max) restOptions.push([String(s), workoutRestWords(s)]);
  }
  if (!restOptions.some(([s]) => s === d.rest_seconds)) {
    restOptions.push([d.rest_seconds, workoutRestWords(Number(d.rest_seconds))]);
  }
  row.append(workoutSelect("Rest between sets", restOptions, d.rest_seconds, (x) => { d.rest_seconds = x; }));
  row.append(workoutSelect("Move forward",
    v.limits.progress.map((k) => [k, WORKOUT_PROGRESS_LABELS[k] || k]), d.progress,
    (x) => { d.progress = x; paintWorkout(); }));
  kids.push(row);
  kids.push(el("p", "note", v.choices[d.progress] || ""));
  if (!v.hidden) {
    const avoid = el("input", "field todo-text");
    avoid.type = "text";
    avoid.maxLength = v.limits.avoid;
    avoid.placeholder = WORKOUT_AVOID_HINT;
    avoid.value = d.avoid;
    avoid.setAttribute("aria-label", WORKOUT_AVOID_HINT);
    avoid.addEventListener("input", () => { d.avoid = avoid.value; });
    kids.push(avoid);
  }
  const actions = el("div", "habit-actions");
  actions.append(button("Save", async () => {
    const out = workoutChanged(v, d);
    if (out.error) {
      toast(out.error, "bad");
      return;
    }
    if (!Object.keys(out.fields).length) {
      toast("Nothing changed.", "ok");
      return;
    }
    if (await lifeLogWrite("brain_workout_save", { fields: out.fields }, "Saved your workout style.")) {
      await loadWorkout();
    }
  }, { live: true, title: "Saves your style and settings on your PC. No approval card." }));
  if (p.set) {
    actions.append(button("Clear", async () => {
      if (await lifeLogWrite("brain_workout_clear", {}, "Cleared. Your settings are back to the start.")) {
        await loadWorkout();
      }
    }, { danger: true, live: true, title: "Forgets your style and puts every setting back to the start." }));
  }
  kids.push(actions);
  if (v.hidden) kids.push(el("p", "empty", WORKOUT_HIDDEN));
  kids.push(el("p", "note", WORKOUT_CHAT_TIP));
  kids.push(...workoutLogPart());
  kids.push(...workoutIdeasPart());
  kids.push(...workoutProgressPart());
  kids.push(el("p", "note", WORKOUT_SAFETY));
  box.replaceChildren(...kids);
}

/* Step 2: the log (JARVIS-API.md section 244). Entries carry only the numbers
   the owner gave; notes come back blank while the private lists are hidden.
   Adding and removing are held on a stale link, with no card. */

const wl = { view: null, error: "", loading: false, again: false, at: 0, form: null };

const blankLogForm = () => ({
  exercise: "", sets: "", reps: "", weight: "", minutes: "", rounds: "", feel: "", note: "",
});

async function loadWorkoutLog() {
  if (!IS_TAURI) return;
  if (wl.loading) {
    wl.again = true;
    return;
  }
  wl.loading = true;
  try {
    wl.view = readWorkoutLog(await invoke("brain_workout_log", { days: WORKOUT_LOG_DAYS }));
    wl.error = "";
  } catch (error) {
    wl.error = errorText(error);
  } finally {
    wl.loading = false;
    wl.at = Date.now();
  }
  if (wl.again) {
    wl.again = false;
    await loadWorkoutLog();
    return;
  }
  if (state.view === "work") paintWorkout();
}

function workoutLogBox(label, key, f, { type = "number", wide = false, max } = {}) {
  const wrap = el("label", "workout-field");
  wrap.append(el("span", "workout-label", label));
  const box = el("input", wide ? "field todo-text" : "field workout-num");
  box.type = type;
  if (type === "number") {
    box.min = "0";
    box.step = "any";
    box.inputMode = "decimal";
  }
  if (max) box.maxLength = max;
  box.value = f[key];
  box.addEventListener("input", () => { f[key] = box.value; });
  wrap.append(box);
  return wrap;
}

function workoutLogPart() {
  const out = [el("h3", "workout-sub", WORKOUT_LOG_TITLE)];
  const v = wl.view;
  if (!v) {
    const line = el("p", "empty", wl.error ? `Could not read your workout log: ${wl.error}` : "Reading\u2026");
    if (wl.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadWorkoutLog));
    }
    out.push(line);
    return out;
  }
  if (!v.available) {
    out.push(el("p", "empty", v.why));
    return out;
  }
  if (!wl.form) wl.form = blankLogForm();
  const f = wl.form;
  const name = el("input", "field todo-text");
  name.type = "text";
  name.maxLength = v.limits.exercise;
  name.placeholder = WORKOUT_LOG_HINT;
  name.value = f.exercise;
  name.setAttribute("aria-label", WORKOUT_LOG_HINT);
  name.addEventListener("input", () => { f.exercise = name.value; });
  out.push(name);
  const row = el("div", "workout-row");
  row.append(workoutLogBox("Sets", "sets", f));
  row.append(workoutLogBox("Reps", "reps", f));
  row.append(workoutLogBox(`Weight (${v.units})`, "weight", f));
  row.append(workoutLogBox("Minutes", "minutes", f));
  row.append(workoutLogBox("Rounds", "rounds", f));
  row.append(workoutSelect("Felt",
    [["", "Not said"], ...v.limits.feels.map((k) => [k, WORKOUT_FEEL_LABELS[k] || k])], f.feel,
    (x) => { f.feel = x; }));
  out.push(row);
  if (!v.hidden) {
    const note = el("input", "field todo-text");
    note.type = "text";
    note.maxLength = v.limits.note;
    note.placeholder = WORKOUT_LOG_NOTE_HINT;
    note.value = f.note;
    note.setAttribute("aria-label", WORKOUT_LOG_NOTE_HINT);
    note.addEventListener("input", () => { f.note = note.value; });
    out.push(note);
  }
  const actions = el("div", "habit-actions");
  actions.append(button("Log it", async () => {
    const res = workoutEntryFields(v, v.hidden ? { ...f, note: "" } : f);
    if (res.error) {
      toast(res.error, "bad");
      return;
    }
    if (await lifeLogWrite("brain_workout_log_add", { entry: res.fields }, "Logged.")) {
      wl.form = blankLogForm();
      await loadWorkoutLog();
      await loadWorkoutProgress();
      await loadWorkoutIdeas();
    }
  }, { live: true, title: "Adds this to your workout log on your PC. No approval card." }));
  out.push(actions);
  const days = workoutByDay(v.entries);
  if (!days.length) {
    out.push(el("p", "empty", WORKOUT_LOG_EMPTY));
  } else {
    for (const [day, entries] of days) {
      out.push(el("p", "workout-day", workoutDayLabel(day, v.today)));
      const list = el("ul", "workout-entries");
      for (const e of entries) {
        const item = el("li", "workout-entry");
        item.append(el("span", "", e.summary));
        if (e.note && !v.hidden) item.append(el("span", "note", ` ${e.note}`));
        item.append(" ", button("Delete", async () => {
          if (await lifeLogWrite("brain_workout_log_delete", { id: e.id }, "Removed that entry.")) {
            await loadWorkoutLog();
            await loadWorkoutProgress();
            await loadWorkoutIdeas();
          }
        }, { danger: true, live: true, title: "Removes this one entry from your log." }));
        list.append(item);
      }
      out.push(list);
    }
  }
  out.push(el("p", "note", WORKOUT_LOG_CHAT_TIP));
  return out;
}

/* Step 3: progress (JARVIS-API.md section 245). Read only: bests and history
   per exercise from the log. A best is a number the owner logged. */

const wp = { view: null, error: "", loading: false, again: false, at: 0, open: new Set() };

async function loadWorkoutProgress() {
  if (!IS_TAURI) return;
  if (wp.loading) {
    wp.again = true;
    return;
  }
  wp.loading = true;
  try {
    wp.view = readWorkoutProgress(await invoke("brain_workout_progress", { days: WORKOUT_PROGRESS_DAYS }));
    wp.error = "";
  } catch (error) {
    wp.error = errorText(error);
  } finally {
    wp.loading = false;
    wp.at = Date.now();
  }
  if (wp.again) {
    wp.again = false;
    await loadWorkoutProgress();
    return;
  }
  if (state.view === "work") paintWorkout();
}

function workoutProgressPart() {
  const out = [el("h3", "workout-sub", WORKOUT_PROGRESS_TITLE)];
  const v = wp.view;
  if (!v) {
    const line = el("p", "empty", wp.error ? `Could not read your progress: ${wp.error}` : "Reading\u2026");
    if (wp.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadWorkoutProgress));
    }
    out.push(line);
    return out;
  }
  if (!v.available) {
    out.push(el("p", "empty", v.why));
    return out;
  }
  if (!v.exercises.length) {
    out.push(el("p", "empty", WORKOUT_PROGRESS_EMPTY));
    return out;
  }
  out.push(el("p", "note", workoutProgressHeader(v)));
  const list = el("ul", "workout-entries");
  for (const g of v.exercises) {
    const item = el("li", "workout-progress");
    const row = el("div", "workout-entry");
    row.append(el("span", "", workoutProgressLine(g, v.today)));
    const open = wp.open.has(g.key);
    row.append(" ", button(open ? "Hide history" : "History", () => {
      if (open) wp.open.delete(g.key); else wp.open.add(g.key);
      paintWorkout();
    }, { title: "Shows the last few times you logged it." }));
    item.append(row);
    if (open) {
      const hist = el("ul", "workout-history");
      for (const h of g.history) hist.append(el("li", "note", `${workoutDayLabel(h.day, v.today)}: ${h.summary}`));
      item.append(hist);
    }
    list.append(item);
  }
  out.push(list);
  return out;
}

/* Step 4: next-session ideas (JARVIS-API.md section 245). Read only: ideas
   from the owner's own last sessions. They decide; nothing is logged. */

const wi = { view: null, error: "", loading: false, again: false, at: 0 };

async function loadWorkoutIdeas() {
  if (!IS_TAURI) return;
  if (wi.loading) {
    wi.again = true;
    return;
  }
  wi.loading = true;
  try {
    wi.view = readWorkoutIdeas(await invoke("brain_workout_ideas"));
    wi.error = "";
  } catch (error) {
    wi.error = errorText(error);
  } finally {
    wi.loading = false;
    wi.at = Date.now();
  }
  if (wi.again) {
    wi.again = false;
    await loadWorkoutIdeas();
    return;
  }
  if (state.view === "work") paintWorkout();
}

function workoutIdeasPart() {
  const out = [el("h3", "workout-sub", WORKOUT_IDEAS_TITLE)];
  const v = wi.view;
  if (!v) {
    const line = el("p", "empty", wi.error ? `Could not read the ideas: ${wi.error}` : "Reading\u2026");
    if (wi.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadWorkoutIdeas));
    }
    out.push(line);
    return out;
  }
  if (!v.available) {
    out.push(el("p", "empty", v.why));
    return out;
  }
  if (v.off || !v.ideas.length) {
    out.push(el("p", "empty", v.said));
    return out;
  }
  const list = el("ul", "workout-entries");
  for (const i of v.ideas) {
    const item = el("li", "workout-entry");
    item.append(el("span", "", i.idea));
    if (i.why) item.append(el("span", "note", ` ${i.why}`));
    list.append(item);
  }
  out.push(list);
  if (v.rest) out.push(el("p", "note", v.rest));
  out.push(el("p", "note", v.decide));
  return out;
}

function renderWorkout() {
  paintWorkout();
  if (!IS_TAURI) return;
  if (!wk.loading && Date.now() - wk.at > LIFE_LOG_READ_MS) loadWorkout();
  if (!wl.loading && Date.now() - wl.at > LIFE_LOG_READ_MS) loadWorkoutLog();
  if (!wp.loading && Date.now() - wp.at > LIFE_LOG_READ_MS) loadWorkoutProgress();
  if (!wi.loading && Date.now() - wi.at > LIFE_LOG_READ_MS) loadWorkoutIdeas();
}

/* ==========================================================================
   Goals - a plan the owner edits, one card per acting step (the owner's
   "build it now", 2026-09-27; JARVIS-API.md section 59; goals.js).

   Drawn on the Projects tab since 2026-11-09 (the IA recommendations): the
   phone has always put this plate under "Your projects and goals"
   (BrainSections.kt, GoalsPlate.kt). The card's id and its menu id stay
   `goals-card` / `brain.work.goals` - only the tab it is drawn on moved.

   Read through its own command (brain/goals.rs), not brain_read - the words
   are taken out while the private lists are hidden, same as Coming up. A new
   draft and marking a step raise no card; Stop tracking is one tap,
   immediate, no confirm. Accepting a draft is the only place this can raise
   a card, and it is the backend's own weekly-check-in card, never one this
   window invents - see goals.js's own module doc for why that check-in's
   live state is read from the very same Coming up list rather than a second
   source of truth.
   ========================================================================== */

const gl = { view: null, error: "", loading: false, again: false, at: 0,
  // The life benchmarks a step can follow (goals.js measureChoices), read
  // from Projects only while a draft is open; `undo` is the last tick.
  measures: [], measuresAt: 0, undo: null };
const GOALS_READ_MS = 20000;

/** goal id -> its working plan while it is still a draft, edited but not yet
 *  sent to Accept. Cleared once accepted (or the goal is gone). */
const draftPlans = new Map();

/** goal id -> the id of the weekly check-in job accept() handed back for
 *  it, so a later read can find that SAME job even if its text ever
 *  changed - a reload of the app still falls back to matching by text
 *  (goals.js checkinJobFor). */
const checkinJobIds = new Map();

async function loadGoals() {
  if (!IS_TAURI) return;
  if (gl.loading) {
    gl.again = true;
    return;
  }
  gl.loading = true;
  try {
    gl.view = readGoals(await invoke("brain_goals"));
    gl.error = "";
  } catch (error) {
    gl.error = errorText(error);
  } finally {
    gl.loading = false;
    gl.at = Date.now();
  }
  if (gl.again) {
    gl.again = false;
    await loadGoals();
    return;
  }
  if (state.view === "projects") paintGoals();
}

/** The working copy of a draft's plan - made once, from what the PC sent,
 *  then edited in place so typing does not get wiped by the next read. */
function workingPlan(goal) {
  if (!draftPlans.has(goal.id)) {
    const copy = goal.plan.map((s) => ({ ...s }));
    // While the private lists are hidden the PC sends the steps with their
    // words taken out. Keeping THAT copy meant the blanks stayed after Show
    // and Accept refused an empty plan (bug audit 2026-09-29). Not kept.
    if (goal.hidden) return copy;
    draftPlans.set(goal.id, copy);
  }
  return draftPlans.get(goal.id);
}

async function createGoal() {
  const input = dom.goalsNewText;
  const words = input ? input.value.trim() : "";
  if (!words) return;
  if (!linkWords(currentLink()).canAct) {
    toast(STALE_TITLE, "bad");
    return;
  }
  try {
    const out = await invoke("brain_goals_create", { text: words });
    if (out && out.ok === false) toast(String(out.error || "Refused."), "bad");
    else {
      toast("Added as a draft.", "ok");
      input.value = "";
    }
  } catch (error) {
    toast(errorText(error), "bad");
  }
  await loadGoals();
}

async function acceptGoal(goal) {
  const limits = gl.view ? gl.view.limits : undefined;
  const plan = workingPlan(goal);
  if (!planIsValid(plan, limits)) {
    toast("Add at least one step, each with some words, none of them too long.", "bad");
    return;
  }
  try {
    const out = await invoke("brain_goals_accept", { id: goal.id, plan: planBody(plan) });
    if (out && out.ok === false) {
      toast(String(out.error || "Refused."), "bad");
    } else {
      toast("Accepted - Atlas will check in once a week.", "ok");
      draftPlans.delete(goal.id);
      if (out && out.goal && out.goal.checkin && out.goal.checkin.id) {
        checkinJobIds.set(goal.id, out.goal.checkin.id);
      }
    }
  } catch (error) {
    toast(errorText(error), "bad");
  }
  await loadGoals();
  // The new job is on Coming up's own list, not this read - fetch it too,
  // straight away, so the check-in's state shows without a second visit.
  await loadComingUp();
}

/** The number benchmarks with a target (life and coding), for "Follows a number" (a read of
 *  Projects; nothing is written). Once a minute at most, and only when a
 *  draft is on screen. */
async function loadMeasures() {
  if (!IS_TAURI) return;
  gl.measuresAt = Date.now();
  try {
    const list = await invoke("projects_read", {});
    const answers = await Promise.all(benchProjectIds(list).map((project) =>
      invoke("projects_read", { project }).catch(() => null)));
    gl.measures = measureChoices(list, answers);
  } catch {
    gl.measures = [];
  }
  if (state.view === "projects") paintGoals();
}

async function goalStep(goal, step, index, done, undoing = false) {
  try {
    // By the step's id when the PC gave one (it stays put when steps move),
    // else by position, as before.
    const args = step && step.id
      ? { id: goal.id, stepId: step.id, done }
      : { id: goal.id, index, done };
    const out = await invoke("brain_goals_step", args);
    if (out && out.ok === false) toast(String(out.error || "Refused."), "bad");
    else if (done && !undoing) {
      gl.undo = { goalId: goal.id, stepId: step && step.id ? step.id : "", index,
        name: goal.hidden ? "" : String((step && step.step) || "") };
    } else gl.undo = null;
  } catch (error) {
    // A locked step ticked from a stale screen: the PC answers 409 with its
    // own sentence, which is shown as it is. Nothing changed.
    toast(errorText(error), "bad");
  }
  await loadGoals();
}

async function stopGoal(goal) {
  try {
    const out = await invoke("brain_goals_stop", { id: goal.id });
    if (out && out.ok === false) toast(String(out.error || "Refused."), "bad");
    else toast("Stopped tracking.", "ok");
  } catch (error) {
    toast(errorText(error), "bad");
  }
  checkinJobIds.delete(goal.id);
  await loadGoals();
  await loadComingUp();
}

function goalStepEditorRow(plan, index) {
  const wrap = el("div", "goal-editor-step");
  const line = el("div", "goal-editor-row");
  const step = el("input", "field goal-step-field");
  step.type = "text";
  step.maxLength = (gl.view && gl.view.limits.text) || 300;
  step.value = plan[index].step;
  step.placeholder = STEP_PLACEHOLDER;
  step.setAttribute("aria-label", STEP_PLACEHOLDER);
  step.addEventListener("input", () => {
    plan[index].step = step.value;
  });
  const by = el("input", "field goal-by-field");
  by.type = "text";
  by.maxLength = (gl.view && gl.view.limits.by) || 40;
  by.value = plan[index].by;
  by.placeholder = BY_PLACEHOLDER;
  by.setAttribute("aria-label", BY_PLACEHOLDER);
  by.addEventListener("input", () => {
    plan[index].by = by.value;
  });
  line.append(step, by, button(REMOVE_STEP_LABEL, () => {
    const name = String(plan[index].step || "").trim();
    const { touched } = removeStepAt(plan, index);
    // The PC does not clean other steps' "Do these first" for the app: it
    // was done above, and the owner is told before anything is saved.
    if (touched) toast(goalFill(NEEDS_CLEANED, { step: name || "the step" }), "ok");
    paintGoals();
  }, { danger: true }));
  wrap.append(line);
  if (gl.view && gl.view.locks) wrap.append(goalLockEditor(plan, index));
  return wrap;
}

/** "Do these first" (up to 3 other steps) and "Follows a number", for one
 *  step of a draft. Plain checkboxes and a list, so a keyboard and a screen
 *  reader reach them; the PC checks circles and the rest when Accept is
 *  pressed and its sentence is shown as sent. */
function goalLockEditor(plan, index) {
  const s = plan[index];
  const max = (gl.view && gl.view.limits.needs) || 3;
  const box = el("div", "goal-lock-editor");
  const group = el("fieldset", "goal-needs");
  group.append(el("legend", "goal-lock-legend", NEEDS_LABEL));
  const choices = needChoices(plan, index);
  if (!choices.length) group.append(el("span", "goal-note", NEEDS_NONE));
  else group.append(el("span", "goal-note", NEEDS_UNDER));
  const boxes = [];
  const sync = () => {
    const full = (s.needs || []).length >= max;
    for (const [cb, id] of boxes) cb.disabled = full && !cb.checked && !(s.needs || []).includes(id);
    note.hidden = !full;
  };
  const note = el("span", "goal-note", goalFill(NEEDS_FULL, { max }));
  for (const c of choices) {
    const label = el("label", "goal-need");
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = (s.needs || []).includes(c.id);
    cb.addEventListener("change", () => {
      if (!setNeed(s, c.id, cb.checked, max)) cb.checked = (s.needs || []).includes(c.id);
      sync();
    });
    boxes.push([cb, c.id]);
    label.append(cb, el("span", "", c.label));
    group.append(label);
  }
  group.append(note);
  sync();
  box.append(group);

  const pick = el("label", "goal-measure");
  pick.append(el("span", "goal-lock-legend", MEASURE_LABEL));
  const sel = el("select", "field goal-measure-select");
  const none = el("option", "", MEASURE_NONE);
  none.value = "";
  sel.append(none);
  const key = (m) => `${m.project}:${m.bench}`;
  const current = s.measure ? key(s.measure) : "";
  const known = gl.measures.map((m) => key(m));
  const list = [...gl.measures];
  if (current && !known.includes(current)) {
    // The number is not in the list read just now (still reading, or the
    // Projects tab is hidden): keep the choice, name it as the PC did.
    list.unshift({ project: s.measure.project, bench: s.measure.bench,
      label: s.measureName || FOLLOWS_LABEL.replace(/:\s*$/, "") });
  }
  for (const m of list) {
    const o = el("option", "", m.label);
    o.value = key(m);
    sel.append(o);
  }
  sel.value = current;
  sel.addEventListener("change", () => {
    if (!sel.value) {
      s.measure = null;
      return;
    }
    const [project, bench] = sel.value.split(":");
    s.measure = { project, bench };
    const m = list.find((x) => key(x) === sel.value);
    s.measureName = m ? m.label : s.measureName;
  });
  pick.append(sel);
  box.append(pick);
  box.append(el("p", "goal-note", list.length ? MEASURE_UNDER : MEASURE_EMPTY));
  return box;
}

function draftGoalBlock(goal) {
  const plan = workingPlan(goal);
  const block = el("div", "goal-block");
  const head = el("div", "goal-head");
  head.append(el("span", "goal-title", goal.hidden ? "" : goal.text));
  head.append(el("span", "row-tag", statusLabel(goal.status)));
  block.append(head);
  const steps = el("div", "goal-steps");
  plan.forEach((_, i) => steps.append(goalStepEditorRow(plan, i)));
  block.append(steps);
  const maxSteps = (gl.view && gl.view.limits.steps) || 7;
  const actions = el("div", "goal-actions");
  actions.append(button(ADD_STEP_LABEL, () => {
    if (plan.length >= maxSteps) {
      toast(`A plan can have at most ${maxSteps} steps - keep the big ones and drop the rest.`, "bad");
      return;
    }
    plan.push(newStep(plan, Boolean(gl.view && gl.view.locks)));
    paintGoals();
  }));
  actions.append(button(ACCEPT_LABEL, () => acceptGoal(goal), { live: true }));
  block.append(actions);
  return block;
}

function goalStepRow(goal, step, index) {
  const row = stepRow(step, { hideWords: goal.hidden });
  const line = el("div", "goal-step");
  if (row.locked) line.dataset.state = "locked";
  const label = el("label", "goal-step-label");
  const box = document.createElement("input");
  box.type = "checkbox";
  box.checked = step.done;
  const active = goal.status === "active";
  // A locked step's tick is shown but disabled, with the reason beside it
  // (a stale screen that ticks it anyway gets the PC's 409 sentence).
  box.disabled = !active || row.locked;
  if (active && !row.locked) {
    liveButtons.add(box);
    syncLiveButton(box);
  }
  const why = el("p", "goal-note goal-lock-line");
  why.id = `goal-why-${goal.id}-${index}`;
  const lines = [];
  if (row.reachedLine) lines.push(row.reachedLine);
  if (row.lockLine) lines.push(row.lockLine);
  if (row.goneLine) lines.push(row.goneLine);
  if (row.follows) lines.push(row.follows);
  if (row.label && row.label !== step.step) box.setAttribute("aria-label", row.label);
  if (row.locked) box.setAttribute("aria-describedby", why.id);
  box.addEventListener("change", async () => {
    const want = box.checked;
    box.disabled = true;
    await goalStep(goal, step, index, want);
  });
  label.append(box, el("span", "goal-step-text", step.step));
  line.append(label);
  if (row.locked) {
    // A padlock glyph plus the word - the word is what is said and read.
    const tag = el("span", "row-tag goal-locked-tag");
    const glyph = el("span", "", "\u{1F512} ");
    glyph.setAttribute("aria-hidden", "true");
    tag.append(glyph, GOAL_WORDS.locked);
    line.append(tag);
  }
  if (row.reached) line.append(el("span", "row-tag goal-reached-tag", REACHED_TAG));
  if (step.by) line.append(el("span", "goal-step-by", step.by));
  if (lines.length) {
    why.textContent = lines.join(" ");
    line.append(why);
  }
  return line;
}

function activeGoalBlock(goal, jobs) {
  const block = el("div", "goal-block");
  const head = el("div", "goal-head");
  head.append(el("span", "goal-title", goal.hidden ? "" : goal.text));
  const tag = el("span", "row-tag", statusLabel(goal.status));
  if (goal.status === "active") tag.dataset.state = "running";
  head.append(tag);
  block.append(head);
  const steps = el("div", "goal-steps");
  goal.plan.forEach((s, i) => steps.append(goalStepRow(goal, s, i)));
  block.append(steps);
  if (gl.undo && gl.undo.goalId === goal.id) {
    // Undo of the last tick: one tap, no card. Unticking clears only that
    // step; a later step stays done and then reads "(open again)".
    const u = gl.undo;
    const said = u.name ? goalFill(UNDO_TICKED, { step: u.name }) : "Ticked a step.";
    const row = el("p", "goal-note goal-undo");
    row.append(said, " ", button(UNDO_LABEL, async () => {
      const target = goal.plan.find((x) => u.stepId && x.id === u.stepId) || goal.plan[u.index];
      if (!target) {
        gl.undo = null;
        paintGoals();
        return;
      }
      const idx = goal.plan.indexOf(target);
      await goalStep(goal, target, idx, false, true);
      if (!goal.hidden) announce(goalFill(UNTICKED, { step: target.step }), "polite");
    }, { live: true }));
    block.append(row);
  }
  if (goal.status === "active") {
    const job = checkinJobFor(goal, jobs, checkinJobIds.get(goal.id));
    if (job) checkinJobIds.set(goal.id, job.id);
    for (const line of checkinLines(job, WAITING)) block.append(el("p", "goal-note", line));
    block.append(button(STOP_LABEL, () => stopGoal(goal), { live: true, danger: true }));
  }
  return block;
}

function paintGoals() {
  const box = dom.goalsList;
  if (!box) return;
  const v = gl.view;
  if (!v) {
    const line = el("p", "empty", gl.error ? `Could not read Goals: ${gl.error}` : "Reading…");
    if (gl.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadGoals));
    }
    box.replaceChildren(line);
    return;
  }
  if (!v.available) {
    box.replaceChildren(el("p", "empty", v.why || GOALS_MISSING));
    if (dom.goalsNewForm) dom.goalsNewForm.hidden = true;
    return;
  }
  const full = openCount(v) >= v.limits.goals;
  if (dom.goalsNewForm) dom.goalsNewForm.hidden = full;
  // "Follows a number" needs Projects' benchmarks, read only while a draft
  // is showing and at most once a minute.
  if (v.locks && v.goals.some((g) => g.status === "draft") && IS_TAURI
    && Date.now() - gl.measuresAt > 60000) loadMeasures();
  if (!v.goals.length) {
    box.replaceChildren(el("p", "empty", EMPTY_GOALS));
  } else {
    const jobs = (upL.view && upL.view.jobs) || [];
    box.replaceChildren(...v.goals.map((g) =>
      (g.status === "draft" ? draftGoalBlock(g) : activeGoalBlock(g, jobs))));
  }
  // The rows above already carry no words while the private lists are
  // hidden (Rust blanked them, same as Coming up) - this only adds the
  // "Show" prompt underneath, exactly as paintComingUp does.
  if (v.hidden) box.append(hiddenNode(0, "words"));
  if (full) {
    box.append(el("p", "empty", `${v.limits.goals} goals are already open - stop tracking one before adding another.`));
  }
}

function renderGoals() {
  paintGoals();
  if (IS_TAURI && !gl.loading && Date.now() - gl.at > GOALS_READ_MS) loadGoals();
  // The check-in's own state is read from Coming up (see loadComingUp), and
  // that list is drawn on the Work tab - so keep it fresh while Goals is on
  // screen here on Projects. It repaints only Goals while this view is up;
  // paintComingUp() stays inside Work.
  if (IS_TAURI && !upL.loading && Date.now() - upL.at > SCHEDULE_READ_MS) loadComingUp();
}

if (dom.goalsNewForm) {
  dom.goalsNewForm.addEventListener("submit", (event) => {
    event.preventDefault();
    createGoal();
  });
}
if (dom.goalsNewAdd) {
  liveButtons.add(dom.goalsNewAdd);
  syncLiveButton(dom.goalsNewAdd);
}

/* ==========================================================================
   Quiz me on a text (the owner's "go ahead", 2026-09-30; docs/STUDY-FROM-
   TEXT-DESIGN.md section 11; JARVIS-API.md section 98; quiz.js).

   The pasted text, the questions, the answers and the marks live in this
   window's memory and on the PC's - NEVER in localStorage or anywhere else
   this app writes (not even a draft). No card: the text is the owner's own
   and only the PC's local model sees it. Every change is held on a stale
   link. While the private lists are hidden Rust takes the questions, the
   comments and the source passages out (brain/quiz.rs), and this section
   shows the "Show" prompt instead.
   ========================================================================== */

const qz = { quiz: null, summary: null, shown: null, busy: "", error: "", last: null, crisis: "",
  // Spanish practice (JARVIS-API 102.4): the chosen mode, the PC's own Spanish
  // notice once it has been seen, and whether the PC is too old for Spanish.
  mode: "text", notice: "", textOnly: false, refusal: "",
  // What the owner typed for each answered question, in this window's memory
  // only, until the quiz ends - it fills the Keep sheet's backs for a "Got it"
  // mark. Never a crisis answer, never stored anywhere.
  answers: new Map(),
  // The PC's sentence above a captions quiz that covers only the first part
  // ({id, note}); the YouTube block hands it over (youtube.js).
  ytNote: null,
  // The Keep sheet (decks.js keepRows) while it is open, and the count kept.
  keep: null, kept: null,
  // Cloud grading (QC_*, JARVIS-API 113)
  cloudInfo: null, cloudRequest: null, cloudUnknownSince: null, cloudTimer: null,
  cloudGen: 0, cloudSaid: "",
  // The control that should have the keyboard after the next paint, and the
  // last one that had it (trackFkeys).
  focusNext: "", lastFocus: "" };

function quizReset() {
  qz.quiz = null;
  qz.summary = null;
  qz.shown = null;
  qz.busy = "";
  qz.error = "";
  qz.last = null;
  qz.crisis = "";
  qz.answers = new Map();
  qz.keep = null;
  qz.kept = null;
  qz.ytNote = null;
  if (qz.cloudTimer) clearTimeout(qz.cloudTimer);
  qz.cloudTimer = null;
  qz.cloudRequest = null;
  qz.cloudUnknownSince = null;
  qz.cloudSaid = "";
}

/** "Quiz me on a YouTube video" under the paste box (youtube.js, JARVIS-API 112). */
const youtubeBlock = createYoutubeBlock({
  root: document.getElementById("youtube-block"),
  invoke,
  canAct: () => linkWords(currentLink()).canAct,
  staleLine: STALE_TITLE,
  live: { add: (b) => { liveButtons.add(b); syncLiveButton(b); }, sync: (b) => syncLiveButton(b) },
  listen: IS_TAURI && TAURI.event && TAURI.event.listen ? (name, fn) => TAURI.event.listen(name, fn) : null,
  view: () => state.view,
  covered: () => Boolean(qz.quiz || qz.summary),
  spanish: () => qz.mode === "spanish",
  errorText: (error) => errorText(error),
  hiddenNode: () => hiddenNode(0, "words"),
  announce: (words, mode) => announce(words, mode),
  adopt: (quiz, note) => {
    takeQuiz(quiz);
    qz.summary = null;
    qz.shown = null;
    qz.answers = new Map();
    qz.keep = null;
    qz.kept = null;
    qz.error = "";
    qz.crisis = "";
    qz.ytNote = note ? { id: quiz.id, note } : null;
    paintQuiz();
  },
});

/** "Watch a video together" under it (watch-along.js, JARVIS-API 265). */
const watchBlock = createWatchBlock({
  root: document.getElementById("watch-along-block"),
  invoke,
  canAct: () => linkWords(currentLink()).canAct,
  staleLine: STALE_TITLE,
  listen: IS_TAURI && TAURI.event && TAURI.event.listen ? (name, fn) => TAURI.event.listen(name, fn) : null,
  view: () => state.view,
  covered: () => Boolean(qz.quiz || qz.summary),
  errorText: (error) => errorText(error),
  announce: (words, mode) => announce(words, mode),
  adopt: (quiz) => {
    takeQuiz(quiz);
    Object.assign(qz, { summary: null, shown: null, answers: new Map(), keep: null, kept: null, error: "", crisis: "", ytNote: null });
    paintQuiz();
  },
});

/** The keyboard's place (a `data-fkey`) inside `root`, noted just before a repaint.
 *  A button that greys itself while it works drops the keyboard, so the last
 *  place noted by `trackFkeys` counts when nothing has it. */
function fkeyBefore(root, holder) {
  const a = document.activeElement;
  if (a && root && root.contains(a) && a.dataset && a.dataset.fkey) return a.dataset.fkey;
  return holder && (!a || a === document.body) ? holder.lastFocus || "" : "";
}

/** Remembers which `data-fkey` control inside `root` had the keyboard last, until
 *  the keyboard or a click goes somewhere else. */
function trackFkeys(root, holder) {
  if (!root) return;
  root.addEventListener("focusin", (event) => {
    const key = event.target && event.target.dataset && event.target.dataset.fkey;
    if (key) holder.lastFocus = key;
  });
  document.addEventListener("focusin", (event) => {
    if (!root.contains(event.target)) holder.lastFocus = "";
  });
  document.addEventListener("pointerdown", (event) => {
    if (!root.contains(event.target)) holder.lastFocus = "";
  }, true);
}

/** Puts the keyboard back on the control with that `data-fkey` after a repaint. */
function fkeyAfter(root, key) {
  if (!key || !root) return;
  const a = document.activeElement;
  if (a && a !== document.body && a.isConnected) return;
  for (const n of root.querySelectorAll("[data-fkey]")) {
    if (n.dataset.fkey === key && !n.disabled) {
      n.focus({ preventScroll: true });
      return;
    }
  }
}

/** Takes the PC's quiz as the open one, and remembers its Spanish notice. */
function takeQuiz(quiz) {
  qz.quiz = quiz;
  if (quiz.mode === "spanish" && quiz.notice) qz.notice = quiz.notice;
}

/** Puts words to a refusal or a thrown error; a quiz the PC no longer holds
 *  ends the session here. Returns true when it was a problem. */
function quizProblem(out) {
  if (isRefusal(out)) {
    qz.error = quizErrorWords(out);
    qz.refusal = out.error || "";
    if (out.error === "not_found") {
      qz.quiz = null;
      qz.summary = null;
      qz.shown = null;
      qz.keep = null;
    }
    return true;
  }
  return false;
}

async function quizCall(cmd, args, busyWords) {
  if (!linkWords(currentLink()).canAct) {
    qz.error = STALE_TITLE;
    paintQuiz();
    return null;
  }
  qz.busy = busyWords;
  qz.error = "";
  qz.crisis = "";
  paintQuiz();
  try {
    const out = await invoke(cmd, args);
    qz.busy = "";
    if (quizProblem(out)) {
      paintQuiz();
      return null;
    }
    return out;
  } catch (error) {
    qz.busy = "";
    qz.error = errorText(error);
    paintQuiz();
    return null;
  }
}

/** Switches between Text and Spanish practice: the choices, the box's words
 *  and the count line. Nothing is sent. */
function setQuizMode(mode) {
  qz.mode = mode === "spanish" && !qz.textOnly ? "spanish" : "text";
  const spanish = qz.mode === "spanish";
  if (dom.quizMode) {
    for (const r of dom.quizMode.querySelectorAll("input[type=radio]")) {
      r.checked = r.value === qz.mode;
      if (r.value === "spanish") {
        r.disabled = qz.textOnly;
        r.title = qz.textOnly ? QUIZ_OLD_PC_SPANISH : "";
      }
    }
  }
  if (dom.quizSpanish) dom.quizSpanish.hidden = !spanish;
  if (dom.quizText) {
    dom.quizText.placeholder = spanish ? QUIZ_SPANISH_PLACEHOLDER : "Paste the text here";
    dom.quizText.setAttribute("aria-label", spanish ? QUIZ_SPANISH_PLACEHOLDER : "The text to be quizzed on");
  }
  if (dom.quizIntro) dom.quizIntro.textContent = spanish ? QUIZ_SPANISH_INTRO : QUIZ_INTRO_TEXT;
  paintQuizNotice();
  paintQuizCount();
  youtubeBlock.sync();
  watchBlock.sync();
}

/** The PC's own Spanish notice under the mode chooser, once it has been seen. */
function paintQuizNotice() {
  if (!dom.quizNotice) return;
  const words = qz.mode === "spanish" ? qz.notice : "";
  dom.quizNotice.textContent = words;
  dom.quizNotice.hidden = !words;
}

async function startQuiz() {
  const box = dom.quizText;
  const value = box ? box.value : "";
  const spanish = qz.mode === "spanish";
  let args;
  if (spanish) {
    const made = quizSpanishStartArgs({
      text: value,
      level: dom.quizLevel ? dom.quizLevel.value : "",
      exercise: dom.quizExercise ? dom.quizExercise.value : "",
      topic: dom.quizTopic ? dom.quizTopic.value : "",
    });
    if (made.error) {
      qz.error = made.error;
      paintQuiz();
      return;
    }
    args = made.args;
  } else {
    const c = quizTextCount(value);
    if (!c.ok) {
      qz.error = quizErrorWords({ error: c.n < QUIZ_LIMITS.textMin ? "text_too_short" : "text_too_long" });
      paintQuiz();
      return;
    }
    args = { text: value };
  }
  qz.refusal = "";
  const out = await quizCall("brain_quiz_start", args, spanish ? QUIZ_SPANISH_WRITING : QUIZ_WRITING);
  if (!out) {
    // A PC with Spanish practice never says "too short" to a Spanish start with
    // no text at all (the model writes the sentences): this one is an older PC.
    if (spanish && !args.text && qz.refusal === "text_too_short") {
      qz.textOnly = true;
      qz.error = QUIZ_OLD_PC_SPANISH;
      setQuizMode("text");
      paintQuiz();
    }
    return;
  }
  const quiz = readQuiz(out.quiz);
  if (!quiz) {
    qz.error = "Atlas answered, but not with a quiz this app can read.";
    paintQuiz();
    return;
  }
  if (!quiz.mode) {
    // No `mode` in the reply: an older PC (JARVIS-API 102.4). Text mode only.
    qz.textOnly = true;
    if (spanish) {
      // It ignored the Spanish choices; let go of the quiz it made.
      try { await invoke("brain_quiz_stop", { id: quiz.id }); } catch { /* it times out on the PC */ }
      qz.error = QUIZ_OLD_PC_SPANISH;
      setQuizMode("text");
      paintQuiz();
      return;
    }
    setQuizMode("text");
  }
  takeQuiz(quiz);
  qz.summary = null;
  qz.shown = null;
  qz.answers = new Map();
  qz.keep = null;
  qz.kept = null;
  // The pasted text is not kept here once the questions exist.
  box.value = "";
  if (dom.quizTopic) dom.quizTopic.value = "";
  paintTopicCount();
  paintQuizCount();
  paintQuizNotice();
  paintQuiz();
}

async function checkAnswer(question, box) {
  const c = quizAnswerCount(box.value);
  if (!c.ok) {
    qz.error = quizErrorWords({ error: c.n < 1 || !box.value.trim() ? "answer_empty" : "answer_too_long" });
    paintQuiz();
    return;
  }
  const value = box.value;
  const out = await quizCall("brain_quiz_answer", { id: qz.quiz.id, n: question.n, answer: value }, QUIZ_CHECKING);
  if (!out) return;
  if (quizIsCrisis(out)) {
    // A crisis answer is not marked (JARVIS-API 98.4): show the PC's own help
    // words calmly, keep the question open, and let go of what was typed.
    // (The busy repaint made a new box that carries the typed words over, so
    // that one is emptied too.)
    box.value = "";
    const liveBox = dom.quizRun ? dom.quizRun.querySelector(".quiz-answer") : null;
    if (liveBox) liveBox.value = "";
    qz.answers.delete(question.n);
    qz.crisis = quizReadCrisis(out);
    if (!qz.crisis) qz.error = "Atlas answered, but not with words this app can read.";
    const open = readQuiz(out.quiz);
    if (open) takeQuiz(open);
    qz.shown = null;
    paintQuiz();
    return;
  }
  const quiz = readQuiz(out.quiz);
  if (quiz) {
    takeQuiz(quiz);
    qz.shown = question.n;
    qz.focusNext = "next";
    // Held in memory only, until the quiz ends, for the Keep sheet.
    qz.answers.set(question.n, value);
  }
  paintQuiz();
}

async function finishQuiz() {
  const questions = qz.quiz;
  const out = await quizCall("brain_quiz_finish", { id: qz.quiz.id }, "");
  if (!out) return;
  qz.summary = readSummary(out.summary);
  // The PC has forgotten the quiz by now; the words shown in the summary are
  // the ones this window already held (empty while the lists are hidden).
  qz.last = questions;
  qz.quiz = null;
  qz.shown = null;
  qz.keep = null;
  qz.answers = new Map();
  paintQuiz();
}

async function stopQuiz() {
  const id = qz.quiz && qz.quiz.id;
  if (!id) return;
  const out = await quizCall("brain_quiz_stop", { id }, "");
  if (!out) return;
  quizReset();
  toast("Quiz forgotten.", "ok");
  paintQuiz();
}

/* ── Grade this better (docs/STUDY-FROM-TEXT-DESIGN.md §15, JARVIS-API 113) ── */

async function loadQuizCloudInfo() {
  try {
    const res = await invoke("brain_quiz_cloud_info");
    qz.cloudInfo = qcReadInfo(res);
    paintQuiz();
  } catch (_) {
    qz.cloudInfo = null;
  }
}

async function startQuizCloud() {
  const q = qz.quiz;
  if (!q || qz.busy || q.mode === "spanish") return;
  if (!qz.cloudInfo || !qz.cloudInfo.ready) return;
  qz.busy = QC_SENDING;
  qz.cloudSaid = "";
  qz.error = "";
  paintQuiz();
  try {
    const res = await invoke("brain_quiz_cloud_start", { quizId: q.id });
    if (res && res.ok === false) {
      qz.error = qcOutcome(res, "Refused.").said;
      qz.busy = "";
      paintQuiz();
      return;
    }
    const out = qcOutcome(res, "Not started.");
    if (!out.ok || !out.request) {
      qz.error = out.said;
      qz.busy = "";
      paintQuiz();
      return;
    }
    qz.cloudRequest = out.request;
    qz.busy = "";
    qz.cloudSaid = out.said;
    qz.cloudGen++;
    paintQuiz();
    pollQuizCloud();
  } catch (e) {
    qz.error = errorText(e);
    qz.busy = "";
    paintQuiz();
  }
}

async function cancelQuizCloud() {
  const r = qz.cloudRequest;
  if (!r) return;
  qz.busy = QC_CANCELLING;
  paintQuiz();
  try {
    const res = await invoke("brain_quiz_cloud_cancel", { id: r.id });
    const out = qcOutcome(res, "Not cancelled.");
    if (out.request) {
      qz.cloudRequest = out.request;
      qz.cloudSaid = out.said;
    }
  } catch (e) {
    qz.cloudSaid = errorText(e);
  } finally {
    qz.busy = "";
    paintQuiz();
  }
}

async function pollQuizCloud() {
  if (qz.cloudTimer) {
    clearTimeout(qz.cloudTimer);
    qz.cloudTimer = null;
  }
  const cur = qz.cloudRequest;
  if (!cur || !qcKeepPolling(cur.phase)) return;
  const gen = qz.cloudGen;
  let answer;
  try {
    answer = await invoke("brain_quiz_cloud_get", { id: cur.id });
  } catch (e) {
    if (gen !== qz.cloudGen) return;
    qz.cloudSaid = errorText(e);
    paintQuiz();
    scheduleQuizCloudPoll();
    return;
  }
  if (gen !== qz.cloudGen) return;
  const out = qcOutcome(answer, "Not read.");
  if (!out.ok || !out.request) {
    qz.cloudRequest = null;
    qz.cloudSaid = out.said;
    paintQuiz();
    return;
  }
  const req = out.request;
  qz.cloudRequest = req;
  qz.cloudSaid = out.said;
  if (req.phase === "ready") {
    if (req.quiz) {
      takeQuiz(req.quiz);
    } else {
      try {
        const q = await invoke("brain_quiz_get", { id: cur.quizId });
        if (q && q.quiz) takeQuiz(q.quiz);
      } catch (_) {}
    }
    qz.cloudRequest = null;
    paintQuiz();
    return;
  }
  if (req.phase === "ended") {
    qz.cloudRequest = null;
    paintQuiz();
    return;
  }
  if (qcIsKnown(req.state)) {
    qz.cloudUnknownSince = null;
  } else {
    const now = Date.now();
    qz.cloudUnknownSince = qz.cloudUnknownSince == null ? now : qz.cloudUnknownSince;
    if (qcGiveUpOnUnknown(qz.cloudUnknownSince, now)) {
      qz.cloudRequest = null;
      paintQuiz();
      return;
    }
  }
  paintQuiz();
  scheduleQuizCloudPoll();
}

function scheduleQuizCloudPoll() {
  if (qz.cloudTimer) clearTimeout(qz.cloudTimer);
  qz.cloudTimer = setTimeout(pollQuizCloud, QC_POLL_SECONDS * 1000);
}

/* The Keep sheet (docs/QUIZ-DECKS-DESIGN.md C3): every answered question with
   a tick, its passage and a box for the back. Nothing is sent until "Keep and
   finish"; the PC takes each question's own words and passage from its open
   quiz - this app sends only the number and the back. */

async function openKeep() {
  const q = qz.quiz;
  if (!q || q.hidden || !Decks.canKeep(q)) return;
  qz.error = "";
  qz.crisis = "";
  qz.keep = {
    rows: Decks.keepRows(q, qz.answers),
    choice: "",
    newName: Decks.defaultDeckName(q.title),
    decks: null,
    why: "",
    error: "",
    nameProblem: false,
    loading: true,
    busy: false,
  };
  qz.focusNext = qz.keep.rows[0] ? `tick:${qz.keep.rows[0].n}` : "keep-cancel";
  paintQuiz();
  await loadKeepDecks();
}

/** Reads the decks the sheet can keep into. */
async function loadKeepDecks() {
  const k = qz.keep;
  if (!k) return;
  k.loading = true;
  k.why = "";
  try {
    const out = await invoke("brain_decks");
    const view = Decks.readDecks(out);
    if (!view) {
      k.decks = null;
      k.why = isRefusal(out) ? Decks.refusalWords(out) : Decks.MISSING;
    } else {
      k.decks = view;
      k.why = view.available ? "" : (view.why || Decks.MISSING);
      if (!view.decks.some((d) => d.id === k.choice)) k.choice = "";
    }
  } catch (error) {
    k.decks = null;
    k.why = errorText(error);
  }
  k.loading = false;
  if (qz.keep === k) paintQuiz();
}

async function keepAndFinish() {
  const k = qz.keep;
  const questions = qz.quiz;
  if (!k || !questions) return;
  const made = Decks.keepPayload(k.rows, k.choice, k.newName);
  if (made.error) {
    k.error = made.error;
    k.nameProblem = Boolean(made.nameProblem);
    paintQuiz();
    return;
  }
  if (!linkWords(currentLink()).canAct) {
    k.error = STALE_TITLE;
    paintQuiz();
    return;
  }
  k.error = "";
  k.nameProblem = false;
  k.busy = true;
  qz.error = "";
  qz.crisis = "";
  paintQuiz();
  let out;
  try {
    out = await invoke("brain_quiz_finish", { id: questions.id, keep: made.keep });
  } catch (error) {
    k.busy = false;
    k.error = errorText(error);
    paintQuiz();
    return;
  }
  k.busy = false;
  if (quizIsCrisis(out)) {
    // Nothing was kept and the quiz is still open (JARVIS-API 102.1): the PC's
    // own words, shown calmly, and the sheet stays as it was.
    qz.crisis = quizReadCrisis(out);
    const open = readQuiz(out.quiz);
    if (open) takeQuiz(open);
    paintQuiz();
    return;
  }
  if (isRefusal(out)) {
    if (out.error === "not_found") {
      qz.error = quizErrorWords(out);
      qz.quiz = null;
      qz.keep = null;
      qz.shown = null;
      paintQuiz();
      return;
    }
    k.error = Decks.refusalWords(out);
    k.nameProblem = out.error === "bad_deck_name";
    if (out.error === "deck_not_found") {
      k.choice = "";
      paintQuiz();
      await loadKeepDecks();
      return;
    }
    paintQuiz();
    return;
  }
  qz.summary = readSummary(out.summary);
  qz.kept = Number.isInteger(out.kept) && out.kept >= 0 ? out.kept : 0;
  qz.last = questions;
  qz.quiz = null;
  qz.shown = null;
  qz.keep = null;
  qz.answers = new Map();
  qz.focusNext = "close";
  paintQuiz();
  // The deck list has new cards in it.
  dk.at = 0;
  if (state.view === "work") loadDecks();
}

function keepSheet(q) {
  const k = qz.keep;
  const box = el("div", "goal-block");
  box.append(el("h3", "subhead", Decks.KEEP_BUTTON));
  box.append(el("p", "note", Decks.KEEP_INTRO));
  if (ytFromCaptions(qz.quiz)) box.append(el("p", "note", Decks.KEEP_VIDEO_NOTE));
  // The backend's check for a crisis phrase reads English only: say so where the
  // owner types the words that will be kept (the quiz's own notice, word for word).
  if (q.mode === "spanish" && q.notice) box.append(el("p", "note", q.notice));
  if (k.loading) box.append(el("p", "note", Decks.LOADING));
  if (k.why) box.append(el("p", "empty failed", k.why));
  k.rows.forEach((r, i) => {
    const row = el("div", "keep-row");
    const label = el("label", "keep-tick");
    const tick = document.createElement("input");
    tick.type = "checkbox";
    tick.checked = r.tick;
    tick.dataset.fkey = `tick:${r.n}`;
    tick.addEventListener("change", () => { k.rows[i].tick = tick.checked; });
    label.append(tick, el("span", "", r.prompt));
    row.append(label);
    if (r.passage) {
      row.append(el("p", "goal-note", quizMarkLines(null, q).passageHeading));
      row.append(el("p", "quiz-passage", r.passage));
    }
    const back = document.createElement("textarea");
    back.className = "field keep-back";
    back.rows = 3;
    back.maxLength = Decks.LIMITS.back;
    back.spellcheck = true;
    back.placeholder = Decks.KEEP_BACK_PLACEHOLDER;
    back.setAttribute("aria-label", `${Decks.KEEP_BACK_PLACEHOLDER}: question ${r.n}`);
    back.dataset.fkey = `back:${r.n}`;
    back.value = r.back;
    const count = el("p", "note", Decks.backCount(r.back).note);
    back.addEventListener("input", () => {
      k.rows[i].back = back.value;
      count.textContent = Decks.backCount(back.value).note;
    });
    row.append(back, count);
    box.append(row);
  });
  // Where the questions go: an existing deck, or a new one.
  const where = el("div", "quiz-spanish-row");
  const choose = document.createElement("select");
  choose.className = "field";
  choose.id = "keep-deck";
  choose.dataset.fkey = "deck";
  choose.append(new Option(Decks.NEW_DECK, ""));
  for (const d of (k.decks && k.decks.decks) || []) choose.append(new Option(d.name || Decks.HIDDEN_NAME, d.id));
  choose.value = k.choice;
  choose.addEventListener("change", () => {
    k.choice = choose.value;
    paintQuiz();
  });
  const chooseLabel = el("label", "quiz-lab", Decks.CHOOSE_DECK);
  chooseLabel.htmlFor = "keep-deck";
  where.append(chooseLabel, choose);
  if (!k.choice) {
    const name = document.createElement("input");
    name.type = "text";
    name.className = "field";
    name.maxLength = Decks.LIMITS.name;
    name.id = "keep-name";
    name.dataset.fkey = "name";
    name.setAttribute("aria-label", Decks.DECK_NAME);
    name.placeholder = Decks.DECK_NAME;
    name.value = k.newName;
    if (k.nameProblem) name.setAttribute("aria-invalid", "true");
    name.addEventListener("input", () => { k.newName = name.value; });
    where.append(name);
  }
  box.append(where);
  if (k.error) {
    const err = el("p", "empty failed", k.error);
    err.setAttribute("role", "alert");
    box.append(err);
  }
  const actions = el("div", "goal-actions");
  const go = button(Decks.KEEP_FINISH, keepAndFinish, { live: true });
  go.dataset.fkey = "keep-go";
  if (k.busy || k.loading || Boolean(k.why) || !k.rows.length) {
    go.dataset.busy = "true";
    go.disabled = true;
  }
  const cancel = button(Decks.KEEP_CANCEL, () => {
    qz.keep = null;
    qz.focusNext = "keep";
    paintQuiz();
  });
  cancel.dataset.fkey = "keep-cancel";
  actions.append(go, cancel);
  box.append(actions);
  return box;
}

function markBlock(mark, quiz) {
  const lines = quizMarkLines(mark, quiz);
  const box = el("div", "quiz-mark");
  const head = el("div", "goal-head");
  head.append(el("span", "goal-title", quizLevelLabel(mark.level)));
  if (lines.cloudLabel) head.append(el("span", "row-tag", lines.cloudLabel));
  if (lines.showGuess) head.append(el("span", "row-tag", QUIZ_GUESS));
  box.append(head);
  if (mark.comment) box.append(el("p", "", mark.comment));
  if (lines.answerLine) box.append(el("p", "quiz-prompt", lines.answerLine));
  if (lines.answerLine && lines.keyLabel) box.append(el("p", "goal-note", lines.keyLabel));
  if (mark.passage) {
    box.append(el("p", "goal-note", lines.passageHeading));
    box.append(el("p", "quiz-passage", mark.passage));
  }
  return box;
}

function paintQuizCount() {
  if (!dom.quizTextCount || !dom.quizText) return;
  const value = dom.quizText.value;
  // Spanish practice takes no text at all: the model writes the sentences.
  dom.quizTextCount.textContent = qz.mode === "spanish" && !value.trim()
    ? `0 / ${QUIZ_LIMITS.textMax.toLocaleString("en-US")} characters`
    : quizTextCount(value).note;
}

function paintTopicCount() {
  if (dom.quizTopicCount && dom.quizTopic) dom.quizTopicCount.textContent = quizTopicCount(dom.quizTopic.value).note;
}

/** The row of Spanish letters under an answer box: each inserts at the cursor. */
function accentRow(answer, count) {
  const row = el("div", "quiz-accents");
  row.setAttribute("role", "group");
  row.setAttribute("aria-label", QUIZ_ACCENT_ROW);
  for (const ch of QUIZ_ACCENTS) {
    const b = el("button", "btn small", ch);
    b.type = "button";
    b.setAttribute("aria-label", `Insert ${ch}`);
    b.dataset.fkey = `accent:${ch}`;
    // A mouse press must not take the cursor out of the answer box.
    b.addEventListener("mousedown", (event) => event.preventDefault());
    b.addEventListener("click", () => {
      const at = quizInsertAtCursor(answer.value, answer.selectionStart, answer.selectionEnd, ch, QUIZ_LIMITS.answerMax);
      answer.value = at.value;
      answer.focus();
      answer.setSelectionRange(at.caret, at.caret);
      count.textContent = quizAnswerCount(answer.value).note;
    });
    row.append(b);
  }
  return row;
}

function paintQuiz() {
  const run = dom.quizRun;
  if (!run) return;
  const focusKey = qz.focusNext || fkeyBefore(run, qz);
  qz.focusNext = "";
  // A repaint from elsewhere (the tab shown again, a link change) must not
  // wipe an answer being typed: carry it over to the same question. It stays
  // in this window's memory only.
  const typing = run.querySelector(".quiz-answer");
  const typed = typing ? { n: typing.dataset.n, value: typing.value } : null;
  if (dom.quizStartForm) dom.quizStartForm.hidden = Boolean(qz.quiz || qz.summary);
  // A quiz made from a video's captions has its own outside-text line.
  if (dom.quizOutside) dom.quizOutside.textContent = ytFromCaptions(qz.quiz) ? YT_OUTSIDE : QUIZ_OUTSIDE_LINE;
  const parts = [];
  if (qz.busy) parts.push(el("p", "note", qz.busy));
  if (qz.error) parts.push(el("p", "empty failed", qz.error));
  if (qz.crisis) {
    // The PC's help words, shown calmly in place of a mark: no colour, no
    // mark label, no "Atlas's guess". Text only; kept until the next action.
    const calm = el("div", "quiz-crisis");
    calm.setAttribute("role", "status");
    for (const para of quizCrisisParagraphs(qz.crisis)) {
      const p = el("p", "");
      for (const run of para) {
        if (run.bold) p.append(el("strong", "", run.text));
        else p.append(document.createTextNode(run.text));
      }
      calm.append(p);
    }
    parts.push(calm);
  }
  const q = qz.quiz;
  if (qz.summary) {
    const s = qz.summary;
    const block = el("div", "goal-block");
    block.append(el("h3", "subhead", QUIZ_AGAIN_HEADING));
    block.append(el("p", "note", quizCountsLine(s)));
    if (qz.kept !== null) block.append(el("p", "note", Decks.keptLine(qz.kept)));
    if (s.again.length) {
      const list = el("div", "quiz-again");
      for (const n of s.again) list.append(el("p", "", quizAgainLine(n, qz.last)));
      block.append(list);
    } else {
      block.append(el("p", "empty", QUIZ_AGAIN_EMPTY));
    }
    const close = button(QUIZ_CLOSE, () => {
      quizReset();
      paintQuiz();
    });
    close.dataset.fkey = "close";
    block.append(close);
    parts.push(block);
  } else if (q && qz.keep && !q.hidden) {
    parts.push(keepSheet(q));
  } else if (q) {
    const block = el("div", "goal-block");
    if (ytFromCaptions(q)) {
      block.append(el("p", "goal-note", YT_LABEL));
      if (qz.ytNote && qz.ytNote.id === q.id) block.append(el("p", "goal-note", qz.ytNote.note));
    }
    if (!q.hidden) block.append(el("p", "goal-note", quizProgressLine(q)));
    if (q.mode === "spanish" && q.level) block.append(el("p", "goal-note", quizLevelLine(q.level)));
    if (q.hidden) {
      block.append(hiddenNode(0, "words"));
    } else {
      const shown = qz.shown != null ? q.questions.find((x) => x.n === qz.shown) : null;
      const next = quizNextQuestion(q);
      if (shown && shown.mark) {
        block.append(el("p", "quiz-prompt", shown.prompt));
        block.append(markBlock(shown.mark, q));
        const more = quizNextQuestion(q);
        const actions = el("div", "goal-actions");
        if (more) {
          const nextButton = button(QUIZ_NEXT, () => {
            qz.shown = null;
            qz.focusNext = "answer";
            paintQuiz();
          });
          nextButton.dataset.fkey = "next";
          actions.append(nextButton);
        }
        block.append(actions);
      } else if (next) {
        block.append(el("span", "row-tag", QUIZ_KIND_LABELS[next.kind]));
        block.append(el("p", "quiz-prompt", next.prompt));
        // Under the answer box too: the PC's own words about Spanish crisis phrases.
        if (q.mode === "spanish" && q.notice) block.append(el("p", "note", q.notice));
        const answer = document.createElement("textarea");
        answer.className = "field quiz-answer";
        answer.rows = 4;
        answer.maxLength = QUIZ_LIMITS.answerMax;
        answer.spellcheck = q.mode !== "spanish";
        if (q.mode === "spanish") answer.lang = "es";
        answer.placeholder = QUIZ_ANSWER_PLACEHOLDER;
        answer.setAttribute("aria-label", `Your answer to question ${next.n}`);
        answer.dataset.n = String(next.n);
        answer.dataset.fkey = "answer";
        if (typed && typed.n === answer.dataset.n) answer.value = typed.value;
        const count = el("p", "note", quizAnswerCount(answer.value).note);
        answer.addEventListener("input", () => {
          count.textContent = quizAnswerCount(answer.value).note;
        });
        block.append(answer, count);
        if (q.mode === "spanish") block.append(accentRow(answer, count));
        const actions = el("div", "goal-actions");
        actions.append(button(QUIZ_ANSWER_LABEL, () => checkAnswer(next, answer), { live: true }));
        block.append(actions);
      } else {
        block.append(el("p", "note", quizProgressLine(q)));
      }
    }
    const foot = el("div", "goal-actions");
    // Finish and Stop reveal nothing (numbers only), so both stay while hidden.
    foot.append(button(QUIZ_FINISH, finishQuiz, { live: true }));
    // Cloud "Grade this better" button (docs/STUDY-FROM-TEXT-DESIGN.md §15)
    // Shown once at least one question is answered and the quiz is a text quiz. Beside Finish.
    if (q.mode !== "spanish" && q.questions.some((x) => x.mark) && qz.cloudInfo && qz.cloudInfo.available) {
      const isWaiting = qz.cloudRequest && qz.cloudRequest.phase === "waiting";
      const isWorking = qz.cloudRequest && qz.cloudRequest.phase === "working";
      if (isWaiting) {
        const cancelBtn = button(QC_CANCEL, cancelQuizCloud, { danger: true });
        cancelBtn.dataset.fkey = "qc-cancel";
        foot.append(cancelBtn);
      } else if (!isWorking) {
        const canGrade = qz.cloudInfo.ready;
        const gradeBtn = button(QC_BUTTON, startQuizCloud, { live: true });
        gradeBtn.dataset.fkey = "qc-grade";
        if (!canGrade) {
          gradeBtn.disabled = true;
          gradeBtn.title = QC_INTRO;
        }
        foot.append(gradeBtn);
      }
    }
    // Keep lists the owner's words, so it is never offered while they are hidden,
    // and of outside text only a video's captions can be kept (the owner, 2026-12-23).
    if (Decks.canKeep(q)) {
      const keep = button(Decks.KEEP_BUTTON, openKeep);
      keep.dataset.fkey = "keep";
      if (q.hidden || !q.questions.some((x) => x.mark)) keep.disabled = true;
      if (q.hidden) keep.title = Decks.KEEP_HIDDEN;
      foot.append(keep);
    }
    foot.append(button(QUIZ_STOP, stopQuiz, { live: true, danger: true }));
    block.append(foot);
    if (qz.cloudSaid) {
      block.append(el("p", "note", qz.cloudSaid));
    }
    if (q.mode !== "spanish" && q.questions.some((x) => x.mark) && qz.cloudInfo && qz.cloudInfo.available) {
      block.append(el("p", "note", QC_LEAVES));
    }
    if (q.hidden && Decks.canKeep(q)) block.append(el("p", "note", Decks.KEEP_HIDDEN));
    parts.push(block);
  }
  run.replaceChildren(...parts);
  fkeyAfter(run, focusKey);
  youtubeBlock.sync();
  watchBlock.sync();
}

/** A hidden quiz read again after Show (or a setting change): Rust decides
 *  whether the words come back. Nothing is asked of the PC when no quiz is
 *  open. */
async function rereadQuiz() {
  if (!IS_TAURI || !qz.quiz) return;
  try {
    const out = await invoke("brain_quiz_get", { id: qz.quiz.id });
    if (quizProblem(out)) {
      paintQuiz();
      return;
    }
    const quiz = readQuiz(out.quiz);
    if (quiz) {
      takeQuiz(quiz);
      // The Keep sheet lists the owner's words: closed while they are hidden.
      if (quiz.hidden) qz.keep = null;
    }
  } catch (error) {
    qz.error = errorText(error);
  }
  paintQuiz();
}

let quizFormReady = false;

/** The Spanish choices' options, filled once, from the shared lists. */
function readyQuizForm() {
  if (quizFormReady) return;
  quizFormReady = true;
  if (dom.quizLevel) {
    for (const id of QUIZ_LEVEL_IDS) dom.quizLevel.append(new Option(id, id));
    dom.quizLevel.value = QUIZ_DEFAULT_LEVEL;
  }
  if (dom.quizExercise) {
    for (const e of QUIZ_EXERCISES) dom.quizExercise.append(new Option(e.label, e.id));
    dom.quizExercise.value = QUIZ_DEFAULT_EXERCISE;
  }
}

function renderQuiz() {
  readyQuizForm();
  setQuizMode(qz.mode);
  paintTopicCount();
  paintQuiz();
  youtubeBlock.enter();
  watchBlock.enter();
  loadQuizCloudInfo();
}

if (dom.quizMode) {
  dom.quizMode.addEventListener("change", (event) => {
    const t = event.target;
    if (t && t.name === "quiz-mode") setQuizMode(t.value);
  });
}
if (dom.quizTopic) dom.quizTopic.addEventListener("input", paintTopicCount);
if (dom.quizStartForm) {
  dom.quizStartForm.addEventListener("submit", (event) => {
    event.preventDefault();
    startQuiz();
  });
}
if (dom.quizText) dom.quizText.addEventListener("input", paintQuizCount);
if (dom.quizStart) {
  liveButtons.add(dom.quizStart);
  syncLiveButton(dom.quizStart);
}

/* ==========================================================================
   My study decks (the owner's decision of 2026-09-30; docs/QUIZ-DECKS-DESIGN.md,
   Slice contract C3-C6; JARVIS-API.md section 102; decks.js).

   Questions kept from a quiz, asked again on a schedule the PC works out.
   Read and changed through their own commands (brain/decks.rs), not
   brain_read. No card anywhere: the owner's own tap saves the owner's own
   words, sealed on the PC. Every change is held on a stale link. While the
   private lists are hidden Rust takes the names and every card's words out
   and does not fetch a review card at all; this section shows the counts and
   the line, and the "Show" prompt.

   Nothing is stored in this window: no name, no card, no typed answer - not
   in localStorage, not as a draft.
   ========================================================================== */

const dk = {
  view: null, error: "", loading: false, again: false, at: 0,
  // The deck whose cards are open, and the cards read for it.
  opening: "", cards: null, cardsError: "", cardsLoading: false,
  // What is being renamed / edited / confirmed / added (ids only, no words).
  renaming: "", editing: "", confirm: "", adding: false,
  // The review session: null when not reviewing.
  review: null,
  // The control that should have the keyboard after the next paint, and the
  // last one that had it (trackFkeys).
  focusNext: "", lastFocus: "",
};
const DECKS_READ_MS = 20000;

async function loadDecks() {
  if (!IS_TAURI) return;
  if (dk.loading) {
    dk.again = true;
    return;
  }
  dk.loading = true;
  try {
    const out = await invoke("brain_decks");
    const view = Decks.readDecks(out);
    if (view) {
      dk.view = view;
      dk.error = "";
    } else {
      dk.error = isRefusal(out) ? Decks.refusalWords(out) : Decks.MISSING;
    }
  } catch (error) {
    dk.error = errorText(error);
  } finally {
    dk.loading = false;
    dk.at = Date.now();
  }
  if (dk.again) {
    dk.again = false;
    await loadDecks();
    return;
  }
  // Hidden lists end a review and close the cards: nothing of them stays drawn.
  if (dk.view && dk.view.hidden) {
    dk.review = null;
    dk.cards = null;
    dk.opening = "";
    dk.renaming = "";
    dk.editing = "";
  }
  if (dk.opening && !dk.cardsLoading) await loadDeckCards(dk.opening, false);
  if (state.view === "work") paintDecks();
}

async function loadDeckCards(id, repaint = true) {
  dk.cardsLoading = true;
  dk.cardsError = "";
  try {
    const out = await invoke("brain_decks_cards", { id });
    const cards = Decks.readCards(out);
    if (cards) {
      dk.cards = cards;
    } else {
      dk.cards = null;
      dk.cardsError = isRefusal(out) ? Decks.refusalWords(out) : Decks.MISSING;
      if (isRefusal(out) && out.error === "deck_not_found") dk.opening = "";
    }
  } catch (error) {
    dk.cards = null;
    dk.cardsError = errorText(error);
  }
  dk.cardsLoading = false;
  if (repaint && state.view === "work") paintDecks();
}

/** One change to a deck or card. Refused on a stale link; the PC's own words
 *  for a refusal. Returns the answer, or null. */
async function decksCall(cmd, args) {
  if (!linkWords(currentLink()).canAct) {
    dk.error = STALE_TITLE;
    paintDecks();
    return null;
  }
  try {
    const out = await invoke(cmd, args);
    if (isRefusal(out)) {
      dk.error = Decks.refusalWords(out);
      if (out.error === "deck_not_found" || out.error === "card_not_found") {
        dk.opening = out.error === "deck_not_found" ? "" : dk.opening;
        dk.at = 0;
        loadDecks();
      }
      paintDecks();
      return null;
    }
    dk.error = "";
    return out;
  } catch (error) {
    dk.error = errorText(error);
    paintDecks();
    return null;
  }
}

async function deckAct(id, action, name) {
  const out = await decksCall("brain_decks_act", name === undefined ? { id, action } : { id, action, name });
  if (!out) return false;
  if (action === "delete" && dk.opening === id) {
    dk.opening = "";
    dk.cards = null;
  }
  dk.renaming = "";
  dk.confirm = "";
  await loadDecks();
  return true;
}

async function cardAct(id, cid, action, front, back) {
  const args = { id, cid, action };
  if (action === "edit") {
    args.front = front;
    args.back = back;
  }
  const out = await decksCall("brain_decks_card_act", args);
  if (!out) return false;
  dk.editing = "";
  dk.confirm = "";
  await loadDeckCards(id, false);
  dk.at = 0;
  await loadDecks();
  return true;
}

async function addDeck(name) {
  const out = await decksCall("brain_decks_create", { name });
  if (!out) return false;
  dk.adding = false;
  dk.at = 0;
  await loadDecks();
  return true;
}

async function setNewPerDay(value, input) {
  const n = Number(value);
  const max = (dk.view && dk.view.limits.newPerDay) || Decks.LIMITS.newPerDay;
  if (!Number.isInteger(n) || n < 0 || n > max) {
    dk.error = `New cards a day is a whole number from 0 to ${max}.`;
    if (dk.view) input.value = String(dk.view.newPerDay);
    paintDecks();
    return;
  }
  const out = await decksCall("brain_decks_settings", { newPerDay: n });
  if (!out) {
    if (dk.view) input.value = String(dk.view.newPerDay);
    return;
  }
  dk.at = 0;
  await loadDecks();
}

/* ── The review session ────────────────────────────────────────────────── */

async function startReview(deck) {
  dk.review = { deck: deck || "", data: null, reveal: null, typed: "", error: "", busy: false, comes: "" };
  paintDecks();
  await fetchReview();
}

/** Ends the session and goes back to the deck list, read again. */
function leaveReview() {
  dk.review = null;
  dk.at = 0;
  paintDecks();
  loadDecks();
}

/** Takes the PC's review answer into the session. */
function takeReview(out, comes) {
  const r = dk.review;
  if (!r) return;
  if (Decks.isHiddenReview(out)) {
    r.error = Decks.REVIEW_HIDDEN;
    r.data = null;
    r.reveal = null;
    return;
  }
  if (isRefusal(out)) {
    r.error = Decks.refusalWords(out);
    return;
  }
  const data = Decks.readReview(out);
  if (!data) {
    r.error = Decks.MISSING;
    return;
  }
  r.error = "";
  r.data = data;
  r.reveal = null;
  r.typed = "";
  r.comes = comes || "";
  dk.focusNext = data.state === "card" ? "typed" : "screen-title";
}

async function fetchReview() {
  const r = dk.review;
  if (!r) return;
  r.busy = true;
  try {
    const out = await invoke("brain_review", { deck: r.deck || null });
    takeReview(out);
  } catch (error) {
    r.error = errorText(error);
  }
  r.busy = false;
  if (r.data && r.data.state === "no_decks") {
    leaveReview();
    return;
  }
  paintDecks();
  if (r.data && r.data.state !== "card") {
    // Empty / enough / paused: the next-ready day comes from the deck list.
    dk.at = 0;
    loadDecks();
  }
}

/** Show the answer. `withAnswer` is the "Mark my answer" tap (slice 22B): the
 *  typed words go to the PC's deterministic grader in the same reveal reply,
 *  and nothing is sent when the box is empty - "Show answer" never sends them. */
async function revealCard(withAnswer = false) {
  const r = dk.review;
  if (!r || !r.data || !r.data.card || r.busy) return;
  if (!linkWords(currentLink()).canAct) {
    r.error = STALE_TITLE;
    paintDecks();
    return;
  }
  r.busy = true;
  try {
    const args = { card: r.data.card.id };
    const typed = withAnswer ? r.typed.trim() : "";
    if (typed) args.answer = typed;
    const out = await invoke("brain_review_reveal", args);
    if (Decks.isHiddenReview(out)) {
      r.error = Decks.REVIEW_HIDDEN;
    } else if (isRefusal(out)) {
      r.error = Decks.refusalWords(out);
      if (out.error === "card_not_found") {
        r.busy = false;
        await fetchReview();
        return;
      }
    } else {
      const back = Decks.readReveal(out);
      if (back) {
        r.reveal = back;
        dk.focusNext = "answer-heading";
        r.error = "";
        // What was typed was only for the PC's grader: dropped either way, and
        // "Show answer" never sends it at all.
        r.typed = "";
      } else {
        r.error = Decks.MISSING;
      }
    }
  } catch (error) {
    r.error = errorText(error);
  }
  r.busy = false;
  paintDecks();
}

async function rateCard(rating) {
  const r = dk.review;
  if (!r || !r.data || !r.data.card || !r.reveal) return;
  // One rating at a time: a second tap while the first is on its way would
  // rate the next card from the first card's answer.
  if (r.busy) return;
  if (!linkWords(currentLink()).canAct) {
    r.error = STALE_TITLE;
    paintDecks();
    return;
  }
  r.busy = true;
  try {
    const out = await invoke("brain_review_rate", { card: r.data.card.id, rating, deck: r.deck || "" });
    if (isRefusal(out) && (out.error === "card_not_found" || out.error === "not_revealed")) {
      // The card is gone or no longer up, or the PC no longer remembers that its
      // back was shown (it restarted): drop the reveal and ask for the card
      // again, so the owner can show the answer and rate it.
      r.busy = false;
      r.reveal = null;
      await fetchReview();
      return;
    }
    const before = r.error;
    const read = Decks.readReview(out);
    takeReview(out, read && read.comesBack ? `Comes back on ${Decks.formatDay(read.comesBack)}` : "");
    if (!r.error && before) r.error = "";
  } catch (error) {
    r.error = errorText(error);
  }
  r.busy = false;
  if (r.data && r.data.state === "no_decks") {
    leaveReview();
    return;
  }
  paintDecks();
  if (r.data && r.data.state !== "card") {
    dk.at = 0;
    loadDecks();
  }
}

async function moreCards() {
  const r = dk.review;
  if (!r || r.busy) return;
  if (!linkWords(currentLink()).canAct) {
    r.error = STALE_TITLE;
    paintDecks();
    return;
  }
  r.busy = true;
  try {
    const out = await invoke("brain_review_more", { deck: r.deck || null });
    takeReview(out);
  } catch (error) {
    r.error = errorText(error);
  }
  r.busy = false;
  if (r.data && r.data.state === "no_decks") {
    leaveReview();
    return;
  }
  paintDecks();
}

function paintReview(box) {
  const r = dk.review;
  const view = dk.view;
  const top = el("div", "goal-block");
  if (r.error) {
    const err = el("p", "empty failed", r.error);
    err.setAttribute("role", "alert");
    top.append(err);
  }
  if (r.comes) top.append(el("p", "note", r.comes));
  const data = r.data;
  if (!data) {
    if (r.busy) top.append(el("p", "note", Decks.LOADING));
    const stop = button(Decks.STOP, leaveReview);
    stop.dataset.fkey = "review-stop";
    top.append(stop);
    box.append(top);
    return;
  }
  const screen = Decks.reviewScreen(data, view ? view.nextReadyDay : null);
  if (screen.kind === "card" && data.card) {
    const card = data.card;
    const head = el("div", "goal-head");
    if (QUIZ_KIND_LABELS[card.kind]) head.append(el("span", "row-tag", QUIZ_KIND_LABELS[card.kind]));
    const level = Decks.cardLevelLine(card.level);
    if (level) head.append(el("span", "goal-note", level));
    top.append(head);
    top.append(el("p", "review-front", card.front));
    if (!r.reveal) {
      const typed = document.createElement("textarea");
      typed.className = "field review-typed";
      typed.rows = 3;
      typed.maxLength = Decks.LIMITS.back;
      typed.placeholder = Decks.TYPED_PLACEHOLDER;
      typed.setAttribute("aria-label", Decks.TYPED_PLACEHOLDER);
      typed.dataset.fkey = "typed";
      // Kept only so a repaint does not wipe it. Sent ONLY by "Mark my answer"
      // (slice 22B, wired on the desktop 2026-10-21) and dropped on reveal.
      typed.value = r.typed;
      top.append(typed);
      const actions = el("div", "goal-actions");
      const show = button(Decks.SHOW_ANSWER, () => revealCard(false), { live: true });
      show.dataset.fkey = "show";
      actions.append(show);
      const mark = labelled(button(Decks.MARK_ANSWER, () => revealCard(true), { live: true }),
        Decks.MARK_ANSWER);
      mark.dataset.fkey = "mark-answer";
      mark.disabled = !r.typed.trim();
      typed.addEventListener("input", () => {
        r.typed = typed.value;
        mark.disabled = !r.typed.trim();
      });
      actions.append(mark);
      top.append(actions);
    } else {
      const back = el("div", "review-back");
      const heading = el("h3", "subhead", Decks.BACK_HEADING);
      heading.tabIndex = -1;
      heading.dataset.fkey = "answer-heading";
      back.append(heading);
      // The PC's own mark of the typed answer, word for word (the same sentence
      // the phone shows; one source, the deterministic grader).
      if (r.reveal.grade && r.reveal.grade.words) {
        back.append(el("p", "review-grade", r.reveal.grade.words));
      }
      back.append(el("p", "", r.reveal.answer || Decks.NO_CARD_ANSWER));
      if (r.reveal.passage) {
        back.append(el("p", "goal-note", Decks.backPassageHeading(r.reveal)));
        back.append(el("p", "quiz-passage", r.reveal.passage));
      }
      if (r.reveal.keyLabel) back.append(el("p", "goal-note", r.reveal.keyLabel));
      if (r.reveal.sourceLabel) back.append(el("p", "goal-note", r.reveal.sourceLabel));
      top.append(back);
      const ratings = el("div", "review-ratings");
      ratings.setAttribute("role", "group");
      ratings.setAttribute("aria-label", Decks.RATING_GROUP);
      for (const rating of Decks.RATINGS) {
        const b = button(rating.label, () => rateCard(rating.id), { live: true });
        b.dataset.fkey = `rate:${rating.id}`;
        b.dataset.rating = rating.id;
        ratings.append(b);
      }
      top.append(ratings);
    }
    const stop = button(Decks.STOP, leaveReview);
    stop.dataset.fkey = "review-stop";
    const foot = el("div", "goal-actions");
    foot.append(stop);
    top.append(foot);
  } else {
    if (screen.title) {
      const title = el("h3", "subhead", screen.title);
      title.tabIndex = -1;
      title.dataset.fkey = "screen-title";
      top.append(title);
    }
    if (screen.note) top.append(el("p", "note", screen.note));
    const actions = el("div", "goal-actions");
    if (screen.actions.includes("more")) {
      const more = button(Decks.MORE, moreCards, { live: true });
      more.dataset.fkey = "more";
      actions.append(more);
    }
    const stop = button(Decks.STOP, leaveReview);
    stop.dataset.fkey = "review-stop";
    actions.append(stop);
    top.append(actions);
  }
  box.append(top);
}

/* ── The deck list ─────────────────────────────────────────────────────── */

function labelled(b, words, name) {
  // The visible words stay in the name; the deck is added for a screen reader.
  b.setAttribute("aria-label", name ? `${words}: ${name}` : words);
  return b;
}

function deckRow(deck, view) {
  const hidden = view.hidden;
  const item = el("div", "deck-row");
  const head = el("div", "goal-head");
  head.append(el("span", "deck-name", hidden ? Decks.HIDDEN_NAME : deck.name));
  if (deck.paused) head.append(el("span", "row-tag", Decks.PAUSED_TAG));
  item.append(head);
  item.append(el("p", "note", Decks.deckMeta(deck)));
  const name = hidden ? "" : deck.name;
  if (dk.renaming === deck.id && !hidden) {
    item.append(nameForm(deck.name, (value) => deckAct(deck.id, "rename", value), () => {
      dk.renaming = "";
      paintDecks();
    }, `rename:${deck.id}`));
    return item;
  }
  const actions = el("div", "goal-actions");
  if (!hidden) {
    const review = labelled(button(Decks.REVIEW, () => startReview(deck.id)), Decks.REVIEW, name);
    review.dataset.fkey = `review:${deck.id}`;
    if (!Decks.canReview(view, deck)) review.disabled = true;
    actions.append(review);
  }
  const pause = labelled(
    button(deck.paused ? Decks.RESUME : Decks.PAUSE, () => deckAct(deck.id, deck.paused ? "resume" : "pause"), { live: true }),
    deck.paused ? Decks.RESUME : Decks.PAUSE, name);
  pause.dataset.fkey = `pause:${deck.id}`;
  actions.append(pause);
  if (!hidden) {
    const cards = labelled(button(Decks.CARDS_LINK, async () => {
      if (dk.opening === deck.id) {
        dk.opening = "";
        dk.cards = null;
        paintDecks();
        return;
      }
      dk.opening = deck.id;
      dk.cards = null;
      dk.editing = "";
      dk.confirm = "";
      paintDecks();
      await loadDeckCards(deck.id);
    }), Decks.CARDS_LINK, name);
    cards.dataset.fkey = `cards:${deck.id}`;
    cards.setAttribute("aria-expanded", String(dk.opening === deck.id));
    actions.append(cards);
    const edit = labelled(button(Decks.EDIT, () => {
      dk.renaming = deck.id;
      dk.focusNext = `rename:${deck.id}`;
      paintDecks();
    }, { live: true }), Decks.EDIT, name);
    edit.dataset.fkey = `edit:${deck.id}`;
    actions.append(edit);
    const del = labelled(button(Decks.DELETE_DECK, () => {
      dk.confirm = `deck:${deck.id}`;
      dk.focusNext = `confirm-delete:${deck.id}:cancel`;
      paintDecks();
    }, { live: true, danger: true }), Decks.DELETE_DECK, name);
    del.dataset.fkey = `delete:${deck.id}`;
    actions.append(del);
  }
  item.append(actions);
  if (dk.confirm === `deck:${deck.id}` && !hidden) {
    item.append(confirmBox(() => deckAct(deck.id, "delete"), `confirm-delete:${deck.id}`));
  }
  if (dk.opening === deck.id && !hidden) item.append(cardsBox(deck));
  return item;
}

/** "Are you sure? ..." with Delete and Cancel. */
function confirmBox(onDelete, fkey) {
  const box = el("div", "deck-confirm");
  box.setAttribute("role", "group");
  box.append(el("p", "", Decks.DELETE_CONFIRM));
  const actions = el("div", "goal-actions");
  const yes = button(Decks.DELETE, onDelete, { live: true, danger: true });
  yes.dataset.fkey = fkey;
  const no = button(Decks.CANCEL, () => {
    dk.confirm = "";
    paintDecks();
  });
  no.dataset.fkey = `${fkey}:cancel`;
  actions.append(yes, no);
  box.append(actions);
  return box;
}

/** A name box with Save and Cancel (a new deck, or a rename). */
function nameForm(value, onSave, onCancel, fkey) {
  const form = el("form", "todo-form");
  form.autocomplete = "off";
  const input = document.createElement("input");
  input.type = "text";
  input.className = "field todo-text";
  input.maxLength = Decks.LIMITS.name;
  input.placeholder = Decks.DECK_NAME;
  input.setAttribute("aria-label", Decks.DECK_NAME);
  input.value = value;
  input.dataset.fkey = fkey;
  const save = el("button", "btn small", Decks.SAVE);
  save.type = "submit";
  liveButtons.add(save);
  syncLiveButton(save);
  const cancel = button(Decks.CANCEL, onCancel);
  cancel.dataset.fkey = `${fkey}:cancel`;
  form.append(input, save, cancel);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!Decks.deckNameOk(input.value)) {
      dk.error = "A deck name is 1 to 60 characters.";
      paintDecks();
      return;
    }
    onSave(input.value.trim());
  });
  return form;
}

function cardsBox(deck) {
  const box = el("div", "deck-cards");
  if (dk.cardsLoading && !dk.cards) box.append(el("p", "note", Decks.LOADING));
  if (dk.cardsError) box.append(el("p", "empty failed", dk.cardsError));
  const list = dk.cards && dk.cards.deckId === deck.id ? dk.cards : null;
  if (!list) return box;
  if (list.hidden) {
    box.append(hiddenNode(0, "words"));
    return box;
  }
  if (!list.cards.length) box.append(el("p", "empty", Decks.NO_CARDS));
  for (const card of list.cards) {
    const item = el("div", "deck-card");
    if (dk.editing === card.id) {
      const front = document.createElement("input");
      front.type = "text";
      front.className = "field";
      front.maxLength = Decks.LIMITS.front;
      front.setAttribute("aria-label", Decks.FRONT_LABEL);
      front.dataset.fkey = `front:${card.id}`;
      front.value = card.front;
      const back = document.createElement("textarea");
      back.className = "field keep-back";
      back.rows = 3;
      back.maxLength = Decks.LIMITS.back;
      back.setAttribute("aria-label", Decks.BACK_LABEL);
      back.dataset.fkey = `back:${card.id}`;
      back.value = card.back;
      const actions = el("div", "goal-actions");
      const save = button(Decks.SAVE, () => {
        if (!front.value.trim()) {
          dk.error = "The front of a card is 1 to 500 characters.";
          paintDecks();
          return;
        }
        return cardAct(deck.id, card.id, "edit", front.value, back.value);
      }, { live: true });
      save.dataset.fkey = `save:${card.id}`;
      const cancel = button(Decks.CANCEL, () => {
        dk.editing = "";
        paintDecks();
      });
      cancel.dataset.fkey = `cancel:${card.id}`;
      actions.append(save, cancel);
      item.append(front, back, actions);
    } else {
      item.append(el("p", "deck-front", card.front));
      item.append(el("p", "deck-back", card.back || Decks.NO_CARD_ANSWER));
      if (card.passage) {
        const heading = card.keySource === "model" ? Decks.EXAMPLE_SENTENCE : Decks.FROM_TEXT;
        item.append(el("p", "goal-note", heading));
        item.append(el("p", "quiz-passage", card.passage));
      }
      if (card.keyLabel) item.append(el("p", "goal-note", card.keyLabel));
      if (card.sourceLabel) item.append(el("p", "goal-note", card.sourceLabel));
      const actions = el("div", "goal-actions");
      const edit = labelled(button(Decks.EDIT, () => {
        dk.editing = card.id;
        dk.confirm = "";
        dk.focusNext = `front:${card.id}`;
        paintDecks();
      }, { live: true }), Decks.EDIT, card.front);
      edit.dataset.fkey = `edit-card:${card.id}`;
      const del = labelled(button(Decks.DELETE_CARD, () => {
        dk.confirm = `card:${card.id}`;
        dk.focusNext = `confirm-delete-card:${card.id}:cancel`;
        paintDecks();
      }, { live: true, danger: true }), Decks.DELETE_CARD, card.front);
      del.dataset.fkey = `delete-card:${card.id}`;
      actions.append(edit, del);
      item.append(actions);
      if (dk.confirm === `card:${card.id}`) {
        item.append(confirmBox(() => cardAct(deck.id, card.id, "delete"), `confirm-delete-card:${card.id}`));
      }
    }
    box.append(item);
  }
  return box;
}

function paintDecks() {
  const box = dom.decksBody;
  if (!box) return;
  const focusKey = dk.focusNext || fkeyBefore(box, dk);
  dk.focusNext = "";
  const parts = [];
  const view = dk.view;
  if (dk.error) {
    const err = el("p", "empty failed", dk.error);
    err.setAttribute("role", "alert");
    parts.push(err);
  }
  if (dk.review && view && !view.hidden) {
    const wrap = el("div", "");
    paintReview(wrap);
    parts.push(wrap);
    box.replaceChildren(...parts);
    fkeyAfter(box, focusKey);
    return;
  }
  if (!view) {
    if (!dk.error) parts.push(el("p", "note", Decks.LOADING));
    box.replaceChildren(...parts);
    return;
  }
  const top = Decks.sectionTop(view);
  if (!view.available) parts.push(el("p", "empty failed", view.why || Decks.MISSING));
  const ready = el("div", "goal-block");
  ready.append(el("h3", "subhead", Decks.CARDS_READY_HEADING));
  if (top.line) ready.append(el("p", "", top.line));
  const nextLine = Decks.nextReadyLine(view.nextReadyDay);
  if (nextLine && view.ready === 0) ready.append(el("p", "note", nextLine));
  if (top.empty) ready.append(el("p", "empty", Decks.EMPTY_STATE));
  // One review over every deck (the phone has the same button).
  if (view.available && !view.hidden && view.ready > 0) {
    const all = labelled(button(Decks.REVIEW, () => startReview("")), Decks.REVIEW_ALL, "");
    all.dataset.fkey = "review-all";
    if (!Decks.canReviewAll(view)) all.disabled = true;
    const allRow = el("div", "goal-actions");
    allRow.append(all);
    ready.append(allRow);
  }
  parts.push(ready);
  // New cards a day: a number from 0 to the PC's limit.
  const perDay = el("div", "goal-block");
  const perLabel = el("label", "quiz-lab", Decks.NEW_PER_DAY_LABEL);
  perLabel.htmlFor = "decks-per-day";
  const per = document.createElement("input");
  per.type = "number";
  per.id = "decks-per-day";
  per.className = "field deck-per-day";
  per.min = "0";
  per.max = String(view.limits.newPerDay);
  per.step = "1";
  per.value = String(view.newPerDay);
  per.dataset.fkey = "per-day";
  liveButtons.add(per);
  syncLiveButton(per);
  per.addEventListener("change", () => setNewPerDay(per.value, per));
  perDay.append(perLabel, per);
  parts.push(perDay);
  if (view.available && view.decks.length) {
    const list = el("div", "");
    for (const deck of view.decks) list.append(deckRow(deck, view));
    parts.push(list);
    // Each row counts what that deck alone would offer today; the day's new
    // cards are shared, so the rows can add up to more than the total above.
    if (Decks.perDeckNoteShown(view)) parts.push(el("p", "note", Decks.PER_DECK_NOTE));
  }
  // The PC's own fading-card sentences (slice 22B). Its rows name decks, so it
  // is withheld with the private lists - Rust drops the field too, and this
  // gate keeps the promise even if an older PC sends one.
  if (view.available && !view.hidden && view.radar.length) {
    const radar = el("div", "goal-block deck-radar");
    radar.append(el("h3", "subhead", Decks.RADAR_HEADING));
    for (const row of view.radar) radar.append(el("p", "note", row.words));
    parts.push(radar);
  }
  if (view.hidden) {
    parts.push(el("p", "note", Decks.REVIEW_HIDDEN));
    parts.push(hiddenNode(0, "words"));
  }
  // A new deck: an empty one, named here.
  if (view.available) {
    const add = el("div", "goal-actions");
    if (dk.adding) {
      parts.push(nameForm("", (value) => addDeck(value), () => {
        dk.adding = false;
        paintDecks();
      }, "new-deck"));
    } else {
      const b = button(Decks.NEW_DECK, () => {
        dk.adding = true;
        dk.focusNext = "new-deck";
        paintDecks();
      }, { live: true });
      b.dataset.fkey = "new-deck-open";
      if (view.decks.length >= view.limits.decks) b.disabled = true;
      add.append(b);
      parts.push(add);
    }
  }
  box.replaceChildren(...parts);
  fkeyAfter(box, focusKey);
}

function renderDecks() {
  if (dom.decksIntro) dom.decksIntro.textContent = Decks.DECKS_INTRO;
  paintDecks();
  if (IS_TAURI && !dk.loading && Date.now() - dk.at > DECKS_READ_MS) loadDecks();
}

/** The private lists were turned on or off, or a Show ran out: read again. */
function rereadDecks() {
  dk.at = 0;
  if (state.view === "work") loadDecks();
}

trackFkeys(dom.decksBody, dk);
trackFkeys(dom.quizRun, qz);

// Private answers turned on or off, or a Show ran out: read it again - Rust
// decides whether the words come back.
if (IS_TAURI && TAURI.event && TAURI.event.listen) {
  const rereadSchedule = () => {
    upL.at = 0;
    wid.at = 0;
    if (showsSchedule()) loadComingUp();
    if (state.view === "work") loadWidgets();
  };
  TAURI.event.listen("security-changed", rereadSchedule);
  TAURI.event.listen("private-hidden", rereadSchedule);
  // Goals hides its words the same way (brain/goals.rs redact_goals). It is
  // drawn on Projects since 2026-11-09, so the re-read follows that tab.
  const rereadGoals = () => {
    gl.measuresAt = 0;
    gl.at = 0;
    if (state.view === "projects") loadGoals();
  };
  const rereadLifeLog = () => {
    hb.at = 0;
    md.at = 0;
    wk.at = 0;
    wl.at = 0;
    wp.at = 0;
    wi.at = 0;
    if (state.view === "work") {
      loadHabits();
      loadMood();
      loadWorkout();
      loadWorkoutLog();
      loadWorkoutProgress();
      loadWorkoutIdeas();
    }
  };
  TAURI.event.listen("security-changed", rereadLifeLog);
  TAURI.event.listen("private-hidden", rereadLifeLog);
  TAURI.event.listen("security-changed", rereadGoals);
  TAURI.event.listen("private-hidden", rereadGoals);
  // A quiz's questions and marks are hidden the same way (brain/quiz.rs).
  TAURI.event.listen("security-changed", rereadQuiz);
  TAURI.event.listen("private-hidden", rereadQuiz);
  // Deck names and card words are hidden the same way (brain/decks.rs).
  TAURI.event.listen("security-changed", rereadDecks);
  TAURI.event.listen("private-hidden", rereadDecks);
  // The deep questions are hidden with the lists too (commands.rs get_deep).
  const rereadDeep = () => {
    deep.at = 0;
    if (state.view === "memory") loadDeep();
  };
  TAURI.event.listen("security-changed", rereadDeep);
  TAURI.event.listen("private-hidden", rereadDeep);
  // And what a focus session is on (brain/focus.rs hide_intent).
  const rereadFocus = () => {
    fx.at = 0;
    if (state.view === "work") loadFocus();
  };
  TAURI.event.listen("security-changed", rereadFocus);
  TAURI.event.listen("private-hidden", rereadFocus);
}

/* ==========================================================================
   Today (the owner's choice of 2026-09-28; JARVIS-API.md section 82;
   today.js).

   The owner's own cards that show today (jobs of kind "today" on the one
   scheduler, from the Coming up read) and the parts of the latest briefing
   made today (from the Morning briefing read). Nothing new is read here.
   Delete is ONE card; Add is one card - both held on a stale link, neither
   raises a card. While the private lists are hidden, Rust already took the
   words out of both reads.
   ========================================================================== */

function todayDays() {
  const boxes = dom.todayDays ? [...dom.todayDays.querySelectorAll("input[type=checkbox]")] : [];
  return boxes.filter((b) => b.checked).map((b) => Number(b.value));
}

async function addToday() {
  const args = todayAddArgs(dom.todayText && dom.todayText.value,
    dom.todayAt && dom.todayAt.value, todayDays());
  if (args.error) {
    toast(args.error, "bad");
    return;
  }
  if (!linkWords(currentLink()).canAct) {
    toast(STALE_TITLE, "bad");
    return;
  }
  try {
    const out = await invoke("brain_schedule_add_today", args);
    if (out && out.ok === false) {
      toast(String(out.error || "Refused."), "bad");
    } else {
      toast(String((out && out.said) || "Done."), "ok");
      if (dom.todayText) dom.todayText.value = "";
    }
  } catch (error) {
    toast(errorText(error), "bad");
  }
  await loadComingUp();
}

function todayRow(card) {
  const item = row({
    tag: TODAY_TAG,
    state: card.today === "showing" ? "ok" : "",
    title: todayCardTitle(card),
    meta: [todayCardMeta(card)],
    actions: [button(TODAY_DELETE_LABEL, () => scheduleAct(card, "delete"),
      { live: true, danger: true })],
  });
  item.dataset.id = card.id;
  return item;
}

/** Copy one prompt for the owner to paste into the Atlas bar: the bar's
 *  own private copy (kept out of Windows' clipboard history), or a plain one
 *  from an older build. Nothing is sent by this page. */
async function copyTodayPrompt(prompt) {
  try {
    await invoke("write_clipboard_private", { text: prompt });
  } catch {
    try {
      await navigator.clipboard.writeText(prompt);
    } catch (error) {
      toast(errorText(error) || DO_THIS_COPY_FAILED, "bad");
      return false;
    }
  }
  return true;
}

/** Snooze ONE job that went off, by a preset - the scheduler's own existing
 *  action (`brain_schedule_act` "snooze", seconds), one job per tap, and
 *  held on a stale link like every change here. */
async function snoozeToday(id, seconds, select) {
  if (!linkWords(currentLink()).canAct) {
    toast(STALE_TITLE, "bad");
    if (select) select.value = "";
    return;
  }
  try {
    const out = await invoke("brain_schedule_act", { id, action: "snooze", seconds });
    if (out && out.ok === false) toast(String(out.error || SNOOZE_FAILED), "bad");
    else toast(String((out && out.said) || SNOOZED_SAID), "ok");
  } catch (error) {
    toast(errorText(error) || SNOOZE_FAILED, "bad");
  }
  await loadComingUp();
}

/** One due reminder's row: Do This, Break Into 3 Easy Steps (only when the PC
 *  said so AND the words are not sensitive), and the Snooze presets (only a
 *  job that really went off - the PC refuses a snooze on any other). */
function todayDueRow(item) {
  const actions = [button(DO_THIS_LABEL, async () => {
    if (await copyTodayPrompt(item.prompt)) toast(DO_THIS_COPIED, "ok");
  })];
  if (item.breakPrompt) {
    actions.push(button(BREAK_LABEL, async () => {
      if (await copyTodayPrompt(item.breakPrompt)) toast(BREAK_COPIED, "ok");
    }));
  }
  if (item.snooze && item.snooze.length) {
    const select = el("select", "field small");
    select.title = SNOOZE_LABEL;
    select.setAttribute("aria-label", SNOOZE_LABEL);
    const first = el("option", "", SNOOZE_LABEL);
    first.value = "";
    select.append(first);
    for (const offer of item.snooze) {
      const option = el("option", "", offer.label);
      option.value = String(offer.seconds);
      select.append(option);
    }
    select.addEventListener("change", () => {
      const seconds = Number(select.value);
      select.value = "";
      if (seconds) snoozeToday(item.id, seconds, select);
    });
    // Snoozing changes the PC's list: held until the link is confirmed.
    liveButtons.add(select);
    syncLiveButton(select);
    actions.push(select);
  }
  return row({
    tag: item.tag,
    state: item.overdue ? "warn" : "ok",
    title: item.title,
    meta: item.meta,
    actions,
  });
}

/** The said-I'd-do switch's own one button (OFF immediate; ON asks first). */
function todayProposalsButton(on) {
  return button(on ? TODAY_PROPOSALS_OFF_LABEL : TODAY_PROPOSALS_ON_LABEL, async () => {
    try {
      const out = await invoke("brain_schedule_set_unspoken", { enabled: !on });
      toast(String((out && out.message)
        || (on ? TODAY_PROPOSALS_TURNED_OFF : TODAY_PROPOSALS_WAITING)), "ok");
    } catch (error) {
      toast(errorText(error), "bad");
    }
    await loadComingUp();
  });
}

/** The Today board's three added sections (GTD-2, 2026-10-18): due now,
 *  next steps, and the said-I'd-do proposals with their own opt-in. Read
 *  from the same Coming up view; nothing here is created without the
 *  owner's own tap, and a tap only copies a prompt for the chat box. */
function todayBoardNodes(v) {
  const cockpit = todayCockpit(v);
  if (!cockpit) {
    // No board: either this PC has none (an older backend - nothing to say)
    // or the read FAILED. The second must never be drawn as nothing: an
    // unanswered "what is due" is not the answer "nothing" (silent-failure
    // audit 2026-10-27, row 5).
    if (!todayBoardUnreadable(v)) return [];
    const line = el("p", "empty", TODAY_BOARD_UNREADABLE);
    line.classList.add("failed");
    line.append(" ", button("Retry", loadComingUp));
    return [line];
  }
  const out = [];
  const due = todayDueRows(cockpit);
  if (due.length) {
    out.push(el("h3", "subhead", TODAY_DUE_TITLE));
    const list = el("div", "rows");
    for (const item of due) list.append(todayDueRow(item));
    out.push(list);
  }
  const steps = todayNextRows(cockpit);
  if (steps.length) {
    out.push(el("h3", "subhead", TODAY_NEXT_TITLE));
    const list = el("div", "rows");
    for (const item of steps) {
      list.append(row({ tag: item.tag, title: item.title, meta: item.meta }));
    }
    out.push(list);
  }
  out.push(el("h3", "subhead", TODAY_PROPOSALS_TITLE));
  if (todayUnspokenEnabled(cockpit)) {
    const proposals = todayProposalRows(cockpit);
    if (proposals.length) {
      const list = el("div", "rows");
      for (const item of proposals) {
        list.append(row({
          tag: "you said",
          title: item.title,
          meta: item.meta,
          actions: [button(TODAY_REMIND_LABEL, async () => {
            if (await copyTodayPrompt(item.prompt)) toast(DO_THIS_COPIED, "ok");
          })],
        }));
      }
      out.push(list);
    } else {
      out.push(el("p", "empty", "Nothing new you said you would do."));
    }
    out.push(el("p", "note", TODAY_PROPOSALS_DETAIL));
    out.push(todayProposalsButton(true));
  } else {
    out.push(el("p", "note", TODAY_PROPOSALS_OFF));
    out.push(todayProposalsButton(false));
  }
  return out;
}

function paintToday() {
  const box = dom.today;
  if (!box) return;
  const out = [];
  const v = upL.view;
  if (!v) {
    out.push(el("p", "empty", upL.error ? `Could not read Today: ${upL.error}` : "Reading…"));
  } else if (!v.available) {
    out.push(el("p", "empty", v.why || TODAY_MISSING));
  } else {
    const { showing, later } = todayCards(cardsOf(v));
    const list = el("div", "rows");
    for (const c of showing) list.append(todayRow(c));
    out.push(showing.length ? list : el("p", "empty", TODAY_EMPTY));
    if (later.length) {
      out.push(el("h3", "subhead", TODAY_LATER_TITLE));
      const rest = el("div", "rows");
      for (const c of later) rest.append(todayRow(c));
      out.push(rest);
    }
    if (v.hidden) out.push(hiddenNode(0, "words"));
    // The Today board (GTD-2): due reminders, next steps, and the
    // said-I'd-do proposals with their own opt-in, from the same read.
    out.push(...todayBoardNodes(v));
  }
  if (dom.todayForm) dom.todayForm.hidden = Boolean(v && !v.available);
  // The briefing's own parts, from the latest one made today - never a new read.
  const bv = brief.view;
  if (bv && bv.available) {
    out.push(el("h3", "subhead", TODAY_FROM_BRIEFING));
    const parts = briefingCards(bv);
    if (!parts) {
      out.push(el("p", "empty", NO_BRIEFING_TODAY));
    } else {
      const list = el("div", "rows");
      for (const s of parts) {
        list.append(row({
          tag: s.title,
          state: s.state === "ok" ? "ok" : s.state === "empty" ? "" : "warn",
          title: s.summary,
          meta: s.items,
        }));
      }
      out.push(list);
    }
  }
  box.replaceChildren(...out);
}

if (dom.todayForm) {
  dom.todayForm.addEventListener("submit", (event) => {
    event.preventDefault();
    addToday();
  });
}
if (dom.todayAdd) {
  liveButtons.add(dom.todayAdd);
  syncLiveButton(dom.todayAdd);
}

/* ==========================================================================
   Morning briefing (the owner's decisions of 2026-09-25; JARVIS-API.md
   section 22; briefing.js).

   The latest briefing, read through its own command (brain/briefing.rs), so
   while the private lists are hidden Rust takes every line out and only the
   counts reach this page. "Brief me now" only READS - the PC puts one
   together without the model - so, like every read, it is not held on a
   stale link. When it arrives each morning is set in Settings. The
   `schedule` event with kind "briefing" (ids only) reads it again; the
   toast is Rust's (toast_ready), with the fixed words only.
   ========================================================================== */

const brief = { view: null, error: "", loading: false, at: 0, asking: false, missedAsking: false };
const BRIEFING_READ_MS = 15000;

async function loadBriefing() {
  if (!IS_TAURI || brief.loading) return;
  brief.loading = true;
  try {
    brief.view = readBriefing(await invoke("brain_briefing"));
    brief.error = "";
  } catch (error) {
    brief.error = errorText(error);
  } finally {
    brief.loading = false;
    brief.at = Date.now();
  }
  if (state.view === "myday") paintBriefing();
}

/**
 * "What did I miss?": the briefing's builder since the owner last talked to
 * Atlas. A read, like "Brief me now" - not held on a stale link. Shown in
 * place of the briefing until the next read; the PC keeps nothing of it.
 */
async function briefMissed() {
  if (brief.asking) return;
  brief.asking = true;
  brief.missedAsking = true;
  paintBriefing();
  try {
    const v = readMissed(await invoke("brain_briefing_now", { missed: true }));
    if (v) {
      brief.view = { ...(brief.view || v), ...v, setups: (brief.view && brief.view.setups) || v.setups };
      brief.error = "";
    } else {
      toast(MISSED_MISSING, "bad");
    }
  } catch (error) {
    toast(errorText(error), "bad");
  } finally {
    brief.asking = false;
    brief.missedAsking = false;
    brief.at = Date.now();
  }
  paintBriefing();
}

async function briefNow() {
  if (brief.asking) return;
  brief.asking = true;
  paintBriefing();
  try {
    brief.view = readBriefing(await invoke("brain_briefing_now"));
    brief.error = "";
  } catch (error) {
    toast(errorText(error), "bad");
  } finally {
    brief.asking = false;
    brief.at = Date.now();
  }
  paintBriefing();
}

function paintBriefing() {
  paintToday();
  const box = dom.briefing;
  if (!box) return;
  if (dom.briefingNow) {
    dom.briefingNow.disabled = brief.asking;
    dom.briefingNow.textContent = brief.asking && !brief.missedAsking ? BRIEFING_NOW_BUSY
      : BRIEFING_NOW_LABEL;
  }
  if (dom.briefingMissed) {
    dom.briefingMissed.disabled = brief.asking;
    dom.briefingMissed.textContent = brief.missedAsking ? MISSED_BUSY : MISSED_LABEL;
  }
  const v = brief.view;
  if (!v) {
    const line = el("p", "empty", brief.error ? `Could not read the briefing: ${brief.error}` : "Reading…");
    if (brief.error) {
      line.classList.add("failed");
      line.append(" ", button("Retry", loadBriefing));
    }
    box.replaceChildren(line);
    return;
  }
  if (!v.available) {
    box.replaceChildren(el("p", "empty", v.why));
    if (dom.briefingNow) dom.briefingNow.hidden = true;
    if (dom.briefingMissed) dom.briefingMissed.hidden = true;
    return;
  }
  if (dom.briefingNow) dom.briefingNow.hidden = false;
  if (dom.briefingMissed) dom.briefingMissed.hidden = false;
  const b = v.briefing;
  const out = [];
  if (v.building || (brief.asking && !brief.missedAsking)) out.push(el("p", "empty", BRIEFING_BUILDING));
  if (!b) {
    if (!v.building && !brief.asking) out.push(el("p", "empty", BRIEFING_EMPTY));
    box.replaceChildren(...out);
    return;
  }
  out.push(el("p", "briefing-heading", b.heading));
  const late = lateLine(b);
  if (late) out.push(el("p", "empty", late));
  const list = el("div", "rows");
  for (const s of b.sections) {
    list.append(row({
      tag: s.title,
      state: s.state === "ok" ? "ok" : s.state === "empty" ? "" : "warn",
      title: s.summary,
      meta: b.hidden ? [] : s.items,
    }));
  }
  out.push(list);
  const missed = b.source === "missed";
  // "What did I miss?" fetches nothing from the internet and is not kept.
  // The last line is the PC's own (the weather from Home Assistant, or not).
  if (!missed) out.push(el("p", "note", briefingOutsideLine(b)));
  for (const n of b.notIncluded) out.push(el("p", "note", n));
  if (b.hidden) out.push(hiddenNode(0, "lines"));
  out.push(el("p", "note", missed ? MISSED_DETAIL : BRIEFING_KEPT));
  box.replaceChildren(...out);
}

function renderBriefing() {
  paintBriefing();
  if (IS_TAURI && !brief.loading && Date.now() - brief.at > BRIEFING_READ_MS) loadBriefing();
}

if (dom.briefingNow) dom.briefingNow.addEventListener("click", briefNow);
if (dom.briefingMissed) dom.briefingMissed.addEventListener("click", briefMissed);

/* My day's appointments: today's and tomorrow's, from the PC's own calendar. */
function renderMyDayCalendar() {
  const box = $("myday-events");
  const data = state.data.calendar;
  if (!box || !data) return;
  box.textContent = "";
  const say = (words) => {
    const p = document.createElement("p");
    p.className = "note";
    p.textContent = words;
    box.appendChild(p);
  };
  if (data.available === false || !Array.isArray(data.events)) {
    say("The calendar could not be read.");
    return;
  }
  if (data.on === false) {
    say("The calendar is off.");
    return;
  }
  const events = data.events
    .slice()
    .sort((a, b) => `${a.date} ${a.time || ""}`.localeCompare(`${b.date} ${b.time || ""}`));
  if (!events.length) say("No appointments today or tomorrow.");
  for (const ev of events) {
    const day = ev.date <= (data.window?.start || "") ? "Today" : "Tomorrow";
    const when = ev.all_day || !ev.time ? "all day" : String(ev.time);
    say(`${day}, ${when}: ${ev.title || "(hidden)"}`);
  }
}

/* My day's "Open calendar": the calendar is the main screen's own panel, so
   this leaves a note for that page (same origin, the way the face size is
   carried) and asks the app to show it. Nothing is read or changed here. */
const calendarDoor = $("myday-calendar");
if (calendarDoor) {
  calendarDoor.addEventListener("click", async () => {
    const note = $("myday-calendar-note");
    note.textContent = "";
    try {
      localStorage.setItem("jarvis.hud.calendarAsked", String(Date.now()));
    } catch (e) {
      /* no storage: the main screen still opens, without the panel */
    }
    if (!IS_TAURI) return;
    try {
      await TAURI.core.invoke("open_fix_place", { place: "calendar" });
    } catch (e) {
      note.textContent = `Couldn't open the calendar: ${e}`;
    }
  });
}

// Hiding turned on or off, or a Show ran out: read it again - Rust decides
// whether the lines come back.
if (IS_TAURI && TAURI.event && TAURI.event.listen) {
  const rereadBriefing = () => {
    brief.at = 0;
    if (state.view === "myday") loadBriefing();
  };
  TAURI.event.listen("security-changed", rereadBriefing);
  TAURI.event.listen("private-hidden", rereadBriefing);
}

/**
 * The job list (2026-10-08, JARVIS-API section 116): work that outlives one
 * chat turn, shown under the Long Fuse jobs.
 *
 * WHAT THE BACKEND SENDS, AND WHAT IT DOES NOT. `/api/tasks` is counted
 * only: ids, states, kinds, step counts and tool names. There is no task
 * title and no step text in the reply at all, which is why this pane cannot
 * show what a job is about - the same rule `jarvis_task_control.status()`
 * follows, so a job list never becomes a new way for private words to reach
 * a screen. The readable feed (`JobList().feed()`) is the PC's own window's,
 * not this one's.
 *
 * NOTHING HERE APPROVES ANYTHING. Pause and Cancel are immediate - stopping
 * is never gated. Resume and Retry only put the job back in the queue, and
 * every step of it still raises its own approval card when its turn comes,
 * through the same gate as any ordinary tool call. The reply to a question
 * carries the owner's own words into the job list and nowhere else.
 */
function renderTaskList() {
  const why = unavailable("tasks");
  if (why && sectionState("tasks").kind === "absent") {
    // An older PC: say so plainly rather than showing an empty list that
    // looks like "no jobs".
    return whyNode("tasks");
  }
  const body = state.data.tasks || {};
  const tasks = Array.isArray(body.tasks) ? body.tasks : [];
  const block = el("div", "tasks-block");
  const head = el("p", "row-meta", "");
  const waiting = Number(body.waiting) || 0;
  const running = Number(body.running) || 0;
  const blocked = Number(body.blocked) || 0;
  const bits = [`${waiting} waiting`, `${running} running`];
  if (blocked) bits.push(`${blocked} needs you`);
  if (body.stop) bits.push("stopped");
  head.textContent = `Job list: ${bits.join(" · ")}`;
  if (why) {
    // No rows to draw, so the heading survives: nothing clears the block here.
    block.append(head);
    block.append(whyNode("tasks"));
    return block;
  }
  if (!tasks.length) {
    block.append(head);
    block.append(el("p", "empty", "No jobs."));
    return block;
  }

  /** Pause/Cancel/Resume/Retry, and the answer to a question. */
  const act = (id, what, value) => async () => {
    try {
      const args = { id: String(id), act: what };
      if (value !== undefined) args.value = value;
      await invoke("brain_task_act", args);
      await load(["tasks"], { quiet: true });
      render("work");
    } catch (error) {
      toast(String((error && error.message) || error), "bad");
    }
  };

  rows(
    block,
    tasks,
    (t) => {
      const jobState = String(t.state || "queued");
      const steps = Number(t.steps) || 0;
      const at = Number(t.step) || 0;
      const tools = Array.isArray(t.tools) ? t.tools.filter(Boolean) : [];
      const on = jobState === "running" || jobState === "queued"
        || jobState === "waiting_approval" || jobState === "waiting_input";
      const actions = [];
      if (on) {
        actions.push(button("Pause", act(t.id, "pause", undefined), { live: true }));
        actions.push(button("Cancel", act(t.id, "cancel", undefined),
          { danger: true, live: true, title: "Stops this job. A cancelled job is not resumable." }));
      }
      if (jobState === "paused") {
        actions.push(button("Resume", act(t.id, "resume", undefined), { live: true }));
        actions.push(button("Cancel", act(t.id, "cancel", undefined), { danger: true, live: true }));
      }
      if (jobState === "blocked" || jobState === "failed" || jobState === "cancelled") {
        actions.push(button("Retry", act(t.id, "retry", undefined), { live: true }));
      }
      const entry = row({
        tag: jobState,
        state: jobState,
        // No title is sent for a job, on purpose. What can be named is the
        // shape of the work: how far it got and which tools it will use.
        title: `${at && steps ? `step ${at} of ${steps}` : `${steps} step(s)`}${
          tools.length ? ` — ${tools.join(", ")}` : ""}`,
        meta: [
          t.kind ? `kind: ${t.kind}` : "",
          t.attempts ? `tries: ${t.attempts}` : "",
          t.needs_attention && t.question ? t.question : "",
        ],
        actions,
      });
      // A job that stopped to ask gets a box, and only that job. This is the
      // one place here that carries the owner's own words - into the job list,
      // never out of the PC.
      if (jobState === "waiting_input") {
        const box = el("div", "row-actions");
        const field = el("input", "task-answer");
        field.type = "text";
        field.placeholder = "Your answer";
        field.setAttribute("aria-label", "Your answer");
        const send = button("Send answer", async () => {
          const value = field.value.trim();
          if (!value) return;
          await act(t.id, "input", value)();
        }, { live: true });
        send.disabled = true;
        field.addEventListener("input", () => {
          send.disabled = !field.value.trim();
        });
        box.append(field, send);
        entry.append(box);
      }
      return entry;
    },
    "No jobs."
  );
  // `rows()` CLEARS the container before painting, so the heading goes in
  // afterwards - appended before the call it was silently wiped, and the pane
  // showed rows with no name and no counts (caught by the DOM half of
  // tests/job-list.mjs, which is the half that had never run).
  block.prepend(head);
  return block;
}

/**
 * Long Fuse's way IN (2026-10-30, jobs-routes.patch; JARVIS-API section 21.10):
 * start ONE job from the owner's own words.
 *
 * The select offers ONLY the job bodies this PC has registered - the server's
 * own `status.handlers`, from the same GET this pane already reads - so a page
 * cannot invent a kind, and the list cannot go stale in two places. `needs` is
 * sent EMPTY on purpose: this window is not a capability picker, so a job that
 * starts with nothing frozen PARKS the moment it needs something, which is
 * what the answer buttons under the job are for. Starting a job approves
 * nothing; it is the owner-present call `create()` has always needed, and the
 * capabilities it writes are the empty set.
 *
 * `ticking === false` is the server saying the one heartbeat is off: a job
 * started then would never run, so the form is replaced by that sentence
 * rather than a button that quietly queues nothing.
 */
function renderJobStart(body) {
  const status = body.status || {};
  const kinds = Array.isArray(status.handlers) ? status.handlers.filter(Boolean) : [];
  const wrap = el("div", "job-start");
  wrap.append(el("h3", "job-start-head", "Start a background job"));
  if (!kinds.length) {
    wrap.append(el("p", "row-meta",
      "No job kinds are registered on this PC yet, so there is nothing to start."));
    return wrap;
  }
  if (body.ticking === false) {
    wrap.append(el("p", "row-meta",
      "The background heartbeat is off, so a job started now would never run. " +
      "Turn [initiative] back on in jarvis-framework.toml first."));
    return wrap;
  }
  const kind = el("select", "field");
  kind.setAttribute("aria-label", "What the job should do");
  for (const name of kinds) {
    const option = el("option", "", fallbackTitle(name));
    option.value = name;
    kind.append(option);
  }
  const text = el("input", "field");
  text.type = "text";
  text.placeholder = "What is it? Your own words";
  text.setAttribute("aria-label", "What is it?");
  // `row`, not `row-actions`: that class is nowrap (it holds two buttons), and
  // a select + a text box + a button in it would push the card wider than the
  // window. `row` wraps.
  const line = el("div", "row");
  line.append(
    kind,
    text,
    button(
      "Start",
      async () => {
        try {
          await invoke("brain_create_job", {
            kind: kind.value,
            text: text.value.trim(),
            // Never a capability here: a job started from this window begins
            // with nothing and parks on its first need, where the owner can
            // answer one question at a time.
            needs: [],
          });
          text.value = "";
          toast(
            "Started. It runs at the next background check, and waits for you if it needs anything.",
            "ok"
          );
          await load(["jobs"], { quiet: true });
          render("work");
        } catch (error) {
          toast(String((error && error.message) || error), "bad");
        }
      },
      {
        live: true,
        title: "Starts one job with NO permissions. It parks and asks you the moment it needs one.",
      }
    )
  );
  wrap.append(line);
  wrap.append(el("p", "row-meta",
    "It starts with no permissions. If it needs one it stops there and waits for you, under the job."));
  return wrap;
}

/**
 * Long Fuse's way OUT (2026-10-30, jobs-routes.patch; JARVIS-API section
 * 21.10): answer the ONE grant a parked job is waiting on.
 *
 * Two buttons and no third: `Allow once` and `No`. There is deliberately no
 * "always allow" - a grant is one shot, spent by its next use, and a No leaves
 * no rule behind for the next job. The action's own words come from
 * card-words.js (the same [fallbackTitle] the approval history uses) rather
 * than being printed raw, so the card reads like every other approval.
 */
function jobGrantActions(job, grants) {
  if (String(job.state || "") !== "waiting_approval") return [];
  const grant = grants.find((g) => String(g.job_id) === String(job.id));
  if (!grant) return [];
  const what = fallbackTitle(grant.action || "that");
  return [
    button(
      `Allow once: ${what}`,
      async () => {
        try {
          await invoke("brain_answer_job", { id: String(job.id), approved: true });
          toast(
            "Allowed once. It carries on at the next check, and that permission is spent by the one use.",
            "ok"
          );
          await load(["jobs"], { quiet: true });
          render("work");
        } catch (error) {
          toast(String((error && error.message) || error), "bad");
        }
      },
      { live: true, title: "One use only. It is not remembered for the next job." }
    ),
    button(
      "No",
      async () => {
        try {
          await invoke("brain_answer_job", { id: String(job.id), approved: false });
          toast("No. That job stops here, and the next one asks again.", "ok");
          await load(["jobs"], { quiet: true });
          render("work");
        } catch (error) {
          toast(String((error && error.message) || error), "bad");
        }
      },
      {
        danger: true,
        live: true,
        title: "Stops this job. It is not a rule about the action.",
      }
    ),
  ];
}

/**
 * The "Needs you" half: a person has to decide, answer, retry or read a
 * failure before these jobs can move. Only called when the list is non-empty;
 * an empty one is not drawn at all, so it takes zero pixels (no heading, no
 * empty box, no gap) - the whole point of the slice.
 */
function renderNeedsYou(jobs, paint) {
  const wrap = el("div", "attention-needs");
  wrap.append(el("h3", "attention-head", NEEDS_YOU));
  const list = el("div", "rows");
  for (const job of jobs) list.append(paint(job));
  wrap.append(list);
  return wrap;
}

/**
 * The "Quiet / healthy" half: ONE line, collapsed, and the full list only
 * after a click. The bar is a real button carrying `aria-expanded`, so a
 * keyboard and a screen reader get the same fact as the two words Show/Hide.
 *
 * The rows inside are the SAME rows the top section draws, so a quiet job
 * keeps its Cancel and its tag; opening this cannot approve anything.
 */
function renderQuietBar(jobs, paint) {
  const wrap = el("div", "attention-quiet");
  const bar = el("button", "quiet-bar");
  bar.type = "button";
  bar.setAttribute("aria-expanded", "false");
  const caret = el("span", "quiet-caret", "▸");
  caret.setAttribute("aria-hidden", "true");
  const words = el("span", "quiet-words", quietSummary(jobs));
  const hint = el("span", "quiet-hint", SHOW);
  bar.append(caret, words, hint);
  const list = el("div", "rows quiet-list");
  list.id = "quiet-jobs";
  list.hidden = true;
  bar.setAttribute("aria-controls", list.id);
  for (const job of jobs) list.append(paint(job));
  bar.addEventListener("click", () => {
    const open = bar.getAttribute("aria-expanded") === "true";
    bar.setAttribute("aria-expanded", open ? "false" : "true");
    list.hidden = open;
    caret.textContent = open ? "▸" : "▾";
    hint.textContent = open ? SHOW : HIDE;
  });
  wrap.append(bar, list);
  return wrap;
}

/**
 * The Work tab's "Background jobs" card.
 *
 * ATTENTION FIRST (2026-11-04, pattern 4 of the owner-forwarded spec): the
 * jobs that wait for a person are drawn first under "Needs you", expanded,
 * with the one action each is waiting on. Everything else is a single
 * collapsed "Quiet / healthy" line that opens on a click. When nothing needs
 * the owner the top section is not created at all, so it takes ZERO pixels.
 *
 * The split is `attention.js`'s `waitsForPerson`: it prefers the PC's own
 * `waits_for_person` boolean when a payload carries it and derives the same
 * answer from the state otherwise, which is why this card looks right against
 * an older backend that has no such field.
 *
 * NOTHING HERE APPROVES ANYTHING. The only actions are the ones the rows
 * always had (a one-shot grant answer, Cancel); the bar only folds and unfolds
 * a list. It also starts no polling: it is rebuilt by the same
 * `load(["jobs"])` the view already makes.
 */
function renderJobs() {
  const body = state.data.jobs || {};
  const why = unavailable("jobs");
  if (why) {
    rows(dom.jobs, [], null, whyNode("jobs"));
    dom.jobs.append(renderTaskList());
    return;
  }
  const list = Array.isArray(body.jobs) ? body.jobs : [];
  // The grants a parked job is waiting on (jobs-routes.patch). They come from
  // the same GET the list does, joined by job id here, so the pane never needs
  // a second read to know what it is asking the owner to allow.
  const grants = Array.isArray(body.grants) ? body.grants : [];

  /** One job row, whichever section it lands in. */
  const paintJob = (j) => {
    const jobState = String(j.state || "queued");
    const live = jobState === "running" || jobState === "queued";
    const grant = jobState === "waiting_approval"
      ? grants.find((g) => String(g.job_id) === String(j.id))
      : undefined;
    // Waiting, with no grant left: the owner has answered and the job is
    // waiting for the next background check to use (or act on) that answer.
    const answered = jobState === "waiting_approval" && !grant;
    // Either set of names: this window's (caps, tainted, created) or the
    // phone's (capabilities, private, progress). jarvis_jobs.py is only on
    // the owner's PC, so both apps read both.
    const caps = Array.isArray(j.caps) && j.caps.length ? j.caps
      : Array.isArray(j.capabilities) ? j.capabilities : [];
    const progress = typeof j.progress === "number" ? `${Math.round(j.progress * 100)}% done` : "";
    const actions = jobGrantActions(j, grants);
    if (live) {
      actions.push(
        button(
          "Cancel",
          async () => {
            if (
              !confirm(
                `Cancel "${j.label || j.id}"?\n\n` +
                  "Cancelling works mid-step and a cancelled job is not " +
                  "resumable — it starts again from the beginning or not at all."
              )
            ) {
              return;
            }
            try {
              await invoke("brain_cancel_job", { id: String(j.id) });
              toast("Cancelled.", "ok");
              await load(["jobs"], { quiet: true });
              render("work");
            } catch (error) {
              toast(String((error && error.message) || error), "bad");
            }
          },
          { danger: true }
        )
      );
    }
    return row({
      // A parked job that is waiting on the owner says so in its tag; the
      // raw state is what colours it.
      tag: grant ? "waiting for you" : jobState,
      state: jobState,
      title: String(j.label || j.handler || j.id || "(job)"),
      meta: [
        grant ? `wants: ${fallbackTitle(grant.action || "that")} — one answer, for this job only` : "",
        answered ? "answered; it carries on at the next background check" : "",
        // The frozen capability set, shown because it is the promise: it was
        // fixed when the job was created and it cannot grow.
        caps.length ? `frozen capabilities: ${caps.join(", ")}` : "no capabilities",
        j.tainted ? "tainted — this job read private data and stays local" : "",
        j.private ? "private — the phone is not shown what this is working on" : "",
        [ago(j.created), j.result_summary || j.error || "", progress].filter(Boolean).join(" · "),
      ],
      actions,
    });
  };

  // The task board (task-board.js, off by default): four lanes with
  // counts over the same jobs; a chosen lane shows only its jobs below.
  const board = boardOn();
  if (!board) boardLane = null;
  const shown = board ? inLane(list, boardLane) : list;
  // Board off: the whole list, split by the shared predicate as before.
  const { needs, quiet } = board ? partitionJobs(shown) : partitionJobs(list);
  // What `rows()` used to do for this container, now done explicitly: the card
  // is a form, then up to two sections, then the task list. There is no
  // "Needs you" node at all when `needs` is empty - zero pixels, not an empty
  // box - and no bar when there is nothing quiet to fold away.
  dom.jobs.replaceChildren();
  // The way in sits above the list, so starting a job is not something the
  // owner has to know to look for at the bottom.
  dom.jobs.append(renderJobStart(body));
  if (board) {
    dom.jobs.append(renderBoard(document, laneCounts(list, boardCards), boardLane, (lane) => {
      boardLane = lane;
      renderJobs();
    }));
  }
  if (needs.length) dom.jobs.append(renderNeedsYou(needs, paintJob));
  if (quiet.length) dom.jobs.append(renderQuietBar(quiet, paintJob));
  if (!list.length) dom.jobs.append(el("p", "empty", "No background jobs."));
  else if (!shown.length) dom.jobs.append(el("p", "empty", "Nothing in this lane."));
  // Appended AFTER the Long Fuse list is painted, so this adds a section to
  // the same card without touching a line of the code above. Rebuilding it on
  // every render is why this is here and not in a render of its own.
  dom.jobs.append(renderTaskList());
}

// The Undo shelf that stood here (it read `/api/undo`) was retired
// on 2026-12-13: nothing ever put an entry on it (jarvis_undo.py's record()
// has no caller). A change is undone from under the answer that made it
// instead - the Atlas bar's Undo button (undo-change.js, jarvis_receipts.py).

/**
 * "Activity" - past approvals, read-only (ease-of-use audit, 2026-09-27,
 * row 11): title, Approved/Denied/Timed out, when, and which device. Never
 * sharing a list with a WAITING
 * card - this reads `gate_history`, its own section (brain/routes.rs), which
 * is the SAME `/api/pending` the stream already polls for the live queue,
 * asked for again so this pane can show the `history` half of that answer -
 * the half the stream's own polling loop reads and discards, because an
 * already-decided row must never be mistaken for one still waiting.
 *
 * What each row shows, and what could and could not be confirmed against
 * this repository (`jarvis_gate.py` itself is not in it - see the module
 * note on this file's `history` handling, and JARVIS-API.md section 3):
 *
 * - title: `notice.title`, else the same action-name fallback a live card
 *   with no notice uses ([fallbackTitle], card-words.js) - confirmed safe
 *   for a lock screen either way, since neither reads `detail` or `prompt`.
 * - outcome: the row's `state` (confirmed values: `approved`, `denied`,
 *   `expired` - backend/test_gate_outcome.py's docstring) or `outcome`
 *   (`timed_out`, the Verdict-level name for the same event); anything else
 *   reads as "Not reported" rather than a guess.
 * - device: `decided_by` (a real column - backend/gate-outcome.patch reads
 *   `row["decided_by"]`), else `device`, else `by`; ASSUMED to be "this PC"
 *   or "another device", the two words every other approval-adjacent route
 *   in this codebase already sends (focus.patch, power-mode.patch,
 *   task-control.patch, note-capture.patch) - not confirmed for the gate's
 *   own history rows. A row with none of the three says nothing about a
 *   device rather than inventing one.
 */
function renderActivity() {
  const body = state.data.gate_history || {};
  const why = unavailable("gate_history");
  if (why) return rows(dom.activity, [], null, whyNode("gate_history"));
  const history = Array.isArray(body.history) ? body.history : [];
  const sorted = [...history].sort((a, b) => activityWhen(b) - activityWhen(a));

  const filterDecision = state.activityFilterDecision || "all";
  const filtered = sorted.filter((h) => {
    if (filterDecision === "all") return true;
    const outcome = activityOutcome(h).toLowerCase().replace(" ", "_");
    return outcome === filterDecision;
  });

  if (dom.activityFilters) {
    const filterRow = el("div", "activity-filters", "");
    filterRow.style.display = "flex";
    filterRow.style.gap = "8px";
    filterRow.style.marginBottom = "8px";
    const decisions = [
      { id: "all", label: "All" },
      { id: "approved", label: "Approved" },
      { id: "denied", label: "Denied" },
      { id: "timed_out", label: "Timed out" },
    ];
    for (const d of decisions) {
      const btn = el("button", "btn btn-subtle", d.label);
      if (filterDecision === d.id) {
        btn.style.fontWeight = "bold";
        btn.dataset.active = "true";
      }
      btn.onclick = () => {
        state.activityFilterDecision = d.id;
        renderActivity();
      };
      filterRow.append(btn);
    }
    dom.activityFilters.replaceChildren(filterRow);
  }

  rows(
    dom.activity,
    filtered,
    (h) => {
      const outcome = activityOutcome(h);
      const device = decidedWhere(h.decided_by || h.device || h.by);
      const when = activityWhen(h);
      const summary = (h.notice && h.notice.summary) || h.summary || h.detail_one_line || h.what || "";
      const meta = [outcome];
      if (summary) meta.push(summary);
      meta.push([device, when ? ago(when) : ""].filter(Boolean).join(" · "));
      return row({
        tag: outcome.toLowerCase(),
        state: outcome === "Approved" ? "ok" : outcome === "Denied" ? "bad" : "warn",
        title: (h.notice && h.notice.title) || fallbackTitle(h.action),
        meta: meta,
      });
    },
    "Nothing decided yet."
  );
}

/** Where a card was answered, in plain words. The gate stores which part of
 * the app answered (`desktop_spotlight`, `hud`): that is never shown.
 * Mirrors `deviceWords` in the phone's GateHistory.kt. */
function decidedWhere(value) {
  const raw = String(value || "").trim();
  const d = raw.toLowerCase();
  if (d === "hud" || d.startsWith("desktop")) return "on the PC";
  if (d === "phone") return "on the phone";
  return d.includes("_") ? "" : raw;
}

/** `approved` / `denied` / `expired` (approvals.state) or `timed_out`
 * (Verdict.outcome) - both accepted, since which one `history()` rows
 * actually carry could not be confirmed. Anything else: "Not reported",
 * never a guess. */
function activityOutcome(h) {
  const state = String(h.state || h.outcome || "").toLowerCase();
  if (state === "approved") return "Approved";
  if (state === "denied") return "Denied";
  if (state === "expired" || state === "timed_out") return "Timed out";
  return "Not reported";
}

/** When to show: the decision time if the row has one, else when it was raised.
 *
 * The gate's `history()` row carries `created`/`decided`; since 2026-10-24 it
 * also carries the same two values as `created_at`/`decided_at`. Read either
 * name, the alias first, so a newer PC and an older one both show the decision
 * time instead of the raise time. */
function activityWhen(h) {
  const decided = Number(h.decided_at ?? h.decided);
  if (Number.isFinite(decided) && decided > 0) return decided;
  const created = Number(h.created_at ?? h.created);
  return Number.isFinite(created) && created > 0 ? created : 0;
}

/**
 * "Tool history" - under Activity (the owner's question of 2026-12-27):
 * which tools are on or off, how often each was used in the last 90 days, and
 * the latest on/off changes. Read-only: `GET /api/tools/history`
 * (jarvis_brain_reads.py). Switching a tool stays in Settings.
 */
function renderToolHistory() {
  const box = dom.toolHistory;
  const why = unavailable("tool_history");
  if (why) return box.replaceChildren(whyNode("tool_history"));
  const body = state.data.tool_history || {};
  if (body.withheld) return box.replaceChildren(el("p", "empty", body.why || "Hidden."));
  const tools = Array.isArray(body.tools) ? body.tools : [];
  if (!body.ok || !tools.length) {
    return box.replaceChildren(el("p", "empty", body.error || "No tool history yet."));
  }
  const on = tools.filter((t) => t.on);
  const used = tools.filter((t) => t.used > 0);
  const shown = tools.filter((t) => t.on || t.used > 0);
  const rest = tools.filter((t) => !t.on && !(t.used > 0));

  const parts = [el("p", "note",
    `${on.length} on, ${tools.length - on.length} off. ` +
    `${used.length} used in the last ${body.days} days.`)];
  if (body.logging === false) {
    parts.push(el("p", "empty", "Logging is off on this PC, so new use is not recorded."));
  }
  const changes = (Array.isArray(body.changes) ? body.changes : []).slice(0, 5);
  for (const c of changes) {
    parts.push(el("p", "row-meta",
      `${c.label} turned ${c.on ? "on" : "off"} · ${ago(c.at)}`));
  }

  const details = el("details", "tool-history-list");
  details.open = Boolean(state.toolHistoryOpen);
  details.addEventListener("toggle", () => { state.toolHistoryOpen = details.open; });
  details.append(el("summary", "", "Every tool"));
  for (const t of shown) {
    const meta = [t.used > 0
      ? `Used ${t.used === 1 ? "once" : `${t.used} times`}, last ${ago(t.last_used)}`
      : "Not used"];
    if (t.failed > 0) meta.push(`${t.failed} failed`);
    details.append(row({
      tag: t.on ? "on" : "off",
      state: t.failed > 0 ? "warn" : t.on ? "ok" : undefined,
      title: t.label,
      meta: meta.join(" · "),
    }));
  }
  if (rest.length) {
    details.append(el("p", "row-meta",
      `Off and not used (${rest.length}): ${rest.map((t) => t.label).join(", ")}`));
  }
  parts.push(details, el("p", "note", body.note || ""));
  box.replaceChildren(...parts);
}

/* ==========================================================================
   Trust
   ========================================================================== */

function renderContentRisk() {
  const body = state.data.content_risk || {};
  const why = unavailable("content_risk");
  dom.contentRisk.replaceChildren();
  if (why) return dom.contentRisk.append(whyNode("content_risk"));

  const rush = body.rush;
  const banner = el(
    "div",
    "row-item",
    ""
  );
  banner.replaceChildren();
  const tag = el("span", "row-tag", rush ? "latched" : "clear");
  tag.dataset.state = rush ? "bad" : "ok";
  banner.append(tag);
  const main = el("div", "row-main");
  if (rush) {
    main.append(
      el(
        "span",
        "row-title",
        "A rush latch is active — outside text tried to hurry a decision."
      )
    );
    // The attacker's own words, quoted, because showing them is the point.
    const said = rush.phrase || rush.quote; // either name, as in the rush strip
    if (said) main.append(el("span", "row-meta", `“${said}”`));
    if (rush.source) main.append(el("span", "row-meta", `from ${rush.source}`));
    main.append(
      el(
        "span",
        "row-meta",
        "It expires on its own. There is deliberately no control here that clears it."
      )
    );
  } else {
    main.append(el("span", "row-title", "No rush latch active."));
  }
  banner.append(main, el("div", "row-actions"));
  const wrap = el("div", "rows");
  wrap.append(banner);
  dom.contentRisk.append(wrap);

  const pins = Array.isArray(body.pins) ? body.pins : [];
  dom.contentRisk.append(el("h3", "inspector-sub", "Pinned text"));
  const pinBox = el("div");
  rows(
    pinBox,
    pins,
    (p) =>
      row({
        tag: "pinned",
        state: "ok",
        title: String(p.name || p.source || "(pinned)"),
        meta: [p.kind || "", p.at ? ago(p.at) : "", p.digest ? `digest ${String(p.digest).slice(0, 12)}` : ""],
        actions: [],
      }),
    "Nothing pinned. A skill or MCP tool description is pinned when a person has read its full current text."
  );
  dom.contentRisk.append(pinBox);
}

function renderLedger() {
  const body = state.data.ledger || {};
  const why = unavailable("ledger");
  dom.ledger.replaceChildren();
  if (why) return dom.ledger.append(whyNode("ledger"));

  const dl = el("dl", "kv");
  const add = (k, v) => {
    if (v === undefined || v === null || v === "") return;
    dl.append(el("dt", "", k), el("dd", "", v));
  };
  add("Entries", body.entries);
  add("Head", body.head ? String(body.head).slice(0, 20) + "…" : "");
  add("Head sequence", body.head_seq);
  add("Last entry", body.head_ts ? ago(body.head_ts) : "");
  add("With payload", body.with_payload);
  add("Metadata only", body.no_payload);
  add("Redacted", body.redacted);
  add("Expired", body.expired);
  dom.ledger.append(dl);

  const anchors = Array.isArray(body.anchors) ? body.anchors : [];
  dom.ledger.append(el("h3", "inspector-sub", "Anchors"));
  const box = el("div");
  rows(
    box,
    anchors.slice(-8).reverse(),
    (a) =>
      row({
        tag: a.mac_ok ? "verified" : "unverified",
        state: a.mac_ok ? "ok" : "bad",
        title: `seq ${a.seq ?? "—"}`,
        meta: [a.hash ? String(a.hash).slice(0, 24) + "…" : "", a.ts ? ago(a.ts) : ""],
        actions: [],
      }),
    "No anchors written yet."
  );
  dom.ledger.append(box);
}

/* ==========================================================================
   Watch
   ========================================================================== */

function renderWatch() {
  const body = state.data.watch || {};
  const why = unavailable("watch");
  if (why) return rows(dom.watch, [], null, whyNode("watch"));

  const head = el("p", "note");
  head.textContent = [
    `${body.topics ?? 0} topics · ${body.tracking ?? 0} repositories known`,
    body.rate_limit || "",
  ]
    .filter(Boolean)
    .join(" · ");

  const list = Array.isArray(body.list) ? body.list : [];
  const box = el("div");
  rows(
    box,
    list,
    (t) =>
      row({
        tag: t.error ? "error" : "watching",
        state: t.error ? "bad" : "ok",
        title: String(t.name || ""),
        meta: [
          t.query && t.query !== t.name ? `query: ${t.query}` : "",
          t.error ? String(t.error) : "",
          [t.checked ? `checked ${ago(t.checked)}` : "never checked",
           t.notify ? "notify on" : "notify off"].join(" · "),
        ],
        actions: [
          button(
            "Forget",
            async () => {
              if (
                !confirm(
                  `Forget "${t.name}"?\n\nEverything remembered about this topic ` +
                    "goes with it — which repositories were already seen, and what " +
                    "was already reported. Adding it back starts from nothing."
                )
              ) {
                return;
              }
              try {
                await invoke("brain_watch_remove", { name: String(t.name) });
                toast(`Forgot ${t.name}.`, "ok");
                await load(["watch", "watch_report"], { quiet: true });
                render("watch");
              } catch (error) {
                toast(String((error && error.message) || error), "bad");
              }
            },
            { danger: true }
          ),
        ],
      }),
    "No topics watched."
  );
  dom.watch.replaceChildren(head, box);
}

function renderWatchReport() {
  const body = state.data.watch_report || {};
  const why = unavailable("watch_report");
  if (why) return rows(dom.watchReport, [], null, whyNode("watch_report"));
  // `GET /api/watch/report` serves {available, new, updated, count, topics,
  // note} and splits its rows by `kind`; the module's own consumer reads
  // `peek["new"] + peek["updated"]`, in that order (jarvis_watch.py:524).
  // Checked against the owner's running backend on 2026-10-09: `findings` and
  // `items` are not in the payload at all, and this read only those two - so
  // `findings` was always [] and the block drew "Nothing new since you last
  // marked the list read." over a list it had never read. A permanent false
  // all-clear on the SUCCESS path, with the badge above free to say
  // "Watches · 3 new" at the same moment - the notification all-clear of #128
  // on a security-watch list.
  const servedByBackend = Array.isArray(body.new) || Array.isArray(body.updated);
  const findings = servedByBackend
    ? [...(body.new || []), ...(body.updated || [])]
    : Array.isArray(body.findings)
      ? body.findings
      : Array.isArray(body.items)
        ? body.items
        : null;

  // A 200 whose body is a shape nobody here knows is NOT a report of nothing
  // new. The empty sentence is the reassuring one, so it is not borrowed for a
  // read that did not happen: the block says so instead (2026-10-09). The list
  // stays readable if a future backend renames these keys, so this is drift
  // made visible, not drift made fatal.
  if (findings === null) {
    dom.watchSeen.disabled = true;
    return rows(dom.watchReport, [], null,
      el("p", "empty failed", "Could not read what is new: your PC's Atlas sent a " +
        "list this window does not recognise."));
  }

  dom.watchSeen.disabled = findings.length === 0;

  rows(
    dom.watchReport,
    findings,
    (f) => {
      // "none stated" means no permission, not "probably fine" — so an absent
      // licence is rendered as a warning, not as a blank. `jarvis_watch.py:492`
      // sends exactly those two words for a repository with no licence file, and
      // the filter below used to test only `none|unknown|null`, so an
      // unlicensed repository was drawn as a settled `none stated` and this
      // warning never appeared (2026-10-09).
      const licence = String(f.licence || f.license || "").trim();
      const stated = licence && !/^(none|none stated|unknown|null)$/i.test(licence);
      return row({
        tag: stated ? licence : "no licence",
        state: stated ? "ok" : "warn",
        // `repo` is what the route serves for a repository
        // (jarvis_watch.py:489); it used to be titled "(repository)" always.
        title: String(f.repo || f.full_name || f.name || "(repository)"),
        meta: [
          String(f.descr || f.description || ""),
          [
            f.stars !== undefined ? `★ ${f.stars}` : "",
            f.topic ? `topic: ${f.topic}` : "",
            f.archived ? "archived" : "",
            stated ? "" : "no licence stated - no permission to use it",
          ]
            .filter(Boolean)
            .join(" · "),
          f.note ? `scanner: ${f.note}` : "",
        ],
        actions: [],
      });
    },
    "Nothing new since you last marked the list read."
  );
}

/* ==========================================================================
   Live
   ========================================================================== */

// ---------------------------------------------------------------------------
// The two numbers behind the budget (2026-10-08)
// ---------------------------------------------------------------------------
// How many times a day Atlas may speak up unasked, and when the brief
// arrives. DOWN is instant; UP is a loosening, so the backend puts one
// approval card to the owner before it writes anything. That is why the
// sentence under the two pickers is the backend's own (`said`, or its refusal
// in the owner's words) rather than a guess made here, and why nothing is
// written locally: the answer comes back from the PC that holds the file.
const BUDGET_CHOICES = [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 16, 20, 24];

/** An hour as the owner reads a clock: "8 pm (20:00)", "midnight (00:00)". */
function budgetHourWords(h) {
  const clock = String(h).padStart(2, "0") + ":00";
  if (h === 0) return `midnight (${clock})`;
  if (h === 12) return `noon (${clock})`;
  return `${h % 12} ${h < 12 ? "am" : "pm"} (${clock})`;
}

function fillBudgetPickers() {
  if (!dom.budgetPerDay || dom.budgetPerDay.options.length) return;
  for (const n of BUDGET_CHOICES) {
    const option = el("option", "", n === 0 ? "not at all" : `${n} times a day`);
    option.value = String(n);
    dom.budgetPerDay.append(option);
  }
  for (let h = 0; h < 24; h++) {
    const option = el("option", "", budgetHourWords(h));
    option.value = String(h);
    dom.budgetHour.append(option);
  }
}

/** Asks the PC to change one of the two numbers, and says what it answered. */
async function setAttentionLimit(body) {
  if (!dom.budgetSetNote) return;
  dom.budgetSetNote.textContent = "Saving…";
  try {
    const out = await TAURI.core.invoke("set_attention_limits", body);
    dom.budgetSetNote.textContent = (out && out.said) || "Done.";
  } catch (err) {
    dom.budgetSetNote.textContent = String((err && err.message) || err);
  }
}

/** Work's "Open the Story desk": opens that window, and says why if it cannot. */
function wireStoriesDoor() {
  const open = $("stories-open");
  const note = $("stories-open-note");
  if (!open || !note) return;
  open.addEventListener("click", async () => {
    note.textContent = "";
    try {
      await invoke("open_stories");
    } catch (error) {
      note.textContent = String((error && error.message) || error);
    }
  });
}

function wireBudgetPickers() {
  fillBudgetPickers();
  if (dom.budgetPerDay) {
    dom.budgetPerDay.addEventListener("change", () =>
      setAttentionLimit({ spokenPerDay: Number(dom.budgetPerDay.value) })
    );
  }
  if (dom.budgetHour) {
    dom.budgetHour.addEventListener("change", () =>
      setAttentionLimit({ digestHour: Number(dom.budgetHour.value) })
    );
  }
}

/** Puts the numbers the PC holds into the pickers, without fighting a click. */
function syncBudgetPickers(attention) {
  if (!attention || !attention.known) return;
  if (dom.budgetPerDay && document.activeElement !== dom.budgetPerDay) {
    const want = String(attention.limit);
    // A budget the settings file holds that is not one of the picks - a
    // hand-typed 9, say - still has to be selectable, so it is added rather
    // than silently showing a different number.
    if (![...dom.budgetPerDay.options].some((o) => o.value === want)) {
      const option = el("option", "", `${attention.limit} times a day`);
      option.value = want;
      dom.budgetPerDay.append(option);
    }
    dom.budgetPerDay.value = want;
  }
  if (dom.budgetHour && document.activeElement !== dom.budgetHour) {
    dom.budgetHour.value = String(attention.digestHour);
  }
}

function renderLive() {
  const link = currentLink();
  const attention = link.attention;

  // The same answer the tray paints, from the same function — including
  // `approval` and `standby`, which the arbiter's own `face_state` does not
  // compose because they are UI precedence rather than its business.
  const face = surfaceState(link);
  dom.nowFace.dataset.face = face;
  dom.nowActivity.textContent = face;
  dom.nowPower.textContent = link.connected
    ? `power: ${link.power}${link.powerSetBy ? ` · ${link.powerSetBy}` : ""}`
    : link.error || "offline";

  const status = state.data.status || {};
  dom.nowKv.replaceChildren();
  const add = (k, v) => {
    if (v === undefined || v === null || v === "") return;
    dom.nowKv.append(el("dt", "", k), el("dd", "", v));
  };
  add("Model", status.model || status.current_model);
  add("Lane", status.lane || status.route);
  add("Approvals waiting", link.approvals);
  add("Stream", link.connected ? (link.stale ? "connected, stale" : "live") : "down");
  add("Last event", link.lastId || "");

  // The budget as pips, one per interruption. Spent ones go flat; when the
  // budget is blocked outright — Quiet, Standby, a locked session, muted — the
  // remaining pips go grey too, because "four left" is not true then.
  dom.budget.replaceChildren();
  if (attention.known) {
    const blocked = Boolean(attention.blockedBy);
    dom.budget.dataset.blocked = String(blocked);
    for (let i = 0; i < Math.max(attention.limit, 1); i++) {
      const pip = el("span", "pip");
      pip.dataset.spent = String(i < attention.spent);
      dom.budget.append(pip);
    }
    dom.budgetNote.textContent = blocked
      ? `Silent — ${attention.blockedBy}. ${attention.pending} waiting to be told.`
      : `${attention.remaining} of ${attention.limit} spoken interruptions left today · ` +
        `${attention.pending} waiting to be told`;
  } else {
    dom.budgetNote.textContent = "The interruption budget has not been read yet.";
  }
  syncBudgetPickers(attention);
}

function pushTrace(frame) {
  const now = new Date();
  const time =
    String(now.getHours()).padStart(2, "0") +
    ":" +
    String(now.getMinutes()).padStart(2, "0") +
    ":" +
    String(now.getSeconds()).padStart(2, "0");

  const kind = String((frame && frame.kind) || "event");
  let body = "";
  const data = (frame && frame.data) || {};
  if (kind === "activity") {
    // Two shapes are in the wild: the state at the top level, and the rebuilt
    // bus's `note()` shape, `{key, value: {state, detail}}`. The detail is
    // what the tool loop announces ("Using calculator..."), so show it.
    const value = data.value && typeof data.value === "object" ? data.value : {};
    const state = String(data.state || value.state || "");
    const detail = String(data.detail || data.activity_detail || value.detail || "");
    body = detail ? `${state} · ${detail}` : state;
  } else if (kind === "step") body = stepText(data);
  else if (kind === "attention") {
    body = `remaining ${data.remaining ?? "?"} · pending ${data.pending ?? "?"}` +
      (data.banked ? " · banked" : "") +
      (data.blocked_by ? ` · ${data.blocked_by}` : "");
  } else if (kind === "approval") body = `${data.count ?? "?"} waiting`;
  else if (kind === "proposal") {
    // The extractor now runs on its own, after a conversation goes quiet, so
    // the review queue fills having asked nobody. Without this branch the
    // event landed in the generic `else` below and read as a raw id array —
    // a doorbell ringing into an empty room, which is the exact defect the
    // backend patch that added the event was written to fix elsewhere.
    //
    // Count only. The event deliberately carries no fact text (a proposal
    // quotes whatever produced it), so there is nothing here to render but
    // the number, and the memory pane is where you go to read them.
    const n = data.count ?? (Array.isArray(data.value) ? data.value.length : "?");
    body = n === 0 ? "review queue empty" : `${n} to review`;
  } else if (kind === "memory_saved") {
    // Automatic learning saved something: how many, never the words (the
    // event carries ids only - JARVIS-API.md section 19).
    const n = savedIds(data).length;
    body = rememberedLine(n) || "saved nothing";
  } else if (kind === "deep") {
    // The id and how it ended - never the question or the answer.
    body = `question ${String(data.id || "?")} ${String(data.state || "")}`.trim();
  } else if (kind === "live") {
    // Atlas Live's session (jarvis_live.status(): fixed words and numbers,
    // never anything said), in one readable line rather than raw JSON (the
    // Live review, 2026-09-28).
    body = liveTraceLine(data);
  } else if (kind === "hello") {
    body = `resumed from ${data.resumed_from ?? 0}${data.stale ? " · STALE" : ""}`;
  } else {
    const value = data.value !== undefined ? data.value : data.title || data.key;
    body = value === undefined ? JSON.stringify(data).slice(0, 120) : String(value);
  }

  state.trace.push({ time, kind, body });
  // Bounded: this window can be left open for a day, and an unbounded list of
  // DOM nodes is a leak with a nice name.
  if (state.trace.length > 300) state.trace.splice(0, state.trace.length - 300);

  if (state.view !== "now") return;
  const li = el("li");
  li.append(
    el("span", "trace-time", time),
    el("span", "trace-kind", kind),
    el("span", "trace-body", body)
  );
  dom.trace.append(li);
  while (dom.trace.childElementCount > 300) dom.trace.firstElementChild.remove();
  dom.trace.scrollTop = dom.trace.scrollHeight;
}

/** A `live` event (Atlas Live's status) as one line. */
function liveTraceLine(s) {
  const d = s && typeof s === "object" ? s : {};
  if (d.on === true) {
    const where = d.device === "desktop" ? "this PC" : d.device === "phone" ? "the phone" : "a device";
    const parts = [`Atlas Live on ${where}`];
    if (Number.isInteger(d.minutes_left)) parts.push(`${d.minutes_left} min left`);
    const why = d.muted ? d.muted_words : d.paused ? d.pause_words : d.hint_words;
    if (why) parts.push(String(why));
    return parts.join(" · ");
  }
  if (d.state === "ended") return `Atlas Live ended${d.ended_words ? `: ${d.ended_words}` : ""}`;
  return "Atlas Live off";
}

// stepText now lives in step-words.js, shared with the Atlas bar
// (item 10, UI-AUDIT-2026-09-26.md).

function repaintTrace() {
  dom.trace.replaceChildren();
  for (const t of state.trace) {
    const li = el("li");
    li.append(
      el("span", "trace-time", t.time),
      el("span", "trace-kind", t.kind),
      el("span", "trace-body", t.body)
    );
    dom.trace.append(li);
  }
  dom.trace.scrollTop = dom.trace.scrollHeight;
}

/* ==========================================================================
   The galaxy
   --------------------------------------------------------------------------
   A force-directed layout, simulated to a stop and then drawn statically.

   Two decisions worth stating. First, the layout runs for a bounded number of
   cooling ticks and then freezes: a graph that jiggles for ever is harder to
   read and burns a core on a window that may be left open all day. The
   assembly is visible while it settles, which is the one moment of spectacle
   this view gets.

   Second, repulsion uses a uniform grid rather than every-pair. The node count
   is set by how much the owner's memory store knows, not by anything the UI
   controls, so O(n²) is a cliff somebody eventually falls off.
   ========================================================================== */

/**
 * A group is a hue AND a form, because ten hues cannot encode ten categories.
 *
 * The old ten-colour map measured CIEDE2000 6.0 between `core` and `cluster`
 * in normal vision — under the visual spec's own "obviously different at arm's
 * length" line before any colour blindness — and 1.0 under deuteranopia, which
 * is the spec's own word for indistinguishable. High contrast gave the two the
 * same hex outright.
 *
 * Five hues each carry two groups, told apart by whether the node is a filled
 * disc or a hollow ring. The pairs are semantically adjacent, so a misread
 * costs the least: a pet mistaken for a person is a smaller error than a
 * person mistaken for a place. Form is not a theme concern — it is a fact
 * about what the group is — so it lives here and not in theme.css.
 *
 * Since 2026-09-28 the groups are the kinds of people and things
 * (galaxy-view.js); the same five hues and two forms, so every contrast and
 * colour-blindness check on them (themecheck.mjs, distinct.mjs) still holds.
 */
const GROUP_STYLE = {
  person: ["--node-h1", "disc"],
  pet: ["--node-h1", "ring"],
  place: ["--node-h2", "disc"],
  organisation: ["--node-h2", "ring"],
  project: ["--node-h3", "disc"],
  thing: ["--node-h3", "ring"],
  other: ["--node-h5", "ring"],
};

/** Unknown groups get the last hue as a ring, which reads as "other". */
function styleFor(group) {
  return GROUP_STYLE[group] || ["--node-h5", "ring"];
}

const view = { x: 0, y: 0, scale: 1 };
let sim = null;
let hovered = null;
let selected = null;
const hiddenGroups = new Set();
/** "Find a name": every match, and which one is shown (findInGalaxy). */
const galaxyFind = { hits: [], at: 0 };

/**
 * Node colours, cached.
 *
 * This is called once per node inside `draw()`, and `draw()` can run many times
 * per displayed frame. `getComputedStyle` per node per frame was a style query,
 * a string allocation and a trim for every dot on screen. The cache is cleared
 * whenever the theme changes and whenever a new graph is loaded, which are the
 * only two moments the answer can move.
 */
const colourCache = new Map();
function colourFor(group) {
  let hit = colourCache.get(group);
  if (hit !== undefined) return hit;
  const token = styleFor(group)[0];
  hit = getComputedStyle(dom.root).getPropertyValue(token).trim() || "#888";
  colourCache.set(group, hit);
  return hit;
}

/** Draws one node in its group's form. A ring is stroked, a disc is filled. */
function drawNode(ctx, x, y, r, group, colour) {
  if (styleFor(group)[1] === "ring") {
    // Stroked inside the radius so a ring and a disc of the same group read as
    // the same size — otherwise the ring looks like a bigger node.
    ctx.strokeStyle = colour;
    ctx.lineWidth = Math.max(1.4, r * 0.42);
    ctx.beginPath();
    ctx.arc(x, y, Math.max(1, r - ctx.lineWidth / 2), 0, Math.PI * 2);
    ctx.stroke();
    ctx.lineWidth = 1;
    return;
  }
  ctx.fillStyle = colour;
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fill();
}

/**
 * Coalesces redraws onto the frame.
 *
 * `pointermove` fires at the mouse's polling rate — 125Hz typically, 1000Hz on
 * a gaming mouse — and every handler used to call `draw()` directly, so the
 * renderer could be asked to draw sixteen times per displayed frame. Every
 * input path goes through here instead.
 */
let drawQueued = false;
// The four theme tokens the canvas paints with. Cached because reading them
// is a forced style recalc and they change only when the theme does.
let _ink = null;
function themeInk() {
  if (_ink) return _ink;
  const css = getComputedStyle(dom.root);
  const edge = css.getPropertyValue("--edge").trim() || "rgba(140,165,190,0.22)";
  _ink = {
    edge,
    edgeActive: css.getPropertyValue("--edge-active").trim() || edge,
    text: css.getPropertyValue("--text").trim() || "#fff",
    faint: css.getPropertyValue("--text-faint").trim() || "#888",
  };
  return _ink;
}

function invalidate() {
  if (drawQueued) return;
  drawQueued = true;
  requestAnimationFrame(() => {
    drawQueued = false;
    draw();
  });
}

/** An empty canvas with a sentence, and a button when there is one to press. */
function graphEmptyWith(words, action = null) {
  if (sim) cancelAnimationFrame(sim);
  sim = null;
  dom.graphEmpty.hidden = false;
  dom.graphEmptyText.textContent = words;
  dom.graphEmptyActions?.replaceChildren(...(action ? [action] : []));
  // A plain count, never the raw em dash an empty canvas used to print
  // (Q13, 2026-11-09: no raw "—" as an empty state). Zero names is the truth
  // here - every empty reason above says WHY there are none.
  dom.graphStat.textContent = "0 names";
  dom.legend.replaceChildren();
  dom.inspector.hidden = true;
  galaxyPanel.clear();
  selected = null;
  state.graph = null;
  draw();
}

function renderGraph() {
  const why = unavailable("memory_entities");
  if (why) {
    graphEmptyWith(why);
    return;
  }
  const view = readEntities(state.data.memory_entities);
  if (view.hidden) {
    // "Windows Hello for memory lists and chat history": Rust took the
    // names out (lock/rules.rs); nothing of them reaches this page.
    const n = view.hiddenCount;
    graphEmptyWith(n
      ? `${n} ${n === 1 ? "name" : "names"}, hidden until Windows Hello confirms it is you.`
      : "Hidden until Windows Hello confirms it is you.",
      button("Show", revealPrivate,
        { title: "Asks Windows Hello - your PIN, fingerprint or face - then shows the names." }));
    return;
  }
  if (!view.available) {
    graphEmptyWith("This PC's Atlas cannot list the people and things in its memory yet. " +
      "Run apply-patches.ps1 on the PC to update it.");
    return;
  }
  const { nodes, links } = buildEntityGraph(view);
  if (!nodes.length) {
    graphEmptyWith("No people or things yet. They appear here as Atlas saves facts that name them.");
    return;
  }
  // The cap again, here. buildEntityGraph already ordered and cut the list
  // (galaxy-view.js), so this slice changes nothing today - it cannot be made
  // to fail, and it is not the cap the picture relies on. It is the bound on
  // what the ring, the signature and the "N names" line can be handed if a
  // caller ever hands this function a node list it built itself; every name
  // is a real button over the picture (galaxy-constellation.js), so the bound
  // is what keeps the tab usable.
  const drawn = nodes.length > MAX_RENDERED_NODES
    ? nodes.slice(0, MAX_RENDERED_NODES)
    : nodes;
  dom.graphEmpty.hidden = true;
  dom.graphEmptyActions?.replaceChildren();

  const byId = new Map();
  const N = drawn.map((n, i) => {
    // A deterministic ring start rather than random: the same graph lays out
    // the same way twice, so the picture the owner learns stays learnable.
    const a = (i / drawn.length) * Math.PI * 2;
    const r = 40 + (i % 9) * 26;
    const node = {
      id: n.id,
      entityId: n.entityId,
      label: n.label,
      group: n.group,
      // Dot size: how many saved facts name it (radiusOf).
      weight: Math.max(1, n.weight),
      facts: n.weight,
      // Newest first: "Facts behind this dot" reads their words by id.
      factIds: n.factIds,
      aliases: n.aliases,
      also: n.also,
      // Most facts first: the names worth labelling at a glance.
      rank: i,
      x: Math.cos(a) * r,
      y: Math.sin(a) * r,
      vx: 0,
      vy: 0,
      deg: 0,
    };
    byId.set(node.id, node);
    return node;
  });
  const L = [];
  for (const l of links) {
    const s = byId.get(l.source);
    const t = byId.get(l.target);
    if (!s || !t || s === t) continue;
    s.deg++;
    t.deg++;
    L.push({ s, t, shared: l.shared, kind: sharedWords(l.shared) });
  }

  colourCache.clear();
  // Same node set as last time? Keep the settled positions. Clicking Galaxy
  // used to replay 1.3s of assembly on every visit, which is charming once and
  // an obstacle by the tenth time. Refresh still re-lays it out, so the
  // spectacle is one click away and never imposed.
  const signature = drawn.map((n) => n.id).join("\u0000");
  const settled = state.graph && state.graph.signature === signature
    ? new Map(state.graph.nodes.map((n) => [n.id, n]))
    : null;
  if (settled) {
    for (const n of N) {
      const was = settled.get(n.id);
      if (was) { n.x = was.x; n.y = was.y; }
    }
  }

  state.graph = { nodes: N, links: L, byId, signature, layoutToken: `${++layoutCount}:${signature}` };
  selected = null;
  dom.inspector.hidden = true;
  galaxyPanel.clear();
  buildLegend();
  // When the cap dropped names, say so: "240 of 648 names" is honest, and
  // "240 names" would read as "these are all the names Atlas knows". A list
  // inside the cap reads exactly as it always did.
  const total = Array.isArray(view.entities) ? view.entities.length : drawn.length;
  const names = drawn.length < total
    ? `${drawn.length} of ${total} names`
    : `${N.length} ${N.length === 1 ? "name" : "names"}`;
  dom.graphStat.textContent =
    `${names} · ${L.length} ${L.length === 1 ? "link" : "links"}`;
  // A search typed before this read finds its matches in the new picture.
  galaxyFind.hits = [];
  if (dom.graphSearch.value.trim()) findInGalaxy({ keepAt: true });
  if (placeActivePresetSafely()) {
    // A flat layout stays chosen across a refresh: the new node list is placed
    // by the same pure layout, never dropped back into the physics assembly.
    if (settled) fitCanvas();
    // A wider margin than the constellation uses: a flat layout puts names on
    // its outer ring/rows, and their labels must not be clipped by the stage.
    fitToContent({ pad: LABEL_FIT_PAD });
    draw();
  } else if (settled) {
    fitCanvas();
    draw();
  } else {
    startLayout();
  }
}

/** One typed key on the focused stage: a layout preset, or null. */
function presetRequestFor(event) {
  if (event.ctrlKey || event.metaKey || event.altKey) return null;
  return switchRequest(event.key, galaxyPreset.id);
}

function countGroups(nodes) {
  const counts = {};
  for (const n of nodes) counts[n.group] = (counts[n.group] || 0) + 1;
  return counts;
}

function buildLegend() {
  const present = countGroups(state.graph.nodes);
  dom.legend.replaceChildren();
  const order = Object.keys(GROUP_STYLE);
  for (const group of Object.keys(present).sort((a, b) => order.indexOf(a) - order.indexOf(b))) {
    const item = el("button", "legend-item");
    item.type = "button";
    item.setAttribute("aria-pressed", String(!hiddenGroups.has(group)));
    const sw = el("span", "legend-swatch");
    const [, form] = styleFor(group);
    sw.dataset.form = form;
    if (form === "ring") {
      sw.style.background = "transparent";
      sw.style.borderColor = colourFor(group);
    } else {
      sw.style.background = colourFor(group);
      sw.style.borderColor = "transparent";
    }
    item.append(sw, el("span", "", groupWords(group)), el("span", "legend-count", present[group]));
    item.title = `Show or hide the ${groupWords(group)} on the picture.`;
    item.addEventListener("click", () => {
      if (hiddenGroups.has(group)) hiddenGroups.delete(group);
      else hiddenGroups.add(group);
      item.setAttribute("aria-pressed", String(!hiddenGroups.has(group)));
      draw();
    });
    dom.legend.append(item);
  }
}

function startLayout() {
  if (sim) cancelAnimationFrame(sim);
  const g = state.graph;
  if (!g) return;

  const reduced = areaStill(readMotion(), "pages", systemAsksStill());
  const total = 320;
  // Ticks are driven by elapsed time, not by frames. Four ticks per frame meant
  // 80 frames of assembly: 1.33s at 60Hz, 0.67s at 120Hz, 0.49s at 165Hz — the
  // animation ran at whatever speed the monitor happened to be. The visual spec
  // already wrote this bug report for the reactor (`state_transforms.phase`:
  // never multiply the clock by a rate, integrate it) and this is the
  // frame-count version of the same mistake.
  const SIM_HZ = 240;
  let tick = 0;
  let carried = 0;
  let last = 0;

  // Reduced motion means no visible ASSEMBLY. It does not mean no time.
  //
  // This used to run all 320 ticks in one synchronous `while` loop, which is
  // the same total work the animated path does — delivered as a frozen window.
  // The node count is set by how much the owner's memory store knows, so on a
  // large graph that is a multi-second hang, and the person who gets it is the
  // one who asked for less motion because motion makes them unwell.
  //
  // Same chunking, same yielding, nothing drawn until it has settled.
  if (reduced) {
    dom.graphEmpty.hidden = false;
    dom.graphEmptyText.textContent = "Laying out the graph…";
    const slice = () => {
      const until = performance.now() + 8;
      while (tick < total && performance.now() < until) {
        step(g, 1 - tick / total);
        tick++;
      }
      if (tick < total) {
        sim = requestAnimationFrame(slice);
        return;
      }
      sim = null;
      dom.graphEmpty.hidden = true;
      fitToContent();
      draw();
    };
    sim = requestAnimationFrame(slice);
    return;
  }

  const frame = (now) => {
    if (!last) last = now;
    // Clamped: a background tab or a stalled frame must not deliver a hundred
    // ticks at once and detonate the layout.
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    carried += dt * SIM_HZ;
    const steps = Math.min(8, Math.floor(carried));
    carried -= steps;
    for (let i = 0; i < steps && tick < total; i++, tick++) {
      step(g, 1 - tick / total);
    }

    // The camera follows the whole way and eases in, rather than tracking for
    // twelve frames and then teleporting to the final fit. `k` is derived from
    // dt so the glide is the same on any refresh rate.
    fitToContent({ ease: 1 - Math.exp(-dt / 0.35) });
    draw();

    if (tick < total) sim = requestAnimationFrame(frame);
    else {
      sim = null;
      fitToContent();
      // Labels are only placed once the nodes have stopped. Re-running the
      // collision test every frame made names flicker in and out as the
      // packing resolved differently each time — the ugliest part of the
      // assembly, and removing it is also cheaper.
      draw();
    }
  };
  sim = requestAnimationFrame(frame);
}

/** One cooling tick: repulsion by grid, springs along links, pull to centre. */
function step(g, heat) {
  const nodes = g.nodes;
  // Tuned away from a lattice. The first pass used uniform repulsion with a
  // short cutoff and a uniform spring rest length, and uniform forces reach a
  // uniform equilibrium: 165 nodes settled into a visible grid, which reads as
  // a diagram of nothing.
  //
  // Two changes break it. Repulsion is longer-range and weaker per pair, so it
  // separates whole clusters rather than spacing individual nodes; and the
  // springs are four times stronger, so anything linked clumps hard. What you
  // see then is the shape of the connections, which is the only thing this
  // view is for.
  const REPEL = 2600;
  // CELL must be at least the reach radius, or the 3x3 neighbourhood below
  // does not contain everything the force is supposed to touch. It used to be
  // 130 against a 286px reach, so repulsion was silently truncated AND
  // direction-dependent: whether a node 200px east pushed you depended on
  // where the cell boundaries happened to fall. The layout still looked
  // plausible, which is why it survived — but it was not the force field the
  // constants describe.
  const REACH_R = 286;
  const CELL = REACH_R;
  const REACH = REACH_R ** 2;
  const SPRING = 0.035;
  const REST = 42;
  const CENTRE = 0.0009;
  const DAMP = 0.86;

  // Bucket by cell so repulsion is over neighbours rather than everybody.
  // Integer keys, not template strings. The string form cost one allocation
  // and one hash per node to insert plus nine more to look up — ten per node
  // per tick, times 320 ticks. At a few hundred nodes the garbage collector
  // was the bottleneck long before the geometry was.
  const key = (cx, cy) => (cx + 4096) * 8192 + (cy + 4096);
  const grid = new Map();
  for (const n of nodes) {
    const k = key(Math.floor(n.x / CELL), Math.floor(n.y / CELL));
    let cell = grid.get(k);
    if (!cell) grid.set(k, (cell = []));
    cell.push(n);
  }
  for (const n of nodes) {
    const cx = Math.floor(n.x / CELL);
    const cy = Math.floor(n.y / CELL);
    for (let dx = -1; dx <= 1; dx++) {
      for (let dy = -1; dy <= 1; dy++) {
        const cell = grid.get(key(cx + dx, cy + dy));
        if (!cell) continue;
        for (const m of cell) {
          if (m === n) continue;
          let ex = n.x - m.x;
          let ey = n.y - m.y;
          let d2 = ex * ex + ey * ey;
          if (d2 > REACH) continue;
          if (d2 < 0.01) {
            // Two nodes exactly on top of each other have no direction to
            // separate along; nudge deterministically by id so the layout
            // stays reproducible.
            ex = (n.id.charCodeAt(0) % 7) - 3 || 1;
            ey = (n.id.charCodeAt(1 % n.id.length) % 7) - 3 || 1;
            d2 = ex * ex + ey * ey;
          }
          const f = (REPEL * (1 + m.deg * 0.12)) / d2;
          const d = Math.sqrt(d2);
          n.vx += (ex / d) * f;
          n.vy += (ey / d) * f;
        }
      }
    }
  }

  for (const l of g.links) {
    const ex = l.t.x - l.s.x;
    const ey = l.t.y - l.s.y;
    const d = Math.hypot(ex, ey) || 0.01;
    const f = (d - REST) * SPRING;
    const ux = (ex / d) * f;
    const uy = (ey / d) * f;
    l.s.vx += ux;
    l.s.vy += uy;
    l.t.vx -= ux;
    l.t.vy -= uy;
  }

  for (const n of nodes) {
    n.vx -= n.x * CENTRE;
    n.vy -= n.y * CENTRE;
    n.vx *= DAMP;
    n.vy *= DAMP;
    const cap = 30 * heat;
    n.x += Math.max(-cap, Math.min(cap, n.vx));
    n.y += Math.max(-cap, Math.min(cap, n.vy));
  }
}

function radiusOf(n) {
  return 3 + Math.min(9, Math.sqrt(n.weight * 2 + n.deg));
}

function visible(n) {
  return !hiddenGroups.has(n.group);
}

/// Device pixels per CSS pixel for the graph canvas.
///
/// One function because there used to be two numbers: `fitCanvas` sized the
/// backing store at one cap and `draw` set its transform with another. Every
/// caller now reads the same value.
///
/// Capped at 3 rather than 2: the cap is a memory guard — a backing store
/// grows with its square — but `devicePixelRatio` also carries the webview
/// zoom, so on a 2x display at 150% the honest ratio is 3 and clamping to 2
/// renders the graph soft for exactly the person who enlarged it to see it.
function canvasScale() {
  return Math.min(3, window.devicePixelRatio || 1);
}

function fitCanvas() {
  const c = dom.canvas;
  const rect = c.getBoundingClientRect();
  // 3, not 2. The cap is a memory guard — a backing store grows with its
  // square — but it is also what a reader who has zoomed to 200% runs into:
  // `devicePixelRatio` carries the webview zoom, so on a 2x display at 150%
  // the honest ratio is 3 and clamping to 2 renders the graph soft for exactly
  // the person who enlarged it in order to see it.
  const dpr = canvasScale();
  c.width = Math.max(1, Math.round(rect.width * dpr));
  c.height = Math.max(1, Math.round(rect.height * dpr));
  draw();
}

function fitToContent({ ease = 1, pad = 60 } = {}) {
  const g = state.graph;
  if (!g || !g.nodes.length) return;
  const shown = g.nodes.filter(visible);
  const list = shown.length ? shown : g.nodes;
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
  for (const n of list) {
    minX = Math.min(minX, n.x);
    maxX = Math.max(maxX, n.x);
    minY = Math.min(minY, n.y);
    maxY = Math.max(maxY, n.y);
  }
  const rect = stageRect();
  const sx = (rect.width - pad * 2) / Math.max(1, maxX - minX);
  const sy = (rect.height - pad * 2) / Math.max(1, maxY - minY);
  const scale = Math.max(0.12, Math.min(2.4, Math.min(sx, sy)));
  const x = rect.width / 2 - ((minX + maxX) / 2) * scale;
  const y = rect.height / 2 - ((minY + maxY) / 2) * scale;
  const k = Math.max(0, Math.min(1, ease));
  view.scale += (scale - view.scale) * k;
  view.x += (x - view.x) * k;
  view.y += (y - view.y) * k;
}

/* ---- The constellation ---------------------------------------------------
 *
 * One real button per name, over an SVG drawing (galaxy-constellation.js). This
 * is the accessible rendering: Tab moves between dots, Enter picks one, CSS and
 * forced-colors paint it, and a screen reader lists them. The canvas below
 * stays as the fallback for a page without the two elements.
 *
 * `built` is the tree from the last build. The tree is rebuilt only when the
 * SET of names changes (or the theme, which moves every colour); a pan, a zoom
 * and a settle tick only repaint, because rebuilding a hundred buttons per
 * frame is the layout cost the old comment on the canvas was worried about -
 * and it is paid once per view now, not sixty times a second.
 */
let constellation = null;
let constellationToken = "";
let constellationTheme = "";

/** Bumped once per laid-out graph. It is what tells the constellation to
 *  rebuild - see the rebuild rule in `drawConstellation`. */
let layoutCount = 0;

/** Where the picture is on screen, so a node's place and a pointer's place are
 *  measured from the same origin. */
function stageRect() {
  return (dom.galaxyStage ?? dom.canvas).getBoundingClientRect();
}

function constellationReady() {
  return Boolean(dom.galaxySvg && dom.galaxyOverlay);
}

/** The panel opens and closes asynchronously (its facts are read over the
 *  bridge), so a repaint is needed the moment its rectangle changes - otherwise
 *  a dot that has just landed under it keeps its button, and that button eats
 *  the panel's own clicks. A `MutationObserver` rather than a call at each site:
 *  the panel is shown and hidden from several places, and this way a new one
 *  cannot forget. */
function watchInspectorBox() {
  if (!dom.inspector || typeof MutationObserver !== "function") return;
  new MutationObserver(() => invalidate()).observe(dom.inspector,
    { attributes: true, attributeFilter: ["hidden"] });
}

/** Dots that would sit under the inspector panel.
 *
 *  The canvas drew underneath that panel and nobody noticed, because pixels
 *  under an opaque-ish panel are not interactive. A BUTTON is: a dot landing in
 *  the panel's corner sat on top of "Open in Memory" and took the click, so the
 *  panel looked broken while nothing errored. `tests/galaxy-panel.mjs` caught it
 *  (four checks went red). The fix keeps the dots out of the panel's rectangle -
 *  the picture is still drawn, it just does not offer controls through the
 *  panel.
 *
 *  Only consulted while the panel is OPEN: with no inspector there is nothing to
 *  avoid, and the ordinary path costs one `hidden` check. */
let inspectorBox = null;
function underInspector(n) {
  if (!inspectorBox) return false;
  const p = constellationModel.translate(n);
  return p.x >= inspectorBox.left && p.x <= inspectorBox.right
    && p.y >= inspectorBox.top && p.y <= inspectorBox.bottom;
}

function syncInspectorBox() {
  const el = dom.inspector;
  // While the panel is open the constellation yields the pointer entirely.
  //
  // Clipping just the dots that fall inside the panel was not enough, and the
  // reason is worth writing down: the panel's surface is 92% opaque, so a dot
  // near its edge can still sit over one of the panel's own controls, and a
  // hit test at that point finds the dot. Suppressing the overlay for as long as
  // the panel is up removes the whole class of problem instead of chasing the
  // geometry. The picture stays; it just stops offering controls while a panel
  // is covering it. `tests/galaxy-panel.mjs` holds this.
  const open = Boolean(el && !el.hidden);
  dom.galaxyOverlay?.classList.toggle("is-yielding", open);
  if (!el || el.hidden || !dom.galaxyStage) { inspectorBox = null; return; }
  const s = dom.galaxyStage.getBoundingClientRect();
  const i = el.getBoundingClientRect();
  inspectorBox = { left: i.left - s.left, top: i.top - s.top, right: i.right - s.left, bottom: i.bottom - s.top };
}

const constellationModel = {
  get nodes() { return state.graph ? state.graph.nodes : []; },
  get links() { return state.graph ? state.graph.links : []; },
  hidden: (n) => !visible(n) || underInspector(n),
  get focus() { return selected || hovered; },
  get selected() { return selected; },
  get near() { return galaxyNear; },
  get labels() { return constellationLabels; },
  translate: (n) => ({ x: n.x * view.scale + view.x, y: n.y * view.scale + view.y }),
  describe: (n) => {
    const radius = radiusOf(n) * Math.max(0.55, Math.min(1.6, view.scale));
    const ink = themeInk();
    const isFocus = n === (selected || hovered);
    const dim = Boolean(constellationModel.focus && !galaxyNear.has(n.id) && n !== constellationModel.focus);
    const name = labelFor(n);
    if (!name) return null;
    return {
      x: n.x * view.scale + view.x,
      y: n.y * view.scale + view.y,
      colour: colourFor(n.group),
      shape: shapeFor(radius, styleFor(n.group)[1]),
      // The words a screen reader hears, and the words the label shows, are
      // built from the same name so they can never disagree.
      label: buttonLabel(n, groupWords(n.group, { plural: false }), "facts"),
      dim,
      selected: n === selected,
      near: galaxyNear.has(n.id),
      labelled: constellationLabels.some((l) => l.node === n),
      focusable: true,
    };
  },
};


/** The focused node and everything joined to it, as ids. Rebuilt per draw, the
 *  same way the canvas computed it inline. */
let galaxyNear = new Set();
let constellationLabels = [];

function refreshConstellationDerived() {
  const g = state.graph;
  galaxyNear = new Set();
  if (!g) { constellationLabels = []; return; }
  const focus = selected || hovered;
  if (focus) {
    galaxyNear.add(focus.id);
    for (const l of g.links) {
      if (l.s === focus) galaxyNear.add(l.t.id);
      if (l.t === focus) galaxyNear.add(l.s.id);
    }
  }
  constellationLabels = labelledNodes(g.nodes, {
    scale: view.scale,
    focus,
    near: galaxyNear,
    hidden: (n) => !visible(n),
  });
}

/** Draws the constellation, and says whether it did. False means "no
 *  constellation on this page", and the caller falls back to the canvas.
 *
 *  THE REBUILD RULE, and it is the subtle part: the tree is rebuilt only when a
 *  NEW GRAPH has been laid out, never on a pan, a zoom or a settle tick.
 *
 *  The first version decided this from a signature of the node ids - but
 *  `renderGraph` keeps settled positions when the node set is unchanged, so
 *  that signature was already the same the moment a re-layout started, and
 *  every animation frame during a DRAG rebuilt a hundred buttons. Rebuilding
 *  destroys the button under the pointer, so the pointerup and the click that
 *  should have followed went to a detached element: pressing a dot and releasing
 *  it selected nothing, with no error anywhere. `tests/galaxy-dots.mjs` caught
 *  it. So the caller now hands over an explicit token that changes only when a
 *  new graph is laid out. */
function drawConstellation() {
  if (!constellationReady() || !state.graph) return false;
  syncInspectorBox();
  refreshConstellationDerived();
  const token = state.graph.layoutToken ?? "";
  const theme = dom.root.getAttribute("data-theme") ?? "";
  if (constellation && token === constellationToken && theme === constellationTheme) {
    paintConstellation({ svg: dom.galaxySvg, overlay: dom.galaxyOverlay }, constellationModel, constellation);
    paintGalaxyGuides();
    return true;
  }
  constellationToken = token;
  constellationTheme = theme;
  constellation = buildConstellation(
    { svg: dom.galaxySvg, overlay: dom.galaxyOverlay },
    constellationModel,
    document
  );
  wireConstellation();
  paintGalaxyGuides({ rebuild: true });
  return true;
}

/** One listener for the whole overlay, added once: a button's own `click` is
 *  enough for the pointer and the keyboard, and a per-button listener would be
 *  a hundred listeners rebuilt on every layout change. */
let constellationWired = false;
function wireConstellation() {
  if (constellationWired || !dom.galaxyOverlay) return;
  constellationWired = true;
  watchInspectorBox();
  dom.galaxyOverlay.addEventListener("click", (event) => {
    const button = event.target.closest?.(".galaxy-node-button");
    if (!button) return;
    const node = state.graph?.byId?.get(nodeIdOf(button));
    if (!node) return;
    select(node);
    // LM-4: ONE click on a person opens their read-only dossier. A row's own
    // action buttons (galaxyPanel's "Open in Memory") are above this overlay
    // and never reach this listener; only a person's NODE does this.
    if (node.group === "person") openPersonDossier(node.label);
    centreOn(node);
  });
  // Hovering a dot lights it and everything joined to it, exactly as the canvas
  // did - without a pointermove handler doing a hit test per mouse event.
  dom.galaxyOverlay.addEventListener("pointerover", (event) => {
    const button = event.target.closest?.(".galaxy-node-button");
    if (!button) return;
    const node = state.graph?.byId?.get(nodeIdOf(button));
    if (node && node !== hovered) { hovered = node; invalidate(); }
  });
  dom.galaxyOverlay.addEventListener("pointerout", (event) => {
    if (!event.target.closest?.(".galaxy-node-button")) return;
    if (hovered) { hovered = null; invalidate(); }
  });
}

/** A button's `data-node` as the id the graph indexes by.
 *
 *  These ids come from `galaxy-view.js` as STRINGS - `e:1`, `e:2` - because the
 *  graph joins an entity id with a prefix so a fact id can never collide with
 *  it (`buildEntityGraph`). Coercing to Number here (the first version did)
 *  made every lookup miss, so a click selected nothing and no error was thrown:
 *  exactly the silent failure a test catches and a reader cannot. */
function nodeIdOf(button) {
  return button.getAttribute("data-node");
}

function draw() {
  // The constellation is the picture now: an SVG drawing with a real button per
  // name over it. It needs no canvas at all, which is the point - a dot is a
  // control, not pixels.
  if (drawConstellation()) return;
  const c = dom.canvas;
  const ctx = c.getContext("2d");
  if (!ctx) return;
  // The SAME cap `fitCanvas` sizes the backing store with. They disagreed —
  // 3 there, 2 here — from the moment the cap was raised, so on any display
  // where `devicePixelRatio` exceeds 2 (a 300% Windows scale, or Ctrl+= up to
  // the 2.5 zoom step) the graph drew into the top-left two thirds of its own
  // buffer while the hit test went on using the full width. Clicking a visible
  // node selected nothing.
  const dpr = canvasScale();
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, c.width / dpr, c.height / dpr);

  const g = state.graph;
  if (!g) return;

  // getComputedStyle forces a style recalc, and this ran inside draw() - so
  // every interaction frame, at up to one per displayed frame while dragging,
  // paid for one. The values are four theme tokens that change only when the
  // theme does, so they are read once and refreshed from followTheme below.
  const { edge, edgeActive, text, faint } = themeInk();

  const T = (n) => [n.x * view.scale + view.x, n.y * view.scale + view.y];
  const focus = selected || hovered;
  const near = new Set();
  if (focus) {
    near.add(focus.id);
    for (const l of g.links) {
      if (l.s === focus) near.add(l.t.id);
      if (l.t === focus) near.add(l.s.id);
    }
  }

  // Two passes, two paths, two strokes — not one path per link. Each
  // beginPath/stroke pair is a separate Skia draw call, and at a couple of
  // thousand links that was the single most expensive thing on the canvas.
  // Links only ever come in two appearances (lit, or not), so two batches
  // covers every case.
  ctx.lineWidth = 1;
  for (const lit of [false, true]) {
    if (lit && !focus) continue;
    ctx.strokeStyle = lit ? edgeActive : edge;
    ctx.globalAlpha = focus ? (lit ? 1 : 0.18) : 1;
    ctx.beginPath();
    let drew = false;
    for (const l of g.links) {
      if (!visible(l.s) || !visible(l.t)) continue;
      const isLit = Boolean(focus && (l.s === focus || l.t === focus));
      if (isLit !== lit) continue;
      const [x1, y1] = T(l.s);
      const [x2, y2] = T(l.t);
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      drew = true;
    }
    if (drew) ctx.stroke();
  }
  ctx.globalAlpha = 1;

  for (const n of g.nodes) {
    if (!visible(n)) continue;
    const [x, y] = T(n);
    const r = radiusOf(n) * Math.max(0.55, Math.min(1.6, view.scale));
    const dim = focus && !near.has(n.id);
    // 0.45, not 0.2. At 0.2 a dimmed node measured 1.11:1 against the canvas —
    // invisible, while `nodeAt` still hit-tested it, so you could click a node
    // you could not see. De-emphasis, not erasure.
    ctx.globalAlpha = dim ? 0.45 : 1;
    drawNode(ctx, x, y, r, n.group, colourFor(n.group));
    if (n === selected) {
      ctx.strokeStyle = text;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(x, y, r + 4, 0, Math.PI * 2);
      ctx.stroke();
      ctx.lineWidth = 1;
    }
  }
  ctx.globalAlpha = 1;

  // Labels only where they can be read: the core, the heavy nodes, and
  // whatever is focused. Every node labelled at any zoom is a grey smear.
  ctx.font = '12px "Segoe UI", system-ui, sans-serif';
  ctx.textAlign = "center";
  ctx.textBaseline = "top";

  // Drawn in importance order and skipped where one would land on another
  // already placed. Overlapping labels are worse than missing ones: two names
  // on top of each other are unreadable AND hide that there are two things.
  // Not while it is still settling: see the note in `startLayout`.
  if (sim) return;
  const placed = [];
  // The names named by the most facts (the first LABELLED_NAMES), and
  // whatever is focused and next to it.
  const LABELLED_NAMES = 24;
  const ordered = g.nodes
    .filter(visible)
    .filter((n) => n.rank < LABELLED_NAMES || near.has(n.id))
    .sort((a, b) => {
      const pull = (n) => (n === focus ? 4 : 0) + (near.has(n.id) ? 2 : 0);
      return pull(b) - pull(a) || a.rank - b.rank;
    });

  for (const n of ordered) {
    if (view.scale < 0.35 && !near.has(n.id) && n.rank >= 6) continue;
    const [x, y] = T(n);
    const label = n.label.length > 34 ? n.label.slice(0, 33) + "…" : n.label;
    const w = ctx.measureText(label).width;
    const top = y + radiusOf(n) * Math.max(0.55, Math.min(1.6, view.scale)) + 3;
    const box = { x1: x - w / 2 - 2, x2: x + w / 2 + 2, y1: top - 1, y2: top + 13 };
    if (placed.some((p) => box.x1 < p.x2 && box.x2 > p.x1 && box.y1 < p.y2 && box.y2 > p.y1)) {
      continue;
    }
    placed.push(box);
    ctx.fillStyle = near.has(n.id) || !focus ? text : faint;
    // 0.55, not 0.25: at 0.25 these measured 1.43:1 and simply vanished — and
    // they are the orientation landmarks, so they disappeared exactly when
    // someone was exploring.
    ctx.globalAlpha = focus && !near.has(n.id) ? 0.55 : 1;
    ctx.fillText(label, x, top);
  }
  ctx.globalAlpha = 1;
}

function nodeAt(clientX, clientY) {
  const g = state.graph;
  if (!g) return null;
  // The SAME origin the buttons are placed from (`stageRect`), so the picture
  // and the hit test can never disagree - which is the class of bug that made a
  // click select nothing back when the canvas and `draw` used two device-pixel
  // caps.
  const rect = stageRect();
  const px = clientX - rect.left;
  const py = clientY - rect.top;
  let best = null;
  let bestD = Infinity;
  for (const n of g.nodes) {
    if (!visible(n)) continue;
    const x = n.x * view.scale + view.x;
    const y = n.y * view.scale + view.y;
    const r = radiusOf(n) * Math.max(0.55, Math.min(1.6, view.scale)) + 4;
    const d = (x - px) ** 2 + (y - py) ** 2;
    if (d <= r * r && d < bestD) {
      best = n;
      bestD = d;
    }
  }
  return best;
}

// The panel under a picked dot (galaxy-panel.js). Read-only; "Open in Memory"
// is the same "About <name>" page the button above it opens.
const galaxyPanel = createGalaxyPanel({
  invoke: IS_TAURI ? invoke : null,
  dom: {
    root: dom.galaxyFacts,
    title: dom.galaxyFactsTitle,
    note: dom.galaxyFactsNote,
    list: dom.galaxyFactsList,
    count: dom.galaxyFactsCount,
    live: dom.galaxyFactsLive,
    foot: dom.galaxyFactsFoot,
  },
  // LM-4 does NOT touch this callback: it is the panel's per-row
  // "Open in Memory" action, and it must keep opening the About page for
  // every row, person or thing. The dossier has its own two doors below
  // (a person's node click and the inspector's "Person dossier" button).
  onOpen: (entityId) => openAboutFromGalaxy(entityId),
});

function select(node) {
  selected = node;
  if (!node) {
    dom.inspector.hidden = true;
    galaxyPanel.clear();
    draw();
    return;
  }
  dom.nodeKind.textContent = groupWords(node.group, { plural: false });
  dom.nodeLabel.textContent = node.label;

  // What the list says about this name - never a fact's words: those are
  // one click away, in "About <name>", read by id and hidden like every
  // memory list.
  dom.nodeFacts.replaceChildren();
  const add = (k, v) => {
    if (v === undefined || v === null || v === "") return;
    dom.nodeFacts.append(el("dt", "", k), el("dd", "", v));
  };
  add("Facts that name it", node.facts);
  if (node.aliases.length) add("You call it", node.aliases.join(", "));
  if (node.also.length) add("Also known as", node.also.join(", "));
  add("Shares facts with", `${node.deg} ${node.deg === 1 ? "name" : "names"}`);

  const nodeButtons = [
    button(aboutTitle(node.label), () => openAboutFromGalaxy(node.entityId),
      { title: "Opens the Memory tab at this name: its facts, word for word." }),
  ];
  if (node.group === "person") {
    // LM-4: the one-click dossier. Read-only; Rust withholds it whole while
    // App lock or the hidden lists are on.
    nodeButtons.push(button("Person dossier", () => openPersonDossier(node.label),
      { title: "What Atlas already keeps about this person, from this PC's own records." }));
  }
  dom.nodeActions?.replaceChildren(...nodeButtons);

  // "Facts behind this dot": their words, read by id, newest 20 first.
  galaxyPanel.show(node);

  const g = state.graph;
  const neighbours = [];
  for (const l of g.links) {
    if (l.s === node) neighbours.push([l.t, l.kind]);
    else if (l.t === node) neighbours.push([l.s, l.kind]);
  }
  dom.nodeLinks.replaceChildren();
  if (!neighbours.length) {
    dom.nodeLinks.append(el("li", "empty", "No other name shares a fact with it."));
  }
  for (const [other, kind] of neighbours.slice(0, 60)) {
    const li = el("li");
    const b = el("button", "", `${other.label}${kind ? ` · ${kind}` : ""}`);
    b.type = "button";
    b.addEventListener("click", () => {
      select(other);
      centreOn(other);
      // `select` calls `replaceChildren` on this list, so the button that was
      // just activated is removed from the document while it holds focus and
      // focus falls to <body>. A keyboard user lost their place on every hop
      // and had to tab from the top of the window again.
      dom.nodeLabel.focus({ preventScroll: true });
    });
    li.append(b);
    dom.nodeLinks.append(li);
  }
  dom.inspector.hidden = false;
  // A canvas has no accessibility tree, so selecting a node is otherwise a
  // silent event. This is the only thing that tells a screen-reader user
  // anything happened.
  announce(
    `${node.label}, ${groupWords(node.group, { plural: false })}, named in ${node.facts} ` +
      `${node.facts === 1 ? "fact" : "facts"}, shares facts with ${node.deg} ` +
      `${node.deg === 1 ? "name" : "names"}.`
  );
  draw();
}

/* ==========================================================================
   Layout presets (Phase G0 of the Galaxy rework, 2026-10-23)

   The Galaxy keeps the constellation that ships today as its DEFAULT view. This
   section adds the eight FLAT layouts beside it - planetary orbit, neural arbor,
   nebula, DNA helix and radar dome (2026-10-27, the owner asked for "an easy way
   to change the appearance of the jarvis galaxy to the other models"), plus star
   map, clean tree and zen ring - from the pure `galaxy-presets.js` module, with
   the chips in the Galaxy bar and the 1-8 hotkeys.

   The rules this section keeps:
   - the default view is untouched: it is still the same physics constellation
     (`startLayout`/`step`), still cached by signature, and switching back
     restores the positions the owner was looking at (only a refresh or a first
     visit rebuilds them);
   - a flat layout only MOVES the nodes the existing renderer already draws. It
     adds no node, no link, no label rule and no cap - `rank`, `group`, `weight`
     and the 240-node bound all stay exactly what `galaxy-view.js` decided;
   - it is a local display choice: no route, no server write, no dependency, no
     3D, no remote asset;
   - every look the module builds is a chip and a hotkey; a look that is PLANNED
     but not built would be shown disabled as "not built yet" rather than
     silently missing - there is none today, all eight are built.
   ========================================================================== */

let galaxyPreset = { id: DEFAULT_PRESET, saved: null, layout: null };

/** Screen pixels of margin a flat layout's fit keeps, so the labels on the outer
 *  ring/rows are never clipped by the stage. The constellation keeps its own 60
 *  (its layout is not ours to change). */
const LABEL_FIT_PAD = 120;

/** The fit margin for the view on screen.
 *
 *  A flat layout puts names on its outer ring/rows, so the two general "fit"
 *  actions (the Fit button and the stage's `0` key) must keep the WIDER margin
 *  too - after a preset switch or a window resize. The constellation keeps the
 *  margin it has always used. (Audit finding F1 of 2026-10-23: both actions used
 *  the constellation's 60 under a flat layout and could clip the outer labels.) */
function presetFitPad() {
  return galaxyPreset.id === DEFAULT_PRESET ? 60 : LABEL_FIT_PAD;
}

/** What the owner's last choice was, read from THIS DEVICE's storage.
 *
 *  A display preference only (`jarvis.galaxy.preset`, the same kind of place
 *  the theme lives in): it is never sent to the PC, and `storedPreset()` in the
 *  pure module never trusts it - a corrupt or stale value can only fall back to
 *  the constellation. Storage can throw (private mode, a locked-down webview);
 *  that is not an error the owner needs to see, just no memory. */
function readPresetStorage() {
  try {
    return localStorage.getItem(PRESET_STORAGE_KEY);
  } catch {
    return null;
  }
}

/** Remember (or forget, for the default view) the owner's choice on this
 *  device. A store that refuses does not stop the switcher working. */
function rememberPreset(id) {
  try {
    if (id === DEFAULT_PRESET) localStorage.removeItem(PRESET_STORAGE_KEY);
    else localStorage.setItem(PRESET_STORAGE_KEY, id);
  } catch {
    /* the picture still switches; only the memory of it is lost */
  }
}

/** Put the current graph's nodes where a flat layout says, and remember the
 *  layout for the guide drawing.
 *
 *  Throws when the layout does not fit the nodes it was given - the caller
 *  turns that into the constellation, never into a broken picture. */
function placeGalaxyLayout(id) {
  const g = state.graph;
  const nodes = g ? g.nodes : [];
  const layout = layoutFor(id, nodes);
  if (!layoutIsUsable(layout, nodes)) {
    throw new Error(`the ${id} layout did not fit this picture`);
  }
  galaxyPreset.layout = layout;
  if (!g) return layout;
  const byId = new Map(layout.nodes.map((p) => [String(p.id), p]));
  for (const n of g.nodes) {
    const p = byId.get(String(n.id));
    if (p) { n.x = p.x; n.y = p.y; }
  }
  // A new token is the constellation's own signal to rebuild: a preset change
  // moves every dot at once, so repainting in place would leave the old
  // buttons where they were.
  g.layoutToken = `${++layoutCount}:${g.signature}:${id}`;
  return layout;
}

/** Put the saved constellation positions back. False when there is nothing to
 *  restore (a first visit, or a node set that changed while a preset was on). */
function restoreConstellationPositions() {
  const g = state.graph;
  if (!g || !galaxyPreset.saved) return false;
  let restored = 0;
  for (const n of g.nodes) {
    const p = galaxyPreset.saved.get(String(n.id));
    if (p) { n.x = p.x; n.y = p.y; restored++; }
  }
  galaxyPreset.saved = null;
  if (restored !== g.nodes.length) return false;
  g.layoutToken = `${++layoutCount}:${g.signature}:${DEFAULT_PRESET}`;
  return true;
}

/** The safe fallback: whatever went wrong with a flat layout, the owner gets
 *  the view that ships today, the menu agrees, and the status line says so. */
function fallBackToConstellation() {
  galaxyPreset = { id: DEFAULT_PRESET, saved: null, layout: null };
  rememberPreset(DEFAULT_PRESET);
  syncPresetMenu();
  setPresetStatus("That layout could not be drawn, so the constellation is showing.");
  if (state.graph) startLayout();
}

/** Switch the picture to one built preset (or back to the constellation).
 *  Never throws: a failure falls back to the constellation. */
function applyGalaxyPreset(id) {
  try {
    applyGalaxyPresetNow(id);
  } catch {
    fallBackToConstellation();
  }
}

function applyGalaxyPresetNow(id) {
  const meta = presetMeta(id);
  if (!meta || !meta.built || id === galaxyPreset.id) return;
  // Captured before the animation is cancelled: only a SETTLED constellation is
  // worth remembering (audit finding F3, 2026-10-23). Saving a frame from the
  // ~1.3 s assembly would restore a part-assembled, frozen picture on the way
  // back; leaving nothing saved makes the return re-run `startLayout()`.
  const midAssembly = Boolean(sim);
  if (sim) {
    cancelAnimationFrame(sim);
    sim = null;
  }
  if (id === DEFAULT_PRESET) {
    const restored = restoreConstellationPositions();
    galaxyPreset = { id: DEFAULT_PRESET, saved: null, layout: null };
    if (state.graph) {
      if (restored) {
        fitToContent();
        draw();
      } else {
        // No positions were saved (the first visit, or the names changed): the
        // default view lays itself out the way it always has.
        startLayout();
      }
    }
  } else {
    if (galaxyPreset.id === DEFAULT_PRESET && state.graph) {
      galaxyPreset.saved = midAssembly
        ? null          // mid-assembly: nothing worth restoring (F3)
        : new Map(state.graph.nodes.map((n) => [String(n.id), { x: n.x, y: n.y }]));
    }
    galaxyPreset = { id, saved: galaxyPreset.saved, layout: null };
    if (state.graph) {
      placeGalaxyLayout(id);
      fitToContent({ pad: LABEL_FIT_PAD });
      draw();
    }
  }
  rememberPreset(id);
  syncPresetMenu();
  setPresetStatus(presetStatus(id));
}

/** Place the active flat layout on the current node set, safely. Used by
 *  renderGraph on every (re)draw, so a refresh while a preset is on keeps the
 *  layout - and a layout that no longer fits turns back into the constellation
 *  instead of an empty or broken picture. */
function placeActivePresetSafely() {
  if (galaxyPreset.id === DEFAULT_PRESET) return false;
  try {
    placeGalaxyLayout(galaxyPreset.id);
    return true;
  } catch {
    galaxyPreset = { id: DEFAULT_PRESET, saved: null, layout: null };
    rememberPreset(DEFAULT_PRESET);
    syncPresetMenu();
    setPresetStatus("That layout could not be drawn, so the constellation is showing.");
    return false;
  }
}

/** The chips in the Galaxy bar. Built once from the module's own menu: the
 *  three featured looks, then a "More looks" button that shows the others
 *  (the owner's choice, 2026-11-30). */
function buildPresetMenu() {
  const host = dom.galaxyPresets;
  if (!host) return;
  host.replaceChildren();
  const chipFor = (meta) => {
    const chip = el("button", "preset-chip");
    chip.type = "button";
    chip.setAttribute("data-preset", meta.id);
    if (meta.key) chip.append(el("span", "preset-key", meta.key));
    chip.append(el("span", "preset-label", meta.label));
    if (!meta.built) {
      chip.disabled = true;
      chip.title = `${meta.label} is not built yet - it is planned for a later phase of the Galaxy rework.`;
      chip.append(el("span", "preset-hint", "not built yet"));
    } else {
      chip.setAttribute("aria-pressed", "false");
      chip.title = meta.id === DEFAULT_PRESET
        ? "The current constellation (default). Press 1 to 8 for a layout."
        : `${meta.hint}. Press ${meta.key}; press it again for the constellation.`;
      chip.addEventListener("click", () => applyGalaxyPreset(meta.id));
    }
    return chip;
  };
  const { featured, more } = lookGroups();
  const rest = el("span", "galaxy-presets-more");
  rest.id = "graph-presets-more";
  rest.hidden = true;
  rest.append(...more.map(chipFor));
  const toggle = el("button", "preset-more", MORE_LOOKS_LABEL);
  toggle.type = "button";
  toggle.id = "graph-presets-more-toggle";
  toggle.setAttribute("aria-controls", rest.id);
  toggle.addEventListener("click", () => {
    rest.hidden = !rest.hidden;
    syncPresetMenu();
  });
  host.append(...featured.map(chipFor), toggle, rest);
  // The owner's last choice comes back on the next launch (a display choice on
  // this device only). A stored value that is not one of the three built
  // layouts reads as the constellation - never as a broken page.
  const stored = storedPreset(readPresetStorage());
  if (stored !== DEFAULT_PRESET) {
    galaxyPreset = { id: stored, saved: null, layout: null };
  }
  syncPresetMenu();
  setPresetStatus(presetStatus(galaxyPreset.id));
}

function syncPresetMenu() {
  if (!dom.galaxyPresets) return;
  // A flat layout is a stationary diagram: the fact-sharing links belong to the
  // physics constellation and would cross every ring and row (see brain.css).
  dom.galaxyStage?.classList.toggle("is-flat-layout",
    galaxyPreset.id !== DEFAULT_PRESET);
  for (const chip of dom.galaxyPresets.querySelectorAll("button[data-preset]")) {
    if (chip.disabled) continue;
    const pressed = chip.getAttribute("data-preset") === galaxyPreset.id;
    chip.setAttribute("aria-pressed", String(pressed));
    // The same `.is-chosen` rectangle as the model row and Settings (Q13,
    // 2026-11-09). aria-pressed stays, so a toggle still reads as a toggle to
    // a screen reader; the class is what makes the chosen one LOOK chosen.
    chip.classList.toggle("is-chosen", pressed);
  }
  syncMoreLooks();
}

/** The "More looks" button. Closed over the chosen look, it names it and wears
 *  the chosen rectangle, so the choice is never out of sight. */
function syncMoreLooks() {
  const toggle = dom.galaxyPresets?.querySelector(".preset-more");
  const rest = dom.galaxyPresets?.querySelector(".galaxy-presets-more");
  if (!toggle || !rest) return;
  const chosen = rest.querySelector(`button[data-preset="${galaxyPreset.id}"]`);
  const tucked = rest.hidden && chosen !== null;
  toggle.setAttribute("aria-expanded", String(!rest.hidden));
  toggle.textContent = tucked
    ? `${MORE_LOOKS_LABEL}: ${presetMeta(galaxyPreset.id).label}`
    : MORE_LOOKS_LABEL;
  toggle.classList.toggle("is-chosen", tucked);
}

function setPresetStatus(text) {
  if (dom.galaxyPresetStatus) dom.galaxyPresetStatus.textContent = String(text || "");
}

/** What a keyboard request from the stage does (the decision is in the module). */
function handlePresetRequest(request) {
  if (request.action === "apply") applyGalaxyPreset(request.id);
  else setPresetStatus(presetStatus(request.id));
}

const GALAXY_SVG_NS = "http://www.w3.org/2000/svg";

/** Draw (or move, or remove) the flat layout's faint guides in the picture.
 *
 *  The guides are world coordinates, so one transform on their layer keeps
 *  them exactly under the dots through every pan and zoom; the shapes are only
 *  rebuilt when the preset itself changes. */
function paintGalaxyGuides({ rebuild = false } = {}) {
  const svg = dom.galaxySvg;
  if (!svg) return;
  const guides = galaxyPreset.id !== DEFAULT_PRESET
    ? galaxyPreset.layout?.guides
    : null;
  let layer = svg.querySelector('[data-layer="guides"]');
  if (!guides) {
    if (layer) layer.remove();
    return;
  }
  if (!layer) {
    layer = document.createElementNS(GALAXY_SVG_NS, "g");
    layer.setAttribute("class", "galaxy-layer galaxy-guides");
    layer.setAttribute("data-layer", "guides");
    // First child: the map is under the links and the dots.
    svg.insertBefore(layer, svg.firstChild);
    rebuild = true;
  }
  layer.setAttribute("transform", `translate(${view.x} ${view.y}) scale(${view.scale})`);
  if (!rebuild && layer.getAttribute("data-preset") === galaxyPreset.id) return;
  layer.setAttribute("data-preset", galaxyPreset.id);
  layer.replaceChildren();
  const shape = (tag, attrs, cls) => {
    const node = document.createElementNS(GALAXY_SVG_NS, tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
    node.setAttribute("class", cls);
    layer.append(node);
  };
  for (const circle of guides.circles ?? []) {
    shape("circle", { cx: 0, cy: 0, r: circle.r },
      `galaxy-guide-ring${circle.kind === "halo" ? " is-halo" : ""}`);
  }
  for (const line of guides.lines ?? []) {
    shape("line", { x1: line.x1, y1: line.y1, x2: line.x2, y2: line.y2 },
      "galaxy-guide-line");
  }
  for (const path of guides.paths ?? []) {
    shape("path", { d: path.d }, "galaxy-guide-chord");
  }
}

buildPresetMenu();

/** "About <name>", from the Galaxy: the Memory tab, opened at that name. */
async function openAboutFromGalaxy(entityId) {
  await showView("memory");
  await openAbout(entityId);
}

/* ==========================================================================
   "Person dossier" (LM-4; JARVIS-API section 143; backend jarvis_people_crm.py)

   One click on a person in People and things opens what the PC already keeps
   about them - saved facts, kept chat turns, mail headers, open to-dos and the
   next shared event. Read-only. The page asks the `people_dossier` command and
   draws EXACTLY what it answers: while App lock or "Hide memory lists and chat
   history" is on, Rust answers one sentence and asks the PC for nothing, and
   the page shows that sentence (no name, no fact, no count). A refusal never
   reaches a renderer with anything in it to leak.
   ========================================================================== */

const peopleL = { name: "", view: null, error: "", loading: false };

function paintPersonDossier() {
  const card = dom.personDossierCard;
  const box = dom.personDossierBody;
  if (!card || !box) return;
  if (!peopleL.name) {
    card.hidden = true;
    box.replaceChildren();
    return;
  }
  card.hidden = false;
  if (dom.personDossierTitle) {
    dom.personDossierTitle.textContent = dossierTitle(peopleL.name, peopleL.view);
  }
  box.replaceChildren();
  if (peopleL.loading) {
    box.append(el("p", "empty", "Reading…"));
    return;
  }
  if (peopleL.error) {
    box.append(el("p", "empty failed", `Could not read this person's dossier: ${peopleL.error}`));
    return;
  }
  if (!peopleL.view) return;
  // `textContent` through el(): a dossier is plain record lines, never markup.
  box.append(el("p", "person-dossier-lines", dossierBody(peopleL.view)));
}

async function openPersonDossier(name) {
  peopleL.name = String(name || "");
  peopleL.view = null;
  peopleL.error = "";
  peopleL.loading = true;
  paintPersonDossier();
  dom.personDossierCard?.scrollIntoView({ block: "nearest" });
  if (!IS_TAURI) {
    peopleL.loading = false;
    peopleL.error = "Not connected to the PC.";
    return paintPersonDossier();
  }
  try {
    peopleL.view = await invoke("people_dossier", { name: peopleL.name });
  } catch (error) {
    peopleL.error = errorText(error);
  } finally {
    peopleL.loading = false;
  }
  paintPersonDossier();
}

function closePersonDossier() {
  peopleL.name = "";
  peopleL.view = null;
  peopleL.error = "";
  paintPersonDossier();
}

// A dossier is a piece of the memory lists: if they are hidden, or the lock
// turns on, the card goes AT ONCE rather than waiting for the next read. The
// command withholds it too; this keeps a dossier already on screen from
// staying there after the switch moved.
if (IS_TAURI && TAURI.event && TAURI.event.listen) {
  TAURI.event.listen("private-hidden", () => closePersonDossier());
  TAURI.event.listen("security-changed", () => closePersonDossier());
}

/* ---- Finding a name (the research audit's B3) ---------------------------
   It used to jump to the first match only, and said nothing when there was
   none. Now every match is counted, Enter steps to the next (Shift+Enter
   back), and the line beside the box says "2 of 5" or "No name matches". */

function findInGalaxy({ keepAt = false } = {}) {
  const q = dom.graphSearch.value.trim();
  const g = state.graph;
  if (!q || !g) {
    galaxyFind.hits = [];
    galaxyFind.at = 0;
    if (dom.graphFind) dom.graphFind.textContent = "";
    return;
  }
  galaxyFind.hits = findNames(g.nodes.filter(visible), q);
  if (!keepAt || galaxyFind.at >= galaxyFind.hits.length) galaxyFind.at = 0;
  if (dom.graphFind) dom.graphFind.textContent = findStatus(galaxyFind.at, galaxyFind.hits.length);
  const hit = galaxyFind.hits[galaxyFind.at];
  if (hit) {
    select(hit);
    centreOn(hit);
  }
}

function stepGalaxyFind(delta) {
  const n = galaxyFind.hits.length;
  if (!n) return;
  galaxyFind.at = (galaxyFind.at + delta + n) % n;
  if (dom.graphFind) dom.graphFind.textContent = findStatus(galaxyFind.at, n);
  const hit = galaxyFind.hits[galaxyFind.at];
  select(hit);
  centreOn(hit);
}

function centreOn(node) {
  const rect = stageRect();
  view.x = rect.width / 2 - node.x * view.scale;
  view.y = rect.height / 2 - node.y * view.scale;
  draw();
}

/* ---- The stage's interaction ---------------------------------------------
 *
 * Pan, zoom and hover live on the STAGE, not on the canvas, because the canvas
 * is no longer the picture: the constellation's SVG and buttons are, and both
 * sit inside the stage. A dot's own click is handled once, on the overlay
 * (`wireConstellation`), so a drag that happens to end on a dot does not select
 * it - the same rule the canvas had.
 */
const stage = dom.galaxyStage ?? dom.canvas;

let dragging = null;

stage.addEventListener("pointerdown", (e) => {
  // NOT captured here. `setPointerCapture` on the stage retargets every later
  // pointer event to the stage, so a press that began on a dot ends as a
  // pointerup on the STAGE - and the browser only synthesises a `click` when
  // press and release share a target. Capturing on pointerdown therefore turned
  // every pointer click on a dot into a pan that selected nothing, silently.
  // `tests/galaxy-dots.mjs` caught it. The capture happens below, once a drag
  // has actually started and the pointer is worth following off the element.
  dragging = { x: e.clientX, y: e.clientY, moved: false, id: e.pointerId, captured: false };
});

stage.addEventListener("pointermove", (e) => {
  if (dragging) {
    const dx = e.clientX - dragging.x;
    const dy = e.clientY - dragging.y;
    if (!dragging.moved && Math.abs(dx) + Math.abs(dy) > 3) {
      dragging.moved = true;
      try { stage.setPointerCapture?.(dragging.id); dragging.captured = true; } catch { /* the pointer may already be gone */ }
    }
    if (!dragging.moved) return; // a press that has not moved is still a click
    view.x += dx;
    view.y += dy;
    dragging.x = e.clientX;
    dragging.y = e.clientY;
    invalidate();
    return;
  }
  const hit = nodeAt(e.clientX, e.clientY);
  if (hit !== hovered) {
    hovered = hit;
    stage.style.cursor = hit ? "pointer" : "grab";
    invalidate();
  }
});

stage.addEventListener("pointerup", (e) => {
  const wasDrag = dragging && dragging.moved;
  dragging = null;
  if (wasDrag) return;
  // This handler owns exactly ONE case: a press on the empty picture, which
  // clears the selection. Everything else on the stage belongs to something
  // with its own handler.
  //
  // It used to be written as "if the target is a dot button, return". That is
  // not the same test, and the difference cost four `galaxy-panel.mjs` checks:
  // a press on one of the PANEL's own buttons also bubbles here, is not a dot
  // button, falls through to `select(nodeAt(...))` - and `nodeAt` excludes the
  // dots hidden under the panel, so it returned null and WIPED the panel the
  // owner had just clicked. The stack trace read
  // `select(null) <- brain.js pointerup <- the row button's click`, and
  // `tests/galaxy-dots.mjs` now holds the rule.
  //
  // So the test is inverted: act only when the press was on the stage itself,
  // or on the constellation overlay with no dot under it. A press that started
  // on the panel or on a dot is never this handler's business.
  const onOverlay = dom.galaxyOverlay?.contains(e.target);
  if (!onOverlay && e.target !== stage) return;
  if (e.target !== stage && e.target.closest?.(".galaxy-node-button")) return;
  select(nodeAt(e.clientX, e.clientY));
});

stage.addEventListener(
  "wheel",
  (e) => {
    e.preventDefault();
    const rect = stageRect();
    const px = e.clientX - rect.left;
    const py = e.clientY - rect.top;
    const factor = Math.exp(-e.deltaY * 0.0016);
    const next = Math.max(0.08, Math.min(4, view.scale * factor));
    // Zoom about the cursor rather than the origin, so the thing under the
    // pointer stays under the pointer.
    view.x = px - ((px - view.x) / view.scale) * next;
    view.y = py - ((py - view.y) / view.scale) * next;
    view.scale = next;
    invalidate();
  },
  { passive: false }
);

// The stage is focusable, so the picture is pannable and zoomable without a
// mouse. Reaching a NAME without one is the buttons' job now - Tab steps
// between them - and the search field still jumps straight to one by name.
stage.addEventListener("keydown", (e) => {
  const request = presetRequestFor(e);
  if (request) {
    e.preventDefault();
    handlePresetRequest(request);
    return;
  }
  const stepPx = e.shiftKey ? 120 : 40;
  const keys = {
    ArrowLeft: () => (view.x += stepPx),
    ArrowRight: () => (view.x -= stepPx),
    ArrowUp: () => (view.y += stepPx),
    ArrowDown: () => (view.y -= stepPx),
    "+": () => (view.scale = Math.min(4, view.scale * 1.2)),
    "=": () => (view.scale = Math.min(4, view.scale * 1.2)),
    "-": () => (view.scale = Math.max(0.08, view.scale / 1.2)),
    "0": () => fitToContent({ pad: presetFitPad() }),
    Escape: () => select(null),
  };
  const fn = keys[e.key];
  if (!fn) return;
  e.preventDefault();
  fn();
  invalidate();
});

/* ==========================================================================
   Theme
   ========================================================================== */

function applyTheme(name, { persist = true } = {}) {
  const theme = normaliseTheme(name);
  dom.root.setAttribute("data-theme", theme);
  dom.themePicker.value = theme;
  try {
    localStorage.setItem("jarvis.theme", theme);
  } catch (error) {
    /* the store below is the source of truth; this is only the anti-flash cache */
  }
  if (persist) {
    invoke("set_theme", { theme }).catch((error) =>
      console.error("[brain] could not persist the theme:", error)
    );
  }
  // The graph reads its colours from the computed style, so a theme change has
  // to repaint it — nothing else on the page needs telling.
  colourCache.clear();
  if (state.graph) draw();
}

/* ==========================================================================
   Wiring
   ========================================================================== */

const TAB_ORDER = Object.keys(VIEWS);

for (const key of TAB_ORDER) {
  const tab = $(`tab-${key}`);
  if (tab) tab.addEventListener("click", () => showView(key));
}

/**
 * The rail is a `tablist`, and a tablist is one Tab stop with the arrows moving
 * inside it. It shipped as six separate Tab stops, which is the pattern the
 * role explicitly is not: a screen reader announces "tab, 1 of 6" and then the
 * arrows do nothing, and a keyboard user has to press Tab six times to get past
 * the navigation to the thing they came for.
 *
 * Vertical rail, so Up/Down are the axis and Left/Right are accepted too —
 * costs nothing and saves the reader guessing which one this rail thinks it is.
 *
 * Cycles only the tabs currently on the rail: while "Advanced" is collapsed
 * its four tabs are `hidden` and cannot take focus, so including them here
 * would let arrowing past Work land nowhere.
 */
function visibleTabOrder() {
  return TAB_ORDER.filter((key) => {
    if (!advancedOpen && ADVANCED_VIEWS.includes(key)) return false;
    if (menuManager.isHidden(`brain.tab.${key}`)) return false;
    return true;
  });
}

/** The Edit button (menu-edit.js). Built on the first repaint, if the page has room. */
let editMode = null;
function startEditMode() {
  const settings = $("refresh"); // the top bar's own buttons
  const view = $("view-galaxy");
  if (!settings || !view?.parentNode || typeof document.createComment !== "function") return null;
  const host = settings.parentNode;
  const panel = document.createElement("div");
  panel.id = "menu-edit-panel";
  panel.className = "menu-edit-panel";
  panel.hidden = true;
  view.parentNode.insertBefore(panel, view.parentNode.firstChild);
  return installEditMode({
    doc: document,
    manager: menuManager,
    toggleHost: host,
    panel,
    cards: () => document.querySelectorAll(".card[data-menu-id]"),
    idOf: (card) => card.dataset.menuId,
    cardFor: (id) => document.querySelector(`.card[data-menu-id="${id}"]`),
    topOf: (card) => ({ parent: card.parentNode, before: card.parentNode.firstChild }),
    refresh: updateMenuVisibility,
  });
}

function updateMenuVisibility() {
  const visible = visibleTabOrder();
  for (const key of TAB_ORDER) {
    const tab = $(`tab-${key}`);
    const item = tab?.closest("li");
    if (item) {
      const isAdv = ADVANCED_VIEWS.includes(key);
      const advHidden = isAdv && !advancedOpen;
      const menuHidden = menuManager.isHidden(`brain.tab.${key}`);
      item.hidden = advHidden || menuHidden;
    }
  }

  if (!visible.includes(state.view) && visible.length > 0) {
    showView(visible[0]);
  }

  const cards = document.querySelectorAll("[data-menu-id]");
  for (const card of cards) {
    const mid = card.dataset.menuId;
    if (!mid) continue;
    card.hidden = menuManager.isHidden(mid);
    if (menuManager.isCollapsed(mid)) {
      card.classList.add("card-collapsed");
    } else {
      card.classList.remove("card-collapsed");
    }
  }

  if (editMode) editMode.paint();
  else editMode = startEditMode();

  const count = menuManager.hiddenCount("desktop");
  const railHidden = $("rail-hidden-menus");
  const railCount = $("rail-hidden-count");
  if (railHidden && railCount) {
    if (count > 0) {
      railHidden.hidden = false;
      railCount.textContent =
        count === 1 ? WORDS.hidden_line_one : WORDS.hidden_line_many.replace("{n}", count);
    } else {
      railHidden.hidden = true;
    }
  }
}

dom.rail?.addEventListener("keydown", (event) => {
  const STEP = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 };
  const order = visibleTabOrder();
  const here = order.indexOf(state.view);
  let next = null;
  if (event.key in STEP) next = (here + STEP[event.key] + order.length) % order.length;
  else if (event.key === "Home") next = 0;
  else if (event.key === "End") next = order.length - 1;
  if (next === null || here < 0) return;
  event.preventDefault();
  // Selection follows focus, which is the right choice for a tablist whose
  // panels are already loaded: it is what a reader expects, and the alternative
  // (arrow to move, Enter to open) makes them press two keys for every view.
  showView(order[next]);
  $(`tab-${order[next]}`)?.focus();
});

/**
 * "Advanced" reveals the four views this window used to always show —
 * Galaxy, Live, Trust, Watch — unchanged, just not on the rail by default.
 * Collapsing it again hides the tabs but never touches `state.view`: a view
 * that was open when the rail collapsed stays open, it just has no visible
 * tab until Advanced is reopened.
 */
dom.advancedToggle?.addEventListener("click", () => {
  advancedOpen = !advancedOpen;
  dom.advancedToggle.setAttribute("aria-expanded", String(advancedOpen));
  // The toggle is a disclosure, so it names the opposite action while it is
  // open: "Advanced" opens, "Hide advanced" closes. The owner asked for this
  // on 2026-11-08 - the line staying "Advanced" made the press look like it
  // had done nothing at all.
  if (dom.advancedLabel) {
    dom.advancedLabel.textContent = advancedOpen ? "Hide advanced" : "Advanced";
  }
  for (const key of ADVANCED_VIEWS) {
    const item = $(`tab-${key}`)?.closest("li");
    if (item) {
      const menuHidden = menuManager.isHidden(`brain.tab.${key}`);
      item.hidden = !advancedOpen || menuHidden;
    }
  }
  // Roving tabindex needs exactly one reachable stop at all times. showView()
  // already keeps that true whenever the active view is on the visible rail;
  // the one gap is collapsing Advanced while one of ITS views is the active
  // one, which would otherwise leave every tab at -1 and the rail untabbable.
  if (!advancedOpen && ADVANCED_VIEWS.includes(state.view)) {
    const first = visibleTabOrder()[0] || "memory";
    for (const key of TAB_ORDER) {
      const tab = $(`tab-${key}`);
      if (tab) tab.tabIndex = key === first ? 0 : -1;
    }
  }
  renderCounts();
});

dom.refresh.addEventListener("click", async () => {
  // Drop the cached layout so a refresh really re-lays out — and note that
  // `render` calls `startLayout` itself, so calling it again here started the
  // simulation twice and cancelled the first one mid-flight.
  if (state.view === "galaxy") state.graph = null;
  if (state.view === "history") chats.at = 0;
  if (state.view === "memory") autoL.at = 0;
  await load(sectionsFor(state.view));
  render(state.view);
});

dom.graphRefit.addEventListener("click", () => {
  fitToContent({ pad: presetFitPad() });
  draw();
});

dom.inspectorClose.addEventListener("click", () => select(null));

dom.memoryFactsFilter?.addEventListener("input", () => renderFacts());
dom.memoryKindPick?.addEventListener("change", () => renderFacts());
$("history-filter")?.addEventListener("input", () => onHistorySearch());

dom.graphSearch.addEventListener("input", () => findInGalaxy());
dom.graphSearch.addEventListener("keydown", (e) => {
  if (e.key !== "Enter") return;
  e.preventDefault();
  stepGalaxyFind(e.shiftKey ? -1 : 1);
});

dom.traceClear.addEventListener("click", () => {
  state.trace = [];
  dom.trace.replaceChildren();
});

dom.themePicker.addEventListener("change", () => applyTheme(dom.themePicker.value));

dom.watchAddOpen.addEventListener("click", () => {
  dom.watchForm.hidden = !dom.watchForm.hidden;
  if (!dom.watchForm.hidden) $("watch-name").focus();
});
dom.watchCancel.addEventListener("click", () => {
  dom.watchForm.hidden = true;
});

dom.watchForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = $("watch-name").value.trim();
  if (!name) return;
  const stars = $("watch-stars").value.trim();
  try {
    await invoke("brain_watch_add", {
      name,
      query: $("watch-query").value.trim() || null,
      minStars: stars ? Number(stars) : null,
      language: $("watch-language").value.trim() || null,
      notify: $("watch-notify").checked,
    });
    toast(`Watching ${name}.`, "ok");
    dom.watchForm.reset();
    dom.watchForm.hidden = true;
    await load(["watch", "watch_report"], { quiet: true });
    render("watch");
  } catch (error) {
    toast(String((error && error.message) || error), "bad");
  }
});

dom.watchSeen.addEventListener("click", async () => {
  try {
    await invoke("brain_watch_seen", { topic: null });
    toast("Marked read.", "ok");
    await load(["watch", "watch_report"], { quiet: true });
    render("watch");
  } catch (error) {
    toast(String((error && error.message) || error), "bad");
  }
});

window.addEventListener("resize", () => {
  if (state.view === "galaxy") fitCanvas();
});

// Toggling the OS setting used to have no effect until the next refresh,
// because `matchMedia` was read once inside `startLayout`.
matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", () => {
  if (state.view === "galaxy" && state.graph) startLayout();
});

// Applied at boot AND on every change. The Brain read `get_theme` once and
// then ignored `theme-changed` for the life of the window, so picking a theme
// in Settings left the largest coloured surface in the product on the old
// palette until it was reopened. `tests/themes-all.mjs` only measured the
// boot path, so it passed while claiming "every window follows the theme".
// The cached ink has to die with the old palette, or the graph keeps painting
// the previous theme's edges until something else forces a reload.
followTheme((theme) => {
  dom.themePicker.value = theme;
  _ink = null;
  if (state.view === "galaxy" && state.graph) invalidate();
});

// The canvas is sized in device pixels from its CSS box, so a zoom step has to
// re-measure it or the graph is drawn at the old scale inside the new box.
followZoom(() => {
  if (state.view === "galaxy") fitCanvas();
});

/* ---- The one stream ------------------------------------------------------ */

startLink();
// "Open the card": one line while an approval card waits (card-link.js).
mountCardLink(document.getElementById("card-link"));
// "Needs input" (needs-input.js): chats Atlas is waiting on, on History.
{ const n = document.getElementById("needs-input-note"); if (n) n.textContent = NEEDS_INPUT.note; }
mountNeedsInput(document.getElementById("needs-input"), {
  invoke,
  toast,
  showing: () => state.view === "history" && !document.hidden,
});
// "Make a view copy" (view-copy.js), on History.
mountViewCopy(document.getElementById("view-copy"), {
  invoke,
  toast,
  showing: () => state.view === "history" && !document.hidden,
});
// "Subscriptions and posts" (my-lists.js), on Work.
mountMyLists(document.getElementById("my-lists"), { invoke, toast });
// "What left this PC" (outside-log.js): the list of outside connections, on Trust.
{ const n = document.getElementById("outside-log-note"); if (n) n.textContent = "Every time Atlas reached outside this PC: when, which feature, which service and how much. Never what was said, and never a password or key. This list stays on this PC."; }
mountOutsideLog(document.getElementById("outside-log"), {
  invoke,
  showing: () => state.view === "trust" && !document.hidden,
});
// The floating "Atlas needs you" card (needs-you-card.js), when it is on.
mountNeedsYouCard(document, { onQueue, openCard: openCardInBar });

onLink((link) => {
  // The same words as every other window. "stream live · stale" used to sit
  // in the same green pill as "stream live", so stale looked fully live.
  const words = linkWords(link);
  dom.linkPill.dataset.connected = String(link.connected);
  dom.linkPill.dataset.tone = words.tone;
  dom.linkText.textContent = words.short;
  dom.linkPill.title = link.error || `${link.base} · last event ${link.lastId}`;
  dom.reconnectLink.hidden = link.connected;
  syncLiveButtons();
  youtubeBlock.linkChanged();
  watchBlock.linkChanged();
  retirementCard.sync();
  if (historyImport) historyImport.sync();
  paintFreshness();
  if (state.view === "now") renderLive();
  renderCounts();
});

dom.reconnectLink.addEventListener("click", () => {
  reconnect();
  dom.linkText.textContent = "Reconnecting…";
  announce("Reconnecting.");
});

// The stream (re)connected: what was read before may be old, and most kinds of
// information send no signal for what changed in between. Forget how fresh
// each card's own read was and read the open tab again. Reads only.
onResync(() => {
  for (const cache of [chats, deep, notes, wiki, fx, cb, sp, upL, brief, quietL,
    wid, hb, md, tk, wk, wl, wp, wi, gl, tp]) {
    cache.at = 0;
  }
  if (state.view === "galaxy") return;
  load(sectionsFor(state.view), { quiet: true }).then(() => render(state.view));
});

onEvent((frame) => {
  pushTrace(frame);
  // A doorbell for the pane that is open. Reading everything on every frame
  // would put the graph's multi-second walk on the event path.
  const kind = String((frame && frame.kind) || "");
  // The next `model` event is the card being answered (or the download
  // moving), so the "waiting for your approval" line has done its job.
  if (kind === "model") {
    const line = Advisor.downloadLine(state.download, frame && frame.data);
    const changed = JSON.stringify(line) !== JSON.stringify(state.download);
    state.download = line;
    if (state.modelAsk || state.modelAskEnded || changed) {
      state.modelAsk = null;
      state.modelAskEnded = null;
      if (state.view === "faculties") renderModels();
    }
  }
  // A deep question finished (`{id, state}` only - a doorbell): read the
  // list again, so the answer shows without polling. Off the Memory tab it
  // is only marked old, and read when the tab is next shown.
  if (kind === "deep") {
    deep.at = 0;
    if (state.view === "memory") loadDeep();
  }
  // Automatic learning saved something (`{ids}` only, never the text): the
  // quiet line, and the list read again. Never a pop-up.
  if (kind === "memory_saved") noteMemorySaved(frame && frame.data);
  // A timer, alarm or reminder went off, or Coming up changed (`{id, kind,
  // state}` only - a doorbell): read the list again. The toast itself is
  // Rust's (brain/schedule.rs toast_fired), so it shows with the Brain shut.
  // A focus session started, changed or ended, or has a line to say
  // (`{state}` or `{state: "callout", seq}` - never what was in front): read
  // it again. The line itself is played by the Atlas bar, fetched by Rust.
  if (kind === "focus") {
    fx.at = 0;
    if (state.view === "work") loadFocus();
  }
  // A chatbot conversation has no event of its own: its progress travels on
  // the one activity line ("Talking to Gemini: message 3 of 5."). Read it
  // again on every activity change while the Work tab is showing.
  if (kind === "activity") {
    cb.at = 0;
    sp.at = 0;
    if (state.view === "work") {
      loadChatbot();
      // A support chat's progress rides on the same activity line ("Chat
      // with Groupon: message 2 of 15.").
      loadSupport();
    }
  }
  if (kind === "schedule") {
    upL.at = 0;
    // Projects too: Goals' weekly check-in is read from this same Coming up
    // list, and Goals is drawn on Projects since 2026-11-09. loadComingUp()
    // repaints only the card whose tab is showing.
    if (showsSchedule() || state.view === "projects") loadComingUp();
    // A briefing went off or is ready (`{id, kind: "briefing", state}`):
    // read the briefing again, its lines by the authenticated route only.
    if (frame && frame.data && frame.data.kind === "briefing") {
      brief.at = 0;
      if (state.view === "myday") loadBriefing();
    }
    // A goal's weekly check-in was approved, paused or changed (`{id, kind:
    // "goal_checkin", state}`): Goals reads its state from the very same
    // Coming up list (goals.js's own module doc says why), so loadComingUp()
    // above already reads the job again - it repaints Goals itself once done.
  }

  const refreshes = {
    model: ["models"],
    finding: ["watch", "watch_report"],
    job: ["jobs"],
    // The learner filled the review queue on its own (or a "Remember:"
    // made a card). Without this the Memory tab showed an old queue until
    // something else refreshed it.
    proposal: ["memory_pending"],
    // ...or saved some on its own (automatic learning): the facts list too.
    memory_saved: ["memory_facts"],
  };
  const sections = refreshes[kind];
  if (!sections) return;
  const showing = VIEW_SECTIONS[state.view] || [];
  if (!sections.some((s) => showing.includes(s))) return;
  load(sections, { quiet: true }).then(() => render(state.view));
});

/* ---- Boot ---------------------------------------------------------------- */

(async () => {
  // The inline bootstrap already painted from localStorage; this reconciles
  // with the store, which is what the other windows read.
  try {
    const stored = await invoke("get_theme");
    if (stored && stored !== dom.root.getAttribute("data-theme")) {
      applyTheme(stored, { persist: false });
    } else {
      dom.themePicker.value = dom.root.getAttribute("data-theme") || THEMES[0];
    }
  } catch (error) {
    dom.themePicker.value = dom.root.getAttribute("data-theme") || THEMES[0];
  }

  repaintTrace();
  // "Forget what you learned last week", said or typed in the Atlas bar:
  // main.js left the place, so the Brain opens at History -> "Forget a time
  // frame" with the list filled in (forget-range-panel.js). "Earlier chats"
  // in the bar, and "Chat history…" in the tray (`#history`), open History
  // itself (the chat audit, 2026-09-28). Navigation only.
  updateMenuVisibility();
  const visible = visibleTabOrder();
  const landing = visible.includes("memory") ? "memory" : (visible[0] || "memory");
  const place = takeAnyPlace() || (location.hash ? location.hash.replace(/^#/, "") : "");
  if (!(await showPlace(place))) await showView(landing);
})();

/**
 * Open the place the Atlas bar or the palette left, if it names one.
 *
 * True when it did. Every place is navigation only - nothing here changes a
 * setting - and the caller falls back to its own landing view when the place
 * is empty or names nothing (a stale key from an older build).
 *
 * A place that is simply one of the rail's own views (`tutorials`, since Help
 * moved to the Brain on 2026-10-08) opens that view: the view key is the
 * catalogue's own `view`, which is what the palette writes, so a new Brain
 * destination needs no new case here.
 */
async function showPlace(place) {
  if (place === FORGET_RANGE_PLACE) {
    await showView("history");
    await openForgetRange();
  } else if (place === HISTORY_PLACE) {
    await showView("history");
    await applyHistoryFilePlace(takePlaceExtras());
  } else if (place === Topics.TOPICS_PLACE) {
    // "Switch off my work topic", said or typed: the picker opens for that
    // topic (topic controls). Nothing changes until Change is tapped.
    await goToTopics(Topics.readTopicPlace(takePlaceExtras()).topicId);
  } else if (place === TUTORIALS_PLACE) {
    // The "Read the FAQ" door and the palette's Help row mean the tutorials and
    // FAQ, not Help's "Start here" tab.
    selectTab($("view-tutorials"), "tutorials");
    // Help, since 2026-10-08: the palette's own Help row leaves this place,
    // and it is the view's key as well, so the branch below would catch it -
    // named here so the one Help destination is greppable and cannot be
    // renamed out from under the palette by accident.
    await showView(place);
  } else if (/^brain\.[a-z0-9.-]+$/.test(String(place)) && menuCard(place) && !tasksPartOf(place)) {
    // A card asked for by its menu id (Find anything, "open my notes"): its
    // view, its tab, and then the card itself.
    takePlaceExtras();
    const card = menuCard(place);
    const view = card.closest(".view").id.replace(/^view-/, "");
    if (ADVANCED_VIEWS.includes(view) && !advancedOpen) dom.advancedToggle?.click();
    await showView(view);
    scrollToCard(card);
  } else if (place === "coming-up") {
    // Coming up is on My day.
    await showView("myday");
  } else if (tasksPartOf(place)) {
    // A card of the Tasks page, asked for by its menu id (the palette).
    await showView("tasks");
    showTaskPart(tasksPartOf(place));
  } else if (Object.prototype.hasOwnProperty.call(VIEWS, place)) {
    // One of the rail's own views. The HUD's "Galaxy" door lands on "galaxy",
    // the memory map (2026-11-09) - and that view is one of the four behind
    // "Advanced". Open the disclosure too, with the same press the owner makes
    // by hand, or he would land on a view with no visible tab saying where he
    // is. `advancedOpen` is this window's own, never stored, so nothing is
    // remembered by it.
    if (ADVANCED_VIEWS.includes(place) && !advancedOpen) dom.advancedToggle?.click();
    await showView(place);
    // A main-screen card's Open also names the card on that tab.
    const card = takePlaceExtras()?.card;
    if (typeof card === "string") scrollToCard(document.getElementById(card));
    else if (place === "work") openWaitingTab();
  } else {
    return false;
  }
  return true;
}

/** The card (or row) in a view with this menu id, or null. */
function menuCard(id) {
  // The Notes card has no menu id of its own; "open my notes" still means it.
  if (id === "brain.memory.notes") return $("notes-card");
  return document.querySelector(`.view [data-menu-id="${String(id)}"]`);
}

/** "Open Work": the tab with something waiting, now or once Work has read it. */
let wantWaitingTabUntil = 0;
function openWaitingTab() {
  wantWaitingTabUntil = selectMarkedTab($("view-work")) ? 0 : Date.now() + 8_000;
}

/** Marks a Work tab, and takes "Open Work" to it if it is still waiting. */
function markWorkTab(tab, waiting) {
  setTabMark($("view-work"), tab, waiting);
  if (waiting && Date.now() < wantWaitingTabUntil) openWaitingTab();
}

/** The Tasks page part holding the card with this menu id, or "". */
function tasksPartOf(place) {
  if (!/^brain\.work\.[a-z-]+$/.test(String(place))) return "";
  const card = document.querySelector(`#view-tasks [data-menu-id="${place}"]`);
  return card ? card.dataset.tasksPart || "" : "";
}

/** The Brain was already open when the Atlas bar asked for a place. */
async function goToPlace(place = takeAnyPlace()) {
  await showPlace(place);
}
window.addEventListener("focus", () => goToPlace());
window.addEventListener("storage", (e) => {
  if (e.key === BRAIN_PLACE_KEY && e.newValue) goToPlace();
  if (e.key && e.key.startsWith("jarvis.menus.")) {
    menuManager.reload();
    updateMenuVisibility();
  }
});

$("open-settings")?.addEventListener("click", () => {
  // The owner asked (2026-10-05) for a Settings door in the program itself,
  // not only the tray icon's row. This opens Settings at the TOP - no place
  // key is left behind, so settings.js's goToPlace() finds nothing to jump
  // to and the window opens where the tray row leaves it. That is what
  // matches the tray row ("Settings and help…", tray.rs ID_SETTINGS ->
  // windows::show_settings) and the jump list, so every door agrees.
  //
  // App lock is not re-checked here and must not be: it lives in
  // windows::show_settings (lock.rs may_open, Covered::Settings), which asks
  // Windows Hello and opens the window once the owner confirms. One gate,
  // every door through it.
  if (IS_TAURI) {
    TAURI.core.invoke("open_fix_place", { place: "settings" });
  } else {
    window.location.href = "settings.html";
  }
});

/**
 * Open Settings AT one card, from a "Change this in Settings" link.
 *
 * The Brain IA audit's recommendation 1 (2026-11-09): Settings is the one
 * place that changes these, and the Brain says the state and links. The road
 * is the rail's "Show or hide menus" road, reused rather than copied: the
 * place travels in `jarvis.settings.place` (settings.js's goToPlace reads it,
 * once and only while fresh) and `open_fix_place` opens the window - it
 * accepts only the window names ("settings", "brain", "history"), never a
 * card. A plain browser has no Tauri to ask, so it goes to the fragment the
 * page already reads.
 *
 * App lock is NOT re-checked here and must not be: it lives in
 * windows::show_settings (lock.rs may_open, Covered::Settings), which asks
 * Windows Hello and opens the window once the owner confirms. One gate,
 * every door through it - the same rule the top-bar Settings door follows.
 *
 * `place` is one lower-case element id on settings.html, never free text:
 * "learning" and "skills-menu" are the two cards this window links to.
 */
function openSettingsAt(place) {
  try {
    localStorage.setItem("jarvis.settings.place",
      JSON.stringify({ place, at: Date.now() }));
  } catch {}
  if (IS_TAURI) {
    TAURI.core.invoke("open_fix_place", { place: "settings" });
  } else {
    window.location.href = `settings.html#${place}`;
  }
}

/**
 * Where a row on the Privacy and Help pages goes: a Settings card, or a card in
 * another view of this window. Navigation only.
 */
async function openFromPage(to) {
  if (to.window === "settings") return openSettingsAt(to.place);
  if (to.window === "help") {
    selectTab($("view-tutorials"), to.tab);
    if (to.card) $("view-tutorials").querySelector(to.card)?.scrollIntoView({ block: "start" });
    return;
  }
  if (ADVANCED_VIEWS.includes(to.view) && !advancedOpen) dom.advancedToggle?.click();
  await showView(to.view);
  if (to.card) scrollToCard(document.getElementById(to.card));
}

/** Help's "Is the PC connected?": asks the link to try again, says where it is. */
function checkTheLink() {
  const link = currentLink();
  if (!link.connected) reconnect();
  return linkWords(link).short;
}

// The two links the Brain IA audit (2026-11-09) put in place of the controls
// this window used to duplicate. `skills-menu` is the Settings Skills card's
// id; `learning` is the Learning card's.
$("skills-open-settings")?.addEventListener("click", () => openSettingsAt("skills-menu"));
$("learning-open-settings")?.addEventListener("click", () => openSettingsAt("learning"));

$("btn-rail-hidden-menus")?.addEventListener("click", () => {
  // The place travels in storage, not in the call: open_fix_place opens the
  // Settings window and accepts only "settings", "brain" and "history"
  // (plain_errors.rs), and settings.js's goToPlace() reads this key on load,
  // on focus and on the storage event. Exactly what the Atlas bar's own "open
  // <a section>" does (main.js openSettingsFromRoute). Bug audit 2026-10-05,
  // R5: with no grant for this window, and "menu-visibility" asked for as the
  // place, this button did nothing at all.
  try {
    localStorage.setItem("jarvis.settings.place", JSON.stringify({ place: "menu-visibility", at: Date.now() }));
  } catch {}
  if (IS_TAURI) {
    TAURI.core.invoke("open_fix_place", { place: "settings" });
  } else {
    window.location.href = "settings.html#menu-visibility";
  }
});
// "Chat history…" in the tray, with the Brain already open (windows.rs
// show_brain_at): the place's name only. `"tutorials"` arrives the same way
// since 2026-10-10 - the "Set up Atlas" card's own "Read the FAQ" - so the
// one Help destination opens whether or not this window was already up.
if (IS_TAURI && TAURI.event && TAURI.event.listen) {
  TAURI.event.listen("brain-place", (event) => {
    const place = event && event.payload;
    // "work" (2026-11-16): "Open Work" on a background job's finished toast.
    // It is `VIEWS.work`, so `showPlace` needs no new branch - only the name
    // here, or an already-open Brain would ignore the click.
    if (place === HISTORY_PLACE || place === TUTORIALS_PLACE || place === "work" || place === "modes") goToPlace(place);
  });
}

// Tabs inside a view (view-tabs.js); before the first showView.
wireViewTabs(document);

// The interruption budget's two pickers: filled once here, and kept in step
// with what the PC holds by renderLive().
wireBudgetPickers();
wireStoriesDoor();
window.addEventListener("pagehide", dropDictation);

console.info(
  `[brain] ready — backend ${IS_TAURI ? "connected" : "absent (browser preview)"}`
);
