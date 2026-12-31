---
title: Analytics: simple and detailed
status: in-progress
area: apps
aliases: stats, speed, trends
updated: 2026-12-31
---

# Analytics: simple and detailed

## What Mark asked

A simple page first (how fast and how often Atlas answered this week) and a detailed view one tap away. Numbers stay on the PC and phone, with no conversation words.

## Where it stands

The simple page is approved. The detailed page is drawn with seven tabs, plus Mark's choice of all the ideas borrowed from other projects (speed ranges per model, click a slow answer, filter by clicking, model-change marks, time per tool). The slowest answers stay on the PC. Neither screen is built; it comes after the screen rework.

**Changed by LOG-02 (31 December 2026):** automatic per-answer speed history is
gone. `speed.jsonl` now holds only measurements Mark starts (benchmarks and
model-switch checks), and the current answer's speed is kept in memory while
Atlas runs. So "how fast this week", "click a slow answer" and "time per tool"
pull from a history that no longer exists. Neither screen is built; if one is
built later it needs an explicit, off-by-default history that Mark turns on (with
a clear button), or it must say it covers only the running session and
benchmarks.
