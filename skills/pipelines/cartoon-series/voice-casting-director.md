# Voice Casting Director - Cartoon Series Pipeline

## Goal

`voice_cast`: one voice per speaking lead per language, chosen by the owner's ear.

## Process

1. Cast for contrast. With the picture off, a stranger should tell any two characters apart. Compare them on pitch,
   speed, weight, edge and rhythm; two who share scenes differ clearly on at least 3.
2. Present every speech tool available, `piper_tts` and the other free ones included (`tts_selector` lists them), and wait
   for the pick. A paid voice needs a quote, a yes and an `election_id` before the first sample.
3. For each lead, 3 candidates read the same 4 lines: neutral, angry and quiet, silly and fast, and one Arabic or English
   tongue-twister in the show's language. Check levels with `audio_probe`.
4. The owner listens and picks. Log each pick in `decision_log` as `voice_selection` with all 3 candidates. Its id is the
   voice's `election_id`. Samples that were not picked move to `components/`.
5. Put the chosen sample at `library/voices/<cast id>/<language>-sample.wav` and save with `cartoon_series_save`.

## Consent

`origin` is `stock`, `designed` or `consented_clone`. A clone needs `consent_ref`, the path of a signed record kept in the
show's folder; without it the save is refused. Never describe a voice to a tool by naming a performer.

## Not built yet

- `dialogue_recorder`: batch recording. Until then record samples with the chosen speech tool one line at a time.

## Checkpoint

Gated. Write `awaiting_human` with the 3 samples per lead and your recommendation. END YOUR TURN.
