# Interface and visual interpretation

The application has eight workspaces: Overview, Inspect, Compare, Batch Inspection,
Reports, Model Catalog, Research and Demo. Use Overview to choose a category and
understand model availability. Inspect supports manual inspection or one model.
Compare aligns outputs from
multiple compatible methods. Batch Inspection uses one model sequentially on up to
20 images. Reports retains that completed batch until it is cleared or the user
leaves the Batch Inspection / Reports pair. Catalog cards and the synthetic Demo
work without model files. Research presents recorded results with their limitations.

The default V3 workbench uses a white canvas, dark text, cobalt actions and an underline
for the active workspace. Warning, error and success states retain their native
roles and text. Disabled controls stay visible. A muted surface separates
supporting information from actions. Diagnostic values use tabular figures.
Narrow screens stack columns. Wide tables scroll inside their own region.

## Appearance and accessibility (V3.3)

Choose **Light** or **Dark** next to **EN / ΕΛ**. The choice applies to the
current browser session, including sign-in, all workspaces and restricted
views. It survives a station sign-out along with the language. A new session
starts in English with the light theme. Switching themes keeps the current
frame, permission, review draft and report section. Submit account forms
before switching. The normal rules for clearing work still apply.

- Use Tab or Shift+Tab to reach a group. Move focus with the arrow keys
  and press Space to select the language or theme. Look for an outline on
  the focused control and an underline on the selected display option.
  A workspace change moves focus to the new heading.
- On tablets and narrow windows, use **Workspace** and **Category** in
  the header. At phone widths the two fields stack. The report section
  choices wrap into two rows. Tables and magnified images can scroll locally.
- In Models, when a table extends beyond its container, press Tab to reach
  **Experiment metrics** or the expanded **Registry summary**. Use the left
  and right arrow keys to reach the other columns. Tab moves to the next
  control. A table that fits has no extra tab stop.
- In Inspect, Compare or Batch, focus **Upload** and press Enter to open
  the file chooser. In Greek the same button is named **Μεταφόρτωση**.
  Each file's name and size are grouped with its **Remove** (×) button.
  Focus that button and press Enter to remove just that file.
- In Inspect, press **Alt+I** to open or close [Pixel detail](#inspect-pixel-detail).
  Tap **Left**, **Right**, **Up** or **Down** for one-pixel steps.
  Buttons stop at the edge of the source.
  **Add files** replaces a single upload in Inspect. Save results first.
- In manual inspection, use the X and Y range sliders or drag on the image.
  Pinch zoom is allowed on the drawing surface. If the browser cancels a
  drag, the previously selected region is restored.

**Ελληνικά** · Διάλεξε **Φωτεινό** ή **Σκούρο** δίπλα στη γλώσσα. Με το
πληκτρολόγιο πάτησε Tab, επίλεξε με τα βέλη και επιβεβαίωσε με το διάστημα.
Στα **Μοντέλα**, αν ο πίνακας δεν χωράει, πάτησε Tab για να φτάσεις στις
**Μετρικές πειράματος** ή στην ανοιχτή **Σύνοψη μητρώου**. Με τα βέλη
αριστερά και δεξιά βλέπεις τις υπόλοιπες στήλες. Με Tab συνεχίζεις στο
επόμενο στοιχείο. Για επιλογή αρχείου πάτησε Enter στη **Μεταφόρτωση**.
Για να αφαιρέσεις ένα αρχείο, πήγαινε με Tab στο **Remove** (×) δίπλα στο
όνομά του και πάτησε Enter. Στην **Επιθεώρηση**, με **Alt+I** ανοίγεις
και κλείνεις τη **Λεπτομέρεια εικόνας**. Μετακίνησε το πλαίσιο κατά ένα
pixel με **Αριστερά**, **Δεξιά**, **Πάνω** ή **Κάτω**.
Η αλλαγή θέματος διατηρεί τη θέση του πλαισίου και τις μετρήσεις.

The interface sets the document language to English or Greek and respects
reduced motion. It uses 44 CSS px targets for core actions and 48 CSS px
on compact screens or when a coarse pointer is available. These are layout
targets. Physical touch, screen reader speech and genuine browser zoom at
200% and 400% require attended checks. Native browser dialogs, some Streamlit
controls and the plotting surface can use their own colors. The theme only
changes the interface around images, maps and inspection evidence.

## Greek and English (V3.2)

Choose **EN** or **ΕΛ** beside the FactoryVision AI name. The selector is
available before sign-in, in each role and in all eight workspaces. Use Tab to
reach the language group and Space to activate a focused option. A new browser
session starts in English. A station sign-out clears inspection data and keeps
the language of that session. Passwords and unsubmitted account forms are
outside the draft workflow.

| English | Ελληνικά | English | Ελληνικά |
|---|---|---|---|
| Overview | Επισκόπηση | Inspect | Επιθεώρηση |
| Compare | Σύγκριση | Batch | Μαζικός έλεγχος |
| Reports | Αναφορές | Models | Μοντέλα |
| Research | Έρευνα | Demo | Επίδειξη |

Changing the language keeps the current workspace, frame, selected source,
consent, inspection settings, report section and review fields. **Save human
review** (**Αποθήκευση αξιολόγησης**) remains the step that commits an edit.
Existing clear, navigation, sign-out and expiry rules still apply. Language
selection never starts a model or grants access.

**Ελληνικά** · Πάτησε **ΕΛ** δίπλα στο λογότυπο. Η αλλαγή γλώσσας διατηρεί
την εικόνα, τις επιλογές και τις πρόχειρες σημειώσεις της αξιολόγησης. Για να
καταχωρίσεις την απόφασή σου, πάτησε **Αποθήκευση αξιολόγησης**. Πριν αλλάξεις
χώρο, έλεγξε την προειδοποίηση για τα δεδομένα που θα χαθούν. Η επιλογή
**EN** επαναφέρει τα αγγλικά.

The app formats display readings such as 75.47 as 75,47 in Greek. It preserves
station codes, account IDs, entered notes, UTC timestamps, model IDs, stored
numbers and machine-readable exports. The browser and Streamlit supply some
native file, camera, date, number and accessibility controls. Their built-in
text and input conventions can remain in English. Research documents and
source citations retain their original wording.

For contributors, keep the English source label and its Greek display text in
`src/factoryvision/app/el.json`. Keep widget keys and options independent of the
language. Use `language.message` to translate the template before inserting
opaque identifiers. Escape HTML values at the original call site. Restrict
`language.Literal` to already prepared display text. Exercise both directions
in `tests/test_language.py` with synthetic fixtures.

## Operations dashboard (V3.1)

**Overview** is the starting point for operators and supervisors. On an
unenrolled local workspace, **Overview mode** switches between Inspection,
Supervision and Research evidence. All three are views for the same local
owner. For separate permissions, use [inspection accounts](#inspection-accounts-5g7).
Protected stations choose the home screen from the signed-in role.

| Role | Starting point | First actions |
|---|---|---|
| Operator | Operator dashboard | Open Inspect for a preview or a model, **Manual without AI** for a human observation, or **Open Batch** for multiple inputs. **Find a product** opens the exact-code search. |
| Supervisor | Supervisor dashboard | Select a visual assignment or a second review. Open its case first in Reports. Expand **Work by team** or enable **Show saved trends**. |
| Researcher | Research evidence | Pick a category and two different methods from the packaged registry. Check image and pixel metrics, their denominators, protocol and source fingerprints. |
| Reader | Saved inspections | Browse and search retained records with read-only controls. |
| Administrator | Inspection access | Manage station accounts and review activity. Check the last file comparison. |

The dedicated researcher account has no station data access, uploads,
exports or model execution. Operators and supervisors retain the existing
Research and Models workspaces. Historical metrics describe their recorded
datasets. Missing metrics are explained, and the registry read time is
separate from any experiment date.

### Supervisor counts

- **Team assignments** covers all retained visual cases across product
  groups. Pending includes overdue work. A deadline is overdue after its
  UTC date. Pending work is ordered by deadline, priority and age.
  Requests without an assignment follow in age order. Reopenings count
  recorded events on retained cases. Reopening one case twice counts twice.
- **Second reviews** covers retained manual cases. Pending requires an
  active request and a live crop. Eligible excludes the signed-in
  supervisor's own cases. Median wait measures elapsed time from the first
  observation to the second, including idle time. It is unavailable without
  completed reviews. The observation count includes both observations.
- Opening a case checks the current version and permissions again. If it
  changed, refresh Overview and choose again. A link never approves an action.
- **Show saved trends** reads two consecutive seven-day periods ending at
  the displayed UTC time. Both include their start and exclude their end.
  The most recent 500 runs per period are included. A warning identifies
  incomplete totals. Unsaved runs and manual observations are excluded.
  This switch leaves the history recording preference unchanged.
- Compare contributes one input and one result per method. Flags count
  positive indications among results with a defined flag. A flag cannot
  confirm a defect. Linked inputs show coverage among scored inputs. The
  item count groups by product, lot and serial across views within each
  period. Unlinked inputs have no inferred identity. Missing records cannot
  establish zero production. The dashboard draws no shift or defect-rate
  conclusions from these counts.

### Station Health Center

Open **Station Health Center** in **Overview** or, for administrators, in
**Inspection access**. The center stays inside the current route. Back
returns to the dashboard or account management.

| Tool | Local owner | Supervisor | Administrator |
|---|---|---|---|
| Status | Yes | Yes | Yes |
| Operations | Yes | Yes | — |
| Releases | Yes | — | Yes |
| Recovery status | Examples only | — | Live check |
| Recovery tests | Yes | — | Yes |
| Data custody | Yes | Yes | — |

The owner is the single user of an unenrolled workspace. The other
inspection roles have no center entry. Access to technical checks does
not expose saved inspections. Changing the overview mode never changes
the account's permissions.

1. Open **Status**. Check free space and the recorded backup comparison.
   A source checkout may show **Unverified**. For a release check, use a
   separate wheel installation and the **Approved build ID** from the
   release custodian. Choose **Verify installation**. A matching local
   package record alone leaves the reference pending.
2. Open **Operations** and select **Try sample incident**. The six fictional
   windows show why work stays on hold after the latest rate recovers.
   This example leaves the station summary untouched. For your own review,
   enter the independent reference under Status, then use **Download
   template**, complete the JSON offline and select **Check windows**.
   The table under **Window counts** gives counts and a textual comparison
   with the limit. Counts determine breaches before rounding. Choose EN
   or ΕΛ before downloading the incident checklist.
3. For release comparisons, recovery exercises or proposal checks, follow
   the [station guide](protocols/station-maintenance.md#in-the-app).
   These checks never install a release, restore a live backup, operate
   equipment or approve data use.

Under **Releases → Check runtime packages**, the owner or administrator
can inspect the current Python environment without choosing wheel files.
The counts cover expected packages, matching notice files, differences
and additional distributions. The first table shows items needing separate
attention. Expand **All expected packages** for the full list and expected
versions. A missing separate notice can be part of the baseline. A match
does not clear redistribution. Run this check again after any changes.

For 5G.12.1 open **Recovery status → Check restored station** as the
administrator on the isolated destination. The Recovery Status Center
checks the protected data and initial account policy on request. After a
successful read it shows the activation time in UTC and counts by role.
Run the check again after a rerender. The result is never cached. The
owner view uses examples only. When sign-in fails, open **Cannot sign in
after a restore?** on the login screen and follow the
[offline procedure](protocols/inspection-backup-v1.md#check-a-destination-after-an-interruption).
Keep the copy, key and independent fingerprint outside the browser.

Under **Recovery tests → Run handoff simulation**, select a **Practice
scenario**. Check the pending number and expand **Events so far**. Choose
the next action and select **Check my answer** to see a hint or the rest
of the original sequence. **Final handoff results** reveals all four
outcomes separately. **Try again** clears the answer. Switching
language keeps your place. Changing the scenario starts a fresh attempt.
Running the simulation again resets the picker to **Duplicate request**.
See the [four cases](protocols/offline-readiness.md#6b-simulated-handoffs).

Under **Recovery tests → Test supervisor restart**, the app stops a test
supervisor at five points. A new process inspects the saved evidence for
each case. Expect three manual starts and two holds. The sender-only test
above it keeps its supervisor alive. Neither test sends a real request.
Switching tools or changing the installed identity clears all three
recovery test results. The next rerender also discards a proposal check
if the UTC date has changed since the check began. Check the proposal
again to see how much time remains.

**Refresh checks** reads the local installation and storage again. Operations
shows the last submitted check in this session until the input, reference
or installation identity changes. There is no background collection.
**Clear session checks** resets the center. Back, leaving Overview, switching
category or signing out also clear center results. Downloads remain with
their custodian.

### Station checks

**Refresh status** reruns the dashboard. Each source is read separately.
The dashboard shows available workspace drive space and the existing file
readiness checks for the selected category. These checks do not test model
execution. The basic strip shows only storage and backup status to
readers and administrators. Administrators can open the separate technical
checks above.

The dashboard never starts the camera. After a validated camera still in
Inspect, choose **Use reading on dashboard** to retain only the time,
dimensions, brightness and edge contrast for this session. The timestamp
belongs to the capture received by the app. A reading can become stale and
cannot establish current connectivity or calibration. Uploads do not update
it. **Forget camera reading**, station sign-out and a new session clear it.

**Inspection backup** shows the last successful [cold file comparison](../SECURITY.md#inspection-station-recovery)
in this station's record, in UTC. The station flags subsequent account or
inspection changes, including expiry. A missing or unusable timestamp shows
**Unverified**. This observation is historical. It cannot confirm present
custody, independent verification, retention compliance or a working restore.
The 6A synthetic backup is separate.

## Inspection accounts (5G.7)

The default launch directory remains a single-owner workspace. On a
[protected Windows station](local-demo.md#enroll-a-new-inspection-station),
sign in with an **inspection** ID and password. A diagnostic account in
Demo cannot unlock this screen. Never share an ID between operators.

| Operation | Reader | Operator | Supervisor | Administrator | Researcher |
|---|---|---|---|---|---|
| Browse saved runs, cases, maps, retained crops and assignments | Yes | Yes | Yes | No | No |
| Inspect, compare, run batches, save readings and review observations | No | Yes | Yes | No | No |
| Retain a visual or manual case with explicit permission | No | Yes | Yes | No | No |
| Record a post-repair view and conclusion on a traced case | No | Yes | Yes | No | No |
| Record a suspected or unknown cause on an unconfirmed case | No | Yes | Yes | No | No |
| Confirm a cause, revise a confirmed result or view cause analysis | No | No | Yes | No | No |
| Request a second review when saving a manual case | No | Yes | Yes | No | No |
| Add the requested second observation as a different account | No | No | Yes | No | No |
| Assign a team, change status, resolve or reopen | No | No | Yes | No | No |
| Pin or renew a reference, delete saved runs or cases | No | No | Yes | No | No |
| Export inspection history, batch reports, readings and reviews | No | No | Yes | No | No |
| Manage inspection accounts and view recent activity | No | No | No | Yes | No |
| Compare packaged evidence on the research dashboard | No | No | No | No | Yes |
| View station-wide assignment and trend summaries in Overview | No | No | Yes | No | No |
| Verify a separate inspection backup from the local console | No | No | No | Yes | No |

Readers start in **Saved inspections**. Operators and supervisors have the
eight workspaces. The inspection role applies across the station, including
cases from other teams. Team numbers organize work and confer no permissions.
Synthetic practice, public model cards and hypothetical cost scenarios are
separate from inspection exports. Existing consent, model availability,
confirmation, retention and stale-selection checks still apply.

Administrators can add, disable or replace access for a non-admin account.
**Replace access** issues a new password, sets the selected role and enables
the account again. Verify the current ID and role before confirming. Old
sessions lose access. A station supports 64 accounts including the initial
administrator. In **Show activity**, a reference is a short digest of a
target ID or the ID of an account being managed. An authorization event
shows that a check passed. It cannot prove a prediction or download completed.

Sessions last 15 minutes from sign-in. Five wrong attempts pause that
account for a minute. Before handing over, choose **Sign out of station**
and wait for the empty sign-in form. This clears session results, uploads,
drafts, review notes and the separate diagnostic session. Saved runs and
cases remain. Signing out inside diagnostics only ends that login.
Close the browser between shifts and protect any files already downloaded.

## Inspect pixel detail

After loading a valid Cashew or MetalParts image in **Inspect**, choose
**Pixel detail** or press **Alt+I**. Choose a window size and use the X
and Y sliders to inspect the original pixels. An arrow key moves the
origin by one pixel. Direction buttons below the sliders provide the same
step without dragging. A fixed axis means the entire image fits along it.
The caption gives inclusive pixel indices. A yellow outline on a separate
overview shows the position of the window.

The view can scale to the screen. It takes its sample before the ordinary
preview is reduced to 1024 px. It cannot change the image, mark a defect,
record a case, run a model or grant permission. Brightness and focus
readings still describe the whole frame. **Back to preview** or the same
shortcut closes detail. Replacing the frame, clearing it or leaving Inspect
resets detail. The regular enlargement and pan controls remain available.

## Report sections

**Reports** opens in **All**, with a horizontal section selector. Use
Tab to reach the selector and the arrow keys to move between choices.

| Section | Contents |
|---|---|
| Daily work | Trace search, saved inspection history, manual and visual cases and Defect Memory |
| Statistics | Human findings, lot comparisons, reviewer agreement and the cost simulator where permitted |
| Research | AI Dataset Manager and the current batch report, subject to station permissions |

Opening a case from the Statistics section takes you to Daily work. The
case is checked again for changes. The dashboard still opens the selected
queue first. The selector does not change station permissions. Leaving a
section discards its temporary registration marks or dataset draft. Save
any pending review edits before switching. A completed batch remains
available under Research during section changes.

### AI Dataset Manager

The local owner or a signed-in inspection supervisor can open **Reports →
Research → AI Dataset Manager**. In Greek, use **Αναφορές → Έρευνα →
Διαχείριση δεδομένων AI**. Choose a task before entering data. Switching
tasks clears pending work.

- **Practise with examples** uses six generated records. Try **Physical
  item in two splits**, expand **Plan a group move** and inspect the
  locked and editable rows. Choose **Development**, move both linked
  rows and record the second practice version for this session.
- **Review a version** checks the cumulative JSON against separate
  receipts. Select a revision to browse its records and annotations.
- **Build a proposal** opens the [5K workflow](dataset-builder.md).
  Check access, permitted retention and evidence with the custodian first.
  Only new images can be added. Changing a group's destination requires
  a separate rights check and clears final confirmation.
- **Aluminium Evidence Register** (**Μητρώο τεκμηρίων αλουμινίου**) opens
  the [13 outstanding checks](dataset-builder.md#aluminium-evidence-register).
  Select **Responsible role** (**Υπεύθυνος ρόλος**) and expand a check
  to see what is missing, what is known and the source. **Download report
  (PDF)** (**Λήψη αναφοράς (PDF)**) includes all checks matching the filter
  in the current language, even when collapsed.
- The searchable **Dataset task** (**Εργασία συνόλου δεδομένων**) picker
  keeps the proposal tools and lists the ten 5K.1 steps in order. A line
  under it identifies the step and scope. Changing tasks clears the draft
  and practice state. **Check primary source eligibility** carries only the
  public primary source into step 10.
- **AI Training Foundation** (**Προετοιμασία εκπαίδευσης AI**) offers
  [four preparation views](dataset-builder.md#ai-training-foundation).
  Review eight source descriptions or rehearse intake checks.
  In **Dataset V1** (**Σύνολο δεδομένων V1**), select a label format and
  scenario, then inspect generated rows and the versioned class mapping.
  **Check CPU preprocessing** (**Έλεγχος προεπεξεργασίας στην CPU**)
  is available only for complete pairs. Changing format or scenario
  starts at row 1 and clears the CPU result. Leaving this view also
  clears the result. **CPU comparison** (**Σύγκριση CPU**) offers a
  fixed recipe and an explicit **Compare CPU batches** action. Inspect
  timings and tensor sizes or export the current report. Changing
  comparison profile or leaving the view clears the measured report.
  A failed rebuild removes the previous download. Changing language
  preserves a valid result. Exports use English JSON.
  The station remains offline. Acquisition is a separate custodian action.
- **AI Training Engine & Experiment Lab** (**Μηχανή εκπαίδευσης AI και
  εργαστήριο πειραμάτων**) offers [three local exercises](dataset-builder.md#experiment-lab)
  and a [shape comparison view](dataset-builder.md#experiment-review).
  In **Shape search** (**Αναζήτηση σχημάτων**), advance one step or
  run the comparison. Inspect a pair of outlines, reopen a session
  version or export the JSON. **Experiment review** (**Ανασκόπηση
  πειραμάτων**) shows completed searches. Choose **Run all nine settings**
  (**Εκτέλεση και των 9 ρυθμίσεων**) for all 18 comparisons. **Compare two
  settings** (**Σύγκριση δύο ρυθμίσεων**) changes the displayed pair.
  The JSON and Markdown exports cover the entire review. Keep the digest
  separately. In an empty session, open **Reopen a saved review**
  (**Άνοιγμα αποθηκευμένης ανασκόπησης**), supply the JSON and its digest,
  then choose **Verify and reopen** (**Επαλήθευση και άνοιγμα**).
  In **CPU batch rehearsal** (**Δοκιμή
  παρτίδων στη CPU**), choose a label format and run three epochs.
  Select a batch size to see where each group starts. In **Windows stop
  checks** (**Έλεγχος διακοπής στα Windows**), expand **Proposed study
  limits** (**Προτεινόμενα όρια μελέτης**) to see the draft separately
  from the smaller tests. **Run Windows stop checks** (**Εκτέλεση ελέγχου
  διακοπής στα Windows**) starts five short synthetic processes in sequence.
  Only a complete series offers a JSON download. Save the result and
  record the digest before retrying or switching exercises. None of the
  three exercises starts training.
- **Dataset Source Registry** (**Μητρώο πηγών δεδομένων**) compares
  [five public descriptions](dataset-builder.md#dataset-source-registry).
  Choose **Primary source** (**Κύρια πηγή**) and optionally **Compare with**
  (**Σύγκριση με**). Selecting Fraunhofer exposes its 13 open checks.
  **Download source review (JSON)** (**Λήψη ελέγχου πηγών (JSON)**) saves
  only the selected public records in English. No files are imported.
- **Bulk Dataset Import** (**Μαζική εισαγωγή δεδομένων**) rehearses
  [whole batches of generated files](dataset-builder.md#bulk-dataset-import).
  Try **Batch with errors** (**Παρτίδα με σφάλματα**). For manual selection
  enter **Expected file count** (**Αναμενόμενο πλήθος αρχείων**) first.
  Only a complete, valid batch can add metadata to this practice session.
- **Label Harmonization** (**Εναρμόνιση ετικετών**) shows the
  [original labels and common categories](dataset-builder.md#label-harmonization)
  of twelve fictional views. Use **Review imported labels** (**Έλεγχος
  ετικετών εισαγωγής**) inside a completed bulk exercise for just that
  session. **Only views needing review** (**Μόνο λήψεις προς έλεγχο**)
  filters both the list and the JSON. Original codes and wording remain
  unchanged in Greek. All decisions about parts remain with people.
- **Duplicate and Leakage Detection** (**Έλεγχος διπλοτύπων και διαρροής
  δεδομένων**) compares [synthetic pairs](dataset-builder.md#duplicate-and-leakage-detection).
  Check both images and their provenance. **Keep linked views together**
  (**Διατήρηση συνδεδεμένων λήψεων στο ίδιο υποσύνολο**) compares
  hypothetical layouts. **Check imported views for leakage** (**Έλεγχος
  διαρροής στις εισαγόμενες λήψεις**) limits the exercise to the current
  confirmed practice import. A JSON download covers all groups in that
  exercise. It grants no study access or split assignment.
- **Image Quality and Resolution Management** (**Ποιότητα και ανάλυση
  εικόνων**) compares a [generated 5 MP plate](dataset-builder.md#image-quality-and-resolution-management)
  with a smaller frame and four overlapping tiles. Use **Included tiles**
  (**Επιλεγμένα τμήματα**) to test incomplete coverage. **Simulate a
  one-pixel mask shift** (**Δοκιμαστική μετατόπιση της μάσκας κατά ένα
  pixel**) checks mask alignment. The JSON describes the active exercise
  in source pixels. Physical dimensions and study approval stay unavailable.
- **Dataset Balancing** (**Εξισορρόπηση δεδομένων**) compares
  [plate counts and proposed weights](dataset-builder.md#dataset-balancing)
  by defect, source, finish or origin. **Add four repeat views of P01**
  (**Προσθήκη τεσσάρων επαναληπτικών λήψεων της P01**) divides the same
  plate probability among more views. Calibration and evaluation counts
  stay fixed. In a completed bulk exercise **Check imported plate counts**
  (**Έλεγχος πλήθους εισαγόμενων πλακών**) reports only counts and holds.
- **Development, Calibration & Independent Evaluation** (**Ανάπτυξη,
  βαθμονόμηση και ανεξάρτητη αξιολόγηση**) opens the
  [group exercise](dataset-builder.md#practice-group-allocation).
  Select **Development** for V01–V04 and **Calibration** for V09
  or choose **Load a valid example** (**Φόρτωση έγκυρου παραδείγματος**).
  Review the reserved and excluded groups. **Lock practice plan**
  (**Κλείδωμα δοκιμαστικού σχεδίου**) freezes this session's choices
  and enables a JSON receipt. The exercise never assigns imported data.
- **Dataset Analytics Dashboard** (**Πίνακας ανάλυσης δεδομένων**)
  opens the [fixed example](dataset-builder.md#dataset-analytics-dashboard).
  To inspect your own exercise without clearing it, select **Show locked
  plan analytics** (**Ανάλυση κλειδωμένου σχεδίου**) beside the lock or
  **Show import analytics** (**Ανάλυση εισαγωγής**) after confirming a
  generated batch. **Inspect selected records** (**Προβολή επιλεγμένων
  εγγραφών**) shows the rows behind the counts. **Reset analytics filters**
  (**Επαναφορά φίλτρων ανάλυσης**) restores all rows in the current exercise.
- **Dataset Versioning & Reproducibility** (**Εκδόσεις και αναπαραγωγή
  δεδομένων**) opens a [six-view rehearsal](dataset-builder.md#dataset-versioning-and-reproducibility).
  **Record new provenance** (**Νέα καταγραφή προέλευσης**) issues a
  separate record for a newly approved version. **Reproduce a version**
  (**Αναπαραγωγή έκδοσης**) checks the selected version against the
  custodian's receipts. Recovered JSON contains private thumbnails.
- **Scientific Eligibility Report** (**Αναφορά επιστημονικής καταλληλότητας**)
  opens the [public evidence review](dataset-builder.md#scientific-eligibility-report).
  Choose **Source** (**Πηγή**) and **Study purpose** (**Σκοπός χρήσης**).
  **Responsible role** (**Υπεύθυνος ρόλος**) filters the screen. Each PDF
  or JSON includes all 14 checks for the selected source and purpose.

## Model Management Center

In **Models**, choose **Open Model Management Center**. In Greek, use
**Μοντέλα → Άνοιγμα κέντρου διαχείρισης μοντέλων**. Select a catalog
method to view its record. Expand **Results for this exact registration**
to see which observations belong to that method. Local file availability
does not validate the current runtime or support a new evaluation.

The local owner and inspection supervisors can
[compare registry exports or rehearse a rollback](model-catalog-demo.md#model-management-center).
Changing the task clears its temporary comparison or exercise. Leaving
the catalog, changing category or signing out clears the center.

## Pre-shift check (5E.4)

Use **Inspect → Pre-shift check** with an approved reference part, the same
fixture, the same view and a permitted frame. The guide also works with
manual inspection. Uploads are rehearsals and cannot verify live camera
conditions. Physical trials require an operator and approved framing.
An input must be at least 64 pixels on each axis.

1. For the first shift a supervisor or local owner chooses **Start a reference**.
   Later, choose **Compare with card** and select the previous private shift
   JSON. Confirm the card's origin and the physical part against the station
   record. The checksum detects accidental edits. It cannot authenticate
   the author or prove that this is the latest copy.
2. Enter the numeric identifier assigned to this setup and the consecutive
   shift sequence, both from 1 to 99999999. A setup includes the same part,
   camera, orientation, background and fixture. A comparison requires the
   same number, category, source and dimensions and the next sequence.
   If a shift is missing, find its card or obtain a newly approved baseline.
3. Adjust the horizontal and vertical ranges to outline the whole part in
   the preview. Keep background on each side. The box is independent of
   any manual defect crop. Record exposure and focus modes only when known
   for this frame. Leave **Unknown** if the current mode is uncertain.
   The guide neither reads device identifiers nor applies camera settings.
4. Compare the current readings with the reference and the preceding
   completed shift. For the first comparison the reference itself is the
   preceding shift. Measurements use the original validated image. The
   table shows luma and neighbour edge RMS inside the box, mean luma and
   standard deviation outside it, and centre and size as frame percentages.
   Deltas are current minus earlier. Position and size changes are percentage
   points. Check setup changes, framing, shadows and automatic modes before
   interpreting differences. Edge contrast alone cannot establish focus.
5. The operator can compare. A supervisor or local owner can explicitly
   approve and download a card. It carries the fixed reference and at most
   one later reading. Keep it private and pass it to the next shift through
   the station's approved process. Changes to the image, position or modes
   require fresh approval. Leaving Inspect clears the session controls.

There is no automatic production release, threshold adjustment, inspection
run, calibration certificate or retained image in this workflow.

## Virtual Inspection Lab

Open **Demo → Virtual Inspection Lab** before generating a demo, or use the
shortcut on an empty **Inspect → Upload** screen. Both open the same exercise
inside Demo. Leaving Inspect clears its setup. The header category does not
select a model or change the simulated metal.

1. Select **Clean plate → Difference map** with all effects at zero. The
   grayscale frames should match. Keep the same specimen ID and finish.
   Try **Single scratch**, **Round dent**, **Scuffed patch**, **Three
   scratches** or **Mixed marks**. **Show mark locations** adds numbered
   guides to the specimen preview only.
2. Compare **Specimen** and **Clean reference**. Both use the same generated
   grain. The clean view stays fixed while you vary the light, reflection,
   blur, noise or position. Change one value at a time. Compare the applied
   shift with the estimate. The difference map uses the Metal comparison
   grid. Bright regions may also come from the simulated capture. Striped
   margins have no matching pixels. Uncertain alignment withholds the map.
3. Choose **Measure a scratch**. For three scratches, pick the number first.
   Trace the two ends in either direction by dragging, using arrows and Enter,
   or adding two points under **Enter exact coordinates**. The crop is
   192 × 192 pixels. Coordinates start at zero at its top left. The answer
   key under **Generated positions and lengths** distinguishes crop inputs
   from positions in the full 768 × 480 frame.
4. For a check with a known answer, reset, set the angle to **0°** and keep
   the length at **120 px**. Enter **(36, 96)** and **(156, 96)**. Both errors
   should be zero. Move both points down by four pixels. The length still
   matches, but the largest endpoint error becomes **4 px**. The signed
   length error is your length minus the generated length. Integer endpoints
   can shift that length slightly from the slider target. Blur and glare may
   hide a mark without changing the original geometry.
5. To repeat a trial, use the same ID and settings in the same version.
   Changing the plate, effects or selected scratch clears the trace. Changing
   views keeps it. **Reset experiment** restores defaults. Closing the lab,
   switching workspace or changing category clears the exercise.

The lab uses generated pixels in the current session. It needs no camera,
uploaded file or model. It adds no inspection, visual memory, report or
dataset row. Normal station access and expiry checks still apply on workbench
reruns. Measurements are in pixels only. These exercises cannot establish
real-world accuracy or satisfy [physical acceptance](protocols/metal-scratch-review.md).

**Γρήγορη άσκηση.** Άνοιξε **Επίδειξη → Εικονικό εργαστήριο επιθεώρησης**.
Κράτησε τη μία γρατζουνιά στα **120 px**, όρισε γωνία **0°** και επίλεξε
**Μέτρηση γρατζουνιάς**. Στο απόκομμα πρόσθεσε τα σημεία **(36, 96)** και
**(156, 96)**. Περίμενε μηδενικό σφάλμα και στα δύο πεδία. Αύξησε μόνο την
αντανάκλαση και δοκίμασε ξανά με το χέρι. Τα σημεία της άσκησης παραμένουν
στη συνεδρία. Η φυσική δοκιμή με πραγματικό τεμάχιο εκκρεμεί.

## Physical Testing Wizard

Open **Overview → Physical Testing Wizard**. The seven steps follow the
[Metal V1 first-use sheet](protocols/metal-scratch-review.md). The wizard
records declarations and figures typed by the user. It never opens a
camera, reads images or retrieves cases. It cannot verify that an operator
attended, that two codes represent independent lots or that a part is safe.

**Start rehearsal** uses fabricated data only. **Fill example numbers**
is available at numerical steps. These examples are arbitrary practice
values. A local owner can only rehearse. A signed-in operator or supervisor
at a protected station can also start a separate attended worksheet after
confirming presence and permission. Obtain site approval first. Record
the decision and real identifiers in the independent site log.

1. **Scope and permissions.** Agree the six first-use parameters. Set
   the error, range and handling budgets before examining results.
   Enter whole numbers, including an explicit zero when appropriate.
   Changing a number clears the stage confirmations.
2. **Bench and golden reference.** Check identity, framing, light and the
   fresh view against the approved [reference](#golden-reference-and-calibration).
   Record the setup externally before leaving Inspect. The attended shortcut
   opens manual MetalParts on Upload. It grants no capture permission.
3. **Scale and repeatability.** Take a fresh view and use the
   [three-reading check](#measurement-verification-and-repeatability).
   Transcribe the independent known length and one triplet in whole μm.
   The signed errors equal reading minus known length. The largest absolute
   error or range above its limit stops the worksheet and preserves the
   series. Check unrounded source data, uncertainty and other planned
   series separately before proceeding. Stop when precision is inadequate.
4. **First lot.** Use an anonymous local number. Reconcile distinct parts
   against three exclusive outcomes. An obscured view takes priority.
   Keep retakes and review wait separate from the initial count.
5. **Second lot.** Use a different anonymous number and the same setup.
   Check for repeated parts across lots using the independent log. Mean
   handling time above budget prompts review. It cannot reject a part.
6. **Agreement and warnings.** Use independent observations recorded
   before discussion. Check the [maps](#defect-analytics-and-spatial-heatmaps),
   missed patterns, unnecessary warnings, exceptions and unresolved parts.
   Agreement counts paired observations minus disagreements. It cannot
   establish accuracy or substitute for independent reference labels.
7. **Quality handover.** Reconcile both languages of the two-page report,
   the instruction revision and open work. The last step leaves attended
   trials awaiting site review. Only site quality can document a decision
   under the applicable procedure. A rehearsal cannot satisfy V1 Final.

**Record step** keeps confirmed values until refresh, sign-out or session
expiry. Protected sessions last 15 minutes. Keep the approved site log
current even when several sessions are needed. Return through Overview
after visiting Inspect or Reports. Unrecorded inputs are lost when leaving
the form. **Pause trial** also drops those fields. Resume only after
checking permissions and unchanged conditions. When a prerequisite is
lost, select a stop reason, stop the trial and acknowledge fallback once in
use. A stopped worksheet cannot resume. To correct a recorded step, preserve
the original externally and explicitly discard and restart the worksheet.

An owner can download a rehearsal. On a protected station only a supervisor
can download JSON. This private, unsigned snapshot includes the mode,
recorded declarations and figures, interruptions, stop reason, fallback
and remaining steps. It contains no images or account names. It cannot
restore a session. Protect copies under the site's access and disposal rules.
The usual station expiry and download access checks continue to apply.

**Γρήγορη πρόβα.** Άνοιξε **Επισκόπηση → Οδηγός φυσικών δοκιμών → Έναρξη
πρόβας**. Πάτησε **Συμπλήρωση ενδεικτικών τιμών**, επιβεβαίωσε τους
ελέγχους του υποθετικού σεναρίου και πάτησε **Καταγραφή σταδίου**.
Δοκίμασε παύση και συνέχιση. Στο τρίτο στάδιο, με γνωστό μήκος 10.000 μm
και όριο 50 μm, δοκίμασε τρίτη μέτρηση 10.100 μm. Ο οδηγός θα κρατήσει
την υπέρβαση και θα σταματήσει πριν από τις παρτίδες. Για πλήρη πρόβα
ξεκίνησε νέο δελτίο με τις ενδεικτικές τιμές. Η φυσική αποδοχή εκκρεμεί.

## Metal Surface Inspection

Open **Inspect → Manual inspection**. Choose **MetalParts** in the product
picker and **Matte aluminium · flat plate** under **Surface profile**.
Choose a permitted frame. The standard manual profile remains available.
This workflow records a human observation without running a model.

1. Open **Station setup**. The dashed rectangle is the inspection area.
   Adjust X and Y in percentages of the original frame. The area starts
   at the full image and must cover at least two pixels on each axis.
   Record the angle above the plate only if known. This changes no hardware.
2. Set optional limits for mean brightness, minimum edge RMS and maximum
   near-white area. Leave unknown fields blank. Use up to two decimals.
   These settings belong to a bench and have no effect on model thresholds.
   No industrial limits have been validated.
3. Use **Pin setup for next part** to reuse settings on matching frames in
   this session. After saving, the source returns to Upload. Select Camera
   yourself to resume a camera setup. Clearing the inspection, switching
   profiles or leaving the workspace removes the pin. **Save setup JSON**
   requires export permission. **Load setup JSON** accepts the same profile,
   source and image dimensions. Verify its origin and physical setup.
   A loaded file takes precedence over a pin. Pin edits to reuse them.
4. Check the original under **View without markings**. Readings come from
   the full-resolution inspection area. Brightness uses 8-bit luma. Edge RMS
   measures local contrast, which can vary with focus, texture and noise.
   The near-white percentage counts pixels at luma 250–255. A white object
   may look bright without glare. A reflection may also fall below 250.
   Inspect the actual surface. Full-frame readings remain separate.
5. Confirm the part and orientation. If identity is uncertain, stop.
   With no measurable edge contrast, a breached limit or an unconfirmed
   view, only **Unable to assess** is available. If a possible scratch is
   visible in this situation, mark it in the crop and request human review.
   For an adequate view choose **Suspected scratch**, **No visible scratch**
   or **Unable to assess**. Always record another visible defect separately
   from a negative scratch observation. No result accepts or rejects a part.
6. The solid rectangle is the evidence crop. Keep a suspected scratch inside
   the inspection area. Changing the setup or crop requires confirmation
   again. On a protected station a finding or unresolved case requests a
   different supervisor automatically on save. Owner mode has no such queue.
   Use the existing human process if the supervisor or crop cannot resolve it.
   Open the saved case in Reports to see the original outcome and settings.

**Compatibility.** The first surface case adds a table to the manual store.
Older builds cannot open this upgraded store or restore its new backups.
Keep an appropriate recovery point before using an existing station.
See [storage](../SECURITY.md#owner-mode-storage) and the
[first-use sheet](protocols/metal-scratch-review.md).

### Golden reference and calibration

1. In the matte aluminium profile, start with a permitted view of a part
   independently checked as good. Use synthetic frames during development.
   Include distinctive stationary features on the part along both axes.
   Check for glare, focus and correct orientation before proceeding.
2. Expand **Golden reference**. Check the sampling step and measurable range.
   Optionally set a maximum absolute displacement per axis in original pixels,
   an absolute brightness change and a maximum drop in edge RMS. Leave these
   blank until the site has measured repeatability. Confirm the reference
   and choose **Set golden reference**. This pins the setup and starts a
   fresh observation. It does not create a case or update an AI model.
3. Replace the image in the same input without clearing the inspection.
   Confirm permission for the new frame. The source, dimensions, inspection
   area, angle and all setup limits must still match. An identical grayscale
   area cannot serve as a new observation with this reference active.
   A different area alone cannot prove a different part or a new acquisition.
4. Compare the grayscale areas and signed changes. Positive X points right
   and positive Y points down. Values are estimates on the displayed grid.
   Near-white differences use percentage points. All readings use the fixed
   original area. Movement, finish and noise can also affect contrast.
   Confirm alignment visually even at zero estimated shift. A stationary
   background can dominate and large movements can produce false matches.
5. If the position is uncertain or a change exceeds a limit, restore the
   view and retake. While this comparison is active the form only offers
   **Unable to assess** in that situation. The underlying station checks
   always apply. No comparison certifies focus, identifies a scratch or
   authorizes release. Check the original and make a human observation.

**Remove golden reference** clears the reference and the current observation
while keeping the setup. Use this before replacing a reference. Upload
references survive **Next manual inspection**. Saving a camera case returns
to Upload and drops the camera reference. Stopping the camera, changing
source, profile, product, mode or workspace, clearing the inspection, signing
out or ending the session clears the reference. The reference, comparison
limits and comparison results are absent from setup JSON, cases and backups.
The [implementation notes](architecture.md#matte-aluminium-profile) describe
the algorithm and its limits.

### Surface difference visualization

After [setting a reference](#golden-reference-and-calibration), load a new
permitted frame and confirm its use. In **View golden reference** open
**Surface difference map**. It requires a different view, the same setup,
a usable shift estimate and no image quality or comparison failures.
When a warning prevents comparison, check the original and retake the frame.
Never loosen limits to make a map appear.

1. **Overlay** blends differences into the current grayscale inspection
   area. Adjust opacity or set it to zero to see the grayscale overlap.
   Diagonal stripes mark edges without a corresponding reference sample.
   They are excluded from the calculations.
2. **Map only** shows absolute luma differences on a fixed colour scale.
   The labelled stops are 0, 8, 24, 64, 128 and 255+. Small changes are
   easier to see in this view. The overlay fades smaller differences and
   blends the colours with the image. No colour is a defect category.
3. Check the overlap percentage and mean absolute difference. The 3 × 3
   table gives the largest difference in each third of the current area.
   A single noisy sample can dominate a cell. Check the original image
   before selecting the manual crop.
4. To explore a uniform change in light, use **Subtract median brightness
   change**. Inspect the signed amount shown beside the readings. The
   adjustment can suppress broad surface changes. Switch it off to compare
   with the original differences. It cannot correct reflections or shadows.

The map uses the same small sample grid as placement estimation. Resizing
may erase narrow lines. Small alignment errors can produce bright outlines.
Neither a bright area nor an empty map establishes the presence or absence
of a scratch. The controls reset on image replacement. No map, overlay or
adjusted reading is stored with the manual observation.

### Interactive defect annotation

1. In **Inspect → Manual inspection → MetalParts**, select **Matte aluminium
   · flat plate**. Check the original image, confirm permission and complete
   the quality checks. Select a crop wholly inside the inspection area.
   Record a named finding such as **Suspected scratch**. The first
   observation supplies the line's type. A clear or unclear observation
   alone has no line. A quality warning still limits the manual outcome.
2. Switch on **Annotate finding** and follow **Edit line on crop**.
   The enlargement uses the exact RGB crop to be saved, at most 256 pixels
   per side. Widen very narrow crops. If a fine mark has disappeared, adjust
   the region or leave annotation off. A reference image is optional.
3. Drag the first segment or tap successive points along the mark. On the
   keyboard, focus the crop, move with the arrow keys and press Enter to
   add a point. Use **Enter exact coordinates** to add or replace the last
   point. The top left pixel is (0, 0). X increases right and Y down.
   **Line coordinates** lists the points in order. **Undo last point** and
   **Clear line** are available until saving.
4. Use 2–32 distinct points for one line. Check both endpoints against the
   original crop. Changing the image, region, setup or finding, or turning off
   annotation, discards the draft. Confirm permission for the final crop,
   line and observation, then choose **Save manual case**. Saving the first
   line upgrades the manual store. Older builds cannot read the upgraded
   store or backups containing it.
5. In **Reports**, compare the unmarked crop with **Show marked crop**.
   On a protected station a different supervisor records a second observation
   and selects **Location matches**, **Location differs** or **Cannot verify
   location** before confirming. The original line stays unchanged. Agreement
   on type and severity can coexist with disagreement on location. Owner
   mode has no in-app second review.

The line and location review expire with the crop 30 days after the initial
save. The case and observations expire after 90 days. The line expresses a
human suspicion. On its own it gives no physical dimensions, automatic
disposition or approval to reuse the image or label for training.

### Defect measurement and severity assessment

After marking at least two points, follow **Review measurements** in Inspect.
In Reports the same readings appear on saved lines, including older ones
while their crop is available. The readout describes the line drawn by a
person. A short or incomplete trace can underestimate the extent of a mark.

1. **Traced length** sums the segments in original image pixels. **End to
   end** is the straight distance. The axis joins those ends and runs
   clockwise from horizontal right over [0°, 180°). Reversing the trace
   leaves this axis unchanged. The halfway point follows the pixel path.
   Its X and Y percentages refer to the inspection area. Expand **Position
   in original image** for the frame coordinates and original crop size.
   If a point touches the crop edge, check for missing portions.
2. Leave **Use physical calibration** off unless an independent physical
   standard was verified for this capture in the same plane. For each axis
   enter the span between pixel centres at original resolution and the
   corresponding distance in millimetres. Use whole pixels and positive
   distances with up to three decimals. A comma or a point marks decimals.
   Never enter thousands separators. Confirm perpendicular or validated
   rectified imaging with orthogonal axes and uniform scale along the
   trace. The app relies on that declaration. It cannot verify the setup,
   correct perspective or infer depth. A golden reference, matching image
   dimensions and DPI provide no scale. The displayed precision does not
   establish measurement accuracy.
3. Separate X and Y scales can change the physical angle. Read the
   millimetre row together with its own axis. Changes to reference values
   or the trace require renewed verification. Calibration applies to this
   capture only and never follows a setup pin or a setup file.
4. **Record a provisional severity** is optional. Only an authorized person
   with an approved work instruction or comparison sample should select
   Minor, Major or Critical and confirm applying the criteria. Leave it off
   when uncertain. No level is inferred from size. **Unable to assess**
   permits pixel readings only and leaves severity undetermined.
5. Saving with an incomplete option is blocked. Confirm the final selection
   or turn the option off. Reports preserves the initial observation and
   shows the provisional assessment separately. Compare the supervisor's
   severity only for the same finding type and a confirmed matching location.
   Disagreement needs human review. Follow the site procedure for disposition.

The first save with reference spans or a provisional assessment upgrades
the manual store. Use a compatible build for recovery. Both expire with
the line at 30 days. The two ordinary observations retain their original
90-day deadline. These options confer no training or production approval.

### Measurement verification and repeatability

Use **Inspect → Manual inspection → MetalParts → Matte aluminium · flat
plate**. Load a permitted image of a flat reference and switch on **Check
measurement repeatability**. Use generated fixtures for software rehearsal.
Changing modes discards the current draft and resets its region. Clearing a
manual inspection unchecks and disables permission until a frame is loaded. Remove any
golden reference first. Resolve image quality flags before continuing.

1. Verify horizontal and vertical spans in the original frame as for
   [physical measurements](#defect-measurement-and-severity-assessment).
   Verify both axes across the whole check area. The scale stays fixed
   for this image. Select one straight mark of independently known length.
   Never use a calibration span as the mark to verify. Include a margin on
   every side within the inspection area. Confirm visibility, independence
   and length. **Start three readings** locks the crop and known length.
2. Select both ends of that same mark by dragging, tapping, using the
   arrow keys and Enter, or typing coordinates. The two pixels must be
   distinct and inside the crop, away from its edges. Correct or undo
   before **Record reading**. Each reading starts with an empty overlay.
   Earlier traces and measurements remain hidden until all three are
   recorded. This reduces prompting. The exercise is not a blind study.
3. Check all three lengths, axes and midpoint locations. A signed error is
   measured length minus known length. Compare the mean error, largest
   absolute error, range, sample standard deviation and largest distance
   between midpoints. Even identical lengths can lie at different locations.
   The displayed precision does not quantify measurement uncertainty.
4. **Check another mark** starts a separate series in the same frame
   with the same scale. Choose another position or direction. Up to nine
   completed series are available. Numbers identify series only. The app
   cannot verify which physical marks were used. **Discard current mark**
   counts one unfinished series and keeps completed results. **Restart
   check** clears every series and the scale. Changing setup, permission,
   input or mode, leaving Inspect or signing out ends the check.
5. After a complete series, an owner or authorized supervisor can download
   [numeric JSON](../SECURITY.md#owner-mode-storage) for local review.
   Keep that file protected. No case, grade, station calibration or model
   result is created. Values never populate another capture or inspection.

Example with a generated mark of 10 mm and readings of 9.9, 10.0 and
10.1 mm gives a mean error of 0 mm, a worst absolute error of 0.1 mm,
a range of 0.2 mm and a sample standard deviation of 0.1 mm. A mean
error of zero alone cannot justify an acceptance decision. Repeat the
exercise separately for each person and capture. The check cannot measure
recapture variability, lens distortion, depth or operator agreement on its own.

## Multi-defect inspection and surface mapping

Use **Inspect → Manual inspection → MetalParts** and the matte aluminium
profile. Rehearse on a permitted synthetic image of one part. Complete the
[first line](#interactive-defect-annotation) and any [measurements](#defect-measurement-and-severity-assessment)
before opening **Surface map**. Finding 1 anchors the observation and the
case. A single line still works on its own.

1. Choose **Add another finding**. Select a type and mark a different line
   using the pointer or exact coordinates. A second scratch can share the
   first crop. Use **Use another region** and the two sliders for a distant
   mark. Keep each box within the inspection area. A new crop is limited
   to 128 × 128 px. The sum of distinct crop areas is limited to 75% of
   the original frame, counting overlaps. Reusing the same box costs no
   extra area.
2. Verify both scales for every new location before using millimetres.
   If uncertain, work in pixels from finding 1. Each grade needs its own
   human assessment against approved criteria. An unresolved view supports
   pixel traces only. A negative scratch observation precludes scratch
   lines. The map makes no inference or disposition.
3. Choose **Add to map** or **Cancel edit**. An open edit blocks saving.
   Check **Focus finding** against the unmarked crop, number, length,
   provisional severity and position. X and Y are the halfway point along
   the trace relative to the inspection area. Select a secondary finding
   to redraw or remove it. Removal renumbers subsequent entries. The limit
   is five including finding 1. An identical path, even reversed or with
   extra points along straight segments, is refused. Nearby lines still
   require human comparison.
4. Finish the first setup before adding lines. Changing the primary
   crop, observation, setup or scale, or clearing its line resets the map.
   Check permission for **all** listed crops. Confirm coverage of both
   scales across the final map if used. **Save manual case** creates one
   case. The first multi-finding save upgrades the store and requires
   V1.6 support for reading, backup, recovery and migration.
5. In **Reports**, select each finding to check its retained pixels, marked
   line and measurements. Blank areas have no retained image. The map is
   a location aid and the individual crop is the evidence. A different
   signed-in supervisor records an observation for finding 1 and one
   location verdict per line. Cause investigation and reinspection also
   concern finding 1. Additional findings have no separate reviewer grade.
   Crops, lines, map details and location verdicts expire together after
   30 days. The case and primary observations expire after 90 days.

## Defect analytics and spatial heatmaps

In **Reports → Statistics**, choose **Open surface analytics**. The local
owner or a signed-in inspection supervisor on a protected station can use
this view. Save a manual plate inspection with a traced finding to start.
Use **Refresh surface analytics** after another person updates the cases.

1. Select the surface setup. Check the image dimensions, inspection area,
   lighting settings and production details. With production codes, select
   all lots, one lot or two different lots side by side. Inspections without
   codes stay separate and may include the same physical part several times.
2. Select a finding type, provisional severity or only locations matched
   by a supervisor. The summaries and shared weekly table update immediately.
   Check **Counting and coverage** and the exclusions for each lot.
3. Before combining locations, verify equivalent parts, orientation and
   framing across the selected inspections. Leave the box clear if you
   cannot verify this. The totals remain available. A new selection or
   a change in the selected records requires a fresh check.
4. Read columns A–E from left to right and rows 1–5 from top to bottom
   within the inspection area. A line contributes at its midpoint along
   the path. Three lines from one inspection in C3 give three findings
   and a cell count of one. A second inspection in C3 makes it a repeated
   zone. The colour uses each lot's mapped baseline.
5. Under **Inspect a zone**, select C3, then choose a **Source finding**
   and **Open source finding**. Check the numbered trace in its manual case
   before investigating any apparent pattern.

See [how the counts work](reporting.md#manual-surface-analytics) for
retention, repeat inspections and the limits of these comparisons.

## Surface patterns and early warnings

The local owner or a protected station supervisor opens **Reports →
Statistics → Open surface analytics**. Select a setup with production codes
and check the orientation and framing. For comparable parts, confirm
alignment. **Early warnings** appears above the heatmaps. Use **Refresh
surface analytics** after another operator adds or reviews a case. Warnings
are calculated only while viewing the report. There is no background monitor.

1. Check **Warning rules and lot coverage**. Each lot needs five eligible
   mapped items. Ten allow a comparison with the previous five. A gap in
   coverage can prevent detection even when another lot has a warning.
2. Select a **Warning to inspect**. Check the zone, type, lot and counts.
   The same pattern can prompt a warning in more than one lot. Compare the
   columns for recent and earlier items. A missing group has no fraction.
3. Check pending locations and whether the supervisor filter is on.
   Review type and provisional severity separately from position.
   Change the filters to see how much the observations depend on them.
4. Open **Items behind the comparison** to reconcile save times in UTC,
   case prefixes and finding numbers. A dash means there is no matching
   line for that item. If the previous group has matching lines, use
   **Evidence group** to switch between the two groups. Select a
   **Warning finding** and use **Open warning finding** to inspect the
   original trace. If it changed or expired, refresh and check again.

These [exploratory rules](reporting.md#early-warning-rules) help decide
what to review. A warning cannot establish a cause, reject a part or stop a
line. The absence of a warning does not clear a lot.

## Metal quality report and inspection record

1. In **Reports → Daily work → Open manual cases**, select a saved matte
   aluminium inspection. Check the part and lot on the station. The local
   owner or a signed-in supervisor on a protected station can export while
   the original crop is retained (up to 30 days).
2. Expand **Quality report and inspection record**. Choose **EN** or **ΕΛ**
   in the app. Check the reference and the second observation. Confirm
   permission to handle copies, then choose **Download draft PDF**. Changing
   the selected revision or language requires fresh confirmation.
3. Check that the [two A4 pages](reporting.md#manual-metal-pdf) match the
   reference on screen. Print both at actual size. If either page is missing,
   the file is empty or the reference changed, discard the copy, refresh the
   case and check access before trying again.
4. The authorized reviewer checks the original evidence and local criteria.
   The blank fields on page two are for completion on paper under the site's
   procedure. The application cannot issue a certificate or record this
   signature. Protect every saved, printed or completed copy separately.

## Inspection workflow and quality rules

Open **Reports → Daily work → Open manual cases**. Select a saved matte
aluminium inspection and use **Open quality workflow**. The workflow concerns
the inspected area only. Keep the approved site procedure in force for
part identity, applicability of the instruction, release, rejection and
escalation. The app supplies no default limits, model verdict or release signal.

### Configure an instruction

1. In local owner mode, preview criteria without saving. On a protected
   station, a supervisor enters a unique instruction and revision code.
   Use 3–24 uppercase ASCII letters, digits or hyphens starting with a
   letter. Keep actual instructions, names and signatures off the form.
2. Select the maximum number of traces (0–5), maximum provisional grade
   (Minor or Major), and whether a physical limit is required for each
   trace. Enter a positive length in mm with up to three decimals using a
   comma or point. No physical limit means that only the length check is
   omitted. The count, grade and evidence checks still apply.
3. Check the preview and verify that the instruction applies across this
   station's **entire matte plate profile**. Do not mix parts needing
   different instructions. Only a supervisor with site authority may
   confirm and choose **Activate new rule**. **Configure a replacement rule**
   creates a new revision. Previous decisions become historical and every
   retained plate needs review again. Other product groups are unaffected.

### Review a case

Use **Open quality reviews only** to show live plate cases under an active
instruction without a current completed decision. This intersects the
second-review filter. Turn it off to inspect earlier actions or reopen a
completed decision. Check the actual item, production link, view, evidence
and applicable rule. Readers and operators can inspect the history. Only
a signed-in supervisor other than the original author can record actions.

| Evidence or current state | Human options |
|---|---|
| Missing production link, unusable view, pending or conflicting assessment, non-scratch finding, open cause investigation or repair | Hold for quality review or request a fresh inspection. A repair needs a separate fresh case. |
| Scratch without a trace, location disagreement, crop edge, absent or excessive grade, or missing required scale | Hold or request fresh inspection. A confirmed scratch above the severity limit can also require rework if the remaining evidence is complete. |
| Complete evidence and no exceeded limits | A supervisor may approve the inspected area. A confirmed scratch may also require rework. Hold and fresh inspection remain available. |
| Only the count or per-trace length exceeds the rule | Hold, request inspection, require rework or request a documented exception from a separate supervisor. |
| Area approval, exception or rework recorded | Choose **Reopen quality review** and record a reason before changing a current completed decision. |

For a graded scratch, the second reviewer independently assesses the primary
line. A different or undetermined grade blocks approval. The first
observation itself keeps its original undetermined severity. For additional
lines the independent check concerns location. A clear observation without
a requested second review still needs a different supervisor's explicit
action. Review of a suspected scratch always requires a second observation.

Choose **Quality action**, select its basis and explicitly confirm authority
and evidence. **Approve by exception** additionally needs a written concession
reference and confirmation covering the part and every exceeded limit. The
supervisor must differ from the original author, second reviewer and rule
issuer. There is no exception to evidence or severity requirements. Use
**Record quality action** and verify the resulting entry in **Quality history**.
If the case changes, refresh and reassess before submitting anything else.

Case history is available until case expiry or deletion. New actions stop
at crop expiry. The [station history](architecture.md#manual-quality-workflow-v110)
is bounded. Use the site procedure if a limit is reached, authority is
unavailable or the evidence is unsuitable.

## Manual inspection (5G.8)

1. Open **Inspect → Manual inspection**. Choose **General**, **Cashew**
   or **MetalParts** as the product group. No model files are required.
   Switching modes, groups, sources or workspaces clears the current input
   and unsaved observation.
2. Choose **Upload** or **Camera** and use one permitted, non-sensitive
   frame. Check brightness, edge contrast and dimensions. Confirm permission
   for the image. Never use official test data.
3. Drag a rectangle or adjust the start and end of both sliders with the
   arrow keys. The initial rectangle covers the middle half on each axis.
   Choose 1–75% on each axis and check **Selected region**. The case retains
   this primary crop, reduced to at most 256 pixels per side. Additional
   crops require the [surface map](#multi-defect-inspection-and-surface-mapping).
4. Choose **Defect type** and **Severity**. Use **No visible defect** for
   severity **None** or **Unclear** for **Undetermined**. On a protected
   station, select **Request second review** before saving if needed.
5. Confirm permission to retain the selected crop and observation, then
   choose **Save manual case**. Verify the short ID. The input clears.
   Choose **Open case in Reports** or **Next manual inspection**.

In **Reports → Manual cases → Open manual cases**, select the ID or filter
by **Awaiting second review only**. A different signed-in supervisor can
choose **Review this region**, inspect the retained crop, enter a second
observation, confirm and save once. The first observation is visible.
The case shows both accounts and UTC times. A difference in type or severity
shows **Observations differ**. Either observation marked **Unclear** makes
the comparison **Inconclusive**. Agreement does not establish a verified
label, a release decision or a model evaluation.

The local owner can save, browse and delete manual cases. A second review
requires a protected station from the start. Readers can browse saved
manual cases. On protected stations only supervisors can confirm deletion.
Up to 500 manual cases share a separate store. The crop and review window
expire 30 days after saving. Case details expire after 90 days, including
both observations. Opening or reviewing a case never extends either date.
Expiry runs on workbench reruns and store access. Refresh an idle page to
see changes. See [storage and backup limits](../SECURITY.md#owner-mode-storage).

Manual cases stay outside model history, visual retrieval and exports.
Saving a manual case is independent of the history switch.

## Product traceability (5G.9)

In **Inspect** (including manual mode), **Compare** or **Batch**, load
permitted inputs and turn on **Product traceability**. It starts off.
Use only approved, non-sensitive production codes. Personal data is
prohibited. The product code identifies the part type independently of the
model category. The production lot comes from the label. FactoryVision
assigns separate IDs to runs, batches and cases.

| Entry method | What to provide |
|---|---|
| Manual | Product code, production lot, serial number, line, shift, station and view. Change the default view `MAIN` for another angle. |
| QR | Paste decoded text or use a keyboard scanner with a complete label. |
| Barcode | Scan the serial and enter the remaining fields, or enable **Full label with all fields**. |

A complete label uses `FV1|product|lot|serial|line|shift|station|view`.
For example, `FV1|P42|LOT9|0007|L2|AM|S1|TOP` identifies serial `0007`
on line `L2`. Each field starts with an ASCII letter or digit and holds
1–32 ASCII letters, digits, dots, underscores or hyphens. Spaces are invalid.
Case and leading zeros matter. The selected method records how the operator
entered the text. The app does not decode camera frames, interpret GS1 data
or verify the physical label.

Check the decoded values before confirming. In Batch, match each accepted
preview to its original image number. Rejected files can leave gaps.
Manual and serial-only entries share line, shift and station. Clear
**Shared product and lot** for mixed lots or products. Full labels provide
all fields per image. A single Compare input keeps one link across models.
Incomplete entries block the action while traceability is on.

- Confirm the codes before running or saving. Changing a code requires a
  fresh check. Edits apply to the next run. Existing results keep their
  original assignments.
- With local history saving on, only scored inputs are linked to a saved
  run. With saving off, codes stay in the session unless you explicitly
  retain a visual case. Manual cases use their own save action.
- A link lasts as long as its own record. History lasts until deletion,
  manual cases last 90 days and visual cases follow their existing 90-day
  or 180-day reference policy with renewal. Crop expiry at 30 days keeps
  the link. Deleting a run leaves separately retained cases intact.
- **The first successful traced save upgrades that store.**
  Earlier builds cannot open the upgraded store. Old records remain
  unlinked. Owner storage is unencrypted. Protected stations retain the
  signed-in account with each link.

In **Reports** or the reader's **Saved inspections**, turn on **Open
product search**. Enter at least one exact product, lot or serial and
choose **Find records**. All supplied filters must match. The search covers
the station's retained records across categories. Only the latest 100
matches are shown. Narrow the search when the limit is reached.

Choose **Product / lot / serial** to see a single item's views, most
recent first. Use a unique serial within each product and lot. Reusing the
same three codes groups records even across stations. A run and a visual
case can describe the same capture. Counts apply to displayed records
and cannot establish production volume. Choose **Linked record** for its
full reference and source details. **Show in Manual cases** or **Show in Visual
memory** selects that case for review. Existing read, save and review permissions still apply.

## Before and after reinspection (5G.10)

Use a retained **Manual case** or **Visual case** with a production identity
and a live crop. A run in history alone has no photo. For future repairs,
save the first case with [product traceability](#product-traceability-5g9)
and include stationary features around the defect in the selected region.

1. In **Reports**, select the original in **Manual cases** or **Visual memory**.
   You can also search by serial in **Open product search** and open the
   linked case. Check the original ID, view and observation.
2. Choose **Reinspect after repair**. Scan or enter the repaired part's codes
   again. Product, lot, serial, view, line and station must match exactly.
   Shift and input method can change. Check the physical item and select
   the corrective action. A matching code alone cannot establish identity.
3. Upload a new permitted JPEG or PNG after the repair. Use the same camera
   position, orientation, frame size, focus, exposure and lighting. Confirm
   permission for this image. The app extracts the original percentage region
   from the new frame. Batch cases use the reduced preview for both crops.
   A different frame size, flat crop, single-pixel axis or identical crop
   blocks comparison. Retake if necessary. **Clear reinspection** resets the
   draft. Changing case, action, codes or workspace also clears it.
4. Check **Before**, **After** and **50% overlay**. The brightness readings
   describe the crops. Look for corresponding fixed landmarks away from the
   repair. Double edges, poor visibility or changed scale call for a retake.
   Confirm comparable capture and alignment separately. There is no automatic
   registration, calibration, measurement of defect size or model execution.
5. Record a **Human conclusion** only after both checks. Choose **No longer
   visible**, **Improved, still visible**, **Unchanged**, **Worse** or
   **Inconclusive**. Use **Inconclusive** for uncertain findings on aligned
   images. Confirm permission to keep the crop and details, then choose
   **Save reinspection**. Check the case ID and result. **Show before and
   after** reopens the pair while the original crop is available.

A case accepts one post-repair observation. The original observation, second
review, assignments, model results and production history stay separate.
No conclusion automatically closes a case or releases a product. For another
repair cycle, capture a new traced baseline. Reader accounts may view saved
pairs. Operators and supervisors can record them. The signed-in author and
UTC save time identify the observation, not the physical time of repair.

Only the new RGB crop (up to 256 pixels per side), structured codes, action,
conclusion and attribution are retained. Both crops expire **30 days after
the original save**, even on a pinned reference. If only a day remains,
the second crop also has only a day. Details follow the original case until
deletion or expiry. Owner storage is unencrypted. The first successful
reinspection upgrades that case store beyond older applications' support.

## Blind review (5J)

Use a station with individual inspection accounts. The anonymous owner
cannot request or perform blind reading. A supervisor opens **Reports →
Open visual memory** and selects a traced case with a retained crop.
Under **Blind review request**, choose one or two observations, confirm
permission to share the region and retain answers, then submit. This is a
one-time request per case. Arrange enough eligible reviewers before starting.

1. Sign out. Each reviewer signs in as an operator or supervisor with
   **Blind review only** checked. This route shows an unmarked crop with
   no filename, trace, model result, task notes or earlier observations.
   The account that saved the original and the requester cannot participate.
   Known involvement with the retained part or item can also exclude a reviewer.
   At selection and submission the station checks linked visual cases,
   manual authors, second reviewers, repair and cause records, supervisors
   who recorded a quality action on the item, and operators on traced
   inspection runs. It follows product, lot and serial across
   views, plus linked visual part numbers. A new matching action can
   invalidate an open task. The [trial checklist](protocols/workflow-trials.md)
   covers prior exposure outside the recorded history.
2. **Skip this crop** for familiar or unsuitable inputs. Skips last for that
   session. For an eligible crop choose a defect type and severity where
   applicable. Confirm no prior exposure to the result or another opinion.
   **Commit observation** saves the answer, time and account permanently
   for the remaining lifetime of this case. A changed case requires a fresh
   reading. Nothing is copied onto the next crop.
3. **Check for completed review** reveals the recorded observations and
   original model evidence only after every requested answer is committed.
   Toggle off and on to check again before leaving this receipt. The model
   saw the original input. The reviewer saw only a region. Sign out before
   handing the station to another person.
4. In a normal supervisor session, **Reports → Open reviewer agreement**
   shows the outcome for each retained request and the account and UTC
   time for completed readings. Disagreement counts pairs with a different
   type or a different severity amongst comparable completed pairs. A type
   difference takes precedence. Uncertain readings and undetermined severity
   for a matching defect are inconclusive. Singles, pending and closed
   requests stay outside the denominator. No comparable pairs means unavailable.

Incomplete requests close when the original crop expires at 30 days.
Responses follow case deletion and 90/180 day expiry. These selected
regions cannot estimate model accuracy, adjudicate a label or prove that
reviewers had no prior exposure. There is no automatic training or case update.

## Root cause analysis (5G.11)

Use this workflow to distinguish a reported defect from an explanation.
For example, record **Dent** even if it is too soon to tell whether handling
or equipment was involved. A repair or a high model score cannot confirm why
the defect occurred.

### Investigate one case

1. In **Reports**, open **Manual cases** or **Visual memory** and select a
   retained case. At least one manual observation must name a defect. If the
   two observations name different defects, choose the one being investigated.
   Visual cases tagged **Observed normal** or **Suspected false alarm** are
   excluded. For other visual cases, identify the observed defect yourself.
2. Open **Investigate cause**. Choose **Suspected** and a category for a
   hypothesis, or **Unknown** and a reason if the investigation could not
   attribute a cause. **Not assessed** means no investigation has been saved.
3. For **Confirmed**, a supervisor or the local owner must select a cause
   and the evidence reviewed, such as a measurement or machine diagnostics.
   Visual observation alone is insufficient. Verify the case ID and selections,
   acknowledge the statement and use **Save assessment**. The app records the
   category of evidence reviewed. Keep the actual evidence separately under
   your station's procedures.
4. Check **Cause history** for earlier assessments, author, role and UTC time.
   An operator may add a hypothesis or unknown result while the current finding
   is unconfirmed. Only a supervisor or owner can revise a confirmed result.
   At most 32 entries fit per case, with the final entry reserved for a
   supervisor or owner. Saving changes to the case clears open drafts. Finish
   one change before starting another, especially when uploading a repair view.

The first save upgrades that case store beyond older builds' support. No new
photo is saved. The history expires with the parent case and survives ordinary
crop expiry. Deleting the case also deletes its assessments.

### Read the charts

Open **Reports → Open root cause analysis** as a supervisor or local owner.
Use **Case source** and **Defect filter** to narrow the sample. **Refresh
analysis** reads the latest retained cases. If a selected store fails, the
combined report stops. Select one source explicitly to inspect it separately.

- **Reported defects** counts a single named manual defect even before an
  investigation. Visual cases and manual cases with two different reported
  types need an assessment to establish the type. Filtering by type excludes
  cases without a type.
- **Confirmed causes** and **Suspected causes** have separate Pareto tables.
  Each case contributes its latest finding once. An unknown result removes
  any earlier attribution from the current ranking. Each running percentage
  uses only cases contributing to that table. The status cards use all
  eligible cases in scope.
- Under **Production associations**, choose a category and group by original
  line, shift or product and production lot. **Match** counts selected cases.
  **Typed** counts cases with a defect type. **Assessed** counts investigations
  including unknown results. All three use the eligible cases in that group
  as denominator. Missing production codes reduce grouping coverage only.
- **Review individual cases** opens a matching record. **Include all cases
  in scope** also lists cases outside the selected ranking. Check the ID
  before editing. Refresh if the case has changed or expired.

These figures describe saved cases. Different views, repeated observations
or separate manual and visual cases may describe one item. The distinct item
count uses linked product, lot and serial combinations. There is no denominator
for all manufactured units. An association cannot establish a cause, a line
defect rate or responsibility for a defect.

## Local inspection history (5L)

1. Choose **Overview → Inspection history** or **Reports → Open local history**.
   A new session starts with history closed. Opening shows saved records without
   enabling writes. It works without model files.
2. Select **Enable saving this session** before running Inspect, Compare or Batch.
   This applies to both categories. Saving starts with the next successful run.
   Existing results, previews, Demo and Human Review cannot add records.
   **Pause saving** keeps browsing available. Use **History on · Pause saving**
   in the workspace heading to pause without leaving a preview or clearing results.
   **Close history** also stops saving.
3. In Reports, filter by category, workflow and period. **Custom dates** includes
   both UTC dates. Use **Find a run or filter batch outcomes** to match the first
   4–32 hexadecimal characters of a run ID or show batches with rejected, failed
   or skipped inputs. These are processing outcomes, independent of anomaly flags.
   The most recent runs appear first, ten per page. Choose a short run ID in **Run details** to see
   the values and the full run and model identities. **Refresh history** checks
   for changes and returns to the first page.
4. Under **Export saved runs**, choose the selected run or all matching runs
   across pages (up to 100). Narrow the filters for larger groups. Select
   **Prepare history files**, then download CSV or JSON. Refresh after another
   session changes the records. Prepared files are a snapshot. Changing the
   selection requires preparing them again. See [field meanings](reporting.md#saved-run-exports).
5. After opening history, Overview shows a separate seven-day chart. Each bar
   counts scored inputs across both categories, with its UTC day of month below.
   Rolling periods include the current UTC calendar date. The session counters above use
   the local day and include runs whether or not saving was enabled.

For 2–100 matches, open **Compare saved runs** and enable **Summarize all
matching runs**. This counts scored inputs, model results, incomplete batches
and their processing outcomes across every matching page. Changing filters or
saved records resets the summary. Use **Compare against** to pick another run
with the same category, workflow, set of models, artifact hashes and applicable
thresholds. Compare the number of results, flags when defined and mean
inference times per method. Two runs may involve different items, batch sizes
and operating conditions. The comparison cannot measure accuracy or drift.

Each saved run has a random ID, UTC timestamp, category, workflow and input count.
One Compare action counts one input and can have several model results. A completed
batch contributes one input per inspected row and counts rejected, failed and
skipped rows separately. A batch with no inspected rows creates no entry.
Mean inference time weights each stored model result equally. Measurements include
the input ordinal, registered model ID and artifact SHA-256, score, applicable
frozen threshold and flag, and inference time. Scores remain method-specific.
Images, filenames, input hashes, maps, error text and review notes are excluded.
Keep exporting research reports and reviews separately.

In owner mode the first save creates `.factoryvision/inspections.sqlite3` under the launch
directory. This unencrypted file remains until you remove it. Records have no
automatic expiry. Resetting counters and clearing current results leave saved
records intact. To remove records, expand **Delete saved history**, select the
run or all records, confirm the displayed scope and press the deletion button.
The all-runs option requires cleared filters and multiple records. The action
cannot be undone in the app. It leaves current results and exports unchanged.
See [local privacy limits](../SECURITY.md).

If a write is unconfirmed, saving pauses. Check Reports and local storage before
enabling it again. The result remains available in the session. The app does
not repeat inference or silently replace an incompatible database.

## Defect Memory with earlier inspections

Use the route that fits the evidence you kept. You can compare existing records
without installed models. The comparison never runs inference or turns on saving.

| What you have | Where to start | Reference and search scope |
|---|---|---|
| Saved runs | **Reports → Open local history → Run details → Defect Memory · Saved inspections** | Select **Find earlier saved scores**, then an input and method. The search covers all filtered pages, from 2 to 100 runs. Changing the reference run, filters or saved membership resets the search. |
| Human Review JSON exports | **Reports → Defect Memory → Use my review files** | Select two or more permitted exports and a reference review. The most recently reviewed result is selected initially. Choose **Follow-up decisions only** to consider earlier results marked `NEEDS_FURTHER_REVIEW`. |
| A current result in Inspect, Compare or Batch | **Human review → Defect Memory · Earlier reviews** | Save edits first. **Compare with review files** needs just one earlier export. For **Search earlier local runs**, open history before running the inspection. Saving may stay off. The search covers the latest 100 earlier runs in that category across workflows, before filtering by method. The app tells you when more runs exist. |

Use one original [Human Review JSON](milestone-5a-human-review.md) per
inspection. You can select up to ten files, each up to 1 MiB and at most
4 MiB combined. If two exports cover the same inspection, keep only the
intended version. A rejected selection yields no partial comparison.
**Clear review files** drops the selection. It leaves local files and current
reviews unchanged. The local process receives the full files, including notes.
Only use material you may review on this machine. See [privacy](../SECURITY.md).

**Check comparison sources** shows full identifiers, UTC times and the model
digest. A small score gap can cross the research threshold. Neither source
contains the image, its spatial map or a physical part ID. Similar scores
cannot establish visual similarity, an identical defect or independent items.
See [how results are ranked](reporting.md#comparing-earlier-scores).

## Visual memory (5G.1)

Saving a visual case is optional and separate from history recording. It works
with a completed local inspection and a saved Human Review decision. Existing
score rows and exported review files lack a map and cannot create visual cases.
The synthetic Demo has its own practice controls.

1. In Inspect, Compare or Batch, choose the correct result under **Human review**.
   In Batch, check the linked image ID in **Image evidence** and **Human
   review**. Save your decision first. Pending decisions and unsaved edits
   have no visual save option.
2. Expand **Defect Memory · Save a visual case** and switch on **Prepare a
   visual case**. Enter anonymous local part and setup numbers (1–999999).
   Reuse a part number for views of the same physical item. Keep the setup
   number stable only for unchanged camera geometry and lighting. These
   numbers are user-supplied. If you cannot group the item reliably, skip it.
3. Choose an observation explicitly. Suspected misses and false alarms require
   a defined research flag and a disagreement. Agreement alone is insufficient
   to label an item. Use an unclassified observation when appropriate.
4. Choose horizontal and vertical intervals from the left and top of the frame.
   Each may span 1–75%. Check the exact crop and the relative full-frame map.
   The teal rectangle marks the selected region for display. Only save if the
   material is permitted for retention, non-sensitive and outside official
   test data. Confirm and select **Save to Defect Memory**. A change to the
   preview or saved revision requires fresh confirmation.

In owner mode the first explicit save creates a private, unencrypted file. One
inspection, image ordinal and model can have one snapshot. Repeating the save
cannot refresh its lifetime. Changes to the current review, clearing results
and deleting scalar history leave the snapshot intact. To replace it, delete
that case explicitly and repeat the save from the current reviewed result.

| What the app keeps | Deadline |
|---|---|
| RGB crop up to 256 × 256 pixels | 30 days from saving, including references |
| Relative 64 × 64 map, region coordinates, crop brightness, dimensions, source, anonymous groups, method, score, threshold, provenance, decision and observation | 90 days from saving for ordinary cases |
| The same map and case details after **Pin as reference** or **Renew reference** | 180 days from the latest confirmed pin or renewal. An expired crop stays unavailable. |

Open **Reports → Visual memory → Open visual memory** to check dates in UTC,
storage usage and reference counts. Choose a case, then **Show saved visuals**.
Opening the manager alone does not display saved pictures. Renewals require
confirmation. Under **Remove visual cases** confirm the selected case or all
cases in this store. The manager stops accepting additional cases at 500.
Deletion frees database pages for reuse and may leave the file size unchanged.

Expiry runs when the application screen starts, on reruns and before store
operations. There is no background job while the app is closed. Refresh a
previously displayed view to reflect expiry or another session's changes.
See [privacy and retention](../SECURITY.md) before saving.

## Visual retrieval (5G.2)

1. In **Reports → Visual memory**, turn on **Open visual memory**. Select
   the saved **Visual case** you want to understand and turn on **Find
   earlier maps**. Earlier means saved strictly before this snapshot.
2. Select **Earlier cases to compare**. Check physical groups, lighting,
   pose, orientation and scale using independent landmarks or a repeatable
   fixture. The app cannot verify the operator's numbers or reconstruct pose
   from the map. Leave out uncertain cases. Confirm only for the exact set
   you checked. Changing cases or the inventory resets confirmation.
3. Use **Compare earlier map** to inspect the earlier parts. Teal shows
   the selected signal, amber the earlier signal and white the shared
   component. Each cell stays at its original frame coordinates. Expand
   **Excluded cases** for counts and individual reasons when present.

The app compares compatible sources, setup groups, categories, methods,
model files, frozen thresholds, frame sizes and original map sizes. It
requires the two selected rectangles to share at least half their union.
It skips the same inspection, the same part, identical grids across selected
part groups, weak signals and pairs with no shared signal. At most one
view per earlier part appears. Different identifiers or pixels cannot
prove that physical items are independent.

Weighted overlap measures how much relative signal the maps share. Even
the highest value can be small. If the leading alternatives are within two
percentage points, choose one manually. Earlier decisions are context only.
These comparisons cannot identify a defect or predict inspection outcomes.
The [calculation](architecture.md#fixed-frame-retrieval-5g2) is experimental.

No crop is required. Retrieval still works after day 30 while the case is
available. Refresh to see changes by another session. With no saved cases,
try [generated maps](model-catalog-demo.md#generated-map-retrieval).

## Current map in Inspect (5G.3)

After an explicit single inspection, expand **Defect Memory → Compare
current map** above Human review. Keep it closed for blinded decisions.
Older observations may bias the reviewer. Upload and Camera remain separate.
This feature works with both supported products when their model is available.

1. Turn on **Compare with visual memory**. Enter the current anonymous
   part and setup groups. Keep them consistent with prior cases. If either
   is unknown, stop. The current result needs no saved decision.
2. Select a region spanning 1–75% on each axis. Confirm the preview and
   follow the [alignment and selection steps](#visual-retrieval-5g2).
   Only cases saved before this result first opened can qualify.
   The same inspection is excluded even if subsequently saved.
3. Check the map pair, shared signal, case ID and review snapshot. Use
   **Show both image regions** only if you may view the earlier crop.
   Once the earlier crop expires, map comparison still works. If no
   comparison is possible, inspect the explanation or exclusion list.

Changing the region, groups, selection or inventory resets confirmation.
Clearing or replacing the result clears the comparison. Comparison never
runs the model again, records a case or changes an observation. Saving
remains a [separate action](#visual-memory-5g1). Scalar history and earlier
review export comparisons keep their own controls. Even a single leader
can be wrong, as the [generated study](retrieval-evaluation.md) demonstrates.

## Case library (5G.4)

Open **Reports → Visual memory → Filter case library**. Product, source,
part and setup groups, observation, review state, reference status and
inclusive UTC save dates apply together. With **Batch**, select a batch
review ID to limit the list to that review. It differs from a scalar run ID.
**Follow-up first, oldest saved first** prioritizes pending cases and
unassigned requests for review. **Review state** filters the decision at
save time. **Follow-up status**, team and priority use the current assignment.
Later edits in Human review remain separate.

Only visible cases participate in **Find earlier maps**. While filters are
on, removal targets one selected case only. A view with no matches offers
no case actions. Turn filters off and select **All cases** to restore the full list.
Another session's changes can invalidate the selected case, photo
access and confirmations. Refresh after an external change. Sessions share
the same trusted local store. Filters do not isolate users and do not carry
over to Inspect.

## Case follow-up (5G.6)

Open **Reports → Visual memory → Open visual memory**. Use permitted
[saved cases](#visual-memory-5g1) on a private trusted station. The first
confirmed follow-up upgrades the local database. Older application versions
cannot open that database. Simply browsing never enrolls a case.

1. Choose **Awaiting triage** to find unassigned snapshots originally marked
   **Needs further review**. Use **All cases** to start from any saved observation.
2. Select a **Visual case**, check its ID and original review, then turn on
   **Manage follow-up**. Enter an anonymous team or shift number (1–9999),
   a priority and a deadline. Confirm the selected case and choose **Open case**.
   A new assignment leaves the triage queue.
3. For a shift change use **Shift handover**. It lists pending work by earliest
   deadline, then High, Normal and Low priority. Filter by team as needed.
   Keep the status to **Update assignment**, or choose **Under review**
   and **Start review**. Confirm each change. Pending includes overdue items.
   Counts reflect library filters before the queue selection.
4. From **Under review**, select **Resolved** and record agreement with the
   original result, disagreement or an inconclusive outcome. Confirm and
   **Resolve case**. In **Resolved**, use **Reopen case** to resume work,
   then start another review. **Follow-up history** shows the newest five
   changes first, including earlier decisions. The original observation,
   scores, model and exports remain unchanged. No outcome is a verified label.

Dates use UTC. A case becomes overdue at the start of the day after its due
date. New deadlines run from today through the day before case expiry.
An overdue date can remain in place while work proceeds. Refresh after an
external change or at the start of a shift. Another save, expired crop or
changed selection can require fresh confirmation. Filtered queues limit map
searches to visible cases and never offer deletion of the entire store.

Owner-mode follow-up is shared and unencrypted. Protected stations restrict
changes to supervisors. Both modes are independent of 6A sign-in. Team numbers
are assignments only. Use no personal identifiers. Up to 100 changes can be
retained per case, reserving room to finish an active review. No free text
is stored. Changes never extend retention. Even unresolved work disappears on
case expiry or confirmed deletion. Only an explicit pin or renewal can move
the case deadline. The original 30-day crop deadline always applies.

## Expiry warnings (5G.6.1)

In **Reports → Visual memory**, open the library and choose **Expiring soon**
in **Work queue**. The notice counts approaching crop and case deadlines
within the current library filters. Cases with unfinished work include
pending assignments and unassigned requests for review. The queue includes
resolved cases too. A review due date is separate from the retention deadline.

The nearest deadline appears first. Each warning shows the tightest window
that applies, within 14 days, 7 days or 24 hours of the exact UTC instant.
Select the case for its timestamp and what will disappear. Crop expiry leaves
the map and review available. Case expiry also removes its follow-up history.
Check active work before expiry. Opening the list never extends retention.
Pinning or renewing a reference never extends a crop.

Use **Refresh visual memory** to update a screen left open. Warnings are local
and recalculate on reruns. No background notifications, email or automatic
renewals. Library filters and the queue also limit saved map searches.
Choose **All cases** and turn off filters to restore the complete inventory.

## Scientific maps

Warm yellow–orange maps are display renderings of original anomaly arrays.
The legend identifies a relative display scale; it is not a probability or a
shared calibrated scale across models or images. Display normalization never
changes raw arrays, scores, frozen thresholds or exported research values.
See [inference contracts](inference.md) for preprocessing and numerical behavior.

## Published screenshots and review evidence

The README includes five reviewed screenshots: source-only Overview,
Model Catalog, generated Demo, synthetic Human Review and synthetic exports.
They document the earlier V2 interface without weights and
original synthetic geometry, with no real predictions or third-party dataset
imagery. Their [capture provenance](https://github.com/GiannisPap24/factoryvision-ai/blob/main/docs/images/README.md)
is recorded alongside the repository images. These presentation assets are
excluded from wheel and sdist packages.

The larger engineering review set and model-enabled captures remain private.
Future public captures should retain the same clear synthetic labels and undergo
review of visible filenames, browser chrome, paths and image metadata.

## Inspection Workbench V3

Eight native navigation buttons share a single workspace value with the compact
picker. At 780 CSS pixels and below only the picker is shown. Between 781 and
1230 pixels the full navigation row sits below the brand and category. The
category selector shows the short name. The heading identifies MetalParts as
experimental. The global Model Catalog covers both categories.

Changing workspace focuses the new heading and returns the scroll area to the
top. A local script runs only on a transition. It discards the previous heading
fragment and uses a fixed route index to distinguish consecutive transitions.
No filename, upload, review text or other user value enters that script.
Navigation and cleanup use native Streamlit callbacks and session state.
When work is present, a notice in the header describes what navigation clears.
Enable **Lock navigation** to disable changes of workspace and category. The
lock leaves downloads and in-page controls available. It cannot prevent data
loss from replacement, Clear, refresh, session expiry or application exit.
Save and export important work first. Unlock to navigate again.

Source and packaged themes share the same controls. The generated FV mark is
a local 192 × 128 WebP displayed at 54 × 36 pixels. The distribution checker
pins the exact icon path and SHA-256 for both source and wheel packages.

IBM Plex Sans provides one shared family for headings, branding, body and controls.
Original, licensed local font bytes are embedded through the existing trusted
style path; static file serving remains disabled. Regular, Medium, SemiBold and
Bold weights plus Regular/SemiBold italics are packaged. Tables and diagnostic
values use tabular lining numerals without changing scalar strings or precision.
Body text remains 16px, supporting/table text at least 14px on mobile, and primary
targets retain their existing sizes. Modern Greek and English are covered; some
polytonic Greek characters use the native fallback stack. See
[font provenance and licensing](../src/factoryvision/app/fonts/README.md).

Overview shows totals for today in this browser session across both categories.
Each successful Inspect or Compare action counts one input, even with multiple
models. A complete batch report adds only its inspected rows. Mean inference
time is per published model result. Saved review revisions count separately.
Demo generation increments its own counter. Previews and synthetic reviews do
not increase inspection or review totals. The in-memory counters hold only a
local calendar day, numeric totals and a timing sum. They survive navigation
and clearing an image. They expire on the next use after a date change or a new
session. Open **How session counters work** and select **Reset counters** to
start again. They are operational feedback, unsuitable for product acceptance.

Overview offers Inspect, Compare and Batch even when models are unavailable.
It also links to the synthetic demo and shows local readiness. Expanding
synthetic inputs does not start a demo session, create a review or run a model.
Preview works without weights. Explicit inference requires verified artifacts,
an eligible input, model selection and confirmation for the current pixels.

At desktop widths the left panel holds setup and the right panel holds image
evidence. At 860 pixels and below the preview comes first, with a shortcut to
setup. Inspect shows mean 8-bit luma, RMS edge contrast and original dimensions
under a validated preview. Wider image panels also display 16 dark-to-light
luma bins, each covering 16 consecutive levels. Each bar is scaled to the peak
count for that image. Open **Frame details** for exact extrema and the counts
at 0 and 255. All readings use the validated image before thumbnail resizing.
The histogram is descriptive and has no effect on a model, recipe or export.

Image sharpness shows the RMS difference between neighbouring luma values on the
same full-resolution image. Compare repeated shots with the same framing,
resolution and lighting. Texture, noise and exposure can also change the number.
A single-pixel image has no neighbouring pixels and displays “Unavailable”.

In **Compare capture readings**, choose **Use as reference** to retain the
current width, height, mean brightness and edge contrast for this session.
Upload a replacement or retake a photo. When the dimensions match, the table
shows the signed change from the reference. Similar framing and acquisition
conditions still matter. A missing or rejected frame leaves the reference in
place and shows no change values. Open **Manage reference** to replace or
remove the reference. Opening or closing this section keeps the readings.
With multiple readings, it shows how many would be cleared. Save the
series under **Recorded values** before choosing either action.
Switching source, workspace or category, or clearing the inspection, removes it.

Use **Record reading** after each replacement to add one point to **Capture
stability**. The first point is the reference. The chart and **Recorded values**
cover at most 20 readings at matching dimensions. Ordinary interface updates
add no points. Uploading the same file again is a new selection, so the count
does not establish distinct items. Replacing or removing the reference resets
the series. Only the two readings are kept per point.

**Chart changes from reference** plots signed changes from the first point.
The largest departures use absolute magnitude, retain the sign and identify
the first occurrence in a tie. A new preview stays outside the chart until
you record it. **Undo last reading** removes the last recorded point and
keeps the reference. It can free a slot at the 20-reading limit.

With two or more points, open **Recorded values → Download readings JSON**
to save `capture-readings-v1`. The file includes source type, dimensions,
recorded means, edge contrast and signed changes from reading 1. Single-pixel
contrast and its change are null. No image, observation time, filename or
device identity is included. Protect downloaded files. No camera quality
limit, model inference or product decision follows from these numbers.

**Six-shot check** guides a short comparison inside **Compare capture readings**.
Use three shots of a fixed scene, two with one condition changed and a final
shot after restoring the setup. Wait for exposure to settle each time.
The guide never triggers a capture. At exactly six recorded readings, confirm
their order to see the summary. Adding, undoing or resetting a reading clears
that confirmation. Previews never enter the calculation automatically.

The summary compares the mean of 4–5 and the value of 6 with the mean of
1–3. The return is below, within or above the observed min–max of 1–3,
using unrounded values with inclusive endpoints. The screen rounds to two
decimals. The original chart and individual changes still use reading 1.
**Download six-shot JSON** adds the assumed sequence and channel summaries
to the numeric readings in a separate `capture-six-shot-v1` file. A missing
edge channel has a null summary. Uploads are rehearsal only. The operator
checks the actual setup. A return outside the initial range cannot by itself
identify the cause or establish a camera fault.

Open **Inspection recipe** with a valid preview. Copy the displayed JSON and
paste it on another preview to compare the current shot with the saved setup.
Version 1 checks category, source, dimensions and, when selected and available,
the model ID and SHA-256 identities of its registered artifact and catalog.
Preview-only codes have all three model fields set to null and can only be
compared in preview-only mode. Matching setups show current minus saved mean
brightness and edge contrast. Check camera identity, angle, focus, exposure and
lighting yourself. Pasted codes are untrusted reference values, limited to 512
characters. They cannot select models, change settings, grant permission or
start inspection. No frame, filename, review, threshold or score is included.
Clearing an inspection does not erase codes you copied outside the app.

Choose **Pin current setup** to keep just the setup code for this Inspect
session. Upload a replacement or retake a photo. When the setup fields match,
the comparison appears automatically. A mismatch lists the incompatible fields
and hides the differences in readings. During a retake the pin waits for a new
valid preview. Pasting another code leaves the pin unchanged. Use **Unpin setup**
to replace it. Clearing the inspection, stopping the camera or switching
source, category or workspace releases it. Permission to run remains separate.

In Inspect, **Image source** defaults to **Upload**. Selecting **Camera** opens
the browser's still-photo control and requests access if needed. Take a photo
to inspect its measurements. **Clear photo** returns to the live preview for a
retake. **Clear image and results** (or its MetalParts equivalent) exits camera
mode. Confirm permission for the chosen frame before selecting Run.

If the browser reports **Camera access denied**, choose **Upload** to
preview a permitted PNG or JPEG. To retry with the camera, select **Stop
camera**, check camera access in the browser's site settings, then select
**Restart camera**. A browser or system policy may prevent changes.
**Waiting for camera access** means the app has no preview or confirmed
denial yet. Some browsers cannot report camera permission. Check the browser
prompt and site settings or choose **Upload** if no camera is available.

Wait for **Live preview** and visually check the scene. The native **Take
Photo** button is hidden until the browser presents a fresh video frame.
Ending or removing the track blocks capture and shows **Camera signal lost**.
Select **Stop camera**, reconnect the device and use **Restart camera**.
A muted, paused or hidden preview, or two seconds without a frame, pauses
capture. A fresh frame can clear a temporary pause. If frame callbacks are
unavailable, use Upload. Repeated identical frames can still arrive on time.
The indicator cannot establish that the scene, exposure or camera is correct.

During **Live preview**, **Exposure** and **Focus** show the modes reported
by the browser. **Manual exposure** shows whether the browser lists a manual
option. **Available** can appear alongside **Continuous auto**. Opening
the [Camera Control Center](#camera-control-center) leaves these settings
unchanged. **No control** means the browser reports
the mode as `none`. **Not reported** means the information is missing or
unrecognized. None of these labels proves exposure lock or image sharpness.
These readings disappear when preview stops and stay out of JSON exports.

**Stop camera** removes the browser capture control, clears the current
photo, confirmation, review and results, and keeps recorded numbers available
for review. Verify the browser indicator and dismiss any pending browser
permission prompt. Stopping cannot revoke browser permissions. Save readings
before **Restart camera**, which opens a fresh capture control with no reference.
Switching sources clears the previous input, permission, review and results.
Retaking a photo requires a fresh confirmation. Clear, changing workspace or
changing category restores Upload. Captured frames use the same local decoder,
protected-image exclusions and category limits as uploads.
Category stays in the header. Preview validation does not load
models or run inference. No weights means no anomaly output. Both categories keep
the original limits, consent and explicit execution gates. Changing files or retaking a photo resets
confirmation. Expected missing
artifacts use informational guidance in Inspect, with verification details and
setup help available; actual input and execution failures remain errors. Compare
uses the same setup and informational missing-artifact presentation. MetalParts also keeps
its minimum image size and exploratory-only restrictions. Clear releases upload
widget state, results, review state and consent through the existing cleanup helper.
Invalid files show validation errors and cannot retain a previous preview.
With no file selected, the viewer prompts for a permitted input.
An early native link goes to the existing Inspection setup heading in both Inspect
and Compare, for both categories. Keyboard Tab continues into its controls. The
narrow empty state is compact; loaded images retain their dominant, stable keyed
preview and aspect ratio. Reading order is unchanged and there is only one uploader.

Native keyboard operation and contextual loss notices are retained. Resizing or
focusing navigation does not clear work. Workspace/category changes
retain their original cleanup rules, including the completed Batch/Reports exception.
Batch Inspection and Reports use the UX-4 presentation below; Research retains
its existing content. All export schemas and serializers are unchanged. Catalog and Demo use the compact UX-2B presentation
described in [Model Catalog and synthetic demo](model-catalog-demo.md), with
the same scientific and session contracts.
Batch discloses selected-model availability before upload; preview and validation
remain usable when inference is unavailable. Empty Reports explains the verified
model prerequisite and links to Catalog without promising reports from Demo.
Demo keeps its synthetic warning, shows replacement/loss warnings whenever content
exists, and disables Clear only when empty. Generate and Clear retain their review
reset semantics through native callbacks.
Empty Demo also opens [Capture diagnostics](model-catalog-demo.md#capture-diagnostics)
for generated patterns. Its request log persists separately. The screen reports
integrity, busy sessions, earlier read-only logs and blocked recovery. Changing workspace
or category requests cancellation and clears the active diagnostics view.
Run spans the setup column and precedes Clear. File replacement and removal
have separate keyboard actions. Preview, comparison and batch inputs require
fresh confirmation after replacement. Inspection measurements remain visible
without confirmation. The input viewer preserves aspect ratio.

These are implementation rules, not a claim of complete accessibility acceptance.
Prior spoken observations apply to their recorded UI state and do not certify a
redesigned state. Screen-reader behavior requires separate verification from
responsive screenshots and AppTest checks.

Image expansion uses native in-page disclosures. The complete fitted image is
primary; optional magnified detail includes a whole-image context graphic.
The preview is replaced visually by the complete view while expanded, avoiding
two consecutive copies of the same primary graphic. Enter or Space on the same
heading opens or collapses it; Escape is not a close action.
Tab enters the detail scroll area, arrow keys pan, and Shift+Tab returns to its
heading. Secondary graphics have distinct role names and retain the original
caption. Closed content is excluded by the native disclosure semantics.
Display scaling adds no scientific resolution. Uploaded images retain native
Streamlit thumbnail resizing and AUTO encoding. Only the two generated Overview
examples use inline PNGs in the native viewer. Their 96 × 80 previews and
384 × 320 original images stay available while navigating away, without
depending on a temporary media URL. The cache holds only these fixed examples.
The stock fullscreen toolbar is hidden inside the shared viewer. Expanding an
image uses native disclosure and preserves the session and exports. Demo image cards stack below 800px; compact secondary
disclosures and a narrow
padding budget preserve useful detail width. Collapsed containers still render:
the four image representations add encoding/DOM work even when hidden.
Preview visibility and expanded card layout follow only the outer disclosure's
own open state. Closing it restores the preview even when the inner detail
remains logically open; reopening retains that native inner state. Scoped
sizing/toolbar hooks require review after upgrades.

Compare presents complete method panels in selection order, at most two per row,
stacking below 800px. Diagnostics adapt to their available panel width and retain
complete numbers; the precision disclosure remains authoritative for raw values.
Batch groups setup, validation and explicit execution, with a responsive thumbnail
grid. Interrupted runs require an explicit clear. Reports place model
identity, outcome counts and provenance before exports. Empty Reports explains
its completed-batch requirement and separate synthetic exports.

Catalog uses balanced category groups and distinguishes registration, verified
local artifacts and research status. Research uses document-style sections with
unchanged historical values, precision and limitations. Demo retains its explicit
generation, synthetic labels, reset warnings, validation and separate exports.
Tables retain local horizontal scrolling and at least 14px mobile type. Scoped
Streamlit caption and metric hooks prevent faded caveats and concealed numbers;
these framework-specific hooks must be rechecked on a Streamlit upgrade.

The main header is part of the content region. There is no collapsible sidebar.
The route change handler and style hooks should be checked when Streamlit changes.

### Synthetic stability checks

In **Demo**, before generating an inspection, open **Performance & Stability
Testing**. Try the four examples. Switch from a normal example to rising
latency, memory growth or a missed cancellation. Select a cycle below
the chart for exact times and memory readings. A striped column marks a
cancellation request. The high-level percentiles use successful measurements.

**Review a test plan** shows the two proposed schedules, limits and plan
fingerprint. The [software protocol](protocols/stability.md) describes the
separate local command. **Read a local report** is available to the owner
and inspection supervisor. It recalculates the summary. A report stays in
the current view and never starts work. Leaving Demo clears the review.

### Camera Control Center

For practice, open **Demo → Camera Control Center · simulation** before
generating a demo. Change the scenario to start again. Try missing controls,
denial, a frozen or disconnected preview, a rejected request and a driver
that silently ignores changes. All values and frame intervals here are
fabricated. This exercise requests no device and creates no inspection.

For an [attended check](local-demo.md#checking-a-physical-camera), use
**Inspect → Camera**. Wait for **Live preview** and open **Camera Control
Center** below **Stop camera**. Compare the browser's resolution, frame
rate, exposure and focus with **Capabilities and limits**. The longest gap
and estimated preview rate use up to 30 displayed frames. A gap may reflect
browser scheduling. Regular delivery cannot prove a stable scene or sharp focus.

1. Select one supported change. The resolution shortlist is 640 × 480,
   1280 × 720 and 1920 × 1080, subject to reported limits. A device may
   reject a combination. Manual exposure time and focus distance use the
   browser's numeric scale. If the range is missing, a mode change alone
   may be available. Missing or unknown settings can make a control read only.
2. Select **Apply change**. The request affects only the existing track.
   The shutter pauses until the reported settings and preview dimensions
   match on two consecutive fresh frames. Compare the request with the
   displayed values. Allow settling time and check the scene before capture.
3. Use **Restore initial settings** to request the original browser constraints.
   The initial dimensions, modes and any reported manual values must return
   before confirmation. If the request fails, goes unanswered or drifts,
   follow the message. Stop and restart if restoration cannot be confirmed.
   Check the actual device again before continuing.

Restore while still in live preview if needed. Taking a still, stopping or
leaving can release the track. Device settings may persist outside this
page. A fresh track starts with its own observed baseline. The app never
replays a previous adjustment on it. Start a fresh measurement series and
recheck the reference and scale after a setup change. Settings and timing
stay in the browser, outside exports and inspection history.

**Δοκιμή χωρίς κάμερα** — Άνοιξε **Επίδειξη → Κέντρο ελέγχου κάμερας ·
προσομοίωση**. Δοκίμασε αλλαγή, έλεγξε αν συμφωνούν οι τιμές και επίλεξε
**Επαναφορά αρχικών ρυθμίσεων**. Η αλλαγή σεναρίου ξεκινά από την αρχή.

## Image Viewer and Compare (UX-3)

Inspect and Compare share a large input preview beside compact setup controls.
Preview decoding remains separate from inference, including when all models are
unavailable. A completed single inspection replaces the preview with the result
viewer. Original, Heatmap, Overlay and Reconstruction / reference are distinct
native tabs; images precede model diagnostics. Unsupported reconstructions have
an explicit unavailable explanation.

Compare uses one view selector for all selected models, in selection order, with
at most two result cards per row. A link beneath Run jumps to the results.
Mobile stacks the cards and wraps the selector. Unsupported reconstructions use
a labelled empty panel to retain alignment with other methods.
Changing the view only changes presentation; it does not rerun inference or clear
results. Each model retains its own map legend, score units, frozen threshold or
unavailable decision, measured timing and artifact identity. Raw scores cannot
rank different methods; relative map colors are not a shared calibrated scale.

Viewers contain the complete image without cropping or stretching its geometry.
Input previews are reduced to at most 1024 pixels per side; result display pixels,
per-map maximum normalization and the 45% overlay remain unchanged. Desktop result
surfaces are 400 pixels high, or 280 on mobile. Input height responds to
available space. The native complete-image disclosure keeps fitted and
magnified views available. Display bounds do not alter inference inputs,
arrays or exports.

## Batch Inspection and Reports (UX-4)

Batch setup and input status sit in adjacent native panels on desktop and stack
on mobile. Setup keeps one compatible model, the existing image limit, upload,
consent, clear and explicit Run controls. Validation counts and ordered thumbnails
are input status, not inspection progress. Progress uses actual completed-row
callbacks from the existing sequential batch service.

Batch checks only the chosen method. Catalog checks each registration once,
while Demo, Reports and Research skip model readiness checks. A run still
verifies the actual artifacts. Confirmation changes invalidate result bundles
and retain the validated plan only when the ordered inputs, category, method
and limit match. Reports opens with the independent hypothetical cost simulator.

An unexpected interruption before a complete report leaves a short random
attempt ID, a diagnostic code and the number of confirmed rows for that session.
Changing permission cannot retry that attempt. Clear the batch to start again.
The interface never shows the underlying exception text. This is in-memory
recovery guidance. Interrupted attempts have no durable execution ledger.
The optional history only records published results with scored inputs.

A completed snapshot exposes three native tabs: **Summary & exports**, **Image
evidence** and **Human review**. Summary distinguishes inspected, rejected, failed
and skipped rows and keeps validated research CSV/JSON downloads near the status.
Image evidence uses the accepted four-view viewer with compact retained previews;
only successful predictions have evidence or review controls. Human Review exports
remain separate and include pending records before any review is saved.

**Inspect individual result** and **Result to review** select the same successful
input by image ID, including across Batch and Reports. A region filter retains
the selection when possible and otherwise selects the first visible input.
Choosing an image outside that filter in Human review clears the filter with
a notice. Check the image ID in both tabs before saving.

Each linked batch image keeps its own session draft once the field change
reaches the app. Leave the text field to apply typing. A rejected note is
not kept when switching. **Discard draft** restores the last saved decision
and note for that image. Only **Save human review** changes review history.
Exports, queue counts and visual saves use saved decisions. Finish or discard
the current edit before saving a visual case. Drafts disappear with the batch.

For multiple results, **Next pending** skips to another unreviewed item.
**Next follow-up** finds one whose latest saved decision is
`NEEDS_FURTHER_REVIEW`. Each count includes the current result. The buttons
wrap at the end and are disabled when there is no other match. In Batch they
also move the evidence viewer. Saving an unchanged record adds no revision
or session count.

Open **Review timeline** after saving a review in Inspect, Compare, Batch
Inspection, Reports or Demo. The newest revisions of the current review bundle
appear first in UTC. Filter by decision or use **Current decisions only** to
show each reviewed record's latest revision. **Decision changes only** shows
the previous and new decisions, excluding first saves and edits that only
changed a note. Notes stay outside the timeline.
Filters leave the history and its exports intact. Clearing the source results
also clears this view. See [reporting](reporting.md) for peak counts and costs.

A visible session notice explains that Batch Inspection and Reports retain the
snapshot and saved reviews. Leaving that pair, changing category or clearing
removes them; refresh, expiry or restart may also discard them. Export results and
saved review history before leaving. Returning from Reports shows a read-only
snapshot until Clear batch; it never resumes inference. Stopped batches retain
successful earlier rows without describing the whole batch as successful.

## Research and scientific evidence (UX-5)

Research leads with evidence status and study membership for the selected category.
Cashew separates historical image/pixel rankings from outcomes at frozen thresholds,
retaining six-decimal published metrics and exact thresholds. Its observed official
test, missed anomalies, false positives and independence limitations remain explicit.
Feature-memory and student–teacher diagnostics are development-only evidence;
PCB1 remains BLOCKED and PCB2 INCONCLUSIVE.

MetalParts presents the observed source-domain comparison with full recorded
precision, methodology, uncertainty and provenance. Independent target evaluation
is NOT CLEARED; there is no binary threshold. Separate-run timings are contextual
diagnostics, not a controlled speed comparison. Earlier normal reconstruction
losses and historical examples remain expandable; absent or unverified images
have an unavailable message. No research output is generated by this workspace.

Native evidence tables and expanders retain keyboard access, with contained
horizontal scrolling for long numeric values on mobile. Model Catalog continues
to provide the frozen artifact/split/protocol identities and model-card downloads.
All eight workspaces share the same navigation and session lifecycle.
