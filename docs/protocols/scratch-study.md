# Steel scratch study · proposed feasibility protocol

The first question is whether one short development run can stay inside an
agreed CPU and memory envelope. A later study could ask whether a detector
helps a person locate a reported linear defect. This proposal authorizes
neither run. The [Experiment Lab](../dataset-builder.md#experiment-lab)
remains a separate exercise on generated inputs.

## Scope and evidence

Use one candidate release, [CR7-DET v1 by Shengquan Jiang and Xiaoyu Wang](https://zenodo.org/records/14264153).
The authors describe cold-rolled steel, 4,140 frames, 11,020 YOLO boxes and
seven classes. Class 5 is Linear. Keep class 1 (Dents) distinct. Preserve
the source, version, authors, [CC BY 4.0 attribution](https://creativecommons.org/licenses/by/4.0/)
and a record of transformations. Check the actual purpose, local authorization,
custodian and retention window before access.

The authors' [experiment instructions](https://github.com/jsq0903/SC-YOLOv8)
ask the user to prepare splits. Example folder paths supply no mapping from
a frame to an original plate, session or coil. Treat the [other record](https://zenodo.org/records/14263276)
as potentially related. Leave physical independence, mapping of derivatives,
reviewer agreement, completeness of labels and full prior exposure
**UNVERIFIED** until backed by records. Technical review counts as exposure.
Exclude historical test sets, the RobustAD cohort and other sources.
A box on steel cannot establish severity, pixel masks, physical dimensions,
performance on aluminium or a decision about a part.

## Review before a split

1. **Station custodian** checks the original transfer, two separately held
   comparisons, retention and scope. Preserve the originals and prior review.
   A changed exclusion list or repaired coordinate requires a new version.
2. **Collection custodian** supplies the complete frame-to-plate, capture
   session and lot or coil map, with references to the original records and
   links to crops or repeated views. Preserve all rows, even excluded ones.
   No group is inferred from filenames, timestamps or a lack of matches.
3. **Quality lead** reviews unchanged boxes at the original resolution.
   Confirm that all visible target instances are marked and other classes
   are accurately identified. A non-target frame requires confirmation
   that no target went unmarked. Another defect does not establish an
   undamaged part. Keep disputed duplicates, unapproved coordinate changes
   and mixed-class cases out of this strict proposal. Use two separate
   judgments for contested cases and a third for disagreement. Unresolved
   cases remain outside. No vote can restore a technical exclusion.
4. **Study lead** joins all known links before exclusions, inspects conflicts
   and records overlap with earlier work. Rebuild a development and internal
   validation split by whole connected group. Aim for roughly 80/20 only
   if group counts and composition permit. Compare class, size and acquisition
   distributions including exclusions. Prior planning sides A and B have no
   standing as roles. Freeze group membership, inputs, ordering, environment,
   seed and protocol digests before model results exist.
5. **Station owner** separately approves the exact study and verifies an
   external stop mechanism, including cancellation, elapsed time and peak
   private process memory. The [offline check](offline-readiness.md#steel-scratch-study)
   only reconciles coded declarations. Human checks of authenticity,
   prior exposure, group adequacy, resources and permissions remain open.

## Proposed first run after separate approval

The machine-readable draft is available with
`python -I -B -m factoryvision.readiness scratch-study`. Its
`protocol_sha256` covers the canonical `protocol` object.

| Item | Proposed choice |
|---|---|
| Input | Exactly 16 approved development frames in frozen order, 400 × 400 RGB. No resize, crop, augmentation, validation or test access. Preserve original edges. |
| Candidate | Faster R-CNN with MobileNet V3 Large FPN. Both detector and backbone weights disabled. No network. Use 32, 64, 128, 256 and 512 px scales with height/width ratios 0.5, 1 and 2. |
| Labels | Keep original IDs 0–6 in evidence. Map to 1–7 only inside the proposed detector. Reserve 0 for background and check the reverse mapping. Linear maps to 6. |
| Budget | Seed 42, CPU only, up to 4 threads, zero loader workers, pairs of frames, at most 8 updates. SGD with learning rate 0.001, momentum 0.9 and weight decay 0.0005. |
| Stop | At 600 seconds or 4 GiB private process memory, whichever comes first. Also stop on cancellation, expired or changed evidence, changed inputs or split, unapproved access, invalid boxes or nonfinite loss. |
| Record | Stop reason, elapsed seconds, peak private bytes and completed updates against the frozen plan. Keep no weights. An interruption is incomplete. Even eight updates establish feasibility only under the measured conditions. |

These ceilings are proposals. The [Windows stop checks](offline-readiness.md#windows-stop-checks)
exercise external controls on small synthetic processes. They leave the
600-second deadline, 4 GiB private memory ceiling and model capacity
unverified. A missing monitor or unverified stop controls for the actual
workload prevent the proposed start. The offline command cannot construct
a detector or change a station.

## Separate performance study

After resource review, preregister repetitions, selection rules and a
matched comparison of standard versus elongated ratios (0.125, 1, 8)
at the same scales and proposal budget. Keep any larger pool separate.
Use one-to-one matching of predicted and annotated boxes. Specify Linear
AP at IoU 0.50 as the proposed primary metric, with AP over 0.50–0.95,
precision and recall, misses by size, false indications per frame and
per part, and processing costs. Predefine the implementation, treatment
of ties and group-level uncertainty before examining validation results.

False alarms on undamaged parts require confirmed normal samples from
the same process and acquisition conditions. Withhold that metric until
such evidence is available. Internal validation cannot establish independent
accuracy. Separate evidence and approval would be required for calibration,
independent confirmation, integration or production use.
