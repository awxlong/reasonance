# Experiment: songs from your own study notes, in any language

Status: **design and placeholders only.** Nothing here is wired into the app, and no OCR model is
installed. `notes_to_song.py` runs as a dry run that prints the plan for a given photo and language.

## The idea

Today a learner types a topic and the LLM writes the facts. Learners revising for a test already
have the facts: in their notes, written in class, often in their own language. This experiment turns
a photo or screenshot of those notes into a song in the language they study in, so that the song
teaches what *their* course says, not what the model happens to know.

```
photo / screenshot / PDF page
  │ 1. OCR (vision model, local)          -> raw text with line positions
  │ 2. Clean-up (LLM)                     -> notes as plain text; unreadable bits marked [?], never guessed
  │ 3. Facts from notes (LLM)             -> 5-8 facts, each citing the note lines it came from
  │ 4. Learner checks facts against the photo (side by side)
  │ 5. Lyrics in the target language (LLM)-> sung + display lines, as today
  │ 6. Quiz in the same language (LLM)
  ▼ 7. ACE-Step sings with vocal_language set to that language
```

Steps 5-7 are the existing pipeline with a language added. Steps 1-4 are new.

## Choosing models

Everything must stay local, free and offline, like the rest of Reasonance. Candidates, to be
checked on our own handwritten samples before choosing (published rankings disagree, and
handwriting is still the hardest case for every model):

| Model | Size | Licence | Why consider it |
|---|---|---|---|
| PaddleOCR-VL | ~0.9B | Apache 2.0 | Small, strong on mixed documents (text, tables, formulas), many languages. Default candidate. |
| Chandra OCR 2 | larger | Modified OpenRAIL-M | Handwriting is a headline feature. Licence is not Apache/MIT: check its use restrictions first. |
| LightOnOCR-3-4B | 4B | Apache 2.0 | Reported results on handwritten pages; permissive licence. |
| Tesseract | tiny | Apache 2.0 | No GPU; printed text and screenshots only, poor on handwriting. Fallback. |

Verify each licence and the exact model name on its model card before adding it; this table records
a December 2026 search, not a decision.

Memory: as with Qwen and ACE-Step, run one model at a time. OCR model → unload → Qwen → unload →
ACE-Step. A sub-1B OCR model adds little to the peak.

## Languages

- **Singing:** ACE-Step 1.5 advertises lyrics in 50+ languages; the API takes `vocal_language`
  (`"en"`, `"zh"`, `"ja"`, ...). Pronunciation quality varies by language and needs listening tests.
- **Writing:** Qwen writes facts, lyrics and quiz in the target language. Keep the JSON keys in
  English; only the values change language.
- **"Sung" spelling rules are per language.** "C O two" is an English rule. Each language needs its
  own way of speaking formulas and numbers (Spanish "ce o dos", German "C O zwei"), held in
  `prompts/fragments.json`, not in code.
- **`validate.py` assumes spaces between words.** Its whole-word match fails for Chinese and Japanese,
  where words are not separated. Those languages need a different blank check (match on characters,
  or a tokeniser), and the fill-in-the-blank prompt needs care.

## Accuracy and privacy

- Notes can be wrong. The facts must come only from the notes, each citing its source lines, so the
  learner can compare them with the photo. The LLM may flag a note that looks wrong but must not
  silently "fix" it.
- OCR misreads (`CO2` read as `C02`) are the main new risk. Show the OCR text next to the photo and
  let the learner correct it before facts are written.
- Photos never leave the computer, and are deleted with the song.

## Open questions

1. One page per song, or several pages merged and then split into songs by topic?
2. Should the quiz be in the notes' language when the song is in another (language learners)?
3. Is a separate OCR model needed at all if the chosen LLM reads images well enough? Worth a test.

## Files

- `notes_to_song.py`: the pipeline as typed placeholders; `--dry-run` prints the plan.
- `prompts/facts_from_notes.txt`: draft prompt for step 3.
