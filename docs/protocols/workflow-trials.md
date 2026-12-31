# Supervised inspection workflows · 5G, 5H and 5J

**Local scope.** The automated rehearsal uses generated test fixtures and
temporary Windows stations. It checks operations across the existing services.
Physical scanning, product alignment, repairs, independent labels, staffing
times and reviewer independence still need separate evidence. Never enrol an
active station or open real cases to run this check.

## Repeat the software check

From the repository root with the pinned [development environment](../development.md)
on Windows, run the focused selection below. Keep generated evidence private.

```powershell
.venv-31410/Scripts/python.exe -B -m pytest -q tests/test_workflow_trials.py tests/test_blind_review.py tests/test_blind_ui.py tests/test_inspection_backup.py tests/test_lot_recurrence.py tests/test_retrieval_evaluation.py
```

| Stage | What the rehearsal checks |
|---|---|
| 5G.8–9 | Decode a generated QR string and a barcode serial with a leading zero. Link the same product, lot and serial across shifts. Record a manual observation and an independent account's second reading. |
| 5G.10–11 | Reinspect the traced synthetic part, preserve both readings and keep the cause at suspected. A changed appearance cannot confirm the cause. |
| 5H.1 | Compare two lots with matching setups and independently specified positions. Keep the repeated view visible as an exclusion. Reject missing confirmation. Count one usable part per lot in this fixture. |
| 5J | Exclude prior participants. Request two readings. Withhold the first answer until both are committed. Record a disagreement without changing the manual history or lot counts. |
| 5G.5 | Run the [fixed geometry exercise](../retrieval-evaluation.md) separately. Check represented and absent classes, ambiguity, weak signals and missing registration. No workflow observation supplies a truth label. |

The blind tests also change the station between displaying a crop and submitting it.
Recording the same item, providing a second observation, reviewing a repair,
investigating a cause, recording a quality decision or saving a linked
inspection invalidates eligibility.
The station must refuse the stale answer. Inconsistent protected attribution
must block the affected check. A serial in a different lot alone is insufficient
to link two items.

## Attended trial checklist

Use only a separately authorized station and permitted items. Agree on the
target product, roles, privacy, retention, test boundaries and stop criteria
before starting. Keep the field record with the custodian outside the source
tree. Mark skipped checks as pending. Do not copy raw images or credentials
into the record.

1. **Prepare the station.** Record the build and approved scope. Confirm the
   operator, supervisor and two separate eligible reviewers. Use individual
   accounts. Check that the selected crop can be retained and shared. Stop
   on identity, storage, authorization or evidence errors.
2. **Trace and repair.** Use a physical scanner. Compare all fields with the
   label, including leading zeros and view. Read the same serial in another
   lot as a negative control. Confirm the physical item, pose and lighting
   before accepting an after-repair view. Record differences and mark the
   cause unknown when evidence is insufficient.
3. **Register the lots.** Confirm the same product, setup, orientation and
   reference points. Preserve the number of unique items, repeats, conflicts
   and excluded maps for each lot. Stop interpretation for uncertain identity
   or alignment. Follow the [lot protocol](../reporting.md#recurrence-by-production-lot-5h1).
4. **Separate the reviewers.** Check actual prior exposure beyond the retained
   records. Use [blind review only](../interface.md#blind-review-5j), sign out
   between people and skip familiar crops. Stop on premature disclosure.
   Record comparable pairs, disagreements, inconclusive answers and pending
   cases separately. A reviewer agreement cannot establish ground truth.
5. **Observe handling time.** With permission, define a consistent start and
   finish for a single alert, including required recording. Keep different
   workflows separate. Document interrupted or unfinished reviews separately.
   Enter only whole seconds from completed comparable reviews in
   [review capacity](../reporting.md#timed-reviews-5i). Keep personal data
   out of the simulator. No benchmark or queue forecast follows from this.
6. **Close the trial.** Record pass, stop or pending per step, supporting
   evidence, unresolved discrepancies and the responsible role. A failed
   check needs investigation before restarting the affected workflow.
   Real retrieval evaluation requires its own [approved study](../retrieval-evaluation.md).
   No review automatically authorizes a [dataset proposal](../dataset-builder.md),
   training, inference or production use.
