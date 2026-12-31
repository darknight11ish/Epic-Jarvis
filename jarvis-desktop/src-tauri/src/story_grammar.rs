//! Spelling and grammar for the Story desk, checked on this PC.
//!
//! The checker is `harper-core` (Apache-2.0), American English. It is compiled
//! into the app: no network, no file is written, and nothing here logs a word
//! of what it is given.
//!
//! It only ever offers small fixes (up to 3 words). It never offers to rewrite
//! a sentence: the writing is the storyteller's.

use std::sync::{Mutex, OnceLock};

use harper_core::linting::{LintGroup, LintKind, Linter, Suggestion};
use harper_core::parsers::Markdown;
use harper_core::spell::FstDictionary;
use harper_core::{remove_overlaps, Dialect, Document};
use serde::Serialize;

/// The only window that may ask.
const WINDOW_LABEL: &str = "stories";
/// The longest text checked in one go, in characters.
const MAX_CHARS: usize = 400_000;
/// The longest fix, and the longest stretch of text a finding may cover.
const MAX_WORDS: usize = 3;
/// How many spellings are offered at most.
const MAX_CHOICES: usize = 3;

/// One thing worth a second look. `from` and `to` are UTF-16 offsets, which is
/// how JavaScript counts. Each entry of `words` replaces exactly `from..to`;
/// an empty entry means "take these characters out".
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Found {
    from: usize,
    to: usize,
    kind: &'static str,
    say: String,
    words: Vec<String>,
}

#[tauri::command]
pub async fn story_grammar(
    window: tauri::WebviewWindow,
    text: String,
) -> Result<Vec<Found>, String> {
    if window.label() != WINDOW_LABEL {
        return Err("The spelling check only works on the Story desk.".to_string());
    }
    // A long page takes a while, so it is checked off the main thread.
    tauri::async_runtime::spawn_blocking(move || check(&text))
        .await
        .map_err(|_| "The spelling check stopped. Please try again.".to_string())?
}

/// The word lists and rules take a moment to build, so they are built once.
fn linter() -> &'static Mutex<LintGroup> {
    static LINTER: OnceLock<Mutex<LintGroup>> = OnceLock::new();
    LINTER.get_or_init(|| {
        let mut group = LintGroup::new_curated(FstDictionary::curated(), Dialect::American);
        // This rule ("could of") stops the program on some odd text in this
        // version of the checker, and a release build cannot recover from
        // that: the whole app would close. It stays off.
        group.config.set_rule_enabled("ModalOf", false);
        // It offers "chi an" for a slip like "chian", and hides the spelling
        // rule's real words. Without it the spelling rule answers.
        group.config.set_rule_enabled("SplitWords", false);
        // A page heading is the writer's to capitalise.
        group.config.set_rule_enabled("UseTitleCase", false);
        Mutex::new(group)
    })
}

fn check(text: &str) -> Result<Vec<Found>, String> {
    if text.chars().count() > MAX_CHARS {
        return Err("This is too long to check in one go. Try one page at a time.".to_string());
    }
    let original: Vec<char> = text.chars().collect();

    // Indented lines would be read as computer code and skipped, so the
    // indent is left out. `origin` says where each kept character came from.
    let mut clean = String::with_capacity(text.len());
    let mut origin = Vec::with_capacity(original.len());
    let mut line_start = true;
    for (at, &c) in original.iter().enumerate() {
        if line_start && (c == ' ' || c == '\t') {
            continue;
        }
        line_start = c == '\n';
        // A "|" inside "[[...]]" can stop this version of the checker (see
        // the rule switched off below for why that matters), so it reads a
        // space there instead.
        clean.push(if c == '|' { ' ' } else { c });
        origin.push(at);
    }

    // `utf16[i]` is where character `i` starts, counted the JavaScript way.
    let mut utf16 = Vec::with_capacity(original.len() + 1);
    let mut units = 0;
    for c in &original {
        utf16.push(units);
        units += c.len_utf16();
    }
    utf16.push(units);

    let document = Document::new_curated(&clean, &Markdown::default());
    let mut lints = linter()
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner)
        .lint(&document);
    // Style advice is dropped before overlaps are, so it cannot hide a mistake.
    lints.retain(|l| kind_of(l.lint_kind).is_some());
    remove_overlaps(&mut lints);

    let mut found = Vec::new();
    for lint in lints {
        let Some(kind) = kind_of(lint.lint_kind) else {
            continue;
        };
        if lint.span.start >= lint.span.end || lint.span.end > origin.len() {
            continue;
        }
        let start = origin[lint.span.start];
        let end = origin[lint.span.end - 1] + 1;
        let here: String = original[start..end].iter().collect();
        // A fix across markdown marks or two lines would damage the page.
        if here.contains(['*', '_', '`', '[', ']', '|', '\n']) {
            continue;
        }
        if here.split_whitespace().count() > MAX_WORDS {
            continue;
        }
        let spelling = lint.lint_kind == LintKind::Spelling;
        // Names of people and places are not in any word list.
        if spelling && starts_with_capital(&here) {
            continue;
        }
        let mut words: Vec<String> = Vec::new();
        for suggestion in &lint.suggestions {
            let word = match suggestion {
                Suggestion::ReplaceWith(chars) => chars.iter().collect(),
                Suggestion::InsertAfter(chars) => {
                    format!("{here}{}", chars.iter().collect::<String>())
                }
                Suggestion::Remove => String::new(),
            };
            if word.split_whitespace().count() <= MAX_WORDS && !words.contains(&word) {
                words.push(word);
            }
            if words.len() == MAX_CHOICES {
                break;
            }
        }
        // A misspelled word is worth showing with no idea for a fix; advice
        // with no small fix is not.
        if words.is_empty() && !spelling {
            continue;
        }
        let say = if spelling {
            "This may be spelled wrong.".to_string()
        } else {
            lint.message.replace('`', "\"")
        };
        found.push(Found {
            from: utf16[start],
            to: utf16[end],
            kind,
            say,
            words,
        });
    }
    found.sort_by_key(|f| (f.from, f.to));
    Ok(found)
}

/// The plain name of a finding, or `None` for advice about style, which is not
/// this checker's business in somebody's own story.
fn kind_of(kind: LintKind) -> Option<&'static str> {
    match kind {
        LintKind::Style | LintKind::Enhancement | LintKind::Readability | LintKind::Regionalism => {
            None
        }
        LintKind::Spelling | LintKind::Typo => Some("spelling"),
        LintKind::Capitalization => Some("capital"),
        LintKind::Punctuation | LintKind::Formatting => Some("punctuation"),
        LintKind::Repetition | LintKind::Redundancy => Some("repeat"),
        _ => Some("grammar"),
    }
}

fn starts_with_capital(word: &str) -> bool {
    word.chars()
        .find(|c| c.is_alphabetic())
        .is_some_and(char::is_uppercase)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The text a finding points at, cut the way JavaScript would cut it.
    fn at(text: &str, f: &Found) -> String {
        let units: Vec<u16> = text.encode_utf16().collect();
        String::from_utf16_lossy(&units[f.from..f.to])
    }

    fn pointed(text: &str) -> Vec<String> {
        check(text).unwrap().iter().map(|f| at(text, f)).collect()
    }

    #[test]
    fn a_misspelled_word_is_found_with_a_few_spellings() {
        let text = "We walked to the libary after lunch.";
        let found = check(text).unwrap();
        assert_eq!(found.len(), 1, "{found:?}");
        assert_eq!(at(text, &found[0]), "libary");
        assert_eq!(found[0].kind, "spelling");
        assert!(found[0].words.iter().any(|w| w == "library"), "{found:?}");
        assert!(found[0].words.len() <= MAX_CHOICES);
    }

    #[test]
    fn a_split_word_is_not_offered_when_a_real_single_word_is() {
        for text in ["The chian was broken.", "We sat on the chian by the gate."] {
            let found = check(text).unwrap();
            assert_eq!(found.len(), 1, "{found:?}");
            assert!(!found[0].words.is_empty(), "{found:?}");
            assert!(found[0].words.iter().all(|w| !w.contains(' ')), "{found:?}");
        }
    }

    #[test]
    fn offsets_count_the_javascript_way() {
        let text = "Grandpa \u{1F600}\u{1F600} went to the libary.";
        assert_eq!(pointed(text), ["libary"]);
    }

    #[test]
    fn names_are_left_alone() {
        let text = "Then Siobhan and Vytautas drove to Pszczyna with Oyelaran's dog.";
        assert_eq!(pointed(text), Vec::<String>::new());
    }

    #[test]
    fn markdown_marks_are_not_mistakes() {
        let text =
            "# The farm\n\nMy **first** job was _hard_.\n\n- We had a [red barn](barn.md).\n\
                    > It was cold.\n";
        assert_eq!(pointed(text), Vec::<String>::new());
    }

    #[test]
    fn indented_paragraphs_are_still_checked() {
        let text = "\tWe sat down.\n\n    Then we saw the libary.";
        assert_eq!(pointed(text), ["libary"]);
    }

    #[test]
    fn a_repeated_word_gets_a_small_fix() {
        let text = "We went to the the market.";
        let found = check(text).unwrap();
        assert_eq!(found.len(), 1, "{found:?}");
        assert_eq!(at(text, &found[0]), "the the");
        assert!(found[0].words.iter().any(|w| w == "the"), "{found:?}");
    }

    #[test]
    fn a_long_sentence_is_never_offered_a_rewrite() {
        let text = "and then we went on and on ".repeat(20);
        for f in check(&text).unwrap() {
            assert!(
                at(&text, &f).split_whitespace().count() <= MAX_WORDS,
                "{f:?}"
            );
            for word in &f.words {
                assert!(word.split_whitespace().count() <= MAX_WORDS, "{f:?}");
            }
        }
    }

    #[test]
    fn odd_text_does_not_break_it() {
        for text in [
            "",
            "   ",
            "\n\n\t",
            "**",
            "[[a|b]]",
            "```\nx",
            "\u{1F600}",
            "a\r\nb",
        ] {
            assert!(check(text).is_ok(), "{text:?}");
        }
    }

    /// Found by throwing random text at the checker: with the "could of" rule
    /// on, each of these stopped the program.
    #[test]
    fn text_that_once_stopped_the_checker_is_fine() {
        for text in [
            ".2 of c\u{201c}Athe  ``` e\u{e9}(could %an more |and ]and the [[ aA)'$ \t*\u{2014}-! -  ,<b> 's \rThe then \
             \u{201c}]a  |[could ]] of ",
            " &\nme@x.org )\u{200d} \u{201d}1st \tthere \u{e9}$ *to  -  \u{201c} -  [[ \n\"`an't ,n't \r I)-\u{df}1\u{201c}than \
             me@x.org '|#<b> \u{1F600}`\rmore >\u{2014}$&I\u{1F600}<b>  ]] ``` >]] ",
            "of there ?h[[ \u{2026}`;Ian |me@x.org  11st cthe \"I<b> \t\u{2026}\u{200d} 1]\"'a\u{2019}h(A$abeb\"I \u{1F600}]c\"b`]] ",
        ] {
            assert!(check(text).is_ok(), "{text:?}");
        }
    }

    #[test]
    fn too_long_is_refused_plainly() {
        assert!(check(&"a".repeat(MAX_CHARS + 1)).is_err());
    }
}
