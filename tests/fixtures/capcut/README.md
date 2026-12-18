# CapCut test fixture

A tiny CapCut draft, timeline files only, for testing the scripts in `starter/scripts/capcut/` without anyone's real project or media.

## Where it came from

A throwaway test project (one 4 second clip and one text, made in CapCut 9.5.0 on macOS and saved there), bundled with capcut-cli's own redaction:

```bash
capcut fixture "<throwaway test project>" --out <empty folder> --anonymize
```

That is read only on the project. It removes home folders, email addresses and the device ids CapCut stamps into every draft, renames the media (`media-002.mov`), renames the project (`project`) and replaces every text with placeholders of the same length (`Xxxxxx xxxx`). It then checks its own output. On top of that, by hand:

- CapCut's shorthand for the draft folder in media paths (`##_draftpath_placeholder_<id>_##`) has its id set to zeros, since I couldn't confirm that id is the same on every computer. The scripts find the shorthand by its pattern, not its id.
- The clip record's `unique_id` is set to zeros.
- The file register's two folder paths (`draft_fold_path`, `draft_root_path`) are emptied; a test fills them in.
- The file register names the clip `media-002.mov`, like the timeline does. capcut-cli's anonymiser had given the same file a different number in each file it rewrote.

No media is stored here, and the repo's guard would refuse it anyway. Tests generate what they need with FFmpeg.

## Files

| File | What it is | Goes back in the draft as |
|---|---|---|
| `timeline.json` | CapCut's own save of the timeline: one video track (`video`, the clip from 0 to 4 s) and one text track (`text`, 0.5 to 3.5 s), 30 fps, 1080 x 1920 | `draft_info.json`, `draft_content.json`, `template-2.tmp`, and `draft_info.json` and `template-2.tmp` under `Timelines/<id>/` (`<id>` is the timeline's `id`) |
| `meta.json` | The file register (which media the draft holds) | `draft_meta_info.json`, with `draft_fold_path` and `draft_root_path` set to the temp draft folder and its parent |
| `timelines-project.json` | The pointer to the active timeline | `Timelines/project.json` |

These names avoid the ones the guard and `.gitignore` block (`draft_info.json` and the rest), so the fixture can be committed.

## Rebuilding a draft from it

A test copies the three files into a temp folder under the names above, then makes the clip the timeline plays:

```bash
ffmpeg -f lavfi -i testsrc=size=1636x472:rate=30:duration=4 -f lavfi -i sine=duration=4 \
  -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest <draft>/assets/video/media-002.mov
```

`tests/test_capcut_tools.py` does this in `build_draft()`. Never point a test at the real CapCut drafts folder; everything is written to temp folders.
