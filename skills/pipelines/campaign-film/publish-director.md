# Publish Director - Campaign Film Pipeline

## Purpose

Prepare the campaign's publishing and ads plan: what goes where, when, with which caption, to
which audience, at what proposed daily budget. **This stage never posts and never spends.**
Posting and ad spend are the owner's own press. Output: `publish_log` with every entry as a
draft or pending review, plus the export bundle.

## Departments

Load each card from `skills/studio/departments/<id>.md` (ids as listed in `skills/studio/roster.yaml`):

- `distribution-and-ads` — calendar, captions, hashtags, ads plan.
- `screenwriter` — caption and ad copy in the brand voice.
- `legal-and-clearances` — claims, licences, likeness, imitation check on every line.
- `deliverables-manager` — the export bundle.

## Inputs

`qc_report`, `deliverables_plan` (required); `production_bible`, `proposal_packet`,
`render_report` (optional). Schema: `schemas/artifacts/publish_log.schema.json`.

## Workflow

1. **Only QC-passed files.** Every entry points at a file that passed `qc_report`.
2. **Calendar.** For each deliverable: platform, proposed date and time slot (Latin digits),
   visibility, the version it uses.
3. **Captions and metadata.** Title, description, hashtags per platform in the brand voice. Speak
   in outcomes; no numbered feature or architecture slogans; genuine buyer facts (price, phone,
   times) only when needed. Arabic copy uses Latin digits.
4. **Ads plan (a proposal, not a launch).** Audience, placements, proposed daily budget, duration,
   creative per placement, what success looks like. Written for the owner to approve and press.
   Do not create campaigns, ad sets, ads or boosts through the `meta-ads` connector, and do not
   publish through the `instagram` connector, unless the owner presses for that exact action in
   their own message.
5. **Entries.** Every `publish_log` entry has `status` `draft` or `pending_review` — never
   `published` from this pipeline.
6. **Bundle.** `export_bundle` packages every deliverable, caption files, key art, and the plan.

## Fields Filled

`publish_log.entries[]`: `platform`, `status` (`draft` / `pending_review`), `visibility`,
`export_path`, `timestamp`, `metadata_used` (`title`, `description`, `hashtags`, `chapters`);
`publish_log.metadata`: `calendar[]`, `ads_plan` (`audience`, `placements`,
`proposed_daily_budget`, `duration_days`, `creatives`, `success_measures`), `bundle_path`,
`owner_press_required: true`.

## Tools, In Order

1. `export_bundle` — the package.

The `instagram` and `meta-ads` connectors are read-only here unless the owner presses for a post
or an ad in their own words.

## Self-Review Checklist

- [ ] Every entry is draft or pending_review; nothing posted, nothing spent.
- [ ] Every entry points at a QC-passed file.
- [ ] Copy speaks in outcomes, no numbered slogans, Latin digits.
- [ ] The ads plan is a proposal with a budget for the owner to approve.

## Checkpoint

`human_approval_default: true`. Validate, review, checkpoint `awaiting_human`, present the
calendar, captions, ads plan and the bundle path — then end your turn. The owner presses publish.

## Hand-Off

The bundle and `publish_log` are the campaign. The run ends here.

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). After review passes:
checkpoint with `status="awaiting_human"`, present the summary (the Backlot board renders
the artifact), and **END YOUR TURN**. Do not start the next stage in the same response.
Approval is per-gate — an earlier "go ahead" does not cover this gate.
