# Nomad → reMarkable (prototype)

Turns a Supernote Nomad `.note` into a reMarkable notebook with native v6
strokes, so Nomad pages stay editable and searchable on the Paper Pro.

- `sntp.py` decodes the `.note` TOTALPATH vector strokes (points in ~10 µm
  units with x flipped, 12-bit pressure, tilt) and bakes Supernote's mask
  erasers (colour 255) into the ink.
- `note2rm.py` writes each page as a v6 `.rm` scene (rmscene) on the Paper Pro
  page (1620 × 2160, x centred) with two layers: **Nomad** (`0:11`, the Nomad's
  strokes) and **Mine** (`0:14`, empty and current). A later Nomad update only
  replaces the Nomad layer's strokes; see `relay/inbox/scripts/nomad-inktest.mjs`
  `mergePage`. Page ids come from the Nomad's FILE_ID + PAGEID, so they stay
  stable across updates.

    python3 note2rm.py notebook.note out.rmdoc "Name"

Needs `supernotelib` and `rmscene` 0.8.
