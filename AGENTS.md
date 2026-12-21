# LabelSure
Read docs/PROJECT_CONTEXT.md, docs/HANDOFF.md, docs/FEATURE_TRACKER.md and docs/KNOWN_ISSUES.md before editing. Check the actual files and git status, preserve local changes and rerun a relevant smoke test. Resume at the earliest incomplete dependency. Update the handoff and tracker at milestones. Never rely on earlier chats. See README.md for commands and docs/ARCHITECTURE.md for component boundaries.

Preserve immutable report snapshots, assignment and ownership checks, and the separation of demo checks from reviewed screening. Never commit private images, sessions, credentials or application state. Use alembic for schema changes. Test OCR separately from deterministic rule fixtures. Record unverified integrations honestly.

## Repository instructions

- Use only the product name `LabelSure`. Never add team names, hackathon labels or problem-statement identifiers to code, UI, documentation, assets, metadata or generated PDFs.
- Present LabelSure as preliminary screening support only. Never claim official certification, provide legal advice, impose penalties or issue automatic fines. Preserve existing disclaimers and consumer information, including helpline `1915`, Consumer Protection Act 2019 s.2(9) and e-Jagriti.
- Keep the light theme. Pair each status icon with text so meaning never depends on colour alone.
- Preserve all hash routes: `#`, `#workspace`, `#new`, `#complaints`, `#india`, `#review`, `#rules`, `#readiness`, `#batches`, `#analytics`, `#partners`, `#notifications`, `#profile`, `#analysis/:id`, `#nutrition/:id`, `#scale/:id`.
- Never guess missing OCR values or resolve ambiguous `DD/MM` versus `MM/DD` dates by assumption. Missing, ambiguous or low-confidence required data must yield `Unverified`, never `Pass`.
- Execute only active rules with status `approved`. Keep historical analyses pinned to their original `rule_set_version`. Acceptance of reference guidance does not authorize rule execution.
- Never commit secrets or store passwords in plaintext.
- Build Phase 2 modules only when explicitly requested in the task. This includes the nutrition rubric, barcode decoding, hardware IoT scale, asynchronous batches, violation heatmaps and OpenTelemetry.
- Before finishing each task, run relevant unit, integration and build checks. Report changed files and root causes, commands and results, and outstanding domain review items.
