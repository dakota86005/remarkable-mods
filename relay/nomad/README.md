# Nomad → reMarkable (Python prototype)

The first version of the Supernote Nomad converter, kept as a reference. The
service that runs on the droplet is the Node port in `relay/inbox/nomad/`,
which produces byte-identical pages.

- `sntp.py` decodes `.note` TOTALPATH strokes and bakes the mask erasers.
- `note2rm.py` writes a `.rmdoc` with "Nomad" and "Mine" layers.

    python3 note2rm.py notebook.note out.rmdoc "Name"   # needs supernotelib, rmscene 0.8
