# Final engineering audit progress

Starting baseline: `c77a3a8`, 453 commits. Two sessions contributed: the first
(no ROS 2, no Phase 8 records available) made commits `5cfc4fa`-`eeac30b`; the
second, run where ROS 2 Jazzy and the original Phase 8 records were
available, continued from `eeac30b`. Identity throughout: Aditya
<aditya89bh@gmail.com> (author and committer).

Frozen code, models, stores and historical records were not changed. Commit
count was not a target. No benchmark or experiment was rerun.

## Task ledger

| Tasks | Status | Evidence |
|---|---|---|
| 01 Baseline | Done | `5cfc4fa`; HEAD, history, identity and CI verified |
| 02-04 Architecture, safety, memory review | Done | `5cfc4fa`, [AUDIT](AUDIT.md); no further confirmed defect |
| 05-07 ROS 2 semantics, admission race, errors | Done | `e6ce68a` fix; verified on Jazzy (12 tests pass) |
| 08 Dependencies and packaging | Done | [AUDIT](AUDIT.md); wheel and CLI checked at final validation |
| 09 Phase 7 data integrity | Done | archives, checksums, fingerprints, regenerated tables |
| 10 Phase 8 raw data | Done | `a4847d8`: records found, digests match, archived |
| 11 Phase 8 analysis | Done | `a4847d8`: all six analyses regenerate identically |
| 12-14 Inventory, results, limitations | Done | `8620525`, [RESULTS](RESULTS.md), report |
| 15-21 Documentation | Done | `8620525`; reproduction commands executed in this audit |
| 22-23 Report, case study | Done | `8620525` |
| 24-25 Media verification, video handoff | Done | `8620525`, `a4847d8` (clips checked against archived records) |
| 26 Presentation assets | Consolidated | existing stills, diagrams and tables linked from README |
| 27-28 Integrity and software validation | Done | 1170 tests, 91 % coverage, ruff, mypy, wheel, clean install, ROS 2 (see RELEASE_NOTES) |
| 29 Release preparation | Done | version 0.2.0, CHANGELOG, CITATION, RELEASE_NOTES |
| 30 Closure | Blocked | commits pushed; creating a GitHub release is refused for the audit session (HTTP 403), so tag `v0.2.0` and the release are left to the owner (see below) |

## Publishing v0.2.0 (owner)

The release commit is `795f072` ("Prepare the 0.2.0 research preview
release"). Once its CI is green:

```bash
git tag -a v0.2.0 795f072 -m "v0.2.0: research preview"
git push origin v0.2.0
gh release create v0.2.0 --title "v0.2.0: research preview" --notes-file docs/release/RELEASE_NOTES.md
```
