---
type: added
issue: 2275
pr: 2295
date: 2026-12-21
box-skill: none
---

Remote spawn and restart carry the primary's resolved engine policy (every `engines.*` key with its source layer and a content revision, `[engines.env]` names but never values) into the role host's `CREW_PROJECT` profile, so host-local CLI reads resolve the primary's engine keys. The host refuses an unsupported schema, a mismatched revision, a stale relaunch, an engine/model/effort outside the role or tier order, an adapter model or role mismatch, or an unset host `[engines.env]` name before launch, with redacted diagnostics. Run records keep the launch revision, and `engine_policy_from` across a policy change.
