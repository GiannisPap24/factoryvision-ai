# AI Dataset Manager (5K)

The local owner or a signed-in inspection supervisor can open **Reports →
Research → AI Dataset Manager**. Choose an exercise, check a delivered
version, compare sources, review aluminium evidence or prepare a private proposal for
offline review. Changing tasks clears the draft, exercise and reference
selection. Check an existing version before starting
new work. This workflow has no training, scoring, deployment or promotion step.
Saved inspection consent does not grant permission to build a dataset.
Never use a historical test image, including a crop or transformed copy.

Use **Dataset task** to search the four original tools, the separate
[AI Training Foundation](#ai-training-foundation), the
[Experiment Lab](#experiment-lab) or steps 01–10.
Each step states its scope. The numbers describe the workflow and do
not represent completed scientific checks. Switching tasks clears
session work. Use the views inside Bulk Dataset Import and a locked
practice plan to explore those records without leaving the exercise.

## AI Training Foundation

**5K.2 · Development only.** In Reports → Research choose
**AI Training Foundation** (**Προετοιμασία εκπαίδευσης AI**). The local
owner or an inspection supervisor can use four views.

1. In **Source plan**, select one of eight records. Review the intended
   task, limitation, route and listed terms. Save the English JSON for
   that source. The five 5K.1 entries retain their original dispositions.
   Their [scientific study](#scientific-eligibility-report) stays separate.
2. In **Quality rehearsal**, compare related views kept together with
   copies across splits and a damaged image. **Two inventories** and
   **Links across sources** exercise coded relationships between two
   fictional sets. One copy, a shared session and a derivative connect
   four rows in the second exercise. No actual release has been compared.
3. In **Dataset V1**, choose a label format and a pairing scenario.
   Inspect a row, its original codes and any reason for exclusion.
   [Rebuild the manifest](#generated-dataset-v1) or check CPU preprocessing.
4. In **CPU comparison**, select a generated format and inspect the
   [timing protocol](#cpu-comparison). Download a recipe or run it
   locally, then retain the JSON and its digest separately.

All four views work locally without importing files, opening websites,
reading station history or running a model.

| Additional public description | Development question | Boundary |
|---|---|---|
| [CR7-DET v1](https://zenodo.org/records/14264153) · Jiang and Wang · 4,140 cold-rolled steel images | Box detection. The authors report 11,020 YOLO annotations in seven classes. Class 5 is linear scratches. | Use only DOI 10.5281/zenodo.14264153 here. Other records with the same title may describe different formats. Keep steel separate from aluminium. |
| [Synthetic Industrial Metal Surface Defects](https://www.kaggle.com/datasets/tatheerabbas/synthetic-industrial-metal-surface-defects) · Tatheer Abbas · [version 2 metadata](https://www.kaggle.com/api/v1/datasets/view/tatheerabbas/synthetic-industrial-metal-surface-defects) | Five generated classes including scratch and normal. The author reports 15,000 grayscale images at 256 × 256, with 2,400 training and 600 validation images per class. | Preserve train and validation roles. Image classes cannot supply YOLO boxes, real-world performance or independent confirmation. |
| [Aluminium_](https://universe.roboflow.com/aluminium-defect-detection/aluminium_) · [version 1](https://universe.roboflow.com/aluminium-defect-detection/aluminium_/dataset/1) | Review only. Ten numeric classes without a verified key. | Reconcile 4,200 project images with 8,400 listed for the version. Confirm source rights and parent links before use. |

All three list [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Record creator, source, release, licence and modifications. Preserve attribution
and applicable notices when sharing. A public licence can cover a permitted
use without email. Check that the release and intended processing are covered.
For each, actual files, original-to-derived relations, acquisition or generator
groups, exposure of other decision makers, prior overlap, label review and
mask quality remain **UNVERIFIED**. This review used public text only.
No counts are pooled. Retain the original MetalParts and VisA history.

### Generated Dataset V1

The two formats use ten original 256 × 256 examples each. They exercise
data handling and contain no images or annotation files from a publisher.
Mapping version `1.0.0` preserves the source code, task and release profile.
The categories below are local review choices. Confirm the dictionary
against the actual release before considering real use.

| Profile | Example mapping | Geometry |
|---|---|---|
| CR7-DET | 5 Linear → scratch, 2 Oil Spots → impurity, 0 Inclusion, 1 Dents, 3 Pits, 4 Punching and 6 Macular → other defect | YOLO class, centre x, centre y, width and height. Convert to decimal pixel edges and back. |
| Synthetic Metal | Scratch → scratch, Normal → reported clear, Crack, Rust and Hole → other defect | Whole-image labels only. No boxes or masks. |

Use exact codes. Normalized coordinates use up to nine fractional digits.
The exercise rejects empty boxes, out-of-bounds edges, aliases, duplicate
geometry and malformed lines. A missing label cannot imply a clear image.
Mixed labels and conflicts require review. No label establishes the absence
of a scratch or a part disposition.

| Pairing scenario | Train / validation / excluded | Expected result |
|---|---|---|
| Complete pairs | 8 / 2 / 0 | Review required. The CPU check is available. |
| Missing and conflicting labels | 3 / 2 / 5 | Hold. One annotation has no matching image. Review rows 1–5. |
| One item in both sets | 7 / 1 / 2 | Hold. Rows 1 and 9 share a parent. Keep both out. |

The exercise links parents, sessions, identical pixels and visual matches
before assigning eligible rows. A held member excludes the linked group.
The manifest records pixel and label fingerprints, recipe, assignment and
issues. Exact practice pixel matches are excluded from study proposals.
Changed copies and prior exposure still require independent review.

Each build runs twice. Save the JSON and retain the digest separately
for an [offline rebuild](protocols/offline-readiness.md#training-preparation).
The optional CPU check uses only the eight generated training views.
Neither a match nor a successful run admits a dataset, trains a model,
validates a GPU or demonstrates scratch detection on aluminium.

### CPU comparison

The recipe fixes package versions, manifest identity, eight training row
IDs, batch sizes, measurement order, tensor format and stop rules.
Validation rows contribute to the manifest only.

1. Two preliminary CPU checks each create a 6 MiB tensor. Compare the
   digest to an independent NumPy conversion of the same generated cards.
   Warm up each batch size once. None of these passes enters the median.
2. Measure six rounds, using every order of 2, 4 and 8 exactly once.
   Each timing covers the same eight views including drawing, pixel checks,
   conversion to normalized float32 RGB and hashing of ordered tensor bytes.
   Compare each complete pass with the reference. The largest single
   output tensors within these passes are 1.5, 3 and 6 MiB respectively.
3. Show the median and range of six observations per size. The JSON
   preserves 18 integer nanosecond samples in recipe order. The median
   rounds down to the nearest whole nanosecond. The 60-second budget
   includes the preliminary CPU checks and warm-up. Check it at pass
   boundaries. A long operation can finish after the deadline. A mismatch,
   unavailable environment or timeout withholds all partial results.

A shorter time in one run does not identify a preferred training
configuration. The timings exclude models, optimization and GPU use.
Process memory can exceed the output tensor sizes. Verify a saved report
with the [offline comparison command](protocols/offline-readiness.md#cpu-comparison).

### Experiment Lab

Choose **AI Training Engine & Experiment Lab** in **Dataset task**.
The three exercises use generated inputs or synthetic processes on the
local station. They require no dataset access. None can load a model,
update weights, authorize training or enter a result in the Model Catalog.

**Shape search** measures the fit of centred rectangles. The generator
creates 60 examples and a second orientation of each. Every fifth pair
goes to validation before search. This leaves 96 development views and
24 validation views, including 16 long marks and 8 compact marks.

1. Select one strategy or compare all three. Each uses scales of 32, 64,
   128, 256 and 512 px. Standard height-to-width ratios are ½, 1 and 2.
   Elongated ratios are ⅛, 1 and 8. The extended pool combines both
   and adds 1/16 and 16. The JSON records the rounded dimensions.
2. Select a limit of 5, 10 or 15 shapes. At each step the search adds the
   shape with the largest total gain in best intersection over union
   (IoU) across the development views. Each IoU rounds down to millionths.
   Pool order breaks ties. Search stops at the limit or at zero gain.
3. Use **Advance one step** to inspect the development trace. Changing
   settings or experiment type discards unfinished progress. **Run synthetic
   experiment** rebuilds and checks any saved steps, completes the search
   and scores the frozen selection. No validation scores or downloads
   appear during a paused search.
4. Compare matches at IoU ≥ 0.50, mean IoU and the number of shapes used.
   Inspect a validation example to compare both outlines at the same scale.
   Centring removes location error. Even 24 matches say nothing about
   finding or recognising a defect in a photograph. These views are reusable
   development examples and cannot serve as independent evidence.

**Session versions** keeps one digest per completed strategy selection
and limit, up to 12. Reopening a version rebuilds it and checks the
digest. Switching dataset tasks or signing out clears this history.

**CPU batch rehearsal** exercises the [generated V1 manifest](#generated-dataset-v1).
Choose a label format, then **Rehearse three epochs**. The preflight checks
the pinned CPU environment and generated baseline. Each epoch orders all
eight training IDs by the SHA-256 of compact JSON `[42,epoch,id]`, starting
at epoch 1. Sizes 2, 4 and 8 must each reproduce the same ordered float32
RGB bytes as an independent NumPy conversion for that epoch. Validation
images never enter batches. The 60-second limit is checked at pass
boundaries. Failure withholds the entire result.

Use **Images per batch** to inspect group boundaries. Changing the label
format or leaving the batch view clears its result. Save the English JSON
and keep the displayed report digest separately for [offline replay](protocols/offline-readiness.md#experiment-lab).
The CPU report documents input consistency only. For timing use the
separate [CPU comparison](#cpu-comparison).

**Windows stop checks** tests whether the station can limit and stop
short synthetic processes. Opening the panel only shows the plan.
Choose **Run Windows stop checks** to compare the same memory request
under two limits, stop two waiting processes by timeout and automatic
cancellation, then confirm that a fresh process completes. The table
shows elapsed time including cleanup. The draft study uses different
limits and still needs its own resource review.

Save the JSON and its displayed digest separately for an
[offline record check](protocols/offline-readiness.md#windows-stop-checks).
Language and theme changes preserve the result. A new attempt, a change
of exercise or task, or signing out clears it. If the application cannot
confirm cleanup, ask the station administrator to check the processes
before restarting the app.

### Experiment review

Open **Experiment review** in the [Experiment Lab](#experiment-lab).
It rebuilds completed **Shape search** versions from this session.
An unfinished search, a CPU input check and a Windows stop check are
ineligible for a geometry comparison.

1. Use existing results or choose **Run all nine settings**. The latter
   adds a three-strategy report for each limit (5, 10 and 15). All prior
   reports must still reproduce. **Completed shape settings** shows each
   strategy and limit once, including when both a single and a grouped
   search cover it. The source list preserves first completion order.
   Repeating a search verifies the same version.
2. Select **Compare two settings**. Each pair changes either the strategy
   or the limit. The full set gives nine comparisons of each kind.
   Within a limit the order is Standard, Elongated, Extended. Within a
   strategy the smaller limit comes first. The arrow points from the
   reference to the second setting. There is no automatic winner.
3. Check all 24 validation views and the two families separately. A gain
   crosses from below 0.50 IoU to at least 0.50. A loss goes the other way.
   The first two strategies at limit 5 give 10 and 16 matches. Eight views
   gain a match and two lose one. Their net change of six hides that tradeoff.
4. The difference in mean IoU subtracts the first floored mean from the
   second. To test sensitivity, keep the selected shapes fixed, omit one
   complete validation pair at a time and inspect the minimum and maximum
   of the 12 differences. These bounds describe only the generated examples.
5. **IoU calculations** counts 96 times the candidate pool size for search
   plus 24 times the shapes actually selected for validation. A search can
   stop early. This count excludes verification and other operations.
   Timing, memory, detector accuracy and generalisation remain unmeasured.

**Save review (JSON)** saves the reproducible record. **Save summary
(Markdown)** gives an English table for reading. Both include the whole
review regardless of the visible pair. Keep the JSON and its displayed
digest separately before leaving the task or signing out. Use an empty
session to reopen it. If needed, save current work before selecting
**Clear session versions**. Open **Reopen a saved review**, supply the
JSON and digest, then choose **Verify and reopen**. The app rebuilds all
sources and comparisons before restoring any versions. A mismatch leaves
the session empty. See [offline verification](protocols/offline-readiness.md#experiment-review).

### Controlled receipt

The application's [offline commands](protocols/offline-readiness.md#training-preparation)
cannot download datasets. The separate source tool
`scripts/acquire_training.py` is for the station custodian **after explicit
access approval** for a named source, version, purpose, storage, retention
and disposal plan. The source argument records intent. It cannot authenticate
the operator or establish legal authority. No transfer runs on startup.

Both routes require `--retain-days` followed by the agreed whole number
of days from 1 through 30. This is a local tool limit. Confirm any shorter
site limit before use. The v2 receipt includes this duration and a UTC
receipt time. Keep the printed `receipt_sha256` separately. It covers the
canonical receipt object with the same JSON rules as Dataset V1. Changing
the duration changes the digest. A local digest alone cannot authenticate
the issuer. Older receipts without a bound duration do not qualify.

- **CR7-DET.** The explicit `--approved-source cr7-det --download` mode uses
  the single HTTPS content endpoint from the [release record](https://zenodo.org/records/14264153/export/json).
  Require a direct 200 response, identity encoding and exactly 53,049,441
  bytes. Compare the published MD5 as a transfer check only. Save the SHA-256
  separately and check it against an independently held value. Use
  `--expected-sha256` when available. MD5, size and a local digest cannot
  prove origin or authenticity.
- **Synthetic Metal v2.** Obtain the approved archive separately through
  the publisher. Use `--approved-source synthetic-metal --stdin` with
  `--expected-bytes` and `--expected-sha256` from a separate trusted
  record for that exact archive. Supply binary bytes via standard input,
  never a text pipeline. Use 64 lowercase hexadecimal characters. The
  tool has no Kaggle credentials or arbitrary URL option. The catalogue's
  reported dataset size is not a trusted compressed byte count.
- Output is a new private, ignored `data/quarantine/5k2-…` directory under
  this checkout. Keep it outside shared or synced storage. Maximum transfer
  is 512 MiB. A completed transfer leaves opaque `archive.bin` and a final
  `receipt.json` with the source plan. Preserve a separate receipt copy.
  Never extract automatically. A stopped transfer may leave partial files.
  Isolate incomplete directories and follow the approved retention policy.
  Even a complete receipt grants no access to image contents or training.
  The custodian tracks expiry, isolates incomplete transfers and handles
  approved disposal. FactoryVision never schedules deletion.

### Coded inventory

Use only after an authorized custodian has prepared and reconciled a coded
inventory outside the app. It is not created by opening the archive here.
The inventory check validates declarations. It cannot prove they were
measured from the archive. Keep source records private.

- UTF-8 JSON, at most 8 MiB and 20,000 rows. Use exactly `schema`
  (`fv-training-inventory-v1`), `source`, `release` (copy the exact
  `record.release` from the plan), `sha256` (archive digest from the receipt)
  and `rows`. No paths, filenames, URLs, free text, test records or images.
- Each row has exactly `id`, `role`, `parent`, `session`, `similarity`,
  `pixels`, `width`, `height` and `luma_span`. Use a unique positive
  integer row ID. Codes and dimensions are positive integers below one
  billion. Preserve the roles `train`, `validation` or `unassigned`.
  Preserve common original and acquisition groups across derivatives.
  For generated images use the generator parent and batch. Missing parent
  or session is null. A positive similarity code groups suspected copies
  and crops, zero records no match after review, null means unchecked.
- `pixels` is the lowercase SHA-256 of the ASCII prefix
  `RGB:<width>:<height>:` followed by row-major decoded RGB bytes.
  `luma_span` is maximum minus minimum 8-bit grayscale value (0–255).
  Zero flags a flat frame. The existing 64 pixel minimum side, 4,096
  maximum side and 2.5 MP limit apply. This is a basic technical screen,
  without a physical visibility, focus or acceptable lighting claim.
- The check joins parent, session, repeated pixels and declared visual
  groups transitively before checking roles. Overlapping findings may
  count the same view. Missing evidence, duplicate or related copies,
  mixed roles, size issues or an inconsistent published count produce
  `HOLD`. Otherwise the result remains `REVIEW_REQUIRED`. Reconcile
  provenance across releases separately. A clean screen proves neither
  independence nor label quality. Never convert development validation
  into calibration or an independent test.

### Receipt and label reconciliation

Use the [custody and overlap commands](protocols/offline-readiness.md#custody-and-overlap)
only for separately authorized records. Prepare an object containing
`receipt` alone or all three fields below. The entire input uses strict
UTF-8 JSON, at most 8 MiB. Duplicate fields and floating JSON numbers fail.

| Field | Required contents |
|---|---|
| `receipt` | Exact v2 receipt object, including its plan, release and duration. Compare the archive digest to an independent record and the receipt digest to a separately retained copy. |
| `inventory` | One [coded inventory](#coded-inventory) matching the receipt and source. A positive similarity code without peers is unresolved. |
| `annotations` | Up to 20,000 objects containing only `id` and `label`. Use the integer row ID and a string in the [matching format](#generated-dataset-v1). Separate YOLO boxes with a newline. At most 32,768 characters per string and 30,000 lines in total. |

Review begins only within the recorded window. At the exact UTC deadline
the receipt is expired. A clock earlier than receipt requires investigation.
A repeated label ID fails the check. An unmatched annotation, a missing
or ambiguous label, a linked exclusion or a known practice pixel match
holds the review. Compare retained counts against 11,020 boxes across
seven classes for the steel profile or 2,400 training and 600 validation
images per class for the synthetic profile. Keep the aggregate review digest
with the receipt. Counts cannot verify what an archive actually contains.

### Cross-source overlap

The separate comparison accepts two receipt and inventory pairs without
annotations. Both receipts must match and be in date before reviewing rows.
Source-local IDs stay separate. Equal decoded pixel digests and explicitly
declared relationships connect groups across sources. A shared session,
parent, repeated pixel identity or similarity group within either source
can extend a connection. Count all affected views, including indirect ones.

Missing relationship review, a local hold, a known practice match or
any cross-source group puts the comparison on hold. No automatic visual
search takes place. Even a clean result requires review of crops, external
development use, historical tests and exposure of decision makers. No
output authorizes pooling, independent evaluation or model use.

## Dataset Source Registry

In **Reports → Research → AI Dataset Manager**, select **Dataset Source
Registry**. It compares five public descriptions reviewed on 2027-01-02.
Every source is **NOT CLEARED**. The app reads a local catalogue. It
does not fetch data or follow the references.

1. Choose **Primary source**, then a different provider in **Compare with**.
   Read the image count separately from the reported plate count. Unknown
   values stay unknown. The two sources may use different units and labels.
2. Expand **Sources** within a card for the reference codes and addresses.
   With Fraunhofer on either side, use **Open check** to inspect each
   of its 13 outstanding requirements. Each entry separates the public
   evidence from the missing record and names the responsible role.
3. **Download source review (JSON)** saves the one or two selected records
   in English with all their citations and unresolved checks. Use the
   [offline command](protocols/offline-readiness.md#dataset-source-registry)
   for the full registry. Neither export contains images or authorizes use.

| Public record | What helps with scratch review | Why it remains separate |
|---|---|---|
| [Fraunhofer ITWM](https://fordatis.fraunhofer.de/handle/fordatis/412?locale=en&mode=full) | The paper counts 18 plates. The mask key includes scratches. | The README says steel. Resolve [the material conflict and 13 gaps](reproduction.md#fraunhofer-aluminum-plates-dual-dataset) before access. |
| [Chukyo](https://isl.sist.chukyo-u.ac.jp/archives/texture-with-text_en/) | 324 scratch images among 1,296 aluminium images. | The number of independent plates and the use terms remain unknown. See the [Chukyo checklist](#aluminium-evidence-register). |
| [ScratchV2 paper](https://www.mdpi.com/1424-8220/26/24/7996) and [repository README](https://github.com/Mileyxu/LDG-CSAFNet/blob/c6582c05e885d9db95196fa7571dda5c973a7812/README.md) | 370 images of reflective aluminium, with induced scratches and manual masks. | Reported plate assignments lack traceable IDs. Verify the archive and terms. Keep induced marks separate. |
| [KolektorSDD2](https://www.vicos.si/resources/kolektorsdd2/) | 3,335 production images with mixed defect types. | Scratch counts and material fit remain unknown. The publisher lists CC BY-NC-SA 4.0. |
| [Nattee project](https://universe.roboflow.com/nattee/aluminium-defect) and [v22 listing](https://universe.roboflow.com/nattee/aluminium-defect/dataset/22) | The project lists 1,235 images. | A single generic defect class cannot supply scratch positives or negatives. Check lineage and version-specific rights. |

A licence shown on a page is a publisher declaration. Check the exact
release, rights, exposure, physical groups and independent labels for each
use. Do not combine counts or convert the registry into a study manifest.

## Bulk Dataset Import

**5K.1.2 · Generated files only.** In **Reports → Research → AI Dataset
Manager**, choose **Bulk Dataset Import**. The station owner or a signed-in
inspection supervisor can rehearse a multi-file import. Each recognized
file carries an example ID, a fictional source, a parent object and a view.
The two views of one parent count as a single object. These examples have
no study labels, split assignments or scientific standing. The public
sources in the registry remain unavailable.

### Check the whole batch

1. Select **First six files**. Expect two sources and four distinct
   parents. Expand **Preview a recognized image** to inspect a row.
2. Select **Batch with errors**. Rows 2 and 3 have identical pixels with
   different compression. Rows 4–6 demonstrate empty data, an unknown
   source image and a frame below the minimum size. The valid first row
   cannot be imported on its own from this batch.
3. Return to **First six files** and choose **Import into practice session**.
   The app checks the bytes again, then adds all six metadata records together.
   A failed check leaves the previous session records unchanged.
4. Choose **Check another batch**. Repeating the first set blocks import.
   Select **Next six files** to reach twelve files across eight parents.
   **Reset import practice**, leaving the task or signing out clears
   the rehearsal. It produces no stored dataset, version or study receipt.

### Select generated files

Choose **Select generated files** and use **Download 12 generated images
(ZIP)** to get the examples produced by this installation. Extract the
archive locally. Enter the **Expected file count** before choosing the
unchanged JPG and PNG files together. For example, choose `FV-01.png`
and `FV-02.jpg` to see two views of parent 1001. Changing the count
starts a new selection. Keep downloads outside the repository.

- Compare the expected count and row IDs with your intended selection.
  The picker can filter unsupported or oversized files before the app
  receives them. A count mismatch prevents import. If the picker displays
  a rejection, correct the selection before proceeding.
- The uploader shows filenames. Use only these generated samples and neutral
  filenames. The app maps exact bytes to the built-in examples before
  decoding. Unknown files, renamed foreign images and uploaded archives
  cannot supply provenance. No uploaded archive is unpacked.
- The selection accepts 1–12 files with at most 8 MiB each, 32 MiB in total
  before and after PNG normalization, 64–4096 pixels per side and at most
  2.5 MP. Count and total limits apply to the entire selection. The 240-row
  cumulative guard remains in effect. This exercise provides only 12 unique
  files. Transport can consume memory before these application checks.
- Every recognized row goes through the protected-input checks. Identical
  decoded pixels block all copies within the batch or a repeat from a
  previous batch. These checks do not determine near-duplicate status or
  independence. Parent identity is part of the fixed exercise.
- After import, only the example identifiers, dimensions and pixel
  fingerprints remain in the exercise record. The separate proposal
  builder excludes the example pixels, including lossless copies.
  Altered images still require provenance checks. Never use practice
  material in a real proposal.

## Label Harmonization

**5K.1.3 · Mapping 1.0.0 · Fictional labels only.** Open **Reports →
Research → AI Dataset Manager → Label Harmonization** for all twelve
views. Alternatively, after a successful [bulk rehearsal](#bulk-dataset-import),
turn on **Review imported labels** within that task. It uses only the
confirmed views in import order. Switching tasks clears the bulk exercise.

The original annotations are fictional records linked by example ID.
The mapping reads no images. The drawn patterns have no ground truth.
The two views of a parent keep separate annotations. The labels do not
establish a decision for a parent, a negative scratch reference or a
severity level. Real collection access and 5F-B remain blocked.

### Read the mapping

1. Compare FV-01 and FV-04. The same code `SC` means a scratch in
   source 101 / A1 and surface contamination in source 102 / B1.
   FV-05 uses a different code for a scratch. The source, dictionary
   revision, original code and exact wording must match.
2. Select **Only views needing review**. In the full exercise eight
   views from six parents remain. **Inspect label mapping** shows each
   term and the reason for review. In FV-08 a clear claim conflicts
   with a scratch. FV-12 keeps the scratch alongside an ambiguous mark.
   Neither row can be resolved by silently dropping one of the labels.
3. Filter **Label source** to 102. The review queue now contains FV-06,
   FV-10, FV-11 and FV-12. Clearing the review filter restores all six
   views from that source. Changing language keeps the original wording.
4. **Download label mapping (JSON)** exports the current filtered rows
   and their counts. An empty filter has no download. The schema
   `fv-label-harmonization-v1` records the rule version separately from
   each source revision. It contains no images, filenames, pixel hashes,
   study admission or proposal receipts.

| Source and dictionary | Original code and text | Common term | Family |
|---|---|---|---|
| 101 / A1 | SC · Surface scratch | scratch | Scratch |
| 101 / A1 | DT · Dent | dent | Other defect |
| 101 / A1 | WS · Water stain | water_stain | Surface impurity |
| 101 / A1 | OK · No visible defect | reported_clear | Reported clear, requires review |
| 102 / B1 | SC · Surface contamination | contamination | Surface impurity |
| 102 / B1 | LN · Scratch line | scratch | Scratch |
| 102 / B1 | D1 · Impact dent | dent | Other defect |
| 102 / B1 | B2 · Raised bump | bump | Other defect |
| 102 / B1 | DF · Defect | Unmapped | Ambiguous |
| 102 / B1 | MK · Possible mark | Unmapped | Ambiguous |

Counts refer to **views**. Two or more distinct recognized findings
give one mixed view. A contradictory, missing, repeated, ambiguous or
unrecognized label puts the view in the unknown category. The individual
codes, descriptions, order and any recognized terms survive. A clear
claim always needs review. A direct match checks vocabulary only.

The full example contains two scratch-only views, one other defect,
one surface impurity, two mixed views, five unknown views and one clear
claim. Five views explicitly mention a scratch, including mixed or
unresolved cases. For every view, `scratch_negative` and `part_decision`
remain null. `not_established` cannot be used as evidence of absence.
Keep the source sheet intact and version any change to the mapping rules.

## Duplicate and Leakage Detection

**5K.1.4 · Rules 1.0.0 · Synthetic exercise only.** Open **Reports →
Research → AI Dataset Manager → Duplicate and Leakage Detection**.
The gallery compares 12 generated views and four extra examples from
fictional sources 101 and 102. For a smaller exercise, turn on **Check
imported views for leakage** after a confirmed [bulk import](#bulk-dataset-import).
This rebuilds only the selected catalogue views in session order. It does
not add gallery examples, reread uploads or change the import ledger.
The bulk picker still blocks duplicate pixels before confirmation.

### Review the evidence

Use **Compare linked views** to inspect both images, local parent codes,
faces, common part records, capture sequences and frames. Different
source codes or distinct file hashes cannot establish independence.

| Pair | What to check | Why keep them together |
|---|---|---|
| FV-03 and CP-03 | Different PNG compression | Equal dimensions and all decoded RGB channels identical. |
| FV-05 and CR-05 | 192 × 112 rectangle at (51, 40) from the top left | All crop rows match exactly. FV-04 stays with both through the capture link. |
| FV-07 and LT-07 | Small change in illumination | Maximum absolute channel difference is 7 out of 255. Keep this candidate with FV-08 pending review. |
| FV-04 and FV-05, FV-10 and FV-11 | Two recorded sequences | Consecutive frames of each part share a capture. |
| FV-01 and FV-02, FV-07 and FV-08 | Different faces | Common part records link both faces even when the pixels differ. |
| FV-10 or FV-11 and RV-10 | Local parents 1007 and 2004 across sources | The fictional provenance sheet explicitly links both faces to common part 1007. |

For equal sizes, a nonzero difference of at most 10 in **every** RGB
channel at the same coordinates flags a possible match. This limit is
for this exercise alone. A crop must match at its original scale and
orientation. The checks can miss rotated, resized, shifted or lossy
copies. Similarity needs review and cannot prove a common origin.
Part and capture keys are shared across this fictional catalogue.
Local parent codes are scoped to a source. The three pixel examples
have separate provisional keys so their links rely on the image checks.

### Compare simulated layouts

1. Inspect the default view-by-view rotation through development,
   calibration and independent evaluation candidate buckets. The full
   gallery checks 120 pairs. Nine links include five across sources.
   Five of eight groups cross splits, so this layout is blocked.
2. Select **Keep linked views together**. All direct and indirect
   links stay in one group, including unresolved pixel similarities.
   The rotation now uses groups. Expand **All groups and simulated
   splits** to check all eight groups including the three single views.
   No group crosses splits in this example.
3. **Download leakage report (JSON)** saves the entire active exercise
   and layout, regardless of the pair on screen. Schema
   `fv-leakage-review-v1` includes the rules version, view metadata,
   pair evidence, group membership and conflicts. The report omits
   images, filenames and hashes. The study builder excludes the exact
   decoded pixels of these generated examples, including the crop.

No action assigns real splits, removes files, accepts a label or clears
a source. No detected crossing is limited to the selected records and
known links. Independent evidence on acquisition, lots, prior use,
rights and review remains necessary. The separate proposal checks
continue to apply. 5F-B stays blocked.

## Image Quality and Resolution Management

**5K.1.5 · Synthetic exercise only.** In **Reports → Research → AI
Dataset Manager**, choose **Image Quality and Resolution Management**.
The [source assessment](reproduction.md#fraunhofer-aluminum-plates-dual-dataset)
raised a resolution question. This exercise uses only the reported frame
dimensions. R1 is a locally drawn plate, with one broad diagonal and a
horizontal line one pixel high. It contains no collection images or
annotations. All views have the same source, part, face and capture.

| View strategy | Dimensions in pixels | What to check |
|---|---|---|
| Original frame | 2448 × 2050 | 5,018,400 pixels exceed the 2,500,000-pixel proposal limit. The reduced overview is for display only. |
| Half resolution | 1224 × 1025 | Each output pixel covers 2 × 2 source pixels. The full surface remains covered. The thin line loses contrast and disappears from the mask. |
| Native tiles | Four views of 1256 × 1057 | Neighbours overlap by 64 pixels. Reassembly preserves both marks and covers all original pixels without resizing. |

### Try the controls

1. Start with all four **Native tiles**. Each source pixel is counted
   once, including 283,776 pixels seen by multiple tiles. The four views
   remain one observation of one part. The fine line retains all 336 mask
   pixels. Its luma contrast is 117 on the 0–255 scale.
2. Uncheck **R1-4 · Bottom right** under **Included tiles**. The report
   shows 1,183,656 uncovered source pixels. The line lies outside the
   selected area. Its contrast is unavailable, never recorded as zero.
   Clear all tiles to remove the readings and download.
3. Restore all tiles and enable **Simulate a one-pixel mask shift**.
   Each mask moves one pixel right within its tile with no wraparound.
   A mismatch flags the view even when dimensions and coverage match.
   Disable the offset before comparing resampling.
4. Choose **Half resolution**. RGB uses box averaging. The categorical
   mask uses nearest neighbour. The sample grid is correct but skips the
   one-pixel line, whose RGB contrast falls to 58. The lower panel of
   the detail shows the corresponding mask. Enlargement is for display.

### Read the evidence

Pixel bounds start at the upper left and exclude the right and bottom
edges. For each axis, multiply an output edge coordinate by the reported
source pixels per pixel and add the source origin. There is no physical
calibration. Do not infer millimetres. Each view is measured at its
actual raster dimensions. Brightness is mean luma. Edge RMS is affected
by texture, noise and resolution. The fine-line contrast is the absolute
difference in mean luma between the generated line and the background
four source rows above it.

Alignment compares mask labels with the expected source samples and
checks agreement in overlaps. Back-projection counts retained, missed
and extra labelled source pixels separately for each mark. Pixels outside
the selection are reported separately from losses inside it. A correct
transform alone cannot establish that a small mark survived.

**Download resolution report (JSON)** exports the current selection
under schema `fv-resolution-review-v1`. The report records numeric
readings, source geometry, rules, transforms, diagnostic offset and flags.
No image, raster mask, private path or proposal is exported. Exact RGB
derivatives and displayed insets are excluded from study proposals.
No upload, model execution, new split or study admission is available.
This exercise does not change the [proposal limits](#before-opening-a-file)
or establish performance on real scratch images.

## Dataset Balancing

**5K.1.6 · Rules 1.0.0 · Fictional metadata only.** Open **Reports →
Research → AI Dataset Manager → Dataset Balancing**. Compare proposed
sampling probabilities for a fixed development exercise. The source
dictionaries come from [Label Harmonization](#label-harmonization).
The plate records, surface finishes, defect origins and reference roles
are invented for this exercise. They do not describe the five registered
collections. No images are opened, sampled or copied.

### Compare the distributions

1. Choose **Balance by** to focus on defect type, source, finish or
   defect origin. The first bar shows the share of distinct development
   plates. The second shows their combined proposed probability.
   The counts beside the bars distinguish plates from views.
2. Compare **Moderate adjustment** and **Equal category shares**.
   For a category containing `n` eligible plates, the per-plate score
   is `1 / sqrt(n)` or `1 / n`, respectively. Divide each score by the
   sum of **all eligible plate scores**. Relative weight is that
   probability times the number of eligible plates. A value of 1×
   means the same probability as uniform plate sampling.
3. Turn on **Add four repeat views of P01**. Its view count goes from
   three to seven. Its probability is divided among those views.
   No other plate loses weight and the plate count remains twelve.
4. Open **Effect on other distributions**. Changing one factor can
   shift the others. These are projections of the same weights, not
   simultaneous targets. Check **Weights by plate** and **Excluded
   groups and review reasons** before reading the proposal.

| Development factor | Plate counts in the exercise |
|---|---|
| Defect type | 8 scratches, 3 dents, 1 water stain |
| Source | 9 from 101, 3 from 102 |
| Finish | 8 matte, 3 brushed, 1 polished |
| Defect origin | 9 production, 2 induced, 1 rendered |

A category with one or two eligible plates is flagged as rare here.
This is a display convention for the exercise. One rendered water stain
represents 8.33% of the plates, 17.98% under moderate defect weighting
and 33.33% with equal category shares. Such a large share on a single
plate warrants review. It adds no new evidence. A water stain remains a
separate impurity and cannot establish scratch absence.

### Check what stays out

The exercise links views by common plate and capture before computing
weights. A link across roles stops the calculation, even when a label
needs review. Unresolved labels, multiple findings on a plate, missing
or inconsistent metadata and groups linking different plates stay out.
P13 has an ambiguous defect, P14 a claim of no visible defect and P15
an unknown finish. Their four views receive no probabilities.

Calibration keeps three plates and four views. Evaluation keeps four
plates and seven views, with one scratch and three dents at plate level.
Neither reference contributes to the development counts or receives
weights. No test prevalence, allocation, eligibility or label changes.
The [source and independence checks](roadmap.md#5k1-multi-source-dataset-engine)
remain open.

After a [bulk exercise](#bulk-dataset-import), **Check imported plate
counts** shows just the confirmed views and reasons for holding each
group. The imported examples have no development designation, finish
or origin. They receive no weight, even for an unambiguous label.
Switching tasks clears the exercise.

**Download balance report (JSON)** exports a snapshot under schema
`fv-dataset-balance-v1`. The standalone exercise includes its settings,
development weights, unrounded probabilities, all four distributions,
held groups and original reference counts. The import review exports
only unassigned practice metadata and counts. Neither file grants
permission to assign splits, train a model or run evaluation.

## Practice group allocation

**5K.1.7 · Rules 1.0.0 · Fictional metadata only.** Open **Reports →
Research → AI Dataset Manager → Development, Calibration & Independent
Evaluation**. This standalone exercise has 17 views of 11 plates from
two fictional sources. It neither consumes the weights in [Dataset
Balancing](#dataset-balancing) nor changes any source or proposal.

### Repair the draft

1. Read the proposed counts. They include conflicting choices until you
   correct them. A group name is its first view ID. Expand **View links
   and review evidence**. V01 and V02 share a plate. V02 and V03 share
   a capture across sources. V03 and V04 share another plate. All four
   must move together because [links are transitive](#duplicate-and-leakage-detection).
2. Set V01–V04 to **Development**. V01 has prior development exposure,
   which rules out the other two roles for the entire group. V05 and V06
   stay in a previously reserved, unused calibration group.
3. Set V09 to **Calibration**. One review is insufficient for independent
   evaluation. V10 has two agreeing reviews but no verified independence
   between reviewers. Like V09 it can go to development or calibration.
   Calibration and evaluation require documented absence of prior exposure.
   The evaluation candidate also needs two agreeing independent reviews on
   every view. Moving both V07–V08 and V11–V12 away from evaluation blocks
   the lock even if each individual choice is permitted.
4. **Load a valid example** restores the following editable plan. It does
   not lock anything. Each of the three active roles must be represented.

| Practice role | Groups | Plates | Views | Members |
|---|---:|---:|---:|---|
| Development | 2 | 3 | 5 | V01–V04 and V10 |
| Calibration | 2 | 2 | 3 | V05–V06 and V09 |
| Independent evaluation candidate | 2 | 2 | 4 | V07–V08 and V11–V12 |
| Excluded | 3 | 4 | 5 | V13–V14, V15–V16 and V17 |

Unknown exposure on V13 excludes its whole capture group. V15 represents
an observed historical test, so its derivative V16 is excluded too. V17
has unresolved evidence. No historical test or actual collection is read.
In [Bulk Dataset Import](#bulk-dataset-import), **Check split eligibility**
shows only confirmed practice views. Missing capture history, prior
exposure evidence and review records leave every group unassigned.

### Lock the exercise

Review **Reserved and excluded groups** before choosing **Lock practice
plan**. Only 20 of the 243 possible assignments pass. The lock binds
all views, links, exposure and review records, decisions, counts and
rules to the chosen plan. The app rebuilds these before showing a receipt.
Changed evidence invalidates the lock. **Start a new allocation exercise**
discards it. Leaving the task or signing out also clears it.

**Download locked practice plan (JSON)** exports a practice receipt.
The `plan` object uses schema `fv-practice-allocation-v1`. Its
`plan_sha256` is calculated over that object with sorted keys, compact
JSON separators and ASCII escapes. It allows comparison of the contents.
It supplies no signature, persistent custody or evidence of independence.
There is no image, upload, training, calibration or evaluation step.
An actual study still needs [separate clearance](reproduction.md#dataset-eligibility-dossier)
and predeclared assignments under independent control before any use.

## Dataset Analytics Dashboard

**5K.1.8 · Practice data only.** Open **Reports → Research → AI Dataset
Manager → Dataset Analytics Dashboard** for the fixed, valid example from
the [group exercise](#practice-group-allocation). This is a separate
fictional ledger. It does not combine the counts of the five public
collections, add the weighting exercise or read any image.

### Choose the population

- **Dataset Analytics Dashboard** uses the 17 example views. A separate
  fictional log supplies session, lot and source labels. Labels use the
  [5K.1.3 mapping rules](#label-harmonization). The log is matched on
  view ID, source and physical plate. The example creates no session lock.
- **Show locked plan analytics** inside the group exercise follows your
  current assignments, including any permitted changes. The app verifies
  the lock again. Filters affect only the dashboard. The **Full locked
  plan** and its receipt remain unchanged. Switching tasks clears the lock.
- **Show import analytics** inside [Bulk Dataset Import](#bulk-dataset-import)
  uses just the confirmed practice views and their original label sheet.
  Sessions, lots, historical test membership and variant counts are
  unavailable. They export as `null`. These views stay unassigned.
  With the first six examples expect four parents and two labels requiring
  review. **Views needing review** selects FV-03 and FV-06.

### Reconcile the example

| Selection | Views | Distinct plates | Sessions | Lots | Unresolved groups | Synthetic variants |
|---|---:|---:|---:|---:|---:|---:|
| Source 101 | 8 | 6 | 5 | 5 | 1 | 1 |
| Source 102 | 9 | 7 | 6 | 4 | 2 | 0 |
| Both sources | 17 | 11 | 7 | 5 | 2 | 1 |

Plates 7 and 10 appear in both sources. Their 13 source entries
represent 11 distinct plates. Groups, sessions and lots can also appear
in multiple sources. Recount each identifier once within the selection.
Session and lot codes provide context only. They are separate from
the capture links used in the exercise and do not establish independence.

V13–V14 form one unresolved group because prior exposure is unknown.
V17 needs label review. These are two groups with three views. The
historical pair V15–V16 stays excluded separately. V16 is the sole
simulated derivative. It inherits the plate, session and lot of V15.
All records are fictional, including the 16 designated original views.

### Filter and inspect

Combine **Source**, **Role**, **View selection**, **Capture session**,
**Lot** and **Finding type**. Import mode omits unavailable dimensions.
Every filter narrows the same population. Bar percentages divide the
number of views by the selected view total. A scratch label describes
a view. It is neither a unique defective part count nor a negative label
for any other view.

1. Select **Synthetic variants** and open **Inspect selected records**.
   Only V16 remains visible. The partial group warning and historical
   exclusion still refer to the full group V15. Filtering cannot change
   any assignment or remove a restriction.
2. Select **Reset analytics filters**, then source 102 and **Calibration**
   in the fixed example. No rows match. The charts and analytics download
   disappear. Reset again to return to all 17 views.
3. **Download filtered analytics (JSON)** exports metadata for the current
   selection under `fv-practice-analytics-v1`. It includes scope, filters,
   total ledger size, distinct counts, shared plate IDs, partial group IDs,
   selected rows and review flags. Parent and group IDs can refer to rows
   outside the selection. Only a locked exercise includes an allocation
   digest. It covers the original allocation, excluding the supplemental
   log and dashboard filters. This report grants no study permission.

## Dataset Versioning and Reproducibility

**5K.1.9 · Local implementation, tested with generated records only.**
Open **Reports → Research → AI Dataset Manager → Dataset Versioning &
Reproducibility**. Start with **Try an example**. Two generated views
become six in the second version. Change a single record to check each
of seven failure cases. The exercise issues no files or study receipts.

### Record new provenance

Use this once for a newly approved version with the custodian present
or with their documented approval. Keep the existing proposal format.
For an older delivery without independent provenance use
[Review a version](#check-a-delivered-version) and resolve missing
records with the custodian. Never create a replacement receipt to
pass recovery.

1. Supply the study code and the separately held **current and parent
   version receipts** for the latest cumulative manifest. Leave the parent
   blank only for the first version. Confirm permission and retention
   before selecting the private JSON. Keep the original ZIPs separately
   while permitted.
2. From version 2 onward also enter the **parent provenance SHA-256**.
   This is the digest of the previous provenance JSON. The app rebuilds
   that record from the earlier rows and checks it before extending it.
3. Check current rights against the custodian's records. Enter the rights
   code and one line per source in the selected history. Each line contains
   four positive integer codes (1–999999999) separated by single spaces.
   Order the fields as shown below. Line order does not affect the result.

| Example | Record to verify separately |
|---|---|
| 10 | Source and acquisition log for a single collection release |
| 1 | Exact upstream edition, archive identity and revision |
| 4 | Transform specification, including any upstream processing, parameters and software versions |
| 7 | Label dictionary, original classes, mapping rules, exceptions and adjudication procedure |

For these fictional codes enter `10 1 4 7`. Keep the referenced records
immutable. Assign a new source code for a different release or processing
history. Include explicit identity rules when no transform or relabelling
was applied. Stop if evidence is missing. Numeric references cannot detect
a document silently edited under the same code.

4. Confirm the checks and approval. Store **Download provenance record
   (JSON)** privately. Have the custodian keep its complete **Provenance
   SHA-256** independently of the files. Each version has its own digest.
   The record includes source codes, the normalization and annotation
   formats, ordered revision counts, rights, dates, version links and the
   manifest digest. It omits images, thumbnails, labels and approver aliases.

### Reproduce a version

1. Begin with the latest approved cumulative JSON and its two version
   receipts as above. Choose the revision to recover. Enter the separate
   **target provenance SHA-256** and, after revision 1, the **parent
   provenance SHA-256** for the selected revision. Use all 64 lowercase
   hexadecimal characters. Obtain them independently of the uploaded file.
2. Recheck the current rights and enter the source records through the
   selected revision. The app checks the complete history, reconstructs
   each selected revision from its ordered rows, original dates and
   attribution, and compares canonical bytes and provenance digests.
   A rights change anywhere, an expired revision, a broken link, a missing
   receipt or a changed record blocks recovery. Correct the evidence with
   the custodian before retrying.
3. A match permits downloading the exact selected manifest and its
   provenance record. **The manifest contains recoverable thumbnails.**
   Respect the earliest deadline for the entire supplied history, even
   when a recovered older file shows a later date. Delete all controlled
   copies by that deadline at 00:00 UTC. The station rechecks access and
   expiry at download time. It cannot revoke downloaded copies.

Recovery requires the cumulative records. It cannot reconstruct missing
full-size images or re-run preprocessing. Matching digests do not
authenticate a custodian, verify upstream evidence, prove independence
or authorize training or evaluation.

## Scientific Eligibility Report

For the first-use review, follow the [site and source worksheet](protocols/first-use-eligibility.md#from-a-first-use-to-a-source-decision)
and the [five source decisions](reproduction.md#first-use-source-decisions).
Record the intended face and the smallest scratch requiring referral before
judging whether an image source could support this question. Leave missing
answers open. Keep work on each source and purpose separate.

**5K.1.10 · Proposed FactoryVision Multi-Source Dataset V1.** The
decision concerns one physical matte aluminium plate at first inspection.
A suspected visible scratch calls for human reinspection. Preserve the
unable-to-assess outcome. No automated rejection, severity rating or
pixel claim is in scope. Mask quality is unverified.

Open **Reports → Research → AI Dataset Manager → 10 · Scientific Eligibility
Report** or select **Check primary source eligibility** in the registry.
The shortcut transfers only the public primary source. The comparison
selection, private codes, exercises and uploaded files stay out of the report.

1. Choose one of five public sources and a study purpose. The header shows
   the review depth, identity, main issue and recommended next action.
   The dates describe the reviews. They do not authenticate releases.
2. Read the 13 source checks and one purpose check. Each has a responsible
   role, a known observation or explicit absence of evidence, a missing
   requirement and references. Expand **Evidence references** to resolve
   the codes. P points to the site protocol and G to this guide. Neither
   proves a source-specific fact. Keep the 14 checks together for each
   selection. Shared requirements recur across purposes.
3. Filter the list by **Responsible role** to prepare a handoff. Both the
   five-page PDF in the current language and the English JSON include
   the complete selected review. The [offline command](protocols/offline-readiness.md#scientific-eligibility-report)
   returns the same JSON content. **Review this source in the registry**
   returns to the selected source with the comparison cleared.

| Study purpose | Additional evidence needed | Responsible role |
|---|---|---|
| Development | Document exposure and exclude related plates and variants from reserved groups. | Study owner |
| Calibration | Reserve unseen groups before selecting the threshold. Document the selection rule and keep calibration out of evaluation. | Study owner |
| Independent evaluation | Freeze method and threshold, establish separate acquisition and dated access history, and obtain two agreeing independent reviews for every candidate view. | Independent reviewer |

The [Fraunhofer dossier](reproduction.md#fraunhofer-aluminum-plates-dual-dataset)
and [Chukyo dossier](reproduction.md#aluminium-plate-scratch-evidence)
provide their own observations and citations. ScratchV2, KolektorSDD2
and Nattee receive a preliminary screen against the same questions
using their own registry entries. Suspected induced marks, mixed defect
counts and generic boxes cannot establish representative scratch labels.
All five sources remain **NOT CLEARED** for all three purposes.

The [source registry](#dataset-source-registry) supplies the public
observations. Steps 02–08 rehearse import, labels, leakage, resolution,
balance, allocation and analytics on generated records. They provide no
study evidence. [Version recovery](#dataset-versioning-and-reproducibility)
checks recorded bytes. A match, a different collection name or distinct
hashes cannot establish rights, label quality or independent acquisition.
No data access, mixing, model execution or 5F-B approval follows from a report.

## Aluminium Evidence Register

For Chukyo aluminium scratch referrals, start with the
[5F-A.2 evidence register](protocols/offline-readiness.md#aluminium-evidence-register)
before considering a proposal. It indexes missing documents without opening
images. Its codes cannot serve as study permission, review records or version
receipts. The candidate remains **NOT CLEARED**.

1. Select **Aluminium Evidence Register**. No file is needed. The totals
   cover the whole collection subset. The number of distinct physical
   plates is unknown. A scratch label describes an image.
2. Select **Responsible role** to filter the 13 open checks by one of
   eight roles. For example, **Collection custodian** shows checks 01,
   06 and 07 on the release, plates and acquisition groups. Filtering
   assigns no permissions. The original numbers survive a language change.
3. Optionally turn on **Use document references** and download the blank
   JSON template. The same template works with the offline command.
   Keep every key, use `null` or integer codes from 1 to 999999999 and
   keep the codebook separate. Supply only a neutrally named UTF-8 JSON
   file without a BOM. The register enforces **16 KiB** even if the native
   uploader displays a 1 MB transport limit. While a file is missing or
   invalid, the filter remains available and the report is withheld.
4. Choose **Download report (PDF)** to save the filtered checks in English
   or Greek. Only the presence of a reference is shown. Neither filenames
   nor codes appear in the report. References never close checks. Turn
   off references to return to the public checklist. The register writes
   no proposal, receipt or inspection record.

## Practise with examples

Select **Practise with examples**. The first simulated version has two
locked rows. The next four rows represent new views. Try **Physical item
in two splits** and open **Plan a group move**. Row 5 shares an item
with row 1 in development and with row 6. Check the linked rows, choose
**Development** and press **Move linked rows**. Once conflicts are clear,
choose **Record practice version 2**. The session shows a `practice-`
identifier. This cannot serve as a proposal receipt.

The eight scenarios cover separate groups, a shared item, related captures,
an exact duplicate, a near duplicate, missing rights, unknown exposure
and a missing second review. Moving a row cannot resolve a duplicate or
supply missing evidence. Reset the exercise or choose another scenario
to start over. Practice has no file input, download or path to a study.

## Before opening a file

For approved originals choose **Build a proposal → Open dataset builder**.
Keep generated material outside the study. Use each source code for one
collection release and acquisition log.

Ask the custodian for a study number, rights record and approved retention
period. Keep supporting records separately. Verify source, acquisition,
prior exposure and agreement documentation with the people who collected,
reviewed and used the images. Resolve conflicting labels before proposing
a version. Use numeric codes from 1 through 999999999 without personal data.
Protect the pixels themselves as well as all codes and downloaded files.

1. Choose **Continue from manifest** and supply the latest approved
   cumulative JSON file from this study. The builder checks the supplied
   chain for internal consistency. [Check both receipts](#check-a-delivered-version)
   separately first. Use **Start a new study** only for an actual first
   version. A missing, invalid or expired manifest must be resolved with the
   custodian. Starting over would conceal earlier exposure.
2. Enter the study and rights codes and select 30, 90 or 180 days.
   Confirm usage and retention separately, including the previous records.
   The deadline starts at 00:00 UTC on the stated deletion date. Choose a
   shorter period if required. If no period is permitted, stop.
3. Upload one approved image at a time. Use upright, opaque JPEG or PNG,
   64–4096 pixels per side, at most 2.5 MP and 8 MiB. Check the preview and
   transcribe the resolved defect type and severity. For a defect, mark
   one rectangle with the two percentage sliders. Stored coordinates are
   original pixel bounds with exclusive right and bottom edges. A clear
   observation covers the full input without a defect region.
4. Enter source, physical item, capture group and review record. Use the
   same item code for every view of the same physical object, even across
   collections. Give all related captures from a run the same group code.
   The review code points to a unique record for this image, with reviewer
   identities, dates, instructions, original labels and any adjudication.
   Record one review or two agreeing reviews accurately.
5. Assign the intended split and **Prior exposure**. Documented development
   exposure is confined to development. Calibration and independent
   evaluation candidates must be documented as unexposed. Evaluation
   candidates also need two agreeing reviews. Unknown exposure, historical
   test inputs and unresolved observations block inclusion.
6. **Add to proposal** copies the normalized image and fields into a new row.
   Check the rows and expand **Check images and review records**. For a
   split correction, [move linked rows](#review-rows-and-plan-a-move).
   For other corrections remove the new row and add it again.
   A new version holds 1–12 images up to
   32 MiB normalized, with at most 240 cumulative rows. Changing study
   settings, withdrawing permission, closing the builder, leaving the
   workspace or category, signing out or losing the session drops the draft.
7. Add or remove any pending upload. Confirm the exact rows and complete
   history. Download the private ZIP
   to controlled storage. Its manifest is also available as JSON for the
   next revision. Verify the full version digest with the custodian. Keep
   the earlier ZIPs if still permitted. A new revision contains only new
   full-size PNGs. The version digest covers the ledger content including
   the parent digest and image hashes, independently of ZIP timestamps.

## Review rows and plan a move

Compare image, distinct item, capture group and marked region counts per
split. An item in two splits can appear in both counts. The overall total
counts it once. **Browse records and annotations** filters by split,
source, observation and physical item. Row numbers always refer to the
cumulative history. Check label, severity, exposure, review method and
pixel bounds against the original evidence.

In **Plan a group move**, select a new row. The manager follows every
item and capture link, including indirect links through other sources or
versions. All linked new rows move together. A locked row constrains the
destination. If earlier assignments disagree or the exposure and review
rules leave no common destination, stop and consult the custodian.
Verify rights and the planned allocation for the whole group. **Move
linked rows** changes only the proposed split. Review all conflicts again
and renew final approval. Earlier versions remain unchanged.

## Check a delivered version

Choose **Review a version**. Enter the study code and the independent
custodian's current and parent receipts as full lowercase 64-character
hexadecimal values. Leave the parent field empty only for version 1.
Confirm permission to review and retain the history, then supply the
unaltered cumulative JSON. A mismatch or expired version blocks the view.
Changing the study or receipts requires fresh permission.

After verification, **View through version** shows the cumulative rows
through that revision without displaying images. Compare the rights record,
creation date, number of additions and deadline. The earliest deadline in
the supplied history applies even when viewing an older version.

Use the [5K custody check](protocols/station-maintenance.md#5k-proposal-custody)
to compare the latest canonical manifest against separately held current
and parent receipts. Review the earliest UTC expiry, rights-code changes
and approvals without a recorded alias. Keep both receipts private.

## What the checks can establish

The service compares original and exported PNG digests across both file
types. It also checks normalized RGB digests,
existing official input exclusions, duplicate review references and item
or capture group overlap between splits. It also flags a mean absolute
channel difference of at most 4 on 8 × 8 RGB reductions. This is a
conservative screening heuristic. Similar scenes can trigger false matches
and other transformations can evade detection. A conflict blocks export.
Resolve it against evidence. Never relabel a group to bypass the check.

Both files contain the full cumulative ledger with original and normalized
hashes, reconstructible 8 × 8 thumbnails, dimensions, region and labels,
source and review codes, declarations, revision date, retention deadline
and approving account alias where available. Neither file is encrypted.
The full-size PNGs use digest-derived filenames and carry pixels only.
Embedded metadata removal cannot remove identifying content in the scene.

The app checks structure, checksums, retained history and the earliest
deadline on the supplied chain. A digest is not a signature. The local
owner has no authenticated identity. Nothing here proves ownership, prior
access, independence, review quality, completeness or lack of overlap with
external collections. No hidden study registry or external lookup is used.
The custodian must control disclosure and delete all downloaded copies by
the earliest applicable deadline. Expired records cannot be imported again.
A new evaluation requires separate review under the
[scientific protocol](reproduction.md#cashew-genuinely-independent-confirmation).
