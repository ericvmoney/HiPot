# Southeast adjacent: restart note (workstream A2, 2026-11-30)

Written before the internet outage at the supervisor's request, because the scratchpad may be cleared. Delete this
file with the Southeast adjacent final.

## State

- Committed: the Southeast adjacent draft (183 proposals, status draft) in `proposals-05-southeast-adjacent.yml` and
  `universe/southeast-adjacent.yml`; the dealroom.co host refusal in `blocked-sites.yml`; the board-probe fixes in
  `tools/probe_boards.py`.
- The identity pass on 64 unchecked names stopped partway (one helper stalled when the network failed). HawkEye 360 is
  held out of it: WebFetch refused he360.com, so its data is not to be reached by any route.

## Identity pass: done (19, outputs in the scratchpad, may be lost)

Alabama Marble, Alaco LLC, Cahaba Resources, Camellia Met Mining, Clas Coal Company, Eaton Resources, ATC Drivetrain,
Branch Technology, Brumley South, Burgess Pigment Company, Highland Energy Company, Mining & Development Company,
RJR Mining, Southland Resources, Nally & Hamilton Enterprises, Jigsaw Enterprises (identified active); Carbon
Conversions (closed); Counter-Drone Research Corporation, Atheraxon (still unknown).

If the scratchpad outputs are gone, redo these too.

## Identity pass: still unknown (45)

AGS America; Alden Resources; B & W Resources; Bluegrass Natural Resources; Brose Sitech; CIMTech.ai; Compressible
MicroInterconnects; Continental Structural Plastics; CPT America; Daesol Ausys Georgia; DAS Corp.; Deep Robotics
(Georgia Tech venture); Draxxon; Eagle Summit Resources; Ecoplastic Corporation; EMCOOL; Ergense; Evapinator; Flying
Wire; Guyoungtech USA; Hanwha (Alabama automotive operations); Hazard Coal Corporation; HD Hyundai Electric America;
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
