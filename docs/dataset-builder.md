# AI Dataset Manager (5K)

The local owner or a signed-in inspection supervisor can open **Reports →
Research → AI Dataset Manager**. Choose an exercise, check a delivered
version, review aluminium evidence or prepare a private proposal for
offline review. Changing tasks clears the draft, exercise and reference
selection. Check an existing version before starting
new work. This workflow has no training, scoring, deployment or promotion step.
Saved inspection consent does not grant permission to build a dataset.
Never use a historical test image, including a crop or transformed copy.

## Aluminium Evidence Register

For aluminium scratch referrals, start with the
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
