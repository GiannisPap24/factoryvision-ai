# FactoryVision AI roadmap

## Next work after V3.1

**Priorities agreed on 2026-12-30.** The goal is a reliable, supervised
inspection on a Windows station. Rank reflects the consequences of a missed
defect, lost records or a blocked decision. Some high-ranking work depends
on evidence that is still missing.

**What can move next**

- **[Performance & Stability Testing](#performance--stability-testing)**
  has four offline examples and two proposed schedules. Review the
  workload, budgets and duration with the station owner before running one.
- **[Model Management Center](#model-management-center)** supports local
  registry comparisons and a simulated return to the previous version.
  Each method has one registration. Live activation remains outside scope.
- **[AI Dataset Manager](#ai-dataset-manager)** is ready for synthetic
  practice in Reports. Real proposals need separate evidence and permission.
- **[Camera Control Center](#camera-control-center)** is ready for local
  rehearsal in Demo. Physical verification requires an attended 5E session
  with permission to change settings and a safe field of view.
- **[Physical Testing Wizard](#physical-testing-wizard)** supports a
  session-only rehearsal now. Site quality still needs to agree the
  first-use sheet and oversee the real trial before V1 Final can close.
- **[Virtual Inspection Lab](#virtual-inspection-lab)** is the first of
  [six engineering upgrades](#engineering-upgrades-alongside-metal-v1).
  Rehearse a measurement without parts or a camera. The attended V1 Final
  gate stays open until the site can supply representative parts.
- **[Metal Surface Inspection](#metal-surface-inspection)** is the first
  application. Design for one flat part at a time, starting with uniform
  matte aluminium. Refer suspected scratches to a human.
  No automatic acceptance or rejection.
- **Without equipment**, describe the actual part, inspected face and one
  permitted machining mark with quality. The [5F-A.2 review](reproduction.md#aluminium-plate-scratch-evidence)
  found a published scratch category but no eligible independent test.
  The [Cashew question](reproduction.md#cashew-genuinely-independent-confirmation)
  remains separate.
- **The next installation test**, [6C.2](#windows-installer-checkpoints),
  is prepared. Wait for approval and a confirmed clean Windows profile before
  starting the eleven checks (rank 6). No camera or model is needed.
- **With an operator**, start with controlled 5E capture (rank 3).
  Manual inspection and traceability can be exercised without AI (rank 7).
  See [attended checks](#attended-checks) for people and equipment.
- **5F-B remains blocked** until an independent dataset is accepted and a
  protocol is separately approved. The supervised AI pilot in 5F-C depends on
  acceptable 5F-B results. The historical VisA test remains observed.

[PR #19](https://github.com/GiannisPap24/factoryvision-ai/pull/19) integrated
the V3.1 workflows. [PR #20](https://github.com/GiannisPap24/factoryvision-ai/pull/20)
integrated V3.2, V3.3, the recovery tools, API rehearsal and station checks.
[PR #21](https://github.com/GiannisPap24/factoryvision-ai/pull/21) raised the
Windows CI job limit to 45 minutes. The installer remains a local preview.
See [integration history](#integration-history) for the corresponding revisions.

The lists below replace the previous work order. Scores express priority.
They do not measure progress or model accuracy. The
[acceptance gates](#unresolved-problems-remediation-roadmap-and-acceptance-gates)
still apply. Scheduling work grants no access to data, models or equipment
and gives no permission to publish or deploy.

### P0 · Critical prerequisites

All five priorities carry a score of **10/10**.

| Rank | Work and current status | Smallest next action | Evidence needed to close |
|---|---|---|---|
| 1 | [5F-A.2](reproduction.md#aluminium-plate-scratch-evidence) / [5K](dataset-builder.md) · Aluminium plate evidence insufficient. | Establish the exact release, permitted use, finish and number of distinct plates from text records. Identify repeat views, sessions and lots. | Accepted rights, provenance, custody and retention. Independent review of group separation, exact and near duplicates, prior exposure and scratch references, including negatives and uncertain cases. Pixel claims require separate masks. |
| 2 | [5F-C · First use case](protocols/metal-scratch-review.md) · Bench design and human authority selected. | Confirm one actual part, matte finish, inspected face and permitted surface mark with quality. Assign site roles. | Agree the [six parameters](protocols/metal-scratch-review.md#what-to-decide-first), sampling, error costs, review capacity, escalation, stop conditions and manual fallback. The pilot decision stays at rank 12. |
| 3 | 5E.1–5E.4 · Repeatable capture. Partial device evidence. | Repeat one fixed-target lighting series with the operator, controlled exposure and recorded settling time. | Reproducible readings, physical blur and motion checks, validated pose, registration, recipes and pre-shift references. Record recovery, capture-to-decision time, retries and errors under the intended conditions. |
| 4 | 5F-B · Independent model validation. **Blocked.** | After rank 1 and separate approval, freeze methods, thresholds, splits and acceptance criteria for the use case at rank 2. | Independent results for missed defects, false alarms, localization where supported, acquisition changes, out-of-distribution behavior and uncertainty. Require an independent review against the agreed criteria. |
| 5 | 5G.7, [5G.12 and 5G.12.1](protocols/inspection-backup-v1.md), [5G.13](protocols/station-migration-v1.md) and 6A.18–19 · Access and recovery. Software rehearsals available. | Assign the administrator, supervisor and custodian. Check denied access and restore a verified synthetic copy into isolation. | Check attribution, history, product links, retention, recovery time and interrupted transfer. Verify new credentials, reboot and handover on a second physical PC. Exercise diagnostic recovery separately. Preserve the active station. |

### P1 · Station and release acceptance

Ranks 6–13 carry a score of **9/10**. Release acceptance remains mandatory
before distribution even when preparatory work starts earlier.

| Rank | Work and current status | Smallest next action | Evidence needed to close |
|---|---|---|---|
| 6 | [6C.2 · First installation](#windows-installer-checkpoints). Prepared only. | Confirm approval and a clean standard-user profile for the exact candidate. | Complete all eleven checks, including cancellation, first install, independent comparison with the retained record, synthetic Demo, restart and final verification. Record the outcome before the installer Git review. |
| 7 | [5G.6–5G.11, 5H/5H.1, 5I, 5J and 5L](protocols/workflow-trials.md) · Field workflow. Synthetic rehearsal available. | Trace one approved part through manual inspection, scanner input, follow-up and reinspection. | Verify physical QR/barcode readings, repair, causes, history, two aligned lots, unique items and exclusions. Obtain two eligible blind readings, representative handling times and documented cost inputs. |
| 8 | [5G.5 · Defect Memory retrieval](retrieval-evaluation.md). Generated cases only. | Define independent labelled groups and freeze acceptance bounds before an approved study. | Report correct and false returns, misses, ambiguity, no-match controls, coverage and uncertainty with verified pose. The workflow trial alone cannot validate retrieval. |
| 9 | [V3.2](interface.md#greek-and-english-v32) / [V3.3](interface.md#appearance-and-accessibility-v33) · Operator accessibility. Automated checks recorded. | Walk through Inspect and Reports in both languages and themes with an operator. | Confirm terminology, retained selections and drafts, stable exports, keyboard and NVDA behavior, true 200% and 400% browser zoom and physical touch. Include role views, errors and dialogs. |
| 10 | [6A.20 · Real inference API](protocols/inference-rehearsal-v1.md). Synthetic only. | Define operator, input and model admission for the selected station. | Separately approved artifacts and inputs, verified identity, access and revocation, measured CPU, memory and latency limits, cancellation and durable recovery without replay of uncertain work. |
| 11 | [6C.3–6C.4 · Installer lifecycle](#windows-installer-checkpoints). Pending. | Agree on signing and independent custody after the source installation test. | Signed installer tested on a clean station. Demonstrate update, interruption, rollback and removal with data preserved and bilingual instructions checked. |
| 12 | 5F-C · Supervised pilot. Awaiting validation. | Review the use case and independent results with the site lead before requesting pilot approval. | Site permissions, operator supervision and documented comparison against the current process for errors, throughput, cost, escalation and safe manual takeover. |
| 13 | [6C · Commercial readiness](protocols/offline-readiness.md#6c-installation-check). No deployment approval. | Name the release owner and review the exact package, including the Streamlit notice gap. | Document security, privacy, redistribution rights, validated use, monitoring and drift limits, support contacts, incident response and fallback. Record a release-specific go/no-go decision. |

### P2 · Work driven by the use case and ongoing maintenance

| Rank | Work and current status | Smallest next action | Evidence needed to close |
|---|---|---|---|
| 14 | [6B · Industrial integrations](protocols/offline-readiness.md#6b-simulated-handoffs) · **8/10**. Offline simulations only. | Select the required protocol and simulate the target camera, sensor, PLC, conveyor or ERP/MES connection locally. | Verify timeout, ordering, duplicates, restart, logging and manual takeover. Require separate equipment approval and supervised safety acceptance. Move this ahead of the pilot if the line depends on it. |
| 15 | [5F-A · Other AI categories](reproduction.md#dataset-eligibility-dossier) · **8/10**. Metal scratch eligibility moved to rank 1. | Keep the [Cashew evidence gaps](protocols/offline-readiness.md#5f-a-evidence-triage) separate. If the target changes, prioritize that product's eligibility review. | Resolve Cashew recording and kernel links and prior exposure. Resolve PCB1 overlap or obtain independent data. Adjudicate 56 PCB2 pairs, including 18 across partitions. Require a separate decision for each category. |
| 16 | 5C–5D · Robustness and performance · **7/10**. Trained workloads unverified. | Identify a measured workload need and define the permitted runtime comparison. | Demonstrate trained-model parity, bounded failures, isolation, memory and latency for the intended CPU, ONNX or GPU runtime under separate approval. |
| 17 | [Development Toolkit](#factoryvision-development-toolkit), documentation and privacy · **7/10**. Maintenance ongoing. | Check tool setup on a clean profile and skill discovery in a fresh session. | Repeat accessibility checks after widget changes and keep evidence linked to revisions. Handle historical Git email exposure by separate decision. Review data governance before adding research tools. |
| 18 | [4F · Community feedback](community-feedback.md) · **6/10**. External testing unverified. | Review existing voluntary reports for reproducible installation and usability problems. | Document confirmed tests, deduplicated issues and verified fixes. Any new outreach requires its own approval. |

### Metal Surface Inspection

**Station Setup & Image Quality Gate · local implementation.** The
[manual MetalParts profile](interface.md#metal-surface-inspection)
supports a separate inspection area, bench settings, reusable JSON, brightness,
edge contrast and near-white checks, three human outcomes and review in Reports.
Test with generated frames only. Real part selection, repeatability, limits
and field usability remain open. No model or pilot has been cleared.

**V1.1 · [Golden Reference & Calibration](interface.md#golden-reference-and-calibration)
implemented locally for synthetic checks.** An operator selects a temporary
baseline. Inspect compares placement, brightness, edge contrast and near-white
coverage. It flags uncertain position and breaches of optional change limits.
Next, choose a physical reference and stable landmarks with quality staff.
Measure repeatability across removals, shifts, lighting changes and operators
before agreeing any limits. This confers no physical calibration or scratch
detection claim.

**V1.2 · [Surface Difference Visualization](interface.md#surface-difference-visualization)
implemented locally for synthetic checks.** Inspect shows aligned grayscale
differences as an overlay or map with regional values. Unpaired margins
are excluded. The optional brightness adjustment changes the display only.
Check the smallest visible mark, reflections and placement error on an
approved bench before relying on this aid. This stays within assisted manual
inspection. Automated defect localization and classification remain open.

**V1.3 · [Interactive Defect Annotation](interface.md#interactive-defect-annotation)
implemented locally for synthetic checks.** Operators can trace one named
finding on the retained crop. Reports shows the original pixels and the
optional line. On protected stations a different supervisor reviews the
location separately from the observation. The next bench check should measure
how often two people can locate the same mark after cropping and resizing.
Agree on a location tolerance with quality staff before evaluating agreement.
Data retention for training, label approval and any model use remain open.

**V1.4 · [Defect Measurement & Severity Assessment](interface.md#defect-measurement-and-severity-assessment)
implemented locally for synthetic checks.** Inspect and Reports show the
traced length, end-to-end distance, axis and position in the original image.
Only a physical reference verified by the operator for this capture enables
millimetre estimates. A provisional human severity requires approved criteria
and stays separate from the initial observation. No automatic grading or
disposition. Next, quality and imaging staff must verify the geometry with
known marks across the field, agree measurement uncertainty, assess operator
repeatability and supply the grading criteria before any bench use.

**V1.5 · [Measurement Verification & Repeatability](interface.md#measurement-verification-and-repeatability)
implemented locally for synthetic checks.** Inspect can rehearse three
independent redraws of the endpoints of a known straight mark. The scale,
crop and capture stay fixed during those redraws. Evaluate errors and
spread separately for each series. No case, severity or station approval
is produced. Physical verification remains open. Next, quality and imaging
staff should agree the reference, field positions, target directions,
uncertainty and permitted error before collecting separate series across
operators, recaptures and part placements on an approved bench.

**V1.6 · [Multi-Defect Inspection & Surface Mapping](interface.md#multi-defect-inspection-and-surface-mapping)
implemented locally for synthetic checks.** One manual case can show up
to five numbered human findings on the same part. Each trace has its own
measurements, optional provisional assessment and location review. Reports
reconstruct the map from approved crops. The first finding anchors the case,
its cause history and repair. Next, quality staff should test whether two
people can distinguish nearby, crossing and separate marks, agree when
to count a mark twice and verify both scales across the field. Bench
acceptance, independent labels and any production decision remain open.

**V1.7 · [Defect Analytics & Spatial Heatmaps](interface.md#defect-analytics-and-spatial-heatmaps)
implemented locally for synthetic checks.** Reports compares two lots
within one setup, shows weekly counts, separates trace type and provisional
severity and links repeated zones to numbered findings. Check alignment
before combining locations. Next, have quality staff independently verify
part identity, framing and zone assignments on approved samples from two
lots. Measure how moving a trace near a zone boundary changes the result.
Production rates, cause attribution and automatic disposition remain open.

#### Metal Surface Inspection V1 completion plan

The following sequence completes the planned assisted inspection scope.
Local software checks and on-site acceptance are separate. These version
numbers refer to the metal workflow, independently of the V3 workbench.

| Milestone | Work and completion evidence |
|---|---|
| V1.8 · [Defect Pattern Detection & Early Warning System](interface.md#surface-patterns-and-early-warnings) | **Implemented locally with synthetic checks.** Compare five recent mapped items per lot, show concentration, increase and recurrence across lots, and open the original findings. Verify the [exploratory rules](reporting.md#early-warning-rules) with quality staff before any operational use. |
| V1.9 · [Quality Reporting & Inspection Certificates](interface.md#metal-quality-report-and-inspection-record) | **Implemented locally with synthetic checks.** Download a [two-page A4 draft](reporting.md#manual-metal-pdf) in Greek or English. Match both pages to the retained case revision. Check the printed copy, the local handling procedure and signatory authority with site quality staff. No certification or approval is issued by the software. |
| V1.10 · [Inspection Workflow & Quality Rules](interface.md#inspection-workflow-and-quality-rules) | **Implemented locally with synthetic checks.** Preview rules, activate a versioned station instruction, resolve or reopen individual case reviews and inspect the decision history. Only a separate supervisor may record a documented exception to a numeric limit. Site limits, actual authority and acceptance remain open. |
| V1 Final · Assisted inspection acceptance | On an approved bench, verify real parts from two lots, reference, camera, scale, repeatability, operator agreement, warnings and handover. Record errors, handling time, exceptions, fallback and a documented decision by quality staff. Keep acceptance open until the agreed limits are met. |

V1.8–V1.10 have software evidence from fabricated records only.
Before V1 Final, complete the [first-use sheet](protocols/metal-scratch-review.md)
with the site and obtain approval for the attended trial. Manual acceptance
does not authorize a model study, deployment or any automatic rejection.

#### Metal product direction after V1

FactoryVision AI remains a shared inspection platform. Its first application
targets suspected visible scratches on **one family of flat parts**. Start
with a matte aluminium plate as the design reference. Use a standalone bench,
a fixed overhead camera and controlled lighting with an adjustable angle.
The [first-use sheet](protocols/metal-scratch-review.md) separates agreed
choices from the site and measurements that remain open.

| Level | Scope | Evidence needed to advance |
|---|---|---|
| V1 · Assisted Inspection | **Manual workflow implemented.** [No visible scratch, suspected scratch or unable to assess](protocols/metal-scratch-review.md#three-inspection-outcomes). An authorized human decides. | Confirm representative parts, acceptable marks, capture conditions and operational limits. Require 5F-A eligibility and separately approved 5F-B validation before a supervised AI pilot. |
| V2 · AI Defect Localization | Future work. Point to a specific scratch. | Independent region or pixel references and an evaluation appropriate to the claimed precision. A manual crop or relative heatmap is insufficient. |
| V3 · AI Defect Classification | Future work. Distinguish scratches from other defects. | Agreed definitions, independently reviewed examples and error limits per class, including ambiguous cases. |
| V4 · Production Integration | Future work. Consider line equipment under 6B. | Site approval, supervised evidence, recovery and stop tests, and separate authorization for any physical integration. |

These levels describe product scope. They do not replace the ranked work,
enable AI in Inspect or approve a release. Other potential applications
include plastics, packaging, electronics, food and assembly checks. Each
would need its own evidence and use case.

### Engineering upgrades alongside Metal V1

These six tracks follow the Metal V1.0–V1.10 [merge](https://github.com/GiannisPap24/factoryvision-ai/pull/22).
The order below is for implementation. It leaves the acceptance priorities,
the [first-use sheet](protocols/metal-scratch-review.md) and the separate
scientific gates in force.

| Order | Upgrade | First deliverable | Evidence needed to close |
|---|---|---|---|
| 1 | [Virtual Inspection Lab](#virtual-inspection-lab) | Generate paired metal views, vary the surface, marks and capture conditions, then rehearse measurement in Demo. | Reproduce an identical scenario, compare known and traced geometry, and verify isolation from inspections, models and reports. |
| 2 | [Physical Testing Wizard](#physical-testing-wizard) | **Implemented locally.** Guide an operator through V1 Final setup, reference, scale, repeats, two lots, reporting and handover. Record missing permissions, stop reasons and manual fallback. | Synthetic checks cover interrupted sessions and missing evidence. Quality staff must verify the attended record on an approved bench before acceptance. |
| 3 | [Camera Control Center](#camera-control-center) | **Implemented locally.** Inspect shows current settings, capabilities, preview timing and verified adjustments. Demo simulates changes, restoration, denials, interruptions and driver failures. | Verify requests, reported values, framing, recovery and restoration on separately permitted hardware. The attended 5E checks remain open. |
| 4 | [AI Dataset Manager](#ai-dataset-manager) | **Implemented locally.** Browse 5K proposals, review versions against receipts and plan linked assignments. | Rehearse conflicts, missing evidence and a second split version with synthetic records. Real access and independent 5F-A eligibility remain separate decisions. |
| 5 | [Model Management Center](#model-management-center) | **Implemented locally.** Link 5B evidence to the exact registered artifact, partition and recorded data revision. Check original exports and rehearse a switch and return. | Exercises cover incompatible, missing and stale versions, evidence mismatches, rollback and permissions. Independent data eligibility and live execution remain separate. |
| 6 | [Performance & Stability Testing](#performance--stability-testing) | **Local tools implemented.** Reuse 5D statistics and 6A.20 for serial synthetic cycles, time and memory limits, cancellation and read-only recovery. | Agree a duration, workload and budgets before a timed run. Review the resulting trends and interruptions. Real model and production load testing require separate clearance. |

#### Virtual Inspection Lab

The [first local version](interface.md#virtual-inspection-lab) is a software
exercise using generated pixels. Start with a clean control. Compare a
scratch, dent, scuff or several marks on the same texture. Change lighting,
reflection, blur, noise and placement independently. Check the estimated
offset against the applied translation. Trace a scratch and compare the
result with the generated endpoints. A change of specimen must invalidate
the previous trace. No exercise contributes to real lot counts, model
evaluation, physical calibration or sign-off.

#### Physical Testing Wizard

The [worksheet in Overview](interface.md#physical-testing-wizard) separates
synthetic rehearsal from operator or supervisor declarations on a protected
station. Confirmed steps survive ordinary navigation within the same session.
Use the independent site log throughout. The worksheet cannot inspect a
bench, verify a physical identity or approve an outcome. Before closing
V1 Final, reconcile the original measurements, coverage, both production
lots, operator differences, exceptions and handover with site quality.

#### Camera Control Center

The [controls in Inspect and Demo](interface.md#camera-control-center)
compare requested settings with reported values and fresh preview frames.
Missing information limits which changes are available. Follow the
[attended checklist](local-demo.md#checking-a-physical-camera) before using a
device. Record exposure behaviour and return to the original setup under
controlled lighting. Continue to verify sharpness, motion, pose, scale and
lighting independently. A simulated pass cannot close a physical gate.

#### AI Dataset Manager

[Reports → Research](interface.md#ai-dataset-manager) groups images by
physical item and capture across sources and versions. Earlier assignments
stay locked. The [5K guide](dataset-builder.md) covers rights, provenance,
annotations, exposure, linked moves and checking externally held receipts.
Eight isolated exercises include overlap, duplicate and missing-evidence
cases. A practice identifier stays in the session. A real study still
requires custodian review. Historical tests stay excluded and no training,
inference or independent evaluation is unlocked.

#### Model Management Center

The [catalog controls](model-catalog-demo.md#model-management-center)
compare unchanged 5B metadata against the installed registry. The selected
method determines the provenance and historical figures shown. Unrecorded
data revisions stay unavailable. The synthetic exercise checks both model
and data identities and rechecks permissions on each transition. It cannot
select a real release, approve a 5K proposal or change scientific settings.

#### Performance & Stability Testing

The [software protocol](protocols/stability.md) proposes six slots in a
minute or sixty in thirty minutes. The [Demo view](interface.md#synthetic-stability-checks)
can show generated readings, review a plan and check a report. It has no
start control. The local command binds execution to a selected plan.
The built-in checks now share one [disposable journal reservation](protocols/stability.md#disposable-journals-and-interrupted-cycles).
Completed cycles no longer consume the 128 retained history locations. The
storage regression covers 240 serial cycles and checks the oldest retained
record. A new timed run needs a fresh plan fingerprint. Representative load,
production acceptance and real-model budgets remain open.

### FactoryVision Development Toolkit

This parallel work supports the milestones above. The
[toolkit guide](development.md#factoryvision-development-toolkit) covers local setup,
scope and interpretation. Only the developer workflow uses these tools.

| Track | Local status | Next evidence |
|---|---|---|
| Toolkit 1 · Accessibility tools | Isolated axe-core and portable NVDA on the development PC | Reproduce the setup on a clean profile. Schedule speech checks in both languages with the operator. |
| Toolkit 2 · Project skills | Six repository skills for roadmap, UI, release, AI validation, industrial simulation and handoff | Check discovery in a fresh session rooted in the checkout. Use the existing milestone skill for the overall workflow. |
| Toolkit 3 · Accessibility checks | Automatic checks of rendered views in the developer preview, with a manual rescan and a control to locate each finding | Repeat the matrix below on widget upgrades. Expand coverage across role views, errors, dialogs, zoom and touch. |
| Toolkit 4 · Release inventory | Offline CycloneDX app inventory and comparison with runtime notices in the Windows verification path | Review distribution rights, any missing notices and actual release files separately before bundling software. |
| Toolkit 5 · Milestone reports | Each full run and opted-in focused test run writes a separate local summary | Attach the matching summary to the local handoff with the source revision, pending review and next decision. |
| 6C · Windows installer and technical manual | [6C.1 source preview and 6C.2 test preparation](#windows-installer-checkpoints) are local. | Complete the clean-profile trial before signing and lifecycle checks. Review licensing, support and recovery before distribution. |
| 6B · Industrial communication simulator | [Four offline decision exercises](protocols/offline-readiness.md#6b-simulated-handoffs) available. Protocol selection pending. | Select a protocol for the target station and rehearse timeouts, duplicates, ordering, restart, manual takeover and supervision against a local simulator before any live PLC, camera or line connection. |
| 5K / 5F · Research tools | Deferred, separate environment | Consider CVAT for annotation and adjudication, FiftyOne for visual review and duplicate triage, DVC for data versioning and MLflow for experiment tracking. First document rights, custody, storage, access, exposure and group separation. Keep held-out material out of development previews and remote services. |

**V3.3 accessibility corrections · local verification.** The axe-core 4.14.1
repeat used the same empty Cashew station matrix. Eight workspaces × EN and ΕΛ ×
light and dark × 1440 × 900 and 390 × 844 CSS pixels gave 64 distinct views.
Views with an automatic violation fell from 20 to zero. The initial rule
counts overlap.

| Rule | Before | After | Additional verification |
|---|---:|---:|---|
| `button-name` | 12 | 0 | In Greek the upload button exposes the visible name. Enter opened the native file chooser for Inspect, Compare and Batch. Removing the sample restored the action. |
| `color-contrast` | 8 | 0 | The disabled Models label in light Inspect and Compare uses opaque muted text. Selection and inference remain unavailable without verified artifacts. |
| `scrollable-region-focusable` | 4 | 0 | Tab reached the narrow catalog metrics table. Arrow keys reached the last column and Tab left the region. Widening removed the extra tab stop. |

Views needing manual checks fell from 28 to four. All four involved the same
14 px catalog caption at phone width. The rendered text and background colors
gave 7.34:1 in light mode and 10.56:1 in dark mode in both languages.
Keep the scanner's manual flags visible. These 64 initial views exclude
populated workflows, other roles and embedded frames.

**V3.3 loaded images · local verification.** The separate axe-core 4.14.1
check covered Inspect, Inspect with Pixel detail open, Compare and Batch
across the same languages, themes and sizes. The 32 final scans reported
zero violations and zero manual checks. Inspect and Compare used one generated
640 × 400 image. Batch used two files, including one with a Greek name.

| Finding | Verification with files selected |
|---|---|
| `aria-prohibited-attr` on the file chip | Each file exposes a group with its original name and size. Tab reaches each Remove button and then Add files. Enter removes just the selected file. |
| `color-contrast` on Alt+I | The native shortcut opens and closes Pixel detail. Its text against the button surface measured 18.75:1 in light mode and 14.64:1 in dark mode. |
| `color-contrast` on Pixel detail controls | The light theme also had violations on slider bounds and disabled axis labels. Active bounds measured 7.34:1 in light mode and 10.56:1 in dark mode. Sizes 256, 512 and 1024 exercised two, one and zero movable axes. |

In an additional keyboard check, opening detail from Remove left only one
pixel of Category in view. Axe requested a manual contrast check on that
input. With the full field visible it passed at 18.75:1 in light mode and
14.64:1 in dark mode. No rules were suppressed. Repeat the loaded checks
after widget upgrades. Speech, real browser zoom and physical touch remain
open.

### Windows installer checkpoints

**6C.1 · Local source preview.** The [bilingual guide](protocols/windows-setup.md)
and first-install flow passed two local rehearsals in disposable directories.
Each verified 229 entries and the synthetic CPU check. The focused run passed
177 tests. Windows Application Control stopped the unsigned native prototype
before execution (4551). Keep Windows protections enabled.

**6C.2 · Prepared only.** A local kit and eleven-step test card are ready.
The kit passed integrity and unpacking checks. Preparation included 19
negative checks and syntax checks of 15 PowerShell blocks. No account was
created and no first installation in a clean profile was attempted. The
fresh-wheel check in main CI covers a different installation path.

Use the same reviewed candidate throughout the trial. Record pass, stop or
pending for each check. Preserve partial installations for investigation.

1. Obtain approval and attest to a clean, standard-user Windows x64 profile.
2. Compare the kit digest with a separately retained record.
3. Verify the local tools and prepare the locked dependency cache.
4. Confirm a vacant destination and check the source and wheel.
5. [Rehearse](protocols/windows-setup.md#preflight-and-rehearsal) and compare the trial receipt while the real destination remains vacant.
6. Cancel at the confirmation prompt and verify exit code 2 and no installation.
7. Perform the approved [first installation](protocols/windows-setup.md#first-install) offline without elevation.
8. Compare the installed receipt and run the installed interpreter's [verification](protocols/windows-setup.md#verify-and-start).
9. Match the candidate digests, 229 entries, CPU result and one known notice gap. Confirm deployment remains disabled.
10. Open the synthetic Demo on loopback, stop it and start it again.
11. Stop the application and repeat both receipt and installation checks.

After a successful trial, reconcile the local installer changes with main,
review the exact diff and run full CI before the separately authorized
Git checkpoint and PR. Retain the identity of the candidate actually tested.

**6C.3 · Signed installer** and **6C.4 · Update, rollback and removal** remain
open. Test the signed build separately. Verify preservation and recovery of
station data across version changes and removal, then check the operating,
troubleshooting and support instructions in Greek and English.

### V3.2 review scope

The local build includes a session language selector, translated workspaces,
sign-in and role views, camera guidance, manual region selection, charts,
reports and diagnostics. Confirm the same synthetic frame, current selection,
unsaved review and export content on an EN → ΕΛ → EN round trip. Exercise
production codes that look like translatable labels. Check long warnings and
the selection indicator at desktop and mobile widths. Native browser and
Streamlit prompts can remain in English. Operator terminology review, assistive
technology testing and attended device checks remain open.

### V3.3 review scope

The local control changes the session theme independently of language and
role. Test switching during a synthetic review and with an uploaded fixture.
Keep image pixels, heatmaps, measurements, draft text, permissions and
exported data unchanged. Exercise the keyboard focus indicator, compact
navigation, expanded image viewer, report controls and one-pixel buttons.
Use the [interface guide](interface.md#appearance-and-accessibility-v33).

For station acceptance, repeat the English and Greek paths with NVDA and
actual browser zoom at 200% and 400%. Verify announced names, selected
states, errors, focus order and recovery. Use a physical touch screen to
check targeting, scrolling and precise positioning without dragging.
Narrow browser windows cover reflow only. Keep the manual checks open
until observed.

### 5G.12 review scope

The [offline console](protocols/inspection-backup-v1.md) requires an
administrator and a supervisor to create an encrypted inspection copy.
Verify the independent receipt, record counts and earliest retention
deadline. Rebuild only into a new isolated Windows directory and check
the stored records before enabling a fresh administrator credential.
Synthetic tests cover attribution, history order, product links, reviews,
repair crops, expiry, revoked access, damaged files and interrupted recovery.
The dashboard cold-copy check and 6A diagnostic recovery remain separate.

Real custody and disposal practices and an attended recovery exercise
remain open.

### 5G.12.1 Recovery Status Center

**Local software implemented.** In [Station Health Center](interface.md#station-health-center)
the administrator can check the activation record, protected inspection
data and enabled accounts by role. A [read-only console check](protocols/inspection-backup-v1.md#check-a-destination-after-an-interruption)
compares an existing destination with the independently held copy even
when login is locked. A missing reply alone cannot distinguish an
interruption from a committed restore. Preserve unresolved destinations.

The attended exercise still needs the site custodian to verify authority,
timing, the latest copy and disposal. A local match never authorizes cutover.

### 5G.13 review scope

The [station migration console](protocols/station-migration-v1.md)
generates a synthetic source and one reviewed, traceable part. Transfer
the protected copy between matching Windows installations. Check the
build, independent transfer ID, retained pixels, product link, audit
continuity and original deadline. Receipt keeps ordinary sign-in locked.
Handover tests both fresh credentials and role restrictions before
committing activation. Local checks cover interruption, retry, tampering
and audit capacity. The original source stays intact.

An attended transfer between two physical Windows PCs, reboot, independent
custody and operator sign-off remain open. No real transfer or retirement
is approved.

## 6A.20 · Inference API preparation · local review

The [Windows rehearsal](protocols/inference-rehearsal-v1.md) checks two
diagnostics roles, one fixed input and program, worker budgets and restart
without replay. Only synthetic measurements are available. Real input
access and model admission require separate approval and validation.

Resume **5E** physical checks only with the operator present and the
framing approved for that session.

## 5G / 5H / 5J · Workflow rehearsal and 5I review times

The [software rehearsal and field checklist](protocols/workflow-trials.md)
cover traceable manual work, reinspection, suspected causes, repeat views,
two lots and separate blind readings. Selection and commitment both check
known involvement across retained records. The generated retrieval study
remains separate from these workflows.

[5I timed reviews](reporting.md#timed-reviews-5i) accepts anonymous
whole-second entries for comparing hypothetical staffing scenarios.
Only synthetic examples have been checked. Physical scanning, supervised
repairs, lot registration, independent reviewer and retrieval evidence,
and representative timings remain open.

## 5F-A, 6B and 6C offline preparation

The [metal scratch review](reproduction.md#metal-surface-scratch-eligibility)
and [aluminium plate review](reproduction.md#aluminium-plate-scratch-evidence)
use documentation only. The current CLI register is specific to Cashew.
The [offline checks](protocols/offline-readiness.md) flag missing Cashew
evidence and acquisition overlap, simulate four interrupted or duplicated
handoffs and compare an installed app with its record and an optional
separately held baseline. **5F-B remains blocked.** No new data access,
physical integration or deployment approval follows from these checks.

The [Station Health Center](interface.md#station-health-center) now pauses
the four fictional handoffs for a decision. The owner or administrator
can inspect the event order, compare a proposed response with the evidence
and review the remaining events. Before 6B can target a real station, agree
the interface and its acknowledgement rules, responsible operator, interlocks
and stop conditions. Process interruption drills remain separate.

## Station maintenance · 6C, 6B and 5K

The [Station Health Center](interface.md#station-health-center) integrates
these checks into Overview and Inspection access in Greek and English.
The local owner can use all five tools. Supervisors review operating
windows and proposal custody. Administrators compare releases and run
the isolated recovery tests. Both roles can verify the installation.
The eight workspaces and the offline [maintenance commands](protocols/station-maintenance.md)
remain available. Synthetic runs can exercise the interface unattended.
The field evidence and independent decisions below remain open.

| Step | Local capability | Remaining evidence |
|---|---|---|
| 6C · Release comparison | Check pinned wheel copies, record integrity, protected changes and installed build identity before or after a switch. | Independent custody, code and dependency review, migration compatibility and deployment decision. |
| 6C · Update and rollback | Rehearse seven transitions with disposable slots, a transactional selector and fictional records. Stop on changed records or missing fallback evidence. | Actual station handover, protected data restore, recovery time and acceptance by the operator. |
| 6C · Operational monitoring | Check contiguous submitted windows against the station build, failure limits, interruptions and completion time budgets. | Representative observations and approved limits. Model drift needs independent study. |
| 6C · Incident handover | Produce local Greek or English role checklists without raw counts or identifiers. | Named support contacts, escalation procedure and supervised closure. |
| 6B · Sender interruption | Terminate a synthetic sender around commit and receipt boundaries. Preserve manual recovery without replay. | Actual transport, safety controls and equipment acceptance. |
| 6B · [Supervisor loss](protocols/station-maintenance.md#6b-supervisor-loss) | Stop a disposable supervisor in five states. A separate interpreter reads the journal and last published checkpoint. Verify two holds and three manual starts without reissuing a request. | Independent custody, coordinated rollback, loss of power or the entire host, interlocks and operator acceptance. |
| 6C · [Dependency inventory](protocols/station-maintenance.md#6c-runtime-packages-and-notices) | Compare metadata and accompanying notices for the 49 dependencies of the locked Windows app. Report differences, missing notices and additional distributions. | Dependency code review, vendored components, terms and redistribution decisions for the exact release. |
| 5K · Proposal custody | Check current and parent version receipts, earliest expiry and changes of rights record offline. | Independent attestations, permitted custody and disposal. No training or evaluation grant. |

**Local checkpoint after Station Health Center.** Both checks are available
in the maintenance CLI and in the owner's and administrator's technical
tools. The installed smoke test now runs both commands. The test scenarios
use disposable local files. No device or model is involved. A successful
software rehearsal leaves the attended checks and release decisions open.

## Attended checks

The owner can delegate station work to the named roles. Keep the owner’s
release and access decisions separate from attendance.

| Stage | What still needs people or hardware |
|---|---|
| 6C.2 | The owner approves the trial. A tester confirms a clean standard-user Windows profile and completes the [eleven checks](#windows-installer-checkpoints). No camera, production data or trained model is needed. |
| 5E and 5E.4 | An operator confirms a safe frame for each session with the HP 320, a fixed reference and controlled lighting. Check exposure, motion, blur, device recovery and pre-shift positioning. |
| V3.2 and V3.3 | Operators review terminology. A tester verifies speech with NVDA, actual 200% and 400% browser zoom, and targeting on a physical touch screen in both themes and languages. |
| 5G.12, 5G.12.1 and 5G.13 | Administrator, supervisor and custodian rehearse protected recovery in isolation. Transfer synthetic records between two physical Windows PCs, reboot, verify credentials and obtain operator sign-off. Keep 6A diagnostic recovery separate. |
| 5G, 5H, 5I and 5J | Operator and supervisor check approved parts, scanner, repair, lots, alignment and timings. Two eligible reviewers work separately. Real retrieval requires an independently labelled study. |
| Later 5F-C and 6B | A supervised pilot or live equipment test needs site-specific authorization, on-site operators and agreed stop conditions. |

Rights, prior exposure and study approval for 5F-A and 5K, approval for
6A.20 real model admission, and the 6C licensing and release decisions can
be reviewed remotely. A test requiring a device stays open until observed.

## V3.1 · Inspection operations · 2026-12-29

The [5G.6 case workflow](interface.md#case-follow-up-5g6), **5G.6.1**,
the opt-in **5G.7** Windows inspection roles, **5G.8** manual inspection
and **5G.9** product and lot traceability are available for local review.
The [V3.1 operations dashboard](interface.md#operations-dashboard-v31)
adds role-specific views within the eight workspaces. Local checks cover
synthetic accounts and records, desktop and mobile layouts, stale actions,
and a same-station backup file comparison. Deployment, physical camera
readiness and recovery drills remain separate.
[5G.10 before and after reinspection](interface.md#before-and-after-reinspection-5g10)
is available for local review. Traced manual and visual cases support one
post-repair crop, a corrective action, explicit capture and alignment checks
and a human conclusion. Synthetic tests cover identity, permissions, stale
writes and expiry. Physical repair validation remains open.
[5G.11 root cause analysis](interface.md#root-cause-analysis-5g11)
is available for local review. Saved manual and visual cases support human
investigations, explicit unknown findings and separate rankings for reported
defects, hypotheses and confirmations. Synthetic checks cover permissions,
revision history and linked case coverage by line, shift and product lot.
Operational validation with real cases remains open.
[6A.19 station health and recovery readiness](protocols/local-probe-api-v1.md#recovery-readiness-6a19)
compares synthetic diagnostic records with an independently retained log
and backup fingerprint. A separate inactive drill rebuilds and reads back
the station without publishing a login marker. Physical replacement and
inspection backup recovery remain separate.
[5E.4 guided pre-shift checks](interface.md#pre-shift-check-5e4)
compare the current reference part with the approved baseline and last
shift using scalar cards. Synthetic verification covers modes, geometry,
readings and access. A physical pre-shift trial remains open.
[5H.1 recurrence by production lot](reporting.md#recurrence-by-production-lot-5h1)
uses registered compact maps and one compatible view per item group.
It exposes conflicts, repeated views and coverage before comparing lots.
Fixture alignment and physical independence still require operator evidence.
[5J](interface.md#blind-review-5j) separates crop-only readings from the
normal workstation. It records disagreements and retains the limits of
reviewer declarations. [5K dataset builder](dataset-builder.md)
prepares bounded, versioned proposals from new, separately approved uploads.
Synthetic tests cover previous revisions, conflicts, exposure declarations,
access, delivery and retention limits. Real use requires a data custodian,
documented provenance, separate rights, an independent review of leakage
and a distinct authorization before any evaluation or training.

The following table records the V3.1 implementation order. Use the
[current priorities](#next-work-after-v31) to schedule remaining work.

| V3.1 order | Work | Original acceptance criteria |
|---|---|---|
| 1 · 5G.6.1 | [Expiry warnings](interface.md#expiry-warnings-5g61) and shared Batch selection | Check 14, 7 and 1 day windows for crops and cases, including active work. Keep Image evidence and Human review on the same inspected input across filters and queue jumps. Check drafts, exports, session clearing and zero extra predictions. |
| 2 · 5G.7 | [Operator identity and access](interface.md#inspection-accounts-5g7) | Authorize viewing, assignment, review, export and deletion in the backend. Protect local storage and keys, record actions by operator, test denied access and restore. 6A diagnostic roles and backups exclude real inspections. |
| 3 · 5G.8 | [Manual inspection](interface.md#manual-inspection-5g8) | Allow permitted capture, region selection, defect type, severity, a case and a second review without running AI. Keep manual evidence identifiable with no fabricated prediction or map. |
| 4 · 5G.9 | [Product and batch traceability](interface.md#product-traceability-5g9) | Link product, production lot, serial, line, shift and station to individual items and repeat views. Validate manual, QR and barcode input. Keep production lots distinct from batch execution IDs. |
| 5 · V3.1 | [Operations dashboard and role-specific workflows](interface.md#operations-dashboard-v31) | Operator sees the next inspection, supervisor sees assignments and trends, researcher sees comparison and evidence. Check server-side access, scoped links, source, freshness and missing data. Include camera and station health and the latest verified backup. |
| 6 · 5G.10 | [Before and after reinspection](interface.md#before-and-after-reinspection-5g10) | Link a corrective action and a new view to the same part. Show the original region and both views. Require comparable capture and alignment before comparing changes. Record the human conclusion. |
| 7 · 5G.11 | [Root cause analysis](interface.md#root-cause-analysis-5g11) | Record suspected and confirmed causes separately, including unknown. Show Pareto counts and associations by line, shift and batch with coverage. Require human confirmation before attributing a cause. |
| 8 · 6A.19 | [Station health and recovery readiness](protocols/local-probe-api-v1.md#recovery-readiness-6a19) | Check storage, diagnostic history and the latest independently verified recovery point. Distinguish an available file from a successful restore drill. Keep synthetic diagnostics separate. |
| 9 · 5E.4 | [Guided pre-shift calibration](interface.md#pre-shift-check-5e4) | Compare lighting, sharpness, placement, background and exposure with an approved reference part and the previous shift. Identify unknown settings. Repeat physical checks only with an operator and approved framing. |
| 10 · 5H.1 | [Recurrence by batch](reporting.md#recurrence-by-production-lot-5h1) | Require compatible setups, registration and independent item groups. Show repeated views, excluded cases and coverage before interpreting patterns across batches. |
| 11 · 5J | [Blind review and reviewer agreement](interface.md#blind-review-5j) | Commit an independent first observation before revealing model evidence. Offer a separate second review. Measure disagreement without treating either reviewer as automatic ground truth. |
| 12 · 5K | [Dataset builder](dataset-builder.md) | Require separate rights and retention consent. Version approved images, regions, labels and review provenance. Audit duplicates, group overlap and prior exposure across development, calibration and independent evaluation. No automatic training or reuse of the historical test. |

[Pixel detail](interface.md#inspect-pixel-detail) adds a pre-run inspection
window with a keyboard shortcut. [Reports](interface.md#report-sections)
separates daily work, statistics and research and retains the combined view.
Measure capture-to-decision time during an attended station trial.
Exercise both languages in the local dark mode and touch layouts
with keyboard, screen reader and zoom checks. Dashboard metrics
distinguish runs, items, flags, human observations, pending and overdue work,
reopenings and elapsed time to a second review. Compare shifts and product trends only
where the denominators and measured times are available.

Keep engineering work and AI research on separate tracks. The first
covers usability, permissions and operational follow-up. The second covers
independent data, validation under real acquisition conditions and possible
future model improvements subject to separate approvals.

At the V3.1 checkpoint, the [5F-A evidence review](reproduction.md#cashew-genuinely-independent-confirmation) focused on Cashew.
The historical Cashew Autoencoder missed 48 of 100 anomalous items. Keep the
observed test historical and 5F-B blocked pending rights, exposure review,
independent groups, label quality and a separately approved protocol.

Keep storage, transitions and interface modules separable. Plan manual keyboard,
screen reader and zoom checks for the operator workflow. PR #19 closed the V3.1 Git checkpoint. Future staging, publication and
new data access require their own authorization.

## V3 workbench · local review, 2026-12-12

The [interface](interface.md) now puts preview and full-resolution readings
together, exposes all eight destinations on desktop and restores heading focus
on transitions. Overview shows daily session totals and separates demo practice.
The optional navigation lock protects work from accidental workspace changes.
Replacing an upload resets permission across Inspect, Compare
and Batch. Local verification follows the active workspace. Interrupted batches
show confirmed progress and an attempt reference without automatic replay.
This checkpoint covers the local application and synthetic tests.

The first operator-assisted [physical capture checks](local-demo.md#checking-a-physical-camera)
on 2026-12-13 covered retakes, a lighting change, device loss and recovery
via Upload. The capture button initially remained enabled after disconnection.
In a second preview-only trial with a USB webcam in Chrome, the new signal
monitor hid the shutter on unplug and displayed a loss message. Stop and
restart restored a live preview after reconnection. The first lighting
trial's return reading fell outside the baseline range.

On 2026-12-13, Chrome Incognito on Windows confirmed blocked access after
**Never allow**. Inspect offered no shutter and kept **Run inspection**
disabled. In the same tab, **Upload** displayed the expected synthetic
reference readings (256 × 256, brightness 128.00, edge contrast 44.63).
The original trial exposed a stale **Waiting for camera access** message.
Inspect now shows **Camera access denied** in setup and preview when the
browser confirms the block. A separate local policy test verified the new
message, keyboard recovery and the absence of a shutter in Chrome. The
in-app browser also verified the reference upload after denial.

In the follow-up operator trial on 2026-12-13, Chrome Incognito displayed
the HP 320 FHD Webcam with its lens covered. Selecting **Never allow**
replaced the waiting messages in both panels with **Camera access denied**.
Site permissions showed the camera blocked. No shutter was available.
Switching to **Upload** cleared the warning and reproduced the reference
readings in the same tab. **Run inspection** remained disabled. The operator
trial ended with the input cleared and the private window closed.

A separate six-photo repeat with the operator and fixed framing returned
within the initial brightness and edge contrast ranges. These comparisons
use manually recorded display values. The session reference disappeared
while recording the fifth reading, so no complete six-shot export exists
for this trial. The cause is unconfirmed. Exposure lock and illuminance
were not verified. Keep each lighting trial separate.

**Manage reference** now groups replacement and removal away from **Record
reading** and warns how many readings would be cleared. On 2026-12-13 a
third operator-assisted lighting trial in Chrome with the HP 320 FHD Webcam
retained all six readings at 1280 × 720. After **Stop camera**, the
**Download six-shot JSON** file matched all six displayed pairs and the
independently recalculated differences. No photograph was saved and
**Run inspection** stayed disabled.

| Measure | Initial range (1–3) | Mean with more light (4–5) | Return (6) |
|---|---:|---:|---:|
| Brightness | 42.91–43.08 | 75.41 | 45.30 |
| Edge contrast (RMS) | 4.62–5.01 | 6.65 | 5.11 |

Both return values exceeded their initial ranges. These comparisons use
unrounded readings. Exposure lock and actual illuminance remain unverified.
Check exposure, lighting and settling time in a separate controlled trial.

Four synthetic JPEG series in Inspect covered defocus and horizontal motion
for both Cashew and experimental MetalParts. With mean brightness fixed at
128.00, edge contrast fell from 44.63 to 10.99 and 23.94 respectively and
returned to 44.63. Physical blur and motion checks remain open.

On 2026-12-13, a separate preview-only check in Chrome on Windows used
the HP 320 FHD Webcam with its lens covered. [Inspect](interface.md)
displayed **Continuous auto** for exposure, **Available** for manual
exposure and **Not reported** for focus. These observations apply only
to that stream. They cannot establish the mode used during earlier lighting
trials. No camera setting was changed. Stopping the preview removed the
labels and returning to Upload left the input empty.

In a separate synthetic check, seven-position horizontal or vertical
averaging left uniform stripes unchanged for motion parallel to the
stripes. The checkerboard responded in both directions. Reducing the
pattern contrast alone also lowered the edge reading. Use a
[two-direction target](local-demo.md#choosing-a-target-for-motion-checks)
and record lighting and geometry before interpreting a physical repeat.

The 5F eligibility gates and 6A API design remain separate. This interface
change adds no persistent image history or industrial acceptance decision.

## 5L · Local inspection history · ready for local review

[Reports](interface.md#local-inspection-history-5l) can retain validated scalar
results across restarts with a per-session opt-in. Overview shows saved daily
volume for seven UTC dates separately from the active session. Check filtering,
weighted timing, restart, duplicate actions, write failure, scoped exports and confirmation
before deletion with fabricated results. Saving defaults to off. A real device
trial and real-model checks remain separate.

## 6A · Local synthetic request API · ready for local review

The [synthetic interface](protocols/local-probe-api-v1.md) adds an opt-in
loopback listener, per-launch access, bounded submission, status, cancellation
and a single isolated Windows worker. A persistent journal prevents another
dispatch of the same slot. Uncertain execution blocks new work. The original
CLI journal and 5L history are independent.

**Phase 2** connects [Demo → Capture diagnostics](model-catalog-demo.md#capture-diagnostics)
to this API. A user can run one or five fixed patterns, observe progress,
cancel work and reopen the same request log. Status refresh never repeats a
submission. The UI distinguishes an unconfirmed response from an unsent
request and blocks new work until the log can be checked.

**Phase 3** adds a [separate local integrity check](protocols/local-probe-api-v1.md#workbench-recovery),
status-only access on refresh and server-enforced permissions for the selected
slots and conditions. One Demo action can run at a time per application process.
Interrupted or unverifiable logs block dispatch. Earlier logs are view-only.

**Phase 4** sends the five [built-in PNGs](protocols/local-probe-api-v1.md#built-in-frame-transfer)
through the authenticated loopback API into the isolated worker. The receiver
and worker both check the selected pattern. Demo shows the full frame and
a breakdown of client time. Timings can be downloaded for the current action.
The five-condition comparison shows changes from that action's reference.
Incomplete runs retain explicit gaps. Inconsistent timing records suppress
both the comparison and the download.
The [session check](development.md#optional-synthetic-api-check) exercises
repeated startup, shutdown, timing exports, reopen and capacity without user history.

**Phase 5** checks [log continuity across sessions](protocols/local-probe-api-v1.md#continuity-across-sessions)
in one running application. A new tab cannot silently start over after both
folders disappear or both digests and the database revert together. The
check covers commits even when a client misses the reply. It accepts an
unchanged prefix with additional slots. The memory ends with the process.

**Phase 6** adds [continuity after restart](protocols/local-probe-api-v1.md#continuity-after-restart)
for new synthetic Demo logs. A 32-byte Windows profile receipt lets a fresh
process detect loss or rollback of both workspace folders at the same path
when the receipt survives unchanged. Interrupted writes block on disagreement.
Earlier verified logs remain read-only. Reopening never retries work.

**Phase 7** bounds [concurrent work and execution time](protocols/local-probe-api-v1.md#resource-limits)
across synthetic logs in a single application process. Two local listeners
share one worker. A busy refusal costs no slot. The five-second budget now
includes reservation, startup and result validation. If worker cleanup
cannot be confirmed, all supervisors in that process stop taking new work.
The operator can still inspect the logs. These limits apply to generated
patterns and need separate sizing for any future real workload.

**Phase 8** separates [caller permissions](protocols/local-probe-api-v1.md#caller-permissions)
for reading, submitting and cancelling. Each synthetic listener defaults to
status only. It issues action credentials only for effective grants. They
expire after two minutes or on closure. Stale plans stay read-only and
reopening rotates all credentials. Phase 11 adds a Windows check to these grants.

**Phase 9** adds [request recovery in Demo](protocols/local-probe-api-v1.md#review-a-lost-reply).
After a lost reply the operator can refresh the original log and see the
specific slot and outcome, even if a newer request used the same pattern.
The original listener must have observed the reservation. Missing evidence
keeps the open panel blocked. Interrupted or unknown outcomes still block
the journal across restarts. Refresh never resumes a sequence.

**Phase 10** adds an optional [independent activity log](protocols/local-probe-api-v1.md#independent-activity-log)
for a new synthetic Demo workspace. Each intended transition goes to a
separate owner-prepared location before the local commit. The owner can
read the event history after loss of the workspace and profile. At the
same configured location, a surviving log blocks reinitialization and
detects rollback of both local copies after restart. A missing or
inconsistent log blocks work. Existing journals retain their original mode.

**Phase 11** adds [Windows caller verification](protocols/local-probe-api-v1.md#windows-caller-verification)
to all synthetic API requests. The client must run inside the process that
opened the listener, with the original Windows primary token, logon and
session. Even valid grants from another process are refused. Uncertain
execution or cleanup at launch leaves the journal read-only over HTTP.
An [optional two-process check](development.md#optional-synthetic-api-check)
exercises both submission formats and all three permissions.

**Phase 12** adds [read-only verification after interruption](protocols/local-probe-api-v1.md#verify-the-original-workspace).
The owner can compare the independent history with the original Demo
workspace and Windows profile before reopening. The check distinguishes
consistent records, unresolved work and evidence it cannot verify. It
preserves the original state without starting a worker or authorizing replay.

**Phase 13** brings [Verify history into Demo](model-catalog-demo.md#verify-history).
Operators can check the original records before opening Capture diagnostics
or from the idle panel. The latest comparison shows counts and the last
recorded outcome only when the evidence agrees. It leaves loaded readings
and any recovery restrictions in place. Opening and refreshing remain
separate actions that can record an interruption.

**Phase 14** adds a [comparison with an owner-held copy](protocols/local-probe-api-v1.md#compare-with-a-retained-copy).
In a dedicated review session, Demo and the local `compare` command check
whether the verified live history still contains every event in a previously
saved copy. A matching earlier copy covers only its own events. A shorter
or different live history fails the comparison, even after restart with all
live files restored together. The owner manages the copy separately.
Comparison cannot prove custody, repair files or authorize another run.

**Phase 15** adds [local diagnostics accounts](protocols/local-probe-api-v1.md#local-diagnostics-accounts)
for shared synthetic sessions. The operator runs checks, the supervisor reviews
records and the administrator manages access. The workbench checks the role
before opening the log and again before dispatch. Current workspaces keep
single-user mode until enrollment. This phase is ready for local review.

**Phase 16** adds [account activity](protocols/local-probe-api-v1.md#account-activity)
to shared synthetic diagnostics. Supervisors can filter by account and request,
distinguish a cancellation request from its outcome, and see which snapshot
a review covered. Earlier work stays unattributed. The account database holds
the private timeline, separate from the existing journal and retained copy.
The local implementation is ready for review.

**Phase 17** adds [activity retention and archives](protocols/local-probe-api-v1.md#activity-retention-and-archives)
for signed-in synthetic diagnostics on Windows. Review at 90 days or with
50 supervisor reviews left. An administrator can preview and confirm a move
to a private encrypted file. The supervisor timeline verifies all segments
together. No automatic expiry, removal of old archives or reset of request
slots. The local implementation is ready for review.

**Phase 18** adds [offline backup and station replacement](protocols/local-probe-api-v1.md#offline-backup-and-station-replacement)
for enrolled synthetic diagnostics. An administrator can create a portable
encrypted snapshot. A custodian can verify it without the original station
and restore it into a new workspace after retiring the old station. Earlier
slots, recorded measurements and activity remain visible. Credentials are
reset. Latest-copy selection and custody stay with the owner. The local
implementation is ready for review.

**Phase 20** adds an opt-in [inference API rehearsal](protocols/inference-rehearsal-v1.md)
with a single authorized request. The owner can inspect a durable dispatch
after interruption. Reopening grants status only. The local implementation
is ready for review.

Before any real input, decide how to authenticate people in the deployment
and govern attribution, access and retention. Review independent custody,
cross-process access if needed, resource budgets and recovery for that
deployment. A local file under the same account
cannot attest to a matching rollback of all copies or hostile modification.
No general upload or real-model API is available. Model access still requires separate
approval and the applicable scientific gates.

## Integration history

Milestone 4E completed source-only publication on 2026-10-26 after owner approval
and the final security/privacy review. The [initial hosted CI run](https://github.com/GiannisPap24/factoryvision-ai/actions/runs/40376270944)
passed. At that checkpoint, platform access and destination verification were still pending.
The later community announcements are recorded below.
Completion of an engineering milestone does not reverse a scientific integrity gate.

**Historical UI integration baseline:** `5d28861c9a2ed3c67e3e976b0b2935ab16926ed2`,
source tree `1d91bc1fec581693faabad6202d68c07867a804d`.
[Main CI 42331567116](https://github.com/GiannisPap24/factoryvision-ai/actions/runs/42331567116)
passed **1,803 tests, 13 skipped; 96.84001981% combined coverage**, including
packaging/privacy and fresh installation. These are source-bound software results;
the optional ONNX skips do not establish trained-model validation.

5C source-only robustness was integrated by [PR #3](https://github.com/GiannisPap24/factoryvision-ai/pull/3)
at `4c3987e669360e36930ffe8d4317dd040bc0f47c`; its historical
[main CI](https://github.com/GiannisPap24/factoryvision-ai/actions/runs/40795664976)
recorded **1,448 passed, 97.61% combined coverage**. Later readiness work entered
through [PR #4](https://github.com/GiannisPap24/factoryvision-ai/pull/4) at
`8a303e9b9641a6d01379a7d20e02239315acbd2d`.
**5D engineering is integrated**, through [PR #5](https://github.com/GiannisPap24/factoryvision-ai/pull/5)
at `684a9932ff0dea1e87c704959cd86c14a3c5b9f9`. The [5D summary](milestone-5d-integration.md#current-integration-status-addendum)
distinguishes CPU synthetic diagnostics, verified display allocation reduction
with exact pixel/output equivalence, inconclusive general latency improvement,
optional random-weight ONNX CPU tooling and closed historical DirectML feasibility.
Production DirectML integration remains deferred; trained-model runtime parity,
industrial throughput and production GPU readiness are not established.

The Industrial Precision UI and native in-page viewer entered main through
[PR #17](https://github.com/GiannisPap24/factoryvision-ai/pull/17); its F5/F6/F7 ancestor
[PR #16](https://github.com/GiannisPap24/factoryvision-ai/pull/16) was indirectly merged.
Current-viewer NVDA speech, genuine Chrome 200% zoom and physical touch remain
**UNVERIFIED** and deferred for research-stage integration only. Four eager image
encodings per viewer remain a documented tradeoff. This is not WCAG certification
or industrial readiness, and it does not reopen UI implementation.

[PR #18](https://github.com/GiannisPap24/factoryvision-ai/pull/18) integrated the 5F-A0 dossier at
`63eadfaa002e3a0e991e1b2b2164e0cdbecd9311`.
The [5F-A1 Cashew review](reproduction.md#cashew-genuinely-independent-confirmation)
found insufficient evidence for the Vietnamese Cashewnut Dataset. The next
scientific decision depends on acquisition-group records and exposure history.
Independent confirmation remains blocked.

[PR #19](https://github.com/GiannisPap24/factoryvision-ai/pull/19) integrated the V3.1
workflows into main at `483ce9ad94beb15b51b8a0b0ecfca38e10565fd3`.
[Windows verification](https://github.com/GiannisPap24/factoryvision-ai/actions/runs/52622608112)
passed 3,109 tests with 13 optional ONNX skips and combined coverage of
23,535 / 24,256 (97.02753958%). This closed the V3.1 Git checkpoint.
The local review entries record implementation history. Physical trials, scientific
validation and deployment decisions are still separate.

[PR #20](https://github.com/GiannisPap24/factoryvision-ai/pull/20) integrated
the bilingual and accessibility changes, inspection backup and migration
tools, synthetic 6A.20 rehearsal, Station Health Center and development
tooling at `aa05a89db74f565d7a08cf169cc5f72b7b44324d`.

[PR #21](https://github.com/GiannisPap24/factoryvision-ai/pull/21) updated
the Windows CI timeout from 30 to 45 minutes and the CI guide at
`ba43d37105a2808f67909ffcc7410abb97d9937a`.
[Main CI](https://github.com/GiannisPap24/factoryvision-ai/actions/runs/52823540586)
passed 3,477 tests with 13 optional ONNX skips and combined coverage of
27,292 / 28,142 (96.97960344%). Packaging, privacy and the fresh installed
application checks passed. This run excludes the local 6C.1 installer and
the 6C.2 test kit. It provides no independent evidence of model accuracy.

## Completed research and engineering

| Milestone | Outcome |
|---|---|
| 0–1B | Hardware feasibility, dataset contracts and CPU PyTorch foundation |
| 2A–2B | Cashew autoencoder and spatial baseline; one historical held-out evaluation, now observed |
| 2C–2D | Frozen pretrained feature memory and trained student–teacher prototypes |
| 2E1–2E2-R | PCB1 preparation and leakage incident audit; **BLOCKED** |
| 2F0–2F0-A | PCB2 integrity screening and adjudication workflow; **INCONCLUSIVE** |
| 3A–3C | Local application and RobustAD integration; independent target evaluation **NOT CLEARED** |
| 3D–3F | MetalParts normal-source training and comparator; exploratory source-domain diagnostics only |
| 4A | Product usability, reliability and research demo |
| 4B1–4B2 | Bounded sequential batch inspection and validated CSV/JSON research reports |
| 4C | Six-method catalog, synthetic demo and source-only CI configuration |
| 4D and remediation | Technical/privacy/licensing audit; Python 3.14.10 adoption; MIT for owned source |
| 4D-UX | Eight-workspace interface with navy, blue, teal and warm scientific maps |
| 4E | Independent source-only publication, final security/privacy review and successful hosted CI |

The [model cards and research chronology](reproduction.md) record limitations and
provenance. No model is validated for consequential industrial quality decisions.

## Separately gated next work

Source publication and successful hosted CI are complete. For the authorized 4F
launch, GitHub private vulnerability reporting has been enabled and its public entry
point verified. Safe issue templates and a [feedback process](community-feedback.md)
supported two initial announcements, in
[r/computervision](https://www.reddit.com/r/computervision/comments/1xifmo2/)
and [r/coolgithubprojects](https://www.reddit.com/r/coolgithubprojects/comments/1xjiflw/).
Feedback about sharing isolated synthetic export rows motivated the JSON row
annotations. External model use and industrial validation remain unverified.

Milestone **5A — Human Review V1** was merged in [PR #1](https://github.com/GiannisPap24/factoryvision-ai/pull/1)
at `648091dbe2301ee2429b0e4c19576f64479efc88`; its
[hosted CI](https://github.com/GiannisPap24/factoryvision-ai/actions/runs/40404981472)
passed. See the [implementation record](milestone-5a-human-review.md).
Human observations do not change predictions, thresholds or research status.

Milestone **5B — Model Registry & Experiment Tracking V1** extends the existing
Model Catalog with content-addressed artifact versions, recorded provenance and
an offline historical evidence index. See the [5B acceptance record](milestone-5b-model-registry.md).
It was merged in [PR #2](https://github.com/GiannisPap24/factoryvision-ai/pull/2)
at `2e59101b011b74b5fc0658c79d46cb2d7fb5f002`. The accepted
[main CI run](https://github.com/GiannisPap24/factoryvision-ai/actions/runs/40565890977)
passed with **840 tests and 98.24% coverage**. The acceptance record retains its
historical local results; those are not the later hosted counts.

The following 5C chronology records each phase's authorization and evidence at
the time. Local checkpoints and pending approvals mentioned below are historical;
the source-only implementation was subsequently merged in PR #3. That merge did
not authorize real data/model execution or establish validated OOD detection.

Milestone **5C-1** is limited to the [synthetic robustness protocol](protocols/robustness-v1.md),
strict metadata contracts and focused offline tests. It implements no perturbation
algorithms, inference runner, OOD detector or UI. Its six-file local checkpoint was
approved and verified before 5C-2 implementation. This work preserves PCB1 BLOCKED,
PCB2 INCONCLUSIVE, observed Cashew test status, exploratory-only MetalParts and
RobustAD target NOT CLEARED. Human Review observations remain distinct from ground
truth. Synthetic diagnostics do not establish industrial accuracy or OOD confidence.

Milestone **5C-2** implements [protocol V2 numerical diagnostics](protocols/robustness-v2.md):
deterministic synthetic-array transformations and model-independent score/raw-map
metrics. The owner approved explicit contrast and noise-stream amendments to V1.
At that checkpoint this was local work awaiting review, with no neural-network inference, dataset
access, runner, UI or publication. Its nine-file local checkpoint was verified
before the separately authorized 5C-3 work.

Milestone **5C-3** adds a [bounded synthetic runner and scalar reports](protocols/robustness-runner-v1.md),
with internally generated probes, analytical-only adapters, cumulative unit
accounting and validated in-memory JSON/CSV. Protocol V2 remains unchanged.
That local implementation awaited owner review; it makes no real-model or industrial
performance claim. Milestone 5C-4 requires separate authorization.

Milestone **5C-4A** accepted the seven-file 5C-3 local checkpoint and reviewed the
six inference interfaces without real-data/model access. It selected Cashew AE as
a conditional planning candidate, not an approved sample or execution.
Milestone **5C-4B1** adds the [development admission foundation](protocols/development-admission-v1.md)
and an internal synthetic service-interface probe. Sample/artifact admission stays
unverified and real execution remains denied. Windows isolation is a documented,
unverified prerequisite; the real pilot remains blocked pending its acceptance and
separate owner authorization. The foundation was checkpointed locally for 5C-4B2A.

Milestone **5C-4B2A** adds [synthetic Windows isolation and supervisor accounting](protocols/windows-isolation-v1.md).
Actual nested-job assignment, suspended launch, small committed-memory caps,
short watchdogs, cancellation and owned-handle cleanup were tested. The implementation
was checkpointed locally for 5C-4B2B. Proposed real-model limits and actual
development execution remain unvalidated and unauthorized; the Cashew pilot is blocked.

Milestone **5C-4B2B** verifies [supervisor crash containment](protocols/windows-crash-containment-v1.md)
with disposable synthetic processes, explicit handle ownership and fail-closed
interruption accounting. The worker exits after actual supervisor termination while
the controller remains outside the dedicated job. These test-only additions were
checkpointed locally for 5C-4C1; real integration and execution need separate approval.

Milestone **5C-4C1** adds [Cashew integration preparation](protocols/cashew-development-preparation-v1.md)
with internal synthetic pixels, lossless transport, existing interface/diagnostic
validators and abort-only ledger accounting. The lifecycle is explicitly a test double;
the Windows runner and real services were unchanged in that phase. Its four-file source-only
checkpoint was reviewed and created locally before 5C-4C2A.
No sample/artifact is cleared, no real worker is enabled and the Cashew pilot remains blocked.

Milestone **5C-4C2A** adds [isolated synthetic Cashew IPC](protocols/cashew-isolated-ipc-v1.md):
one fixed analytical worker, two explicitly inherited pipe endpoints, bounded frames,
five supervisor-charged requests and scalar-only diagnostics. Actual Windows subprocess,
failure and cleanup tests pass locally. The numerical double and owned-job cleanup are
reused through small extractions. Its eight-file local checkpoint is
`c2148cba82d59ecff9684db40d0a0ea14aa79082`; real models/data remain unauthorized
and the Cashew pilot remains blocked.

Milestone **5C-RC1** integrates the source-only acceptance review, packaging smoke
and [runnable robustness guide](protocols/robustness-source-only.md). This was local
release preparation; publication then required a separate owner decision. Earlier
paragraphs and protocol reports retain the scope and evidence of their own phases.

## Owner-agreed strategic direction

The table distinguishes integrated engineering from **proposed, separately gated**
work. Its listing is neither execution authorization nor evidence of achieved
industrial performance, customer adoption or deployment approval.

| Milestone | Proposed direction |
|---|---|
| 5D | CPU/display/optional ONNX engineering integrated; synthetic GPU feasibility closed, production DirectML integration deferred |
| 5F-A0 | Documentation-only evidence baseline and dataset eligibility dossier; no execution or access grant |
| 5E | Camera Inspection; separately approved capture, privacy and inspection scope |
| 5F-A / 5F-B / 5F-C | Dataset eligibility, independent model validation, then supervised pilot discovery |
| 6A | Local Inference API |
| 6B | Industrial Integrations |
| 6C | Commercial Readiness |

## Product extensions agreed on 2026-12-12

| Milestone | Operator question | First acceptance check |
|---|---|---|
| 5E.1 · Camera Health Monitor | Has brightness or sharpness drifted across captures? | Track a bounded series for one fixed setup, with explicit sampling, a baseline and reset. Verify lighting shifts and blur on synthetic targets before physical trials. |
| 5E.2 · Defect Verification | Does a highlighted area move with a repositioned part or stay fixed in the frame? | Compare two views with a known transform. Check object motion, stationary artefacts, disappearance and ambiguous matches. Require adequate alignment and human review. |
| 5E.3 · Inspection Recipes | Can an operator reproduce the same setup? | Bind category, model version, capture conditions and geometry. Detect unavailable or changed versions before reuse. Preserve frozen thresholds. |
| 5G · Inspection Timeline | Which inspections need follow-up, and in what order? | Filter by batch, date and product with explicit retention, deletion and export controls. |
| 5G · Defect Memory | Have reviewers seen a similar pattern? | Retrieve permitted examples with provenance, version compatibility and reviewer decisions. Validate retrieval on independently labelled cases. |
| 5H · Batch Intelligence | Where do spatial peaks recur across a batch? | Aggregate comparable raw maps by region with coverage and exclusion counts. Distinguish frame coordinates from aligned part coordinates. Investigate recurrence across batches only after traceable registration. |
| 5I · Cost Simulator | How do missed defects and false alarms affect a shift? | Accept explicit hypothetical rates, volume and unit costs. Show the separate contributions and sensitivity to assumptions. Keep scenarios separate from observed model performance. |

These features support operator review. Equipment control, independent validation
and data permissions retain the gates below.

### Local implementation checkpoint

| Area | Available for review | Remaining evidence or work |
|---|---|---|
| 5E.1 | [Inspect](interface.md) displays browser-reported camera modes, tracks up to 20 readings, blocks the shutter on signal loss and supports manual restart. Chrome trials verified denial recovery via Upload and a complete six-shot numeric export after stopping the camera. | Repeat the [physical checks](local-demo.md#checking-a-physical-camera) with controlled exposure, then assess blur, motion and additional browser/device combinations. No universal focus limit is defined. |
| 5E.2 | [Demo](model-catalog-demo.md) estimates horizontal and vertical travel and rotation, checks a third pin and overlays both predictions. Missing or repeated marks and close calls give no movement conclusion. | Validate registration and correspondence on permitted real scenes before offering any real-image comparison. |
| 5E.3 | [Inspect](interface.md) pins a setup for retakes and compares pasted codes separately. Both check category, source, model identity and dimensions before displaying changes in the readings. | Verify actual equipment settings and positioning separately. The recipe applies no settings. |
| 5G · Timeline | Human Review handles follow-up and revisions. The [scalar timeline](interface.md#local-inspection-history-5l) filters and exports runs. The [case library](interface.md#case-library-5g4) filters retained observations by batch review, product and UTC save dates and prioritizes follow-up. | Explicitly saved snapshots and their optional follow-up history share the 30/90/180 policy. Session notes and editable histories stay separate. |
| 5G · Defect Memory | [Inspect](interface.md#current-map-in-inspect-5g3) and [Reports](interface.md#visual-retrieval-5g2) compare maps separately from [scores](interface.md#defect-memory-with-earlier-inspections). [Demo](model-catalog-demo.md#generated-study) exercises the evaluator on held-out generated items. | Check pose independently. Real retrieval quality remains unevaluated pending permitted data and independent labels. |
| 5H | [Batch summaries](reporting.md#regional-intensity-5h) aggregate peak votes and raw regional means with input tracing and exclusions per size group. [Demo](model-catalog-demo.md) illustrates the different denominators and compares generated frame and part coordinates. | Establish part alignment and independent item IDs before interpreting repeated locations across parts or batches. |
| 5I | [Reports](reporting.md#rate-ranges-5i) compares hypothetical shifts, brackets prevalence changes and shows both extremes under independent error-rate ranges with a shared defective share. [Review capacity](reporting.md#review-capacity-5i) compares mean alerts with complete reviews per shift. Each exercise has a separate JSON export. | Any real forecast needs validated rates, owner-supplied costs and measured review times. Mean demand alone cannot predict queues. |
| 5L | [Local inspection history](interface.md#local-inspection-history-5l) supports optional recording, filtering, daily counts and confirmed deletion. Summarize up to 100 matching runs and compare compatible runs per method. | Retention is manual on one trusted local workstation. Images and review notes remain excluded. |

### Visual Defect Memory (5G.1–5G.9)

The existing score comparison and synthetic practice stay separate. A saved
case is a local observation. It cannot change a prediction or enter training.

| Step | Scope | Acceptance and status |
|---|---|---|
| 5G.1 · Local visual cases | [Save one reviewed region](interface.md#visual-memory-5g1), compact anomaly map and provenance. Manage expiry, storage, renewal and confirmed deletion. | Available for local review. Fabricated cases exercise opt-in and expiry. The crop lasts 30 days. The case lasts 90 days or 180 days from pinning or renewal. No automatic enrolment. |
| 5G.2 · Visual retrieval | [Compare earlier saved maps](interface.md#visual-retrieval-5g2) with versioned fixed-frame descriptors after operator alignment confirmation and checks on setup, source and model. | Available for local review. Fabricated cases exercise unknown groups, same parts, displaced and rotated marks, duplicate grids, weak signals, expiry and ambiguous results. No automatic registration or real-data performance claim. |
| 5G.3 · Comparison in Inspect | [Compare a current result](interface.md#current-map-in-inspect-5g3) with earlier maps, observations and optional crops. | Available for local review. Expired thumbnails, incompatible views, reruns and missing results handled. No save or scalar recording required. |
| 5G.4 · Case library | [Browse visual cases](interface.md#case-library-5g4) by product, setup, part, source, batch review, dates, observation, review state and reference status. | Available for local review. Filtered searches and single-case actions tested across sessions. The local store is shared by trusted sessions. |
| 5G.5 · Retrieval evaluation | [Protocol and evaluator](retrieval-evaluation.md) define item groups, independent truth, query separation, ambiguity, coverage and false returns. | Software and generated study available. **Real study pending** separate permission, independently labelled held-out groups and frozen acceptance bounds. No real performance claim. |
| 5G.6 · Case follow-up | [Manage pending work](interface.md#case-follow-up-5g6) by team, priority, due date and current state. Preserve each resolution and reopening. | Local review with fabricated observations. Anonymous assignment only. Opening a case never extends retention. |
| 5G.6.1 · Review continuity | [Warn before expiry](interface.md#expiry-warnings-5g61) and select the same scored image in both Batch tabs. | Local review with fabricated observations. No automatic renewal or new retention. |
| 5G.7 · Inspection access | Protect actual inspection data and attribution separately from synthetic diagnostics. | Local Windows pilot with fabricated observations, separate accounts, encrypted storage, denial checks and same-profile restore. Existing owner stores remain separate. Shared deployment and migration need review. |
| 5G.8 · Manual inspection | Record a selected region, defect type and severity in Inspect. Request a second observation in Reports on protected stations. | Local review with generated uploads, simulated camera input and separate operator, supervisor and reader accounts. Keep both observations, expire crops at 30 days and cases at 90 days. No model or verified label. Physical camera and production trials remain open. |
| 5G.9 · Product traceability | Link each input to a product, lot, serial, line, shift, station and view. Find repeated views across saved runs and cases in Reports. | Local review with synthetic data, manual codes and decoded QR or barcode text. Production lots are independent of execution IDs. Physical scanner compatibility, label authenticity and factory trials remain open. |

## Unresolved Problems, Remediation Roadmap and Acceptance Gates

This is a planning map, **not authorization to execute future milestones**.
Software test success is not scientific validation or commercial readiness.
Evidence and permissions must be reviewed for the specific use case. No row
authorizes threshold tuning against the already observed Cashew test, automatic
training from Human Review, autonomous product rejection or machine control.

For 5E repeat-capture checks, Inspect can retain a numeric reference and show
per-shot changes at matching dimensions. The next physical trial follows the
[camera checklist](local-demo.md#checking-a-physical-camera).

The first 6A implementation is an [offline synthetic capture probe](protocols/capture-probe-journal-v1.md).
It exercises persistent request identity, concurrent submissions and restart
behavior on fixed inputs. The [local API](protocols/local-probe-api-v1.md)
adds isolated synthetic execution and a Demo client. Real inference over an API remains open.

| Target milestone / problem | Current status | Proposed remediation | Completion evidence | Required authorization | Stop / blocked condition |
|---|---|---|---|---|---|
| **5D — Performance & Runtime Compatibility** | Integrated CPU/display/optional random-weight ONNX tooling; historical DirectML parity and feasibility closed. Display allocation reduction verified; general latency improvement inconclusive. Production DirectML deferred; trained-model performance unverified. Portable reference checks use the Python 3.14 Windows reserved-name predicate. | Preserve accepted results; profile only a demonstrated new workload need under a separately approved protocol. Trained-model runtime work requires artifact/data eligibility and full-service parity. Retain cross-platform reserved-name regression coverage. | Existing source-hashed allocation/equivalence and synthetic feasibility records; future changes need workload-matched measurements, uncertainty, parity and bounded failure/resource evidence. | Separate owner approval for any code/runtime change, trained artifacts/data access or execution. | Unclear eligibility, changed scientific semantics, unsupported runtime or weakened Windows protections. Synthetic parity is not trained-model acceleration. |
| **5E — Camera & Input Reliability** | [Inspect](interface.md) supports uploads and opt-in browser still capture. Inspect and the [offline input check](local-demo.md#check-input-brightness-offline) display luma and can measure edge contrast. Synthetic tests cover blur, invalid frames, retake and permission reset. | Repeat denial, upload fallback, device loss, retake and recovery on additional browsers and hardware. Compare repeated shots of a fixed target across lighting, focus and motion conditions. | Document capture conditions, device/browser, reference frames, observed failures and operator recovery. Keyboard, speech, zoom and physical touch checks remain relevant. | Operator and capture/privacy permission for the specific physical test. | Unresolved acquisition issues, a universal sharpness cutoff without calibration, or using these readings to infer category, OOD or defects. |
| **5F-A — Dataset Integrity & Scientific Eligibility** | Metal scratch labels and physical-part independence **UNVERIFIED**. PCB1 **BLOCKED** by source overlap; PCB2 **INCONCLUSIVE**, 56 similarity pairs await independent adjudication; RobustAD target **NOT CLEARED**. | Establish train/validation/test and source/acquisition-group independence; exact/near-duplicate screening; provenance/licensing review, independently acquired evaluation data where necessary and independent human label adjudication. | Documented group-aware split audit, resolved similarity evidence, licensing/provenance records and independent adjudication accepted before evaluation. | Explicit data acquisition/access and independent-adjudication approval. | Any unresolved overlap, missing rights or non-independent labels. Historical observed tests never become new blind evidence. Frozen gates cannot be overridden. |
| **5F-B — Independent Model Validation** | Cashew AE historical recall **0.52**, **48/100 anomalies missed** at its frozen threshold; official test already observed. MetalParts remains exploratory-only. | False-negative/false-positive analysis; predeclared model selection and evaluation; separate development/calibration, independent held-out testing, pixel localization where applicable, real acquisition robustness, independent OOD evaluation, defensible uncertainty and use-case acceptance thresholds. | Eligible independent data from 5F-A, preregistered protocol, error/localization analyses with uncertainty and independently reviewed acceptance results. | New model/evaluation scope and trained-artifact access approved in advance. | Tuning against the observed Cashew official test, unresolved eligibility or presenting exploratory scores as industrial accuracy. |
| **5F-C — Supervised Industrial Pilot Discovery** | Flat matte aluminium reference and human-only disposition selected. Actual part, site, responsible personnel and measured limits remain open. No validated industrial pilot or customer acquisition claimed; real Cashew development pilot remains **BLOCKED**. | Establish customer/use-case requirements, defect definitions, missed-defect costs, false-alarm tolerance, camera conditions/throughput, data/privacy permissions, human-supervised design, escalation and pilot stop criteria. | Documented use case, appropriate scientific eligibility and independent validation, signed-off permissions and supervised pilot protocol. Evidence collection is separately authorized. | **New owner decision** plus data/customer permissions; discovery alone does not approve a pilot. | Missing eligibility, unacceptable error costs, absent supervision or unclear stop/escalation rules. |
| **6A — Local Inference API Reliability** | Synthetic-only loopback API with Windows process verification, optional local diagnostics roles, scoped Demo access, read-only recovery checks, local rollback checks and an isolated capture worker available for review. The real inference API remains open. The 5C diagnostic ledger is still in memory. Windows Job Objects are **not a full security sandbox**. | Bounded inputs, request validation and authenticated local access where appropriate; resource limits, timeouts, cancellation/failures, execution accounting, replay prevention/idempotency and supervisor-failure recovery. Explicit unknown/interrupted states; no automatic retry after uncertain execution. | Failure-injection, restart/accounting and replay tests; resource-limit evidence and reviewed access design. | Scoped API and security-design approval; separate model execution permission. | Lost ledger state, uncertain prior execution or unverifiable isolation. Never silently retry an unknown outcome. |
| **6B — Industrial Integration Safety** | No industrial camera/controller actuation authorized. | Connection-loss/interruption handling, operator control/manual fallback, auditable commands/outcomes, duplicate-action prevention and separation of research predictions from operational decisions. | Approved integration specification, simulated failure/duplicate-command tests and human-supervised safety acceptance. | Separate owner and equipment-operator approval for each integration. | Unknown command outcome, absent manual fallback or autonomous rejection/machine control outside explicit scope. |
| **6C — Commercial Readiness** | Not commercially/industrially validated. Third-party redistribution rights are separate from MIT source licensing. | Security/privacy review, runtime/deployment maintenance, monitoring/drift, independent use-case validation, dataset/weight/runtime licensing and redistribution permissions, support/documentation, incident response and operational fallback. | Reviewed technical/scientific/legal evidence and final documented **GO/NO-GO** for the exact deployment/use case. | Separate commercial/deployment approval and required rights/permissions. | Missing independent performance evidence, unresolved licensing/security or inability to support safe operations. Passing software tests is insufficient. |
| **4F — Community feedback (cross-cutting)** | Two announcements recorded above; feedback on detached JSON rows addressed. Confirmed external testers remain **unverified**. | Track synthetic-demo testers, installation issues, reproducible bugs, usability/documentation feedback and GitHub issue triage using non-sensitive voluntary evidence. | Deduplicated confirmed reports and reproducible resolutions under the [feedback process](community-feedback.md). | Destination/rules review and explicit owner approval before posting or outreach. | Sensitive data, unsupported capability claims or treating stars/views as users or industrial evidence. |
| **Maintenance — Privacy, documentation and UI** | Historical public Git author email exposure remains a separate privacy matter. 5F-A0 documentation and UI modernization are integrated. Current-viewer manual accessibility checks remain open. | Preserve the accepted evidence chronology and the settled UI. Address manual accessibility or compatibility gaps only under a separately scoped decision. | Consistent source-bound guides, complete prerequisite dossier, unchanged scientific resources and no invented evidence or clearance. | Separate approval for any history/privacy action, code change, manual campaign or publication; no general UI redesign proposed. | Destructive history change, lost evidence, fabricated provenance or promotion of research status without accepted evidence. |

The historical launch-readiness checkpoint addressed the P2 first-run action and contextual
navigation warning only. Cleanup remains intentional: workspace/category changes
clear current images, results and reviews; only a completed batch and saved reviews
survive Batch Inspection ↔ Reports. The warning is not a confirmation dialog or
persistence mechanism. Later UI integration is recorded above; unresolved manual
accessibility checks retain their stated limits. Historical reports, thresholds and
nine pinned scientific resources stay intact.

See [publication record](publication.md), [contributing](../CONTRIBUTING.md)
and [licensing](licensing.md).
