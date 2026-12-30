---
title: Stop the two apps' tests reading each other
status: idea
area: project
aliases: contract folder, coupling
updated: 2026-12-30
---

# Stop the two apps' tests reading each other

## What Mark asked

Does either app depend on the other when it need not?

## Where it stands

To run, no. In building and testing, somewhat: each side's tests read the other's code, a desktop release waits for the phone's tests, shared example files sit in the phone's folder, and three copies of the look-and-design file differ. Idea: move what both share into the contract folder.
