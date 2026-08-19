---
name: verify-parity-end-to-end
description: "Prove parity between two frontends over one shared catalog (ACP vs TUI) per advertised command through the REAL shipped artifact before claiming it; shared semantics live in ONE implementation both hosts delegate to. Learned 2026-08-19 from the Agent Vesper port: ACP /skills answered 'No learned skills.' while the TUI listed them, 15 of 28 advertised commands were stubs, and docs claimed full parity."
environments: ["python", "rust"]
requires_tools: ["run_command"]
tasks: ["parity", "acp", "verification", "e2e", "drift", "release"]
---

# Verify Parity End-to-End Before Claiming It

A port shipped claiming "full slash-command parity with the TUI" while the
user saw `No learned skills.` over ACP. Three independent wiring gaps
survived green unit tests and CI.

## When to apply

- Claiming parity between two frontends over one shared catalog.
- Adding/renaming commands, store roots, or global layers in either host.
- Opening shared durable stores from a new composition.

## Rules

1. **ONE shared implementation.** Cross-host semantics (store-open roots,
   command execution) live in ONE module; both hosts delegate. Parallel
   private copies WILL drift — the drift here was exactly a private
   `open_default` in one binary gaining a global layer the shared one
   lacked.
2. **Every advertised catalog name needs a real match arm** in the shared
   executor. `_ => Unknown` fallthrough prints "Unknown command" for a
   command you advertise.
3. **Prove each surface through the real shipped artifact**: spawn the
   actual server binary, drive its wire protocol (ACP JSON-RPC over stdio
   with real pipes), assert user-visible output. Unit tests on internals
   cannot catch wiring gaps.
4. **Grep shipped text for stub markers** ("not available yet",
   "deferred", "TODO") over README/AGENTS/docs before declaring a surface
   done; update the docs in the same commit as the fix.
5. **Append-then-rewrite persistence**: an atomic rewrite issued after an
   append must include the just-appended record in its buffer, or it
   clobbers it; only fresh reopens lose data, so in-process tests mask it.
6. **Verify CI on the final HEAD after every push**, including docs-only
   pushes.

## Failure signature (do not repeat)

- One frontend showed empty where the other showed real data (skills,
  sessions, lineage).
- Advertised command list longer than the executor's match arms.
- A "parity" claim in docs with zero end-to-end test through the binary.
