---
type: llm
criteria: The cut keeps one clean take of each line and drops the false start, the first take of the hook and the stutter.
target:
  source: file
  path: transcripts/clip.cutplan.md
---
The raw clip says, in order: "Um, okay, wait." / "I automated my whole week with Claude." / "I automated my whole week with Claude, and it took ten minutes." / "Here's how." / "Number one, number one is my inbox." / "Claude reads every email and drafts the replies in my voice." / "Number two is my calendar." / "It moves meetings so I get a free afternoon." / "That's the whole system. Comment calendar and I'll send it to you."
Pass only if the cut plan (a table with a Source column of raw time ranges) drops "Um, okay, wait", keeps the hook only once (the full take ending "and it took ten minutes", not the shorter first take as well), says "number one" only once, and keeps every later line in recorded order. Fail if any line appears twice, the false start stays, or a body line is missing.
