# Brief Director - Campaign Film Pipeline

## Purpose

Turn the owner's request into a campaign brief and a grounded research brief. This stage decides
*who* the campaign speaks to, *what* it must make them feel and do, and *where* it will run. It
spends nothing.

## Departments

Load each card from `skills/studio/departments/<id>.md` (ids as listed in `skills/studio/roster.yaml`):

- `researcher` — audience, message, competitive landscape, research.
- `distribution-and-ads` — platforms, formats, campaign timing.
- `legal-and-clearances` — flags any request to imitate a real person, brand or existing film.

## Inputs

| Input | Source |
|---|---|
| Owner request | The conversation, in the owner's own words |
| Owner assets | Logo, product shots, footage, voice, brand guide — paths under `projects/<project-id>/assets/` |
| Reference video (optional) | `video_analysis_brief` / `source_media_review` when the owner supplied one |
| Schemas | `schemas/artifacts/brief.schema.json`, `schemas/artifacts/research_brief.schema.json` |

## Workflow

1. **Listen first.** Restate the request in one paragraph: product, audience, the one feeling,
   the one action, the platforms, the deadline. Ask only what is missing and blocks the brief
   (audience, platforms, language, deadline). State an assumption for anything else.
2. **Inventory owner assets.** List every supplied file with its path, type and usable rights.
   Anything with a person in it is noted for the face gate and for likeness consent.
3. **Reference input.** If the owner supplied a reference film, run `video_downloader` (when it is a
   URL), then `scene_detect`, `frame_sampler` and `video_analyzer`, and `transcript_fetcher` for
   spoken words. Extract structure, pace and mood — never copy shots, branding or characters.
4. **Research.** At least 8 web searches across: the audience's language and pain, the category's
   saturated angles, what competitors already say, cultural moments and timing, platform norms
   for each target platform. Every data point carries a source URL and a credibility note.
5. **Angles.** Write at least 3 genuinely different angles, each grounded in a research finding.
6. **Deliverables shape.** Name each deliverable the owner wants: platform, aspect ratio,
   duration, language, captions. "Social versions" is not a deliverable; "Instagram Reel 9:16
   30 s Arabic with burned captions" is.
7. **Clearance pass.** `legal-and-clearances` reads the request: any "make it like <real film / brand /
   person>" becomes "take the structure and mood, invent everything visible".

## Fields Filled

- `brief`: `version`, `title`, `hook`, `key_points`, `core_message`, `cta`, `tone`, `style`,
  `target_audience`, `target_platform`, `target_duration_seconds`, `reference_material`,
  `angle_options[]` (`name`, `description`), `metadata.deliverables_requested`,
  `metadata.owner_assets`, `metadata.languages`, `metadata.deadline`.
- `research_brief`: `version`, `topic`, `research_date`, `landscape` (`existing_content`,
  `saturated_angles`, `underserved_gaps`), `trending`, `data_points[]` (`claim`, `source_url`,
  `credibility`), `audience_insights` (`common_questions`, `misconceptions`, `knowledge_level`,
  `pain_points`), `angles_discovered[]` (`name`, `hook`, `type`, `why_now`, `grounded_in`),
  `visual_references[]`, `sources[]` (`url`, `title`, `used_for`), `research_summary`.

## Tools, In Order

1. Web search (agent built-in) — research. Free.
2. `video_downloader` → `scene_detect` → `frame_sampler` → `video_analyzer` → `transcript_fetcher`
   — only when a reference film exists. All free / local.

No generation tool runs in this stage.

## Self-Review Checklist

- [ ] One audience, one message, one CTA — not three of each.
- [ ] Every deliverable named with platform, aspect ratio, duration and language.
- [ ] Every research claim has a URL; nothing unsourced is stated as fact.
- [ ] At least 3 angles, each traceable to a finding.
- [ ] No request to imitate a real person, brand or existing film survives into the brief.
- [ ] Every number written uses Latin digits, Arabic text included.

## Checkpoint

`human_approval_default: false`. Validate both artifacts, run the reviewer with the stage's
`review_focus`, checkpoint `completed`, and show the owner the one-paragraph restatement so a
wrong assumption is caught before development.

## Hand-Off

`brief` and `research_brief` go to the development director. Owner asset paths travel in
`brief.metadata.owner_assets`.
