# Project Board

This is a living working-memory document for this repository.
It is intentionally lightweight. Humans and coding agents should update it when useful discoveries, ideas, plans, optimizations, problems, or follow-up work arise during normal development.
Do not turn this into a duplicate issue tracker or a dump of temporary thoughts.

## Inbox

Quick captures that still need classification.

## Ideas & Opportunities

Potential improvements, features, optimizations, or architectural ideas.

## Discoveries & Tips

Useful technical discoveries, undocumented behavior, shortcuts, implementation tricks, platform behavior, or reusable knowledge discovered while working.

## Experiments / Investigations

Things worth testing or researching before deciding whether to implement them.

## Open Questions

- Before integration, provision an authorized Sefaria API key and independent proxy bearer token, update callers, and verify the live notes contract in the intended deployment. No live account operation was performed in PRO-01.
- Rotate the previously embedded account credentials through the owner's credential workflow; assess historical exposure without deleting source history.

Important unresolved questions or uncertainties.

## Planned / Todo

Concrete work that is worth doing but is not part of the current task.

Use Markdown checkboxes where useful:

- [ ] Example item

## Done

- [x] 2026-12-02 PRO-01 isolated repair: removed inline credentials and import-time login, restored executable startup, used supported API-key/form JSON notes submission, and added fail-closed caller authentication and bounded upstream error handling. Offline evidence and deployment limits are recorded in README and tests.

Completed items that are still useful to retain because they document an important decision, discovery, or implementation.

Example:

- [x] Example improvement
  - Implemented: YYYY-MM-DD
  - Commit/PR: ...
  - Notes: ...

## Archive

Older completed/superseded items that still have historical value.
