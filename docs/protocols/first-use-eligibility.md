# First use and data eligibility

**5F-A.2 / 5K / 5F-C planning · 2027-01-02**

**Decision today.** Keep the existing manual process. No representative part
has been selected and no site limits have been approved. The flat matte
aluminium plate is a design example. No collection is cleared for any use.
[Scientific decision record](../reproduction.md#first-use-source-decisions)
· [Ελληνικό φύλλο εργασίας](#πρώτη-συζήτηση-με-την-ποιότητα)

## The first conversation

Would a suspected visible scratch on one required face at first inspection
warrant a second look by a person? Count one physical part once. The operator
records an observation. A qualified reviewer investigates. Only the site's
authorized person can decide disposition.

**Copy these four lines to a private, approved location.** The product and
quality owners can start in words. Leave unknown fields blank. Keep names,
identifiers, drawings, photos and completed records outside Git.

| ID | Private answer to obtain | Example for discussion only |
|---|---|---|
| P1 | Which part family and revision is representative? | One flat plate, one at a time on a bench. |
| P2 | Which material, finish, grain and lot differences are in scope? | Matte aluminium. Do not equate lightly brushed and matte finishes. |
| P3 | Which face and orientation are required? What locates them? | One broad face facing a fixed camera, with a repeatable locating edge. |
| P4 | Which mark is permitted, and how does it differ from a suspect line? | Compare regular, parallel tool lines with an unexpected line across them. Neither appearance has site approval. |

Record the decision owner, date, revision and supporting record for each answer.
If the part, face, finish, intended use or setup changes, open a fresh review
and keep the previous one. Do not transfer a prior conclusion automatically.

## Six site decisions

All six are **UNVERIFIED**. The first column identifies the decision in the
[metal inspection protocol](metal-scratch-review.md#what-to-decide-first).
Keep the proposed value and units separate from the record that substantiates it.

| ID | Decision and lead | What would support an answer | Until then |
|---|---|---|---|
| S1 | Smallest scratch needing referral, quality and imaging | Specify dimensions, units, contrast and view conditions. Demonstrate visibility with a scale at several positions and directions after all cropping and resizing. | No minimum size or sensitivity claim. |
| S2 | Required area, quality | Locate boundaries and permitted exclusions from part features. Document how to recognize a misplaced plate or missing edge. | Treat incomplete coverage as unable to assess. |
| S3 | Surface variation, quality | Agree acceptable, suspect and ambiguous examples, including residue, grain and mixed defects. | Keep uncertainty and other defects visible. |
| S4 | Image quality, imaging lead and operator | Record the fixture, camera, distance, lighting angle, focus, exposure, glare, pose, required views and retake stop rule. Check repeatability on approved parts. | Brightness alone cannot clear a view. No automatic retries. |
| S5 | Miss tolerance and workload, quality and operations | Specify the miss cost, maximum acceptable miss rate, unnecessary referral burden, unresolved cases, uncertainty rule and when to stop. Agree denominators before any study. | No target rate or automatic rejection. |
| S6 | Time and capacity, operations | Specify seconds per part including handling and retakes, shift volume, reviewer capacity and response deadline. Measure queue time separately. | No throughput or staffing claim. |

## From a first use to a source decision

1. Open **Reports → Research → AI Dataset Manager → 01**. Read the
   [comparison](../reproduction.md#first-use-source-decisions). Start with
   Chukyo for label questions and Fraunhofer for material identity. Keep both
   separate. A missing site value prevents a match even if a publisher gives a number.
2. Select the primary source and use **Check primary source eligibility**
   to carry it to **10**. Changing tasks through the menu clears the selection.
   Start with **Development** as a question only. Verify the source and purpose
   before saving. Keep the 13 source checks and the selected purpose
   together. Save one separate review per source, revision and purpose.
   The [offline report](offline-readiness.md#scientific-eligibility-report)
   uses the same keys. The older [13-field register](offline-readiness.md#aluminium-evidence-register)
   accepts document codes for Chukyo only. Never submit the other source's records there.
3. For each key, record what was claimed, the specific missing evidence,
   responsible role, dated record reference and independent reviewer decision
   privately. A supplied code means only that someone can locate a document.
   Keep contradictory or incomplete records **UNVERIFIED**. A public listing,
   a successful software check or an exercise cannot grant access.

| Software check keys | Match to the first use | Evidence required before reconsideration |
|---|---|---|
| `release_inventory`, `use_rights`, `custody` | P1–P2 and intended purpose | Exact revision, inventory, applicable terms, notice, permitted processing, access, retention, backups and disposal. |
| `part_and_face`, `acquisition` | P1–P4 and S1–S4 | Demonstrate a matching finish and view, physical scale, coverage and visibility under representative lighting. |
| `physical_plates`, `sessions_and_lots` | P1–P3 and sampling | Map plate, face, session, lot, original frame, crop, retake, repair and derived variants. Keep each related group together. |
| `prior_exposure`, `group_separation`, `duplicate_review` | S5 and study history | Collect dated declarations from all decision makers. Reconcile groups against previous uses across sources. Any later exact and near-copy review requires separate access approval. |
| `label_protocol`, `reference_cases`, `adjudication` | P4 and S1–S5 | Agree scratch-specific instructions, reference negatives, mixed and ambiguous cases. Require two agreeing independent reviews per candidate evaluation view. Preserve disagreements and resolutions. |
| `purpose` | S5–S6 and intended claim | Record development exposure. Reserve unseen groups for calibration before selecting a threshold. Independent evaluation requires separately acquired groups and a frozen method and threshold. |

## Unsent clarification drafts

Only send after separate authorization. Request written metadata only.
No sample, archive link, identifying record or credential is needed.

**Fraunhofer ITWM custodian**

> Could you confirm the substrate for Real_clean and Real_defected in Fordatis
> 412, DOI 10.24406/fordatis/361? The catalogue describes aluminium and the
> attached README describes steel. Please identify the exact revision and
> affected archives, and point to a dated correction or material declaration.
> A text reply is sufficient.

If the response identifies steel, exclude that subset from this aluminium
question. If it confirms aluminium, retain the correction and request the
finish, rights by file type, physical plate counts and links between a/b
suffixes, faces, sessions and lots before considering access. A mixed revision
needs a subset-level inventory. An unclear answer leaves the conflict open.

**Chukyo University laboratory custodian and rights holder**

> For the aluminum subset of Texture Image Dataset with Text of Defect
> Aspect, could you identify the release revision, finish and distinct
> physical plate counts by scratch status? Is there a mapping from plates
> to original frames, crops, repeated views, sessions and lots? Which
> written terms govern local offline development, processing, retention,
> derivatives and reporting for this revision? Please reply in text only.

If only image counts or a citation are returned, leave grouping or rights
open respectively. Ask the annotation lead separately about natural versus
induced scratches, negative review and disagreements. Each additional use
requires its own review, including calibration and independent evaluation.

## Supervised use remains on hold

The following questions belong to a future site conversation. The existing
manual procedure stays in force. No collection, contact, study, equipment
connection or pilot is authorized here.

| ID | Role | Decision to record privately |
|---|---|---|
| H1 | Operations | Site, fixture and sampling rule across shifts and lots, with the current manual baseline. |
| H2 | Quality | Operator, qualified reviewer, final decision authority, backup and escalation path for absence, lateness or disagreement. |
| H3 | Data owner | Capture, review and reuse permissions by purpose, storage, access control, retention, copies and disposal. |
| H4 | Quality and operations | Stop on identity or custody uncertainty, missing supervision, unresolved view failure, lost traceability or a breached agreed limit. Preserve the open case. |
| H5 | Responsible site lead | Who resumes the manual process, reconciles pending parts, investigates and authorizes restart after a documented check? |
| H6 | Study owner | How will the existing manual process and any later supervised candidate be compared for misses, referrals, abstentions, time, interruptions and cost on comparable parts? |

**Paper rehearsal.** Use the [three outcomes](metal-scratch-review.md#three-inspection-outcomes).
An unknown identity prevents associating a mark with a part. A line plus glare
over any required area gives *Unable to assess* while preserving the line for
review when identity is known. A clear retake cannot erase a previous suspicion.
With no reviewer available, stop the assisted path and hand over pending work
to the existing manual process.

**Counting plan for a later authorized comparison.** Predefine sampling and
obtain independent references for flagged and unflagged parts. Cross the
three initial outcomes with reference positive, negative and unresolved.
Measure clear observations on positive parts as misses and suspected scratches
on negative parts as unnecessary referrals. Report each count against its full
reference group, including unassessable parts in those groups. Report inability
to assess separately by reference and overall. Show unresolved references and
their follow-up separately. An empty denominator gives no estimate. A later
repair, repeated capture or disagreement cannot replace the original row.
Count handling, retakes, human waiting and interruptions in workload.
An ordinary supervisor who has seen the first reading is not a blind reviewer.

**Exit conditions.** Site discovery needs the actual part, all six parameters,
roles, fallback and a documented stop rule agreed by the owner and quality lead.
Source eligibility requires independent evidence for the exact release and
purpose. A later 5F-B decision requires separate approval. An AI pilot at
[rank 12](../roadmap.md#next-work-after-v31) additionally requires accepted
independent validation, site permissions, supervision and an agreed comparison.

## Πρώτη συζήτηση με την ποιότητα

Η ματ πλάκα αλουμινίου παραμένει παράδειγμα. Κανένα εξάρτημα ή αριθμητικό
όριο δεν έχει εγκριθεί. Για αρχή αρκούν τέσσερις γραπτές απαντήσεις.
Κρατήστε τις ιδιωτικά, μαζί με τον ρόλο, την ημερομηνία και την έκδοση.

| Κωδικός | Συμπληρώστε όταν υπάρχει πραγματική προδιαγραφή |
|---|---|
| P1 | Οικογένεια εξαρτήματος και έκδοση |
| P2 | Υλικό, φινίρισμα και φυσιολογική υφή |
| P3 | Ελεγχόμενη όψη, προσανατολισμός και σημείο αναφοράς |
| P4 | Ένα επιτρεπτό σημάδι κατεργασίας και τι το διακρίνει από ύποπτη γραμμή |

Για τα S1–S6 συμφωνήστε το ελάχιστο εύρημα, την περιοχή, την αποδεκτή
υφή, τις συνθήκες λήψης, την ανοχή αστοχιών και τη δυναμικότητα της βάρδιας.
Για τα H1–H6 ορίστε χώρο και δειγματοληψία, υπευθύνους και αναπλήρωση,
δικαιώματα, διακοπή, επιστροφή στη χειροκίνητη διαδικασία και τρόπο σύγκρισης.
Δείτε και το [δελτίο πρώτης χρήσης](metal-scratch-review.md#δελτίο-πρώτης-χρήσης).

Στη **Διαχείριση δεδομένων AI**, συγκρίνετε τις πηγές στο βήμα 01.
Πατήστε **Έλεγχος καταλληλότητας κύριας πηγής** για να μεταφερθεί η πηγή
στο βήμα 10. Η αλλαγή από το μενού διαγράφει την επιλογή. Εξετάστε
πρώτα την ανάπτυξη. Ελέγξτε πηγή και σκοπό πριν την εξαγωγή. Κρατήστε
κάθε σκοπό σε δικό του αρχείο. Ένας κωδικός παραπέμπει σε τεκμήριο που
χρειάζεται εξέταση. Δεν εγκρίνει χρήση. Η άγνωστη ταυτότητα, η ελλιπής
κάλυψη και η απουσία αξιολογητή απαιτούν ανθρώπινο χειρισμό. Καμία
παρατήρηση του λογισμικού δεν αποδεσμεύει ούτε απορρίπτει τεμάχιο.
