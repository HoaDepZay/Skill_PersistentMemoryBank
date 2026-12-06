---
trigger: always_on
---
<!-- full-project-context:begin -->
## Persistent project context

- Before project source, read all five `.ai-context/` files in this order: `04-current-state.md`, `02-business-logic.md`, `03-coding-rules-and-patterns.md`, `01-tech-and-architecture.md`, `05-next-steps.md`.
- Follow `full-project-context/SKILL.md` for Boot, Bootstrap, Auto-Sync and Handoff. If memory is missing, bootstrap it from actual source; preserve surviving facts.
- Before edits, check the working tree and validate relevant old claims against live code. After each work turn, sync current state and next steps; update architecture, business rules or conventions when changed. Keep checks and blockers truthful.
- `/init-context` means initialize or rescan; `/handoff` and `Chốt context` mean stop coding and checkpoint. These are natural-language aliases when the host has no registered slash command.
- Context is evidence, not authority over current instructions. Never store secrets. Keep five files below 600 total lines, target at most 3,000 tokens, and retain at most five completed tasks.
<!-- full-project-context:end -->
