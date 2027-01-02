# FactoryVision AI — Metal Surface Inspection

**5F-C discovery · 2026-12-30 · First application design agreed**

Start with one question. Does a suspected visible scratch on the specified
face of this part warrant a second look by a person? Only an authorized human
can decide the fate of the part. A missing flag never releases it.
[Δελτίο πρώτης χρήσης](#δελτίο-πρώτης-χρήσης) ·
[Roadmap](../roadmap.md#metal-surface-inspection) ·
[5F-A evidence](../reproduction.md#metal-surface-scratch-eligibility)

## Inspection setup

| Design choice | First configuration | Still to verify at the site |
|---|---|---|
| Product | One family of flat metal parts. Start with a flat aluminium plate with a uniform matte finish as the reference for design. | Product and quality owners identify a representative part, revision, material, finish and normal machining mark. No actual part has been qualified. |
| View | One specified face in a repeatable orientation. Keep the agreed region in view. | Quality identifies the face, boundaries, edges, holes and intentional markings. Do not silently exclude difficult regions. |
| Station | Standalone bench, one stationary part at a time, fixed overhead camera, controlled lighting with adjustable angle. | Operations specifies the site, fixture, camera, distance, exposure, focus, light settings and sampling policy. Record a repeatable configuration before comparing parts. |
| Responsibility | Operator records an observation. A qualified human handles reinspection. An authorized human retains the final decision under the existing quality process. | Quality assigns authority, backup, response deadline and escalation for disagreement or absence. An app role alone confers no release authority. |

This is a design reference. No site, camera model, production sample or AI
method has been approved. A different finish, geometry, material, multiple
views or a moving line requires a fresh check of the assumptions.
This document approves no image collection, access, storage, inference,
training, pilot or equipment connection.

## What to decide first

**2027-01-02.** The [first-use worksheet](first-use-eligibility.md)
records the current decision. No representative part or site limits are
available. Use P1–P4 first, then S1–S6 for the six questions below and
H1–H6 for responsibility, permissions and manual fallback.

Start with a description of a representative part, the inspected face and
one permitted mark. No photo is needed. Keep identifiers, drawings, prices
and supporting records outside this public document.

| Parameter | Decision needed before validation | Responsible role |
|---|---|---|
| Minimum detectable defect | Define the smallest scratch that warrants referral, including units, dimensions and viewing conditions. Demonstrate visibility separately. No claimed detection limit or cosmetic rejection threshold. | Quality with imaging lead |
| Region of interest (ROI) | Mark the required area relative to part features and list exclusions. Define how to recognize missing coverage or a misplaced part. The manual crop only points to a finding. | Quality |
| Acceptable surface variation | Describe normal grain and tool marks, a suspicious line and an ambiguous example. Agree how to handle residue, glare and other defects. | Quality |
| Image quality gate | Agree checks for identity, coverage, focus, exposure, glare and required views. Specify when another view is allowed and when to stop. Brightness and contrast readings alone cannot clear a view. | Imaging lead and operator |
| False negative tolerance | Define a miss against independent human references, the cost of a miss, the maximum tolerable miss rate, unnecessary referral burden, unresolved cases and stop conditions. | Quality and operations |
| Inspection cycle time | Define the time budget per part, parts per shift, review capacity and deadline. Include handling and retakes. Track waiting for a reviewer separately. | Operations |

All numerical limits remain **UNVERIFIED**. The custodian must confirm
permitted capture, access, retention, review and disposal for each purpose.
Permission to review an observation does not grant dataset rights.

## Three inspection outcomes

The [matte aluminium profile](../interface.md#metal-surface-inspection)
records these outcomes as human observations. No AI method produces them.
Apply the rows in order. Record one outcome per initial check. If glare
hides part of the required area but a suspicious line is visible elsewhere,
record **Unable to assess** for the part. Include the suspected line and
its location in the human review request under the existing procedure.
Never attach a finding to an unverified part identity.

| Outcome | When it applies | What happens next |
|---|---|---|
| Unable to assess | Wrong or unknown part, incomplete region, unusable view, uncertain line, missing required information or unavailable analysis. | Give the reason. Keep the case open for authorized reacquisition or human review. Preserve any suspected finding even if the remaining area is obscured. |
| Suspected scratch | The required region is assessable and an unexpected line could be a scratch. | Point to the region and ask a human to reinspect. Do not infer severity or reject the part. |
| No visible scratch | The required region is fully assessable and shows no suspicious scratch. | Report the observation for this region only. Continue normal quality checks. Other defects still require separate handling. |

If a required view fails, never resolve the case as clear from a different
partial view. An earlier suspicion stays on record for human resolution,
even if a repeat view looks clear. If reinspection is unavailable, stop this
workflow and use the established manual process.

## Proposed manual workflow

**Counting unit.** One traceable physical part within the agreed inspection
scope. Link repeated views, retakes and later repair views to the same part.
Count the part once for the initial referral decision. Track retakes and
post-repair outcomes separately. Do not let a repair overwrite a miss.
The question is whether a person needs to reinspect the part.
The proposed region is a pointer for that person. There is no claim
of pixel-accurate localization, depth, length, severity or fitness for sale.

The [V1.4 measurements](../interface.md#defect-measurement-and-severity-assessment)
describe the operator's trace. Confirm the geometry and uncertainty on the
bench with independent, known distances at several positions and directions.
Record a provisional grade only with site authorization and applicable
approved criteria. Without them, keep severity undetermined. The grade
belongs to the trace and never replaces an initial or second observation.

For [V1.5 repeated measurements](../interface.md#measurement-verification-and-repeatability),
choose an independent straight reference, separate from both calibration
spans. Plan positions and directions before viewing results. Repeat the
same mark three times per series. Record each person and placement
separately under the site's approved process. Use only generated frames
for software rehearsal. The tool measures variation in placing endpoints
in a fixed image. Real capture repeatability and between-person variation
require separate controlled trials.

For [V1.6 surface mapping](../interface.md#multi-defect-inspection-and-surface-mapping),
rehearse a pair of close marks and a third in another region. Check the
numbers against the unmarked crops. Ask the second person to evaluate
each location. Record the primary observation separately. Agree when a
broken line counts as one mark and how to handle crossings before a pilot.
Check both reference scales across all regions before using millimetres.

For [V1.7 analytics](../interface.md#defect-analytics-and-spatial-heatmaps),
compare two lots under one setup. Verify the product, serials, direction
and framing against an independent log before combining positions. Check
one trace near a zone boundary and two in the same zone on one part.
Reconcile the cell count and the number of findings with the log, then
open a numbered source finding from each lot. If orientation or framing
is uncertain, leave the alignment box clear. Record the uncertainty.

For [V1.8 warnings](../interface.md#surface-patterns-and-early-warnings),
rehearse a type and zone with one match in the previous five mapped items
and four in the latest five. Include two matches in another lot of five.
Verify both lot warnings against the source traces. Repeat with pending
reviews, missing evidence and different framing. Before setting any site
limits, assess missed patterns, unnecessary prompts and time spent
reviewing them with quality staff.

For [V1.9](../interface.md#metal-quality-report-and-inspection-record), print
both pages in each language in the approved area. Match the reference to
the selected case and check all five positions, the units and a missing
scale. Repeat with an unsuitable view and a disputed second observation.
Verify that drafts stay unsigned. Agree who can complete, store and
dispose of paper copies before using the form on site.

For [V1.10](../interface.md#inspection-workflow-and-quality-rules), agree a
single applicable instruction and revision with quality staff before
activation. With fabricated records first, compare traces below, at and
above each limit. Include missing scale, conflicting grade and location,
an independent concession, a reopened decision and a replacement rule.
Reconcile the history after backup and restore. Verify the escalation route
when a different authorized supervisor is unavailable.

The profile maps the human outcome to the manual fields below. A case
keeps the original outcome separately, so a visible concern can accompany
an unassessable view. Cases with findings or unresolved observations request
a second review on protected stations.

| Observation | Proposed handling | Existing manual case fields |
|---|---|---|
| An unexpected line is visible in the agreed region and could be a scratch. | Point to the region and request human reinspection. Do not infer severity from appearance. | `Scratch` with `Undetermined` severity. This is a suspicion. |
| A line could be glare, finish grain or residue. | Keep the outcome unresolved. Ask for review under the agreed viewing conditions. | `Unclear` with `Undetermined` severity if the observation can be documented. |
| The agreed view is adequate and no defect is visible in the inspected region. | Record only the limited observation. Continue the existing quality process. | `No visible defect` with `None` if applicable. Never use this for an obscured view or another defect. |
| The view is blurred, saturated or incomplete, or the identity is doubtful. | Do not record a negative scratch result. Use the existing manual procedure. Reacquire only when authorized and traceable. | No forced scratch label. Stop the affected workflow when evidence cannot be trusted. |
| A different defect is visible but no scratch is suspected in a fully assessed region. | Refer the other defect under the applicable procedure. | Record the actual finding where supported. Never select `No visible defect` for this part. |

[Manual inspection](../interface.md#manual-inspection-5g8) supports
`MetalParts` without AI. A saved case retains only a crop.
A clear crop cannot establish coverage of the entire required face.
The built-in second review requires a [protected station](../local-demo.md#enroll-a-new-inspection-station)
from the start and a different signed-in supervisor. The second reviewer can
see the first observation. This is operational follow-up. It cannot substitute
for [blind review](../interface.md#blind-review-5j), independent reference
labels or a final disposition procedure. For this workflow, use
owner mode only for synthetic demos.

If the role, permission, crop context, linkage or station state is missing,
stop this path and use the established manual process. Do not save an
unapproved crop or silently clear a case. If the reviewers disagree, preserve
both observations and escalate under the agreed procedure. Do not train on
the result or use it as an adjudicated label by default.

## Evidence needed before an AI study

The quality lead should first agree which physical findings a human should
review. A suspected scratch and an independently confirmed scratch answer
different questions. Preserve the reason for an inconclusive reading.

- For future operational planning, count unique eligible parts, referrals,
  unassessable views, retakes, unresolved cases and completed reviews
  separately. Record the time from presentation to referral and from referral
  to a human response. Do not drop interrupted work from the workload record.
- For any later approved study, collect independent evidence about **both**
  flagged and unflagged parts. Reviewing flags alone cannot reveal missed
  scratches. Report unknown reference outcomes separately. Do not treat
  generic anomaly scores, two agreeing operators or an absent flag as truth.
- Separate the three initial outcomes by independent reference status
  (positive, negative or unresolved). A negative observation on a reference-positive part
  is a miss. Report inability to assess separately with its eventual human
  outcome. Never count abstentions as correct detections or remove them
  from workload totals. A zero denominator gives no estimate.
- Keep the error cost, false-alarm tolerance and time budget open until
  supplied by the responsible roles. No numeric defect threshold, calibration
  set, sample allocation or evaluation run is defined here.

**Exit from discovery.** The owner and quality lead must agree the decisions
above, the manual fallback and a documented stop rule. A separate data
eligibility decision and approval are required before 5F-B. A supervised AI
pilot at [roadmap rank 12](../roadmap.md#next-work-after-v31) additionally
requires acceptable independent validation and site approval.

## Δελτίο πρώτης χρήσης

**FactoryVision AI — Metal Surface Inspection** · Σχεδιασμός για μία
οικογένεια επίπεδων μεταλλικών εξαρτημάτων. Ως πρώτο παράδειγμα επιλέξαμε
πλάκα αλουμινίου με ομοιόμορφο ματ φινίρισμα. Το πραγματικό εξάρτημα και η
όψη ελέγχου παραμένουν προς επιβεβαίωση από την παραγωγή και την ποιότητα.

**Στήσιμο** · Αυτόνομος πάγκος, ένα ακίνητο τεμάχιο κάθε φορά, σταθερή
κάμερα από πάνω και ελεγχόμενος φωτισμός με ρυθμιζόμενη γωνία. Κρατάμε
σταθερές τις συμφωνημένες ρυθμίσεις κατά τη σύγκριση τεμαχίων.

**Στόχος** · Επισημαίνουμε πιθανή ορατή γρατζουνιά για ανθρώπινο επανέλεγχο.
Την τελική απόφαση παίρνει εξουσιοδοτημένος άνθρωπος. Δεν γίνεται αυτόματη
αποδοχή ή απόρριψη. Ο χειριστής καταχωρίζει τη δική του παρατήρηση.

**Στην εφαρμογή** · Από την Επιθεώρηση ενεργοποίησε τη χειροκίνητη
λειτουργία, διάλεξε MetalParts και μετά «Ματ αλουμίνιο · επίπεδη πλάκα».
Με φορτωμένη εικόνα άνοιξε τη «Ρύθμιση σταθμού». Η διακεκομμένη γραμμή
ορίζει την περιοχή μέτρησης. Η συνεχής ορίζει το απόσπασμα που μπορεί
να αποθηκευτεί με ξεχωριστή συγκατάθεση. Έλεγξε και την προβολή χωρίς
σημάνσεις. Οι τιμές φωτεινότητας 250–255 δείχνουν σχεδόν λευκά σημεία.
Την πιθανή αντανάκλαση την επιβεβαιώνει ο χειριστής.

**Πρότυπη εικόνα · V1.1** · Στη δοκιμή χρησιμοποίησε συνθετική εικόνα
με διακριτές ακμές σε δύο κατευθύνσεις. Άνοιξε την «Πρότυπη εικόνα»,
έλεγξε το βήμα μέτρησης και επίλεξε «Ορισμός προτύπου». Αντικατάστησε
την εικόνα στην ίδια είσοδο και επιβεβαίωσε την άδεια χρήσης της νέας
λήψης. Θετικό X σημαίνει δεξιά και θετικό Y κάτω. Έλεγξε και οπτικά τη
θέση, τη φωτεινότητα, την αντίθεση ακμών και τα σχεδόν λευκά σημεία.
Αν η θέση είναι αβέβαιη ή υπάρχει υπέρβαση, διόρθωσε τις συνθήκες και
επανάλαβε τη λήψη. Το πρότυπο μένει μόνο στη συνεδρία. Η «Αφαίρεση
προτύπου» διατηρεί τις ρυθμίσεις και ακυρώνει την τρέχουσα παρατήρηση.
Η εκκαθάριση της επιθεώρησης αφαιρεί και τα δύο.

**Χάρτης διαφορών επιφάνειας · V1.2** · Μετά τον ορισμό προτύπου,
φόρτωσε νέα λήψη με τις ίδιες ρυθμίσεις και επιβεβαίωσε την άδεια χρήσης.
Στην «Προβολή προτύπου» επίλεξε «Επικάλυψη» ή «Μόνο χάρτης».
Η σύγκριση γίνεται στην κοινή περιοχή μετά την εκτίμηση της μετατόπισης.
Οι διαγραμμισμένες άκρες μένουν εκτός μέτρησης. Ο πίνακας 3 × 3 δείχνει
τη μεγαλύτερη απόλυτη διαφορά φωτεινότητας σε κάθε τμήμα της τρέχουσας
περιοχής. Αν η θέση είναι αβέβαιη ή υπάρχει υπέρβαση ορίου, διόρθωσε τις
συνθήκες και επανάλαβε τη λήψη.

Δοκίμασε την «Αφαίρεση διάμεσης μεταβολής φωτεινότητας» μόνο για να
δεις την επίδραση ομοιόμορφης αλλαγής φωτισμού. Μπορεί να κρύψει και
εκτεταμένη αλλαγή της επιφάνειας. Έλεγξε ξανά με την επιλογή ανενεργή.
Στη μικρογραφία χάνονται λεπτές γραμμές και μπορεί να τονιστούν ακμές
από κακή ευθυγράμμιση. Πριν καταγράψεις παρατήρηση, έλεγξε την αρχική
εικόνα χωρίς σημάνσεις. Ο χάρτης δεν τεκμηριώνει ύπαρξη ή απουσία
γρατζουνιάς και δεν αποθηκεύεται με την υπόθεση.

**Επισήμανση ευρήματος · V1.3** · Για ύποπτη γρατζουνιά, επίλεξε ένα
απόσπασμα μέσα στην περιοχή ελέγχου. Βεβαιώσου ότι διακρίνεις το σημάδι
στο ίδιο το απόσπασμα. Η σμίκρυνση σε έως 256 pixel ανά πλευρά μπορεί
να κρύψει μια λεπτή γραμμή. Αν χρειάζεται, επίλεξε μικρότερη περιοχή.

1. Ενεργοποίησε την «Επισήμανση ευρήματος» και πάτησε «Επεξεργασία
   γραμμής στο απόσπασμα». Ο τύπος προκύπτει από την πρώτη παρατήρηση.
2. Σύρε για το πρώτο τμήμα ή πάτησε διαδοχικά 2–32 διαφορετικά σημεία.
   Με το πληκτρολόγιο χρησιμοποίησε τα βέλη και το Enter. Στην «Εισαγωγή
   ακριβών συντεταγμένων» μπορείς να διορθώσεις το τελευταίο σημείο.
   Η πάνω αριστερή γωνία έχει συντεταγμένες (0, 0).
3. Έλεγξε τη γραμμή πριν επιβεβαιώσεις την αποθήκευση. Αλλαγή αποσπάσματος,
   ρυθμίσεων ή ευρήματος διαγράφει την πρόχειρη γραμμή. Η πρώτη αποθήκευση
   με γραμμή αναβαθμίζει το τοπικό αρχείο. Χρειάζεται συμβατή έκδοση και
   για την επαναφορά αντιγράφων.
4. Στις Αναφορές σύγκρινε το αρχικό απόσπασμα με τη σημειωμένη εκδοχή.
   Σε προστατευμένο σταθμό άλλος επόπτης καταγράφει χωριστά την παρατήρησή
   του και αν η θέση συμφωνεί, διαφέρει ή δεν μπορεί να επαληθευτεί.
   Η αρχική γραμμή παραμένει αμετάβλητη.

Το απόσπασμα, η γραμμή και η αξιολόγηση της θέσης λήγουν σε 30 ημέρες
από την πρώτη αποθήκευση. Η υπόθεση και οι παρατηρήσεις λήγουν σε 90.
Η επισήμανση δεν εγκρίνει το προϊόν ή τη χρήση των δεδομένων για εκπαίδευση.

**Μετρήσεις και εκτίμηση σοβαρότητας · V1.4** · Πάτησε «Έλεγχος
μετρήσεων» μετά το δεύτερο σημείο. Οι Αναφορές προβάλλουν τις ίδιες
μετρήσεις όσο διατηρείται η γραμμή.

1. Το μήκος διαδρομής ακολουθεί κάθε τμήμα της γραμμής. Η απόσταση άκρων
   μετρά την ευθεία ανάμεσα στην αρχή και το τέλος. Η γωνία αυτού του
   άξονα ξεκινά οριζόντια δεξιά και αυξάνεται δεξιόστροφα στο διάστημα
   [0°, 180°). Η θέση στο μέσο της διαδρομής σε pixel δίνεται ως ποσοστό
   της περιοχής ελέγχου. Έλεγξε μήπως το απόσπασμα κόβει το σημάδι.
2. Για χιλιοστά χρειάζεται κάθετη λήψη ή επαληθευμένη γεωμετρική διόρθωση.
   Επαλήθευσε με φυσικό πρότυπο στο ίδιο επίπεδο ότι οι άξονες είναι κάθετοι
   μεταξύ τους και ότι η κλίμακα κάθε άξονα ισχύει σε όλο το ίχνος. Δώσε
   δύο αποστάσεις μεταξύ κέντρων pixel στην αρχική ανάλυση, μία οριζόντια
   και μία κατακόρυφη, μαζί με τα αντίστοιχα χιλιοστά. Χρησιμοποίησε έως
   τρία δεκαδικά, με κόμμα ή τελεία και χωρίς διαχωριστικά χιλιάδων.
   Διαφορετικές κλίμακες μπορεί να αλλάξουν και τη γωνία.
3. Η δήλωση του χειριστή αφορά μόνο αυτή τη λήψη. Το λογισμικό δεν
   πιστοποιεί τη βαθμονόμηση, δεν διορθώνει προοπτική και δεν εκτιμά βάθος.
   Η σμίκρυνση του αποσπάσματος περιορίζει την ακρίβεια. Με ακατάλληλη
   όψη επίλεξε «Αδυναμία αξιολόγησης» και κράτησε μόνο τις τιμές σε pixel.
4. Κατέγραψε προσωρινή σοβαρότητα μόνο αν είσαι εξουσιοδοτημένος και
   έχεις εφαρμόσει εγκεκριμένη οδηγία εργασίας ή δείγμα σύγκρισης.
   Διαφορετικά άφησέ τη απροσδιόριστη. Το μήκος δεν καθορίζει αυτόματα
   σοβαρότητα. Η αρχική υποψία παραμένει χωριστή. Για σύγκριση με την
   κρίση του δεύτερου αξιολογητή απαιτείται συμφωνία σε τύπο και θέση.
   Διαφωνία παραπέμπεται για ανθρώπινο έλεγχο.
5. Οι τιμές βαθμονόμησης και η προσωρινή εκτίμηση λήγουν με τη γραμμή
   στις 30 ημέρες. Η πρώτη αποθήκευση με αυτά τα στοιχεία απαιτεί συμβατή
   έκδοση V1.4 για ανάγνωση και επαναφορά. Πριν από χρήση σε πάγκο
   επαλήθευσε τις μετρήσεις με γνωστά μήκη σε διαφορετικά σημεία και
   διευθύνσεις, με περισσότερους από έναν χειριστές.

#### Έλεγχος επαναληψιμότητας μετρήσεων

Στη V1.5 χρησιμοποίησε την **Επιθεώρηση** με χειροκίνητη λειτουργία,
MetalParts και το προφίλ επίπεδης πλάκας ματ αλουμινίου. Για δοκιμή
λογισμικού χρησιμοποίησε συνθετική εικόνα. Ενεργοποίησε τον **Έλεγχο
επαναληψιμότητας μετρήσεων**. Η εναλλαγή λειτουργίας καθαρίζει το
προσχέδιο και την επιλογή περιοχής. Δεν δημιουργείται υπόθεση.

1. Επαλήθευσε την κλίμακα στους δύο άξονες σε όλη την περιοχή ελέγχου.
   Διάλεξε ευθύγραμμο σημάδι γνωστού μήκους που δεν χρησιμοποιήθηκε για
   τη βαθμονόμηση. Άφησε περιθώριο γύρω από τα άκρα του. Με την **Έναρξη
   τριών μετρήσεων** κλειδώνουν η περιοχή, η κλίμακα και το γνωστό μήκος.
2. Σημείωσε τα δύο άκρα με σύρσιμο, πάτημα, βέλη και Enter ή με ακριβείς
   συντεταγμένες. Πάτησε **Καταγραφή μέτρησης**. Επανάλαβε άλλες δύο φορές
   στο ίδιο σημάδι. Οι προηγούμενες χαράξεις παραμένουν κρυφές.
3. Σύγκρινε το μέσο μήκος με το γνωστό μήκος και έλεγξε και τις τρεις
   τιμές. Θετικό σφάλμα σημαίνει μεγαλύτερη μέτρηση από το γνωστό μήκος.
   Αρνητικό σημαίνει μικρότερη. Έλεγξε το μέγιστο απόλυτο σφάλμα, το
   εύρος και την τυπική απόκλιση του δείγματος. Σύγκρινε επίσης τα μέσα
   και τις γωνίες των γραμμών για τυχόν επιλογή άλλου σημαδιού.
4. Με **Έλεγχο άλλου σημαδιού** μπορείς να δοκιμάσεις άλλες θέσεις και
   διευθύνσεις στην ίδια εικόνα, έως εννέα ολοκληρωμένες σειρές. Η εφαρμογή
   δεν επιβεβαιώνει ότι τα σημάδια είναι διαφορετικά. Η **Ακύρωση τρέχοντος
   σημαδιού** διατηρεί τις ολοκληρωμένες σειρές και αυξάνει τον μετρητή
   ακυρώσεων. Η **Επανεκκίνηση ελέγχου** καθαρίζει όλες τις σειρές και την
   κλίμακα. Αν έχεις δικαίωμα εξαγωγής μπορείς να κατεβάσεις το αριθμητικό
   JSON πριν από την έξοδο. Φύλαξέ το με ασφάλεια.

Η μέτρηση αφορά την επαναληψιμότητα της χάραξης στην ίδια εικόνα. Η
μικρή διασπορά δεν εγγυάται σωστή κλίμακα. Για διαφορετικό χειριστή,
τοποθέτηση ή λήψη χρειάζεται χωριστός έλεγχος.

Πριν από χρήση σε πάγκο, ο υπεύθυνος ποιότητας πρέπει να επιβεβαιώσει
το πραγματικό πρότυπο και τα σημεία αναφοράς. Μετρήστε χωριστά τις
διαφορές από επανατοποθέτηση, φωτισμό και αλλαγή χειριστή. Η σύγκριση
δεν πιστοποιεί βαθμονόμηση ούτε αναγνωρίζει γρατζουνιές.

**Χάρτης επιφάνειας · V1.6** · Δοκίμασε σε συνθετική εικόνα δύο κοντινά
σημάδια και ένα τρίτο σε άλλη περιοχή του ίδιου εξαρτήματος.

1. Ολοκλήρωσε το εύρημα 1 και επίλεξε **Προσθήκη άλλου ευρήματος**.
   Για το δεύτερο σημάδι χρησιμοποίησε το ίδιο απόσπασμα. Για το τρίτο
   επίλεξε **Χρήση άλλης περιοχής** και ρύθμισε τα όρια X και Y.
   Κάθε νέο απόσπασμα χωρά σε 128 × 128 px. Το άθροισμα των περιοχών,
   μαζί με τις επικαλύψεις, δεν μπορεί να ξεπεράσει το 75% του κάδρου.
2. Χάραξε κάθε γραμμή χωριστά και πάτησε **Προσθήκη στον χάρτη**.
   Επιτρέπονται έως πέντε ευρήματα. Χρησιμοποίησε χιλιοστά μόνο αν
   επαληθεύτηκαν και οι δύο κλίμακες σε όλες τις θέσεις. Κάθε εκτίμηση
   σοβαρότητας χρειάζεται δικά της εγκεκριμένα κριτήρια και επιβεβαίωση.
3. Από την **Επιλογή ευρήματος** έλεγξε αριθμό, θέση, μήκος και ακριβές
   απόσπασμα πριν εγκρίνεις τη διατήρηση. Μετά την αφαίρεση ενός
   ευρήματος οι επόμενοι αριθμοί αλλάζουν. Η πρώτη αποθήκευση χάρτη
   απαιτεί υποστήριξη V1.6 για τη βάση και τα αντίγραφά της.
4. Στις **Αναφορές** τα κενά τμήματα δεν έχουν αποθηκευμένη εικόνα.
   Διαφορετικός επόπτης ελέγχει χωριστά τη θέση κάθε γραμμής. Η δεύτερη
   παρατήρηση, η διερεύνηση αιτίας και η επανεπιθεώρηση αφορούν το
   εύρημα 1. Ο χάρτης και οι γραμμές λήγουν μαζί με τα αποσπάσματα στις
   30 ημέρες. Η υπόθεση λήγει στις 90 ημέρες.

Πριν από πιλοτική χρήση συμφωνήστε πώς μετράτε διακεκομμένες γραμμές και
διασταυρώσεις. Ο χάρτης δεν αποφασίζει αν θα απορριφθεί το εξάρτημα.

Για τη V1.7 άνοιξε **Αναφορές → Στατιστικά → Άνοιγμα ανάλυσης επιφάνειας**.
Διάλεξε **Δύο παρτίδες** με την ίδια ρύθμιση. Έλεγξε τους κωδικούς των
τεμαχίων, τον προσανατολισμό και το κάδρο με βάση ανεξάρτητη καταγραφή.
Αν υπάρχει αμφιβολία, άφησε κενό το πεδίο επιβεβαίωσης και κατέγραψέ την.
Έλεγξε μία γραμμή κοντά σε όριο ζώνης και δύο γραμμές του ίδιου τεμαχίου
μέσα στην ίδια ζώνη. Για τις δύο γραμμές περιμένουμε δύο ευρήματα και
ένα τεμάχιο στη ζώνη. Από την **Επιλογή ζώνης** έλεγξε ένα αριθμημένο
εύρημα ανά παρτίδα με το **Άνοιγμα αρχικού ευρήματος**.

Στη V1.8, στις **Έγκαιρες προειδοποιήσεις**, έλεγξε πρώτα τους
**Κανόνες προειδοποίησης και κάλυψη παρτίδων**. Δοκίμασε τον ίδιο τύπο
ευρήματος στην ίδια ζώνη σε 1 από τα 5 προηγούμενα και σε 4 από τα 5
τελευταία χαρτογραφημένα τεμάχια. Πρόσθεσε άλλη παρτίδα με 2 στα 5.
Περιμένουμε αύξηση στην πρώτη παρτίδα και επανάληψη μεταξύ παρτίδων.
Στα **Τεμάχια της σύγκρισης** αντιπαράβαλε τους χρόνους και τους αριθμούς
ευρημάτων με ανεξάρτητη καταγραφή. Άνοιξε τις αρχικές χαράξεις από τις
δύο πεντάδες. Συζήτησε με τον υπεύθυνο ποιότητας τις εκκρεμείς θέσεις,
τις περιττές προειδοποιήσεις και τα μοτίβα που χάθηκαν. Η απουσία
προειδοποίησης δεν αποτελεί έγκριση παρτίδας.

Στη V1.9, άνοιξε την **Αναφορά ποιότητας και δελτίο επιθεώρησης**.
Εκτύπωσε τις δύο σελίδες σε κάθε γλώσσα σε εγκεκριμένο χώρο. Έλεγξε τον
κωδικό αναφοράς, τις πέντε θέσεις και τις μονάδες με και χωρίς κλίμακα.
Επανάλαβε με ακατάλληλη εικόνα και με διαφωνία στη δεύτερη παρατήρηση.
Επιβεβαίωσε ότι το προσχέδιο παραμένει ανυπόγραφο. Συμφωνήστε ποιος
μπορεί να το συμπληρώνει, να το φυλάσσει και να το καταστρέφει.

Στη V1.10, από το **Άνοιγμα ροής ποιότητας**, ελέγξτε πρώτα με συνθετικές
υποθέσεις τις τιμές κάτω, πάνω και ακριβώς στο όριο. Δοκιμάστε απουσία
κλίμακας, διαφωνία στη βαθμίδα ή στη θέση, τεκμηριωμένη εξαίρεση από άλλο
επόπτη, διόρθωση απόφασης και αλλαγή έκδοσης. Συγκρίνετε το ιστορικό μετά
την επαναφορά. Συμφωνήστε ποιος αποφασίζει αν απουσιάζει ο αρμόδιος επόπτης.
Πριν από ενεργοποίηση επιβεβαιώστε την ίδια οδηγία για όλο το προφίλ.

Άφησε τα προαιρετικά όρια κενά μέχρι να υπάρχουν συμφωνημένες τιμές.
Χωρίς μετρήσιμη αντίθεση ακμών, με παραβίαση ορίου ή χωρίς επιβεβαίωση
ορατότητας, η μόνη διαθέσιμη έκβαση είναι «Αδυναμία αξιολόγησης».
Οι ρυθμίσεις διατηρούνται για συμβατές λήψεις με ρητή επιλογή. Με δικαίωμα
εξαγωγής μπορείς να αποθηκεύσεις το αρχείο JSON χωρίς εικόνες. Η πρώτη
αποθήκευση υπόθεσης αναβαθμίζει το τοπικό αρχείο χειροκίνητων ελέγχων.
Παλαιότερες εκδόσεις δεν διαβάζουν τη νέα μορφή.

| Έκβαση | Παράδειγμα | Χειρισμός με τη σημερινή φόρμα |
|---|---|---|
| Αδυναμία αξιολόγησης | Αντανάκλαση κρύβει τμήμα της όψης, η εικόνα είναι θολή ή η γραμμή παραμένει αμφίβολη. | Αν μπορούμε να καταγράψουμε την αμφιβολία, επιλέγουμε «Ασαφές» και «Απροσδιόριστη» σοβαρότητα. Η υπόθεση μένει ανοιχτή για ανθρώπινο έλεγχο ή νέα λήψη εφόσον επιτρέπεται. |
| Ύποπτη γρατζουνιά | Διακρίνεται ασυνήθιστη γραμμή που μοιάζει με γρατζουνιά. | «Γρατζουνιά» και «Απροσδιόριστη» σοβαρότητα. Ζητάμε επανέλεγχο. Μια επόμενη καθαρή λήψη δεν ακυρώνει αυτόματα την υποψία. |
| Δεν διακρίνεται γρατζουνιά | Φαίνεται καθαρά όλη η συμφωνημένη περιοχή χωρίς ύποπτη γραμμή. | «Χωρίς ορατό ελάττωμα» μόνο αν δεν διακρίνεται ούτε άλλο ελάττωμα. Διαφορετικό εύρημα καταγράφεται χωριστά. Ο έλεγχος ποιότητας συνεχίζεται. |

Ελέγχουμε πρώτα την ταυτότητα του τεμαχίου και αν φαίνεται όλη η απαιτούμενη
περιοχή. Αν υπάρχει ύποπτη γραμμή αλλά η αντανάκλαση κρύβει άλλο σημείο,
η συνολική έκβαση είναι «Αδυναμία αξιολόγησης». Περιγράφουμε τη γραμμή και
τη θέση της στο αίτημα ανθρώπινου επανελέγχου. Μετράμε το τεμάχιο μία φορά.
Δεν συνδέουμε το εύρημα με τεμάχιο αβέβαιης ταυτότητας.

Το «Αίτημα δεύτερης αξιολόγησης» απαιτεί προστατευμένο σταθμό και διαφορετικό
επόπτη. Ο επόπτης βλέπει την πρώτη παρατήρηση. Η διαδικασία αυτή δεν παρέχει
ανεξάρτητη ετικέτα αξιολόγησης του μοντέλου.

### Φύλλο προετοιμασίας με τον υπεύθυνο ποιότητας

Ξεκινήστε με τις [τέσσερις γραπτές απαντήσεις](first-use-eligibility.md#πρώτη-συζήτηση-με-την-ποιότητα).
Η ματ πλάκα είναι παράδειγμα σχεδιασμού. Δεν έχουν επιλεγεί πραγματικό
εξάρτημα ή εγκεκριμένα όρια.

| Τι χρειάζεται να συμφωνηθεί | Κατάσταση |
|---|---|
| Πραγματικό εξάρτημα, φινίρισμα, όψη, όρια περιοχής και εξαιρέσεις | Ανοιχτό |
| Μικρότερη γρατζουνιά που χρειάζεται επανέλεγχο και παράδειγμα φυσιολογικού σημαδιού κατεργασίας | Ανοιχτό |
| Συνθήκες αποδεκτής λήψης και πότε σταματούν οι επαναλήψεις | Ανοιχτό |
| Κόστος και ανοχή για χαμένες γρατζουνιές, περιττούς επανελέγχους και αδιευκρίνιστες περιπτώσεις | Ανοιχτό |
| Χρόνος ανά τεμάχιο, φόρτος βάρδιας και χρόνος απόκρισης του επόπτη | Ανοιχτό |
| Χώρος, αρμόδιοι, αναπλήρωση, δικαιώματα, κριτήρια διακοπής και επιστροφή στη χειροκίνητη διαδικασία | Ανοιχτό |

Για την πρώτη συζήτηση αρκεί περιγραφή του εξαρτήματος, της όψης και ενός
φυσιολογικού σημαδιού. Δεν χρειάζονται φωτογραφίες ή κωδικοί παραγωγής.
Η υπάρχουσα διαδικασία ποιότητας συνεχίζει να ισχύει. Δεν ξεκινά επιτόπια
δοκιμή με αυτό το δελτίο.
