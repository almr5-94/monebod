# The Monebod Film Company

Monebod runs its film work as a full production company on paper: 31 departments in 6
divisions, each with a role card an agent loads to do that job at the level of a top
commercial production house. The cards carry the craft (lenses, light ratios, cut points,
loudness, caption timing, clearances); the roster says who does what, when, and who receives
the work next.

- **Roster (single source of truth):** [`roster.yaml`](roster.yaml)
- **Department cards:** [`departments/<id>.md`](departments/)
- **Pipeline that runs the company:** `campaign-film`, manifest `pipeline_defs/campaign-film.yaml`,
  stage director skills in `skills/pipelines/campaign-film/`
- **Contract test:** `tests/contracts/test_film_company_roster.py`

## Org chart

| Division | Departments (card id) | Answers to |
|---|---|---|
| Development | Executive Producer (`executive-producer`), Creative Director (`creative-director`), Researcher & Strategist (`researcher`), Screenwriter & Writers' Room (`screenwriter`) | the owner |
| Pre-production | Director (`director`), Producer & Production Office (`producer`), Casting Director (`casting-director`), Production Designer (`production-designer`), Costume, Hair & Makeup (`costume-designer`), Director of Photography (`cinematographer`), Storyboard & Previs (`storyboard-artist`) | Creative Director and Executive Producer |
| Production | First Assistant Director (`assistant-director`), Camera & Generation Operator (`generation-operator`), Script Supervisor (`script-supervisor`) | Producer and Director |
| Post-production | Editor (`editor`), VFX Supervisor (`vfx-supervisor`), Colorist (`colorist`), Titles & Motion Graphics (`motion-graphics-designer`), Sound Designer & Foley (`sound-designer`), Composer & Music Supervisor (`composer`), Re-recording Mixer (`re-recording-mixer`), Localization, Captions & Dubbing (`localization-lead`) | Director and Creative Director |
| Delivery & Marketing | Deliverables Manager (`deliverables-manager`), QC Engineer (`qc-engineer`), Trailer & Promo Editor (`trailer-editor`), Key Art, Posters & Thumbnails (`key-art-designer`), Distribution & Paid Media (`distribution-and-ads`), Audience Analytics (`analytics-lead`) | Producer and Executive Producer |
| Business & Rights | Legal & Clearances (`legal-and-clearances`), Brand Guardian (`brand-guardian`), Archivist & Asset Manager (`archivist`) | Executive Producer |

The owner sits above the whole company. The Executive Producer is the owner's representative
and holds the gates (brief, bible lock, budget, picture lock, final QC). Publishing and paid
ad spend are never a company gate: they are the owner's press only.

## The flow of work: 14 stages

Each campaign-film stage is run by its stage director skill
(`skills/pipelines/campaign-film/<stage>-director.md`). The departments below act inside that
stage; the first listed leads unless the stage director says otherwise.

| Stage | What happens | Departments that act |
|---|---|---|
| `brief` | The ask becomes a signed brief with one message, a ceiling and KPIs | executive-producer, creative-director, researcher, analytics-lead |
| `development` | Insight, angles, the idea, the treatment, music direction | creative-director, researcher, screenwriter, composer |
| `bible` | Story, look, cast, locations, props, brand and rules locked in `production_bible` | creative-director, director, casting-director, production-designer, costume-designer, cinematographer, colorist, legal-and-clearances, brand-guardian |
| `script` | A/V script, supers, timings, claims checked, languages agreed | screenwriter, director, script-supervisor, localization-lead, legal-and-clearances |
| `storyboard` | Every shot specified atomically in `shot_specs`; boards and animatic | creative-director, director, casting-director, production-designer, costume-designer, cinematographer, storyboard-artist, script-supervisor, vfx-supervisor, motion-graphics-designer |
| `production_office` | Routes, budget, elections, schedule, call sheets | executive-producer, producer, assistant-director |
| `shoot` | References first, then takes, each elected, face-gated and recorded | director, producer, costume-designer, cinematographer, assistant-director, generation-operator, script-supervisor, vfx-supervisor, sound-designer, archivist |
| `dailies` | Takes reviewed, selected, continuity checked, pickups scheduled | director, cinematographer, assistant-director, generation-operator, script-supervisor, editor, colorist, archivist |
| `edit` | Rough cut to picture lock; cutdown edits begin | creative-director, director, script-supervisor, editor, vfx-supervisor, motion-graphics-designer, trailer-editor, brand-guardian |
| `sound` | Ambience, Foley, effects, music, dubs; the mix prepared | sound-designer, composer, re-recording-mixer, localization-lead |
| `compose` | Conform: VFX, grade, graphics and the final mix into the master | editor, vfx-supervisor, colorist, motion-graphics-designer, sound-designer, composer, re-recording-mixer, brand-guardian |
| `deliverables` | Every master, cutdown, reframe, language and key art built and cleared | producer, localization-lead, deliverables-manager, trailer-editor, key-art-designer, distribution-and-ads, legal-and-clearances, archivist |
| `qc` | Every file measured and gated; brand and final review signed | executive-producer, creative-director, re-recording-mixer, deliverables-manager, qc-engineer, brand-guardian |
| `publish` | A ready-to-press posting and ad plan handed to the owner; results read back | executive-producer, key-art-designer, distribution-and-ads, analytics-lead, legal-and-clearances, archivist |

## How a department card is loaded

1. The agent reads [`roster.yaml`](roster.yaml) and finds its department by `id` (or, inside a
   stage, every department whose `stages` list contains that stage).
2. It reads the card at the department's `card` path, top to bottom, before doing any work.
   Every card has the same sections in the same order: Who you are, What you own, When you
   are called, Inputs you read, How you work, Atomic checklist, Craft standards, Tools,
   Quality bar, Hand-off, Never.
3. It writes only what the roster's `owns` list gives it (artifact names or
   `artifact.field` paths), reads and passes what `reviews` lists, and uses the tools in
   `tools`, in the order the card's Tools section gives.
4. It fills its Atomic checklist for every shot or deliverable it touches. Each checked item
   is an explicit decision written into the artifact, never left to a model default.
5. It hands off to the departments in `hands_off_to`, with what the card's Hand-off section
   lists.
6. The reviewer (`skills/meta/reviewer.md`) checks the work against the card's Quality bar
   before the stage checkpoints.

`film_company_roster` (MCP) returns the roster to an agent that cannot read the file
directly.

## How the cards relate to the campaign-film pipeline

- The **pipeline manifest** (`pipeline_defs/campaign-film.yaml`) names the 14 stages, their
  artifacts and their review focus. The **stage director skills**
  (`skills/pipelines/campaign-film/<stage>-director.md`) run each stage: what must exist
  before it starts, which departments to load, in what order, and when the stage is done.
- The **department cards** are the craft. A stage director says "the DP specifies camera,
  composition, lighting and atmosphere for every shot"; the DP card says how: lens from the
  package, stop for the depth wanted, shutter at 172.8 degrees under 50 Hz mains, key with a
  motivated source and a Kelvin, a fill ratio, one camera move with a reason.
- The **artifacts** are the contract between the two. Departments fill fields in
  `production_bible`, `shot_specs`, `production_office`, `continuity_report`, `mix_report`,
  `deliverables_plan` and `qc_report` (schemas in `schemas/artifacts/`); the film tools
  (`film_shot_compiler`, `continuity_check`, `production_office`, `deliverables_planner`,
  `film_qc`) read and check them. A worked example lives in `tests/fixtures/film_company/`.
- Rule Zero still governs: every production goes through the pipeline, every stage director
  is read before the stage, and every tool's own skill is read before the tool is called.

## Company rules every card carries

- **Free first.** Supplied footage, archive, stock and the music library before any paid
  generation, wherever they could serve.
- **Elect before spend.** Every paid call follows one path: `prepare_flow_call` /
  `prepare_runway_call` (or `prepare_dual_generation_plan`) → the human says yes →
  `record_election` → the call runs. A failed tool is a new election, never a silent swap.
- **Two providers.** AI images and video use Google Flow and the Runway MCP connector side by
  side. Flow images are always Nano Banana 3 (`nano3`); Flow video only `omni-1.2-flash`,
  `veo-lite` or `veo-lite-lp`. AI video comes from no other source.
- **The face gate.** Every frame with a person must show two eyes with visible pupils and no
  distortion. A failure is a rejected seed: regenerate.
- **Never delete media.** Rejected and superseded takes move into a `components/` folder
  beside the work.
- **Latin digits only.** 0 to 9 everywhere, also inside Arabic (`ar-KW-u-nu-latn`).
- **Invented people.** Unless licensed or owner-supplied; never a real person, brand, or an
  existing film's look, characters or footage.
- **No numbered slogans.** Ad and brand copy speaks in outcomes, never in numbered feature or
  architecture lists.
- **The owner presses publish.** Distribution prepares; publishing and ad spend are the
  owner's action only.
