# Confirm and cancel sound concepts

An audition page for user interface sounds in a car. Pick a taste and a
concept, then press the buttons on the mock car display to hear the sounds in context.

The page has no build step. Everything it shows comes from one file, `sounds.json`.
To add, remove or replace sounds you edit that file and put audio files in `sounds/`.
You never need to touch `index.html`.

## Adding or replacing sounds

**Replace a sound, same name:** overwrite the file in `sounds/` and commit. Done.

**Replace a sound, new name:** put the new file in `sounds/`, then change the matching
`"file"` path in `sounds.json`.

**Add a concept:** add an entry to a taste's `"concepts"` list:

```json
{
  "name": "Chime",
  "idea": "One line on why this concept exists.",
  "confirm": { "file": "sounds/my_chime_confirm.wav", "note": "What you hear" },
  "cancel":  { "file": "sounds/my_chime_cancel.wav",  "note": "What you hear" }
}
```

**Add a taste:** add an entry to the top-level `"tastes"` list:

```json
{
  "label": "Hybrid",
  "icon": "spark",
  "accent": "#7a4fd0",
  "shape": "round",
  "concepts": [ ... ]
}
```

**Remove** a concept or taste by deleting its entry. Order in the file is order on the page.

### Fields

| Field | Where | Required | Meaning |
| --- | --- | --- | --- |
| `password_sha256` | top level | no | Turns on the password screen. Set it with `tools/set_password.py`, never by hand. |
| `title`, `intro` | top level | no | Page heading and the line under it. Use `intro` to say what to do on the page. |
| `subtitle` | top level | no | Small line under the heading, for example the version and status. |
| `dialog.question`, `dialog.body` | top level | no | Text on the mock car display. `\n` starts a new line, for example after the first sentence. |
| `dialog.gauge` | top level | no | A bar on the display, in percent: `{ "idle": 80, "confirmed": 80, "cancelled": 100 }`. Use it for level settings such as brightness. Left out, no bar is shown. |
| `notes_title` | top level | no | Heading above the `notes` blocks, for example "Design rules for all concepts". Left out, no heading. |
| `notes` | top level | no | List of blocks at the foot of the page: `{ "title", "text" }` for a paragraph, `{ "title", "points": [ ... ] }` for bullet points, or both. |
| `label` | taste | yes | Name in the "Sound family" list. With one taste the list is hidden and the other steps renumber. |
| `icon` | taste | no | Small icon before the label in the "Sound family" list: `"spark"` or `"leaf"`. Left out or unknown, no icon is shown. |
| `id_prefix` | taste | no | Dev view only. Prefix for sound IDs, for example `"f"`. Default: the first letter of `label`. |
| `accent` | taste | no | `"cool"`, `"warm"` or a hex colour such as `"#7a4fd0"`. |
| `shape` | taste | no | `"sharp"` or `"round"` corners on the display dialog. |
| `name`, `idea` | concept | name: yes | Name in the concept list, and a one-line brief shown under it in "About this concept". Left out, the box is hidden. |
| `confirm`, `cancel` | concept | no | A sound: either a path string, or `{ "file", "note", "gain_db" }`. `note` is not shown on the page at the moment. Leave one out if it does not exist yet; pressing that button shows "no cancel sound set" (or confirm) under the display. |
| `gain_db` | sound | no | Playback trim in dB, for example `-3`. Use it to level-match a file without re-exporting. |
| `banks` | concept | no | Dev view only. Other versions of the concept by bank letter: `{ "b": { "confirm": "...", "cancel": "..." }, "c": { ... } }`. Each sound takes the same forms as `confirm` and `cancel`. The concept's own `confirm` and `cancel` are bank `a`. |

### Things to know

- **Formats:** WAV is safest. MP3, M4A/AAC, FLAC and OGG also work in current browsers.
  Mono or stereo, any sample rate.
- **Measurements are automatic.** The length (time to 20 dB below peak) and spectral
  centre shown after "Last played" are measured in the browser from the file itself.
- **Levels are not matched for you.** The original 20 samples are level-matched
  (confirm at -17 dBFS RMS over the loudest 50 ms, cancel at -19). Match new files to
  that, or use `gain_db`.
- **Mistakes are reported on the page.** A missing or unreadable file is listed by name
  under the display (when all files load, nothing is shown there), and a syntax error in `sounds.json` is shown with its line number.
- **File names:** avoid spaces and special characters. Paths are case-sensitive on
  GitHub Pages even if they are not on your computer.
- **Up to nine concepts per taste** have number-key shortcuts; more still work by click.
- **After a push,** GitHub Pages takes a minute or two to update. The page always
  re-checks its files, so a normal reload shows the new sound.

### Test locally before pushing

Opening `index.html` by double-click does not work, because browsers block a page on
disk from loading other files. Run a small local server in this folder instead:

```
python3 tools/serve.py
```

Then open `http://localhost:8000/`. (Plain `python3 -m http.server 8000` also works, but
on a Mac it sometimes drops a few sound files at random and the page reports them as
not found.)

## Publish with GitHub Pages

1. Create a new repository on GitHub and upload everything in this folder to its root,
   including the `sounds` folder and the `.nojekyll` file.
2. In the repository, open Settings, then Pages.
3. Under "Build and deployment", choose "Deploy from a branch", select the `main`
   branch and the `/ (root)` folder, and save.
4. After a minute or two the site is live at
   `https://<your-user-name>.github.io/<repository-name>/`.

Note: a Pages site is public to anyone who has the link, even if the repository is
private (private Pages needs a GitHub Enterprise plan). The page asks search engines
not to index it, but that is a request, not access control.

## Contents

| Path | What it is |
| --- | --- |
| `index.html` | The page. Loads nothing from outside: fonts are in `fonts/`. |
| `fonts/` | Barlow Semi Condensed and Figtree as WOFF2 (Latin), with their SIL Open Font Licenses. |
| `sounds.json` | All content: texts, tastes, concepts and which file plays where. |
| `sounds/` | The audio files. The original 20 are 48 kHz, 16-bit, mono WAV. |
| `submission/` | The selected, post-processed sounds the shared page plays. |
| `tools/selection.py` | Joins a selection into one file for post-processing and slices it back. |
| `tools/set_password.py` | Sets, changes or removes the page password. |
| `tools/make_sounds.py` | Optional. The Python script that synthesised the original samples, banks a, b and c. |

## Languages

The page has English and Japanese. The switch is at the top right; the first visit follows the
browser language, and `?lang=ja` or `?lang=en` in the address picks one.

- Any text field in `sounds.json` can be one string, or one text per language:
  `"name": { "en": "Step", "ja": "ステップ" }`. A missing language falls back to English.
- `points` in `notes` works the same way, with a list per language.

## Password

The page asks for a password when `sounds.json` has `password_sha256`.

- **Set or change:** `python3 tools/set_password.py "new password"`, then commit and push `sounds.json`.
- **Remove:** `python3 tools/set_password.py --off`.
- A browser that has unlocked the page stays unlocked until the password changes.
- **This keeps casual visitors out. It is not real security.** The repository is public, so the
  page code and every sound file can be read directly without the password.

## Dev view: sound banks

Add `?dev` to the address (for example `http://localhost:8000/?dev`) to compare banks.

- A bank switch appears under the concept tabs. The keys <kbd>A</kbd>, <kbd>B</kbd>, <kbd>C</kbd> switch banks too.
- Tabs and "Last played" show sound IDs: taste prefix, concept number and bank letter, for example
  `f1a` (Futuristic, Step, bank a) or `o3b` (Organic, Bird, bank b).
- Banks come from each concept's `banks` field. Bank `a` is `banks.a` if present, otherwise the
  concept's own `confirm` and `cancel`.
- Without `?dev`, the page plays only each concept's own `confirm` and `cancel`. These now point to
  `submission/`: the selected, post-processed sounds.
- The 40 extra sounds: bank `b` "Tight" (dry, fast, precise) and bank `c` "Warm" (soft, round, wet).
  Each keeps its concept's idea and the shared rules, with a new gesture, source and envelope per sound.
- Futuristic 3 is "Vowel" in all banks. It replaced "Sweep", whose direction did not read, and a trial "Pulse".
  Files are in `sounds/b/` and `sounds/c/`.

## Submission and post-processing

The shared page plays `submission/`. To rebuild it from a new selection:

1. Join the selected sounds into one file, one per second on a fixed grid, with cue markers:
   `python3 tools/selection.py join private/selection/selection_for_post.wav f1a f2c f3c f4c f5a o1a o2a o3c o4c o5c`
2. Post-process that file. Keep 48 kHz and the length; do not trim or shift the start.
3. Slice it back: `python3 tools/selection.py slice PROCESSED.wav submission --layout private/selection/selection_for_post.txt --trim`.
   - Each sound starts at its slot start, or up to 10 ms earlier if processing moved a soft attack forward.
   - With `--trim`, it ends once the room has decayed 60 dB below the sound's peak, with a 30 ms fade.
   - Without `--trim`, it runs to 10 ms before the next slot. Files stay 24-bit with their channels.

## Using the page

- Enter confirms, Esc cancels.
- Number keys select a concept, T switches to the next taste.
- Listen on speakers at a low level; phone speakers thin out low sounds.
