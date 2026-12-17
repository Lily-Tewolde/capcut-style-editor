# Caption presets

My caption and title text styles as capcut-cli preset JSON, one file per style, named for what it's for (`main-caption.json`, `hook-word.json`, `section-label.json`).

Make one from a text segment in one of my finished projects (read only; it never changes the project):

```bash
capcut make-preset "<project>" <text-segment-id> --out caption-presets/<name>.json
```

For restyling a build, use a style-only copy: no `transform`, an absolute font path, and no `font_size` when each word keeps its own size (`capcut-notes.md` > Text).

If I contribute to public tools, add each new font name and colour to `../public-denylist.txt` in the same commit.
