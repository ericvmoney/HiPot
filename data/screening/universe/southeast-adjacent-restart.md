# Southeast adjacent: restart note (workstream A2, 2026-11-30)

Written before the internet outage at the supervisor's request, because the scratchpad may be cleared. Delete this
file with the Southeast adjacent final.

## State

- Committed: the Southeast adjacent draft (183 proposals, status draft) in `proposals-05-southeast-adjacent.yml` and
  `universe/southeast-adjacent.yml`; the dealroom.co host refusal in `blocked-sites.yml`; the board-probe fixes in
  `tools/probe_boards.py`.
- The identity pass on 64 unchecked names stopped partway (one helper stalled when the network failed). HawkEye 360 is
  held out of it: WebFetch refused he360.com, so its data is not to be reached by any route.

## Identity pass: done (39, outputs in the scratchpad, may be lost)

- Batch 1 (`unchecked_seadj_out_a.yml`), all 33 names: 19 identified active, 1 closed (Carbon Conversions: PhlexTek
  took over its plant), 1 renamed (Continental Structural Plastics, now CSP, HQ Auburn Hills, MI, plants in Lenoir and
  Salisbury, NC), 12 still unknown (Atheraxon, Compressible MicroInterconnects, EMCOOL, Ergense, Deep Robotics,
  Evapinator, Flying Wire, Draxxon, Ecoplastic, Guyoungtech USA, Counter-Drone Research, CIMTech.ai). Alabama
  operators confirmed from the Alabama Department of Labor FY2025 mining report; B & W Resources and Bluegrass Natural
  Resources from Kentucky's 2024 licensed-mines list; Alden Resources not on the 2024 list; Eagle Summit's mines are
  all outside the region.
- Batch 2 (`unchecked_seadj_out_b.yml`), 6 of 31 identified active: Highland Energy Company, Mining & Development
  Company, RJR Mining, Southland Resources, Nally & Hamilton Enterprises, Jigsaw Enterprises.

If the scratchpad outputs are gone, redo these too.

## Identity pass: still to run (25, batch 2's remainder)

Hanwha (Alabama automotive operations); Hazard Coal Corporation; HD Hyundai Electric America;
Ju-Young Manufacturing America; Judco Manufacturing; JW Holdings; Kobay Enstal; Macerata Wheels; Metallum3D;
MobileShaping; New Riverside Ochre Company; NYX Linden; Peak+; R/S-Godwin Truck Body; Resonance Systems; RESRG
Automotive; RMS Aerospace; Satellite Orbital Systems; Seagrave Carolina (Seagrave Fire Apparatus); Sinoora; Southern
Fire Service; TSA LLC; UDM Systems; VK Integrated Systems; WEAV3D.

## Queue, in order

1. registry-fixes-39 (take main's highest number plus one): decision 29 covers facts too. Clear or re-source the
   headcounts taken from minesnearme.com for Brick-Wall Corp (The Hesse Companies, 10) and Seashore Asphalt (6), and
   check every NY-NJ fact for any other fact that rests only on a third-party copy of a record.
2. Southeast final: finish the identity pass on the names above (no Dealroom; decision 29; the official Alabama
   mining report for the Alabama coal operators), fold it in, set the status final, rebuild, dry-run with the
   `git diff -- companies.yml | grep '^-'` check, run the tests, commit, delete this note, report.
3. Decision 30: the national portfolio pass (reports/scout-discovery-scope.md).
4. Decision 31: SBIR and STTR awards through the USAspending.gov API. sec.gov stays untouched (decision 32).
