# My style guide

**Status:** Not learned yet. The first session fills this in from my finished projects and a short interview (see "First session" in `CLAUDE.md`), and every correction I make after that updates it.

Each rule says how sure it is: *seen once*, *seen often* (in most of my learning set), or *confirmed* (I said so, or I corrected an edit to match it). Positions are CapCut's own x and y (-1 to 1, y up) unless a rule says otherwise. Sizes are the effective size: font size x scale.

**How each answer gets found.** First from my finished projects: the public repo's `learn/` scripts measure cuts, captions, titles, pictures, sounds and where everything sits relative to my head. Anything they can't show, the agent asks me. For anything visual (a position, a size, a font, a picture style), it shows me two or three options as test frames over my real footage on the review page, and I pick. Nothing gets a value I haven't seen or chosen.

**Learning set** (the finished projects my style was learned from; these are the kind of video I want made):

| CapCut project | Raw clip | Opens with | Final length |
|---|---|---|---|
| | | | |

Each section below lists the questions to answer. Replace them with my rules as they're learned.

## Where I post
- Which platforms (TikTok, Reels, Shorts), and which one comes first? Their bars and buttons decide the safe area.
- Where do my viewers drop off in the first seconds (from my analytics)? That's the deadline for the hook.

## The shape of a video
- How does a video open: the hook, how long it runs, what's on screen?
- Is there an intro line I reuse?
- How is the body built: a list, steps, a story?
- How does it end: what's the call to action, and how does it look and sound?
- How long are my videos?

## Formats
- Do I make more than one kind of video (short and long, talking and tutorial)? What changes between them?
- What do I do while filming that the edit should respect (framing, glances at notes, looking down on purpose)?

## Layers and placement
- Where do I sit in the frame (where's my face, the top of my head)? Is that steady from video to video?
- What's the layer order, bottom to top? Does text ever sit behind me (a cut-out of me on top)?
- Which layers do I want to move myself in CapCut? Those stay unlocked; everything else gets locked (`scripts/capcut/lock_for_review.py --editable`).

## Cuts
- How much of the recording do I keep?
- How long a pause survives inside a line? Do breaths stay? (`scripts/cut/cut.py check --max-pause`)
- Retakes: which take wins when a line is said twice?
- Do I reorder sections, or keep recorded order?
- Do I change speed?
- Do I zoom or crop the footage?

### What I cut
- Stumbles, restarts, filler, doubled words: what goes, what stays for voice?
- What gets condensed away (second explanations, tangents, side tips, notes about the video)?
- Glances down at notes or a screen: cut, swapped for another take, or kept?
- What goes before the first line and after the last?

## Captions
- Font, colour, outline or shadow, background (preset files in `caption-presets/`).
- Size (effective size) and position (x, y). Does it move when something else needs that spot, or when something bright sits behind it?
- Words per caption, line breaks, capitals and punctuation.
- Emphasis: which words get highlighted, and how.
- When are captions off (while big text is up, over a visual, in a short gap between two big-text screens)?
- How early does a caption come in against the word, and how long does it stay?

## Titles and text on screen
- What text goes on screen besides captions (hook words, item headings, labels, the ending)?
- For each kind: font, effective size, position (x, y), and how many words at a time.
- How does a size change with word length, so nothing runs off the frame? A small table of word length against effective size works well.
- How is a screen composed: one line or a stack, centred or staggered, one bigger hero word?
- Where does the text sit relative to my head: above it, beside it, tucked behind it?
- How do words come in and go out (all at once, one by one, an animation), and when, against my voice? How long does a group's last word stay up?
- Does every phrase get something of its own on screen, or can a screen hold through the next phrase?
- Safe area: how far from the top and the sides does important text stay?

## Zooms
- Do I zoom? When, how far, how fast, and how does it return?

## Images and overlays
- Do I use pictures at all? When does one come in (the hook, each item, every key word)?
- Where do my pictures come from: a board or folder of my own, search, screenshots, my own photos?
- What kind of pictures do I like: stickers, cut-out objects, logos, photos, screenshots, illustrations? Any I never use?
- How do I pick the picture for a word: the literal thing, the brand, something from my own life?
- Do pictures repeat from video to video, or is each video mostly new pictures?
- Placement, size (scale), tilt, and how long each stays. Do they sit beside the words, around my head, at the edges?
- Transitions in and out.
- Screen recordings, B-roll or animated visuals: when, where, how big? Rules for those go in `animated-visuals/style.md`.

## Sound
- Music? Added in the edit or at upload?
- Sound effects: which ones and where they come from (my CapCut presets, my saved sounds, files of my own), how loud against my voice, how often, and on what (a word, a picture, a cut)?
- My voice: how loud, and what processing still sounds like me? (Decided by ear from a before/after.)

## One-offs
Things seen once that shouldn't repeat unless a video calls for them.
