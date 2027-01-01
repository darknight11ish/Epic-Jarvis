#!/usr/bin/env python3
"""Writes the plain words for each tool that both apps' step view uses.

    python3 tools/gen_step_words.py

One table here, two files written, so the desktop and the phone cannot say
different things about the same step:

    jarvis-desktop/src/step-plain.js
    jarvis-client/app/src/main/java/com/jarvis/client/net/StepPlain.kt

Each tool has three forms: (finished, happening now, still to do). A tool not
listed here gets a general phrase, never its id. jarvis-desktop/tests/
task-steps.mjs fails if the two files disagree.
"""
import pathlib

WORDS = {
    "github_search": ("Searched GitHub", "Searching GitHub", "search GitHub"),
    "github_list": ("Listed your GitHub projects", "Listing your GitHub projects", "list your GitHub projects"),
    "github_read_file": ("Read a file on GitHub", "Reading a file on GitHub", "read a file on GitHub"),
    "github_ci_status": ("Checked GitHub's tests", "Checking GitHub's tests", "check GitHub's tests"),
    "github_comment": ("Posted a comment on GitHub", "Posting a comment on GitHub", "post a comment on GitHub"),
    "github_open_issue": ("Opened an issue on GitHub", "Opening an issue on GitHub", "open an issue on GitHub"),
    "github_rerun_workflow": ("Ran GitHub's tests again", "Running GitHub's tests again", "run GitHub's tests again"),
    "github_create_repo": ("Created a project on GitHub", "Creating a project on GitHub", "create a project on GitHub"),
    "github_pr_scan": ("Checked your open pull requests", "Checking your open pull requests", "check your open pull requests"),
    "github_merge_pr": ("Merged the pull request", "Merging the pull request", "merge the pull request"),
    # These two tools have several stages (copy, read, edit, check, send) under
    # one name, and the step view only knows the name. So the finished words
    # must be true after any stage: "Changed files and pushed them" was shown
    # after a read that changed nothing.
    "github_fix_and_push": ("Worked on a pull request fix", "Working on a pull request fix", "fix a pull request"),
    "review_changes": ("Reviewed the changes", "Reviewing the changes", "review the changes"),
    "check_records": ("Checked the records", "Checking the records", "check the records"),
    "github_pr_detail": ("Read the pull request", "Reading the pull request", "read the pull request"),
    "github_pr_read": ("Read pull requests", "Reading pull requests", "read pull requests"),
    "github_open_pr": ("Worked on a new pull request", "Working on a new pull request", "open a pull request"),
    "github_workflow": ("Changed a test run", "Changing a test run", "change a test run"),
    "github_issue_labels": ("Changed labels", "Changing labels", "change labels"),
    "github_issue_edit": ("Changed an issue", "Changing an issue", "change an issue"),
    "github_edit_pr": ("Edited the pull request", "Editing the pull request", "edit the pull request"),
    "github_pr_review": ("Reviewed the pull request", "Reviewing the pull request", "review the pull request"),
    "github_issue_state": ("Closed or reopened an issue", "Closing or reopening an issue", "close or reopen an issue"),
    "web_search": ("Searched the web", "Searching the web", "search the web"),
    "read_web_page": ("Read a web page", "Reading a web page", "read a web page"),
    "read_web_pages": ("Read web pages", "Reading web pages", "read web pages"),
    "read_web": ("Read web pages", "Reading web pages", "read web pages"),
    "web_archive": ("Looked up an old web page", "Looking up an old web page", "look up an old web page"),
    "product_check": ("Checked a product", "Checking a product", "check a product"),
    "browser_control": ("Used the browser", "Using the browser", "use the browser"),
    "control_computer": ("Worked on your PC", "Working on your PC", "work on your PC"),
    "control_phone": ("Worked on your phone", "Working on your phone", "work on your phone"),
    "phone_apps": ("Looked at your phone's apps", "Looking at your phone's apps", "look at your phone's apps"),
    "shell_exec": ("Ran a command", "Running a command", "run a command"),
    "run_data_script": ("Ran a calculation script", "Running a calculation script", "run a calculation script"),
    "calculator": ("Did a calculation", "Calculating", "do a calculation"),
    "show_visual": ("Drew a card", "Drawing a card", "draw a card"),
    "file_read": ("Read a file", "Reading a file", "read a file"),
    "my_files": ("Looked through your files", "Looking through your files", "look through your files"),
    "project_read": ("Read a project", "Reading a project", "read a project"),
    "notes_search": ("Searched your notes", "Searching your notes", "search your notes"),
    "memory_search": ("Checked what Atlas remembers", "Checking what Atlas remembers", "check what Atlas remembers"),
    "vault_read": ("Read your notes", "Reading your notes", "read your notes"),
    "vault_write": ("Saved a note", "Saving a note", "save a note"),
    "vault_delete": ("Deleted a note", "Deleting a note", "delete a note"),
    "calendar_read": ("Checked your calendar", "Checking your calendar", "check your calendar"),
    "email_check": ("Checked your email", "Checking your email", "check your email"),
    "draft_email": ("Wrote an email draft", "Writing an email draft", "write an email draft"),
    "send_email": ("Sent an email", "Sending an email", "send an email"),
    "tidy_inbox": ("Tidied your inbox", "Tidying your inbox", "tidy your inbox"),
    "send_text_message": ("Sent a text", "Sending a text", "send a text"),
    "send_text_to_many": ("Put a list of people to text on your phone", "Putting a list on your phone", "text many people"),
    "send_message": ("Sent a message", "Sending a message", "send a message"),
    "send_file_to_phone": ("Sent a file to your phone", "Sending a file to your phone", "send a file to your phone"),
    "calendar_write": ("Changed your calendar", "Changing your calendar", "change your calendar"),
    "story_look": ("Looked at your Story desk", "Looking at your Story desk", "look at your Story desk"),
    "story_add": ("Added to your Story desk", "Adding to your Story desk", "add to your Story desk"),
    "home_read": ("Checked your home devices", "Checking your home devices", "check your home devices"),
    "home_control": ("Changed a home device", "Changing a home device", "change a home device"),
    "change_setting": ("Changed a setting", "Changing a setting", "change a setting"),
    "propose_plan": ("Wrote a plan", "Writing a plan", "write a plan"),
}

GITHUB = ("Did something on GitHub", "Working on GitHub", "work on GitHub")
OTHER = ("Did a step", "Working on a step", "do a step")

HEAD = ("GENERATED by tools/gen_step_words.py - change the table there and run it again.\n"
        "Plain words per tool for the step view: finished, happening now, still to do.")


def js() -> str:
    rows = "".join(f'  {k}: ["{a}", "{b}", "{c}"],\n' for k, (a, b, c) in WORDS.items())
    head = "".join(f"// {line}\n" for line in HEAD.split("\n"))
    q = lambda t: "[" + ", ".join(f'"{w}"' for w in t) + "]"
    return (f"{head}export const WORDS = Object.freeze({{\n{rows}}});\n"
            f"export const GITHUB = Object.freeze({q(GITHUB)});\n"
            f"export const OTHER = Object.freeze({q(OTHER)});\n")


def kt() -> str:
    rows = "".join(f'        "{k}" to listOf("{a}", "{b}", "{c}"),\n' for k, (a, b, c) in WORDS.items())
    head = "".join(f"// {line}\n" for line in HEAD.split("\n"))
    q = lambda t: "listOf(" + ", ".join(f'"{w}"' for w in t) + ")"
    return (f"{head}package com.jarvis.client.net\n\nobject StepPlain {{\n"
            f"    val WORDS: Map<String, List<String>> = mapOf(\n{rows}    )\n"
            f"    val GITHUB: List<String> = {q(GITHUB)}\n"
            f"    val OTHER: List<String> = {q(OTHER)}\n}}\n")


if __name__ == "__main__":
    root = pathlib.Path(__file__).resolve().parent.parent
    (root / "jarvis-desktop/src/step-plain.js").write_text(js(), encoding="utf-8", newline="\n")
    (root / "jarvis-client/app/src/main/java/com/jarvis/client/net/StepPlain.kt").write_text(
        kt(), encoding="utf-8", newline="\n")
