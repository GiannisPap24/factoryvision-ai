# FactoryVision AI · Windows setup from source (6C)

## Ελληνικά

Ο οδηγός κονσόλας προορίζεται για συνθετικές δοκιμές σε καθαρό προφίλ
Windows x64, με έναν έμπιστο χρήστη. Η εφαρμογή ανοίγει με δικαιώματα
τοπικού κατόχου, χωρίς υποχρεωτική σύνδεση χειριστή. Μη χρησιμοποιήσεις
πραγματικά δεδομένα, μοντέλα ή σταθμό παραγωγής. Δεν υπάρχει έγκριση διανομής.

Το Windows Application Control απέκλεισε το ανυπόγραφο πρωτότυπο EXE πριν
εκτελεστεί (4551). Ο οδηγός χρησιμοποιεί μόνο τον ελεγμένο πηγαίο κώδικα,
την επαληθευμένη Python και το uv. Δεν χρησιμοποιεί το EXE. Μην αλλάξεις
τις ρυθμίσεις ασφαλείας. Αν αποκλειστεί κάποιο εργαλείο, σταμάτησε.

1. Ακολούθησε την [προετοιμασία του περιβάλλοντος](../local-demo.md#first-installation)
   σε ιδιωτικό τοπικό δίσκο, εκτός συγχρονιζόμενων φακέλων. Έλεγξε την
   υπογραφή της Python. Χρειάζεσαι 5 GiB ελεύθερα, την αρχική αρχειοθήκη
   Python, το ελεγμένο uv και την πλήρη τοπική μνήμη πακέτων για το ίδιο
   αρχείο κλειδώματος. Η αρχική προετοιμασία απαιτεί σύνδεση στο διαδίκτυο.
2. Άνοιξε PowerShell χωρίς δικαιώματα διαχειριστή στη ρίζα του ελεγμένου
   αποθετηρίου. Όρισε στις μεταβλητές `$Wheel` και `$WheelSha256` τη διαδρομή του πακέτου
   και το αντίστοιχο SHA-256 από ανεξάρτητα φυλαγμένη
   [αναφορά CI](../ci.md#local-evidence-per-run). Μη χρησιμοποιήσεις ως
   τεκμήριο αποτύπωμα που μόλις υπολόγισες από το προς έλεγχο πακέτο.
3. Εκτέλεσε τον [έλεγχο και την πρόβα](#preflight-and-rehearsal).
   Η πρόβα γράφει μόνο σε νέο προσωρινό προορισμό για την εφαρμογή.
   Μπορεί επίσης να χρησιμοποιήσει την τοπική μνήμη του uv. Διατήρησε
   την αναφορά `Bundle/verified.json` και σύγκρινε τα πεδία με το CI.
4. Μόνο μετά από επιτυχή πρόβα και έγκριση σε καθαρό προφίλ ακολούθησε την
   [πρώτη εγκατάσταση](#first-install). Το Enter ακυρώνει. Η πληκτρολόγηση
   INSTALL επιβεβαιώνει. Ο οδηγός δεν αντικαθιστά υπάρχοντα φάκελο.
5. Για την [εκκίνηση](#verify-and-start) άνοιξε χειροκίνητα την τοπική διεύθυνση
   http://127.0.0.1:8501 αφού εμφανιστεί στην κονσόλα. Χρησιμοποίησε μόνο το
   συνθετικό Demo. Τερμάτισε με Ctrl+C. Το `Station` παραμένει ιδιωτικό.

Σε σφάλμα κράτησε μόνο τον κωδικό σταδίου και την έκδοση. Για cache έλεγξε
την πληρότητα της τοπικής μνήμης. Για tools, signature, wheel ή verify
ζήτησε έλεγχο από τον υπεύθυνο. Μην ανοίξεις ημιτελή εγκατάσταση, μην
διαγράψεις τον φάκελο και μην επαναλάβεις την εγκατάσταση πάνω του.
Η αναβάθμιση, η επαναφορά και η απεγκατάσταση δεν υποστηρίζονται ακόμη.
Οι σύνδεσμοι παραπέμπουν στο αποθετήριο πηγαίου κώδικα.

## English

This console preview is for synthetic demos in one fresh, trusted Windows
x64 profile. It opens an owner workspace without enforced operator login.
Do not enroll a station here or use it for protected inspections. No model
weights or inspection records are provided. Links refer to the source repository.

Windows Application Control stopped an unsigned prototype before execution
(4551). This guide uses the reviewed source checkout directly. It does not
use that executable. Keep Windows protections enabled. Stop if Windows blocks
a component. Signing, independent custody and clean-machine acceptance remain open.

### Prerequisites

Prepare the reviewed checkout following the [first installation guide](../local-demo.md#first-installation).
Initial preparation requires internet access. Use a standard user, a private
fixed local drive, no redirections or synced folders, and at least 5 GiB free.
Keep the following in the same trusted kit that supplied the project environment.

- The original pinned .tools/python-3.14.10-amd64.zip and verified Python installation.
- The verified .tools/uv-0.13.5/uv.exe and a trusted .uv-cache populated for
  the exact Windows x64 CPU app lock. Do not copy an unknown cache.
- A reviewed source checkout with .venv-31410 built from this Python.
  The kit defaults to the parent of the bootstrap .tools directory.

Use PowerShell at the checkout root. Set `$Wheel` to the reviewed local wheel
path and `$WheelSha256` to its lowercase SHA-256 from independently retained
[CI evidence](../ci.md#local-evidence-per-run). A fresh digest of an untrusted
file is insufficient. Use the same values throughout. Run the entire preflight
block. Set `$Language` to `en` on the first line for English.

### Preflight and rehearsal

~~~powershell
$Language = 'el'
$Python = '.venv-31410/Scripts/python.exe'
$SetupArgs = @('-B', '-m', 'scripts.windows_setup', '--language', $Language, '--wheel', $Wheel, '--sha256', $WheelSha256)
& $Python @SetupArgs
if ($LASTEXITCODE -ne 0) { throw 'Input check stopped' }
& $Python @SetupArgs --rehearse
if ($LASTEXITCODE -ne 0) { throw 'Rehearsal stopped. Preserve the trial folder.' }
~~~

The first command validates local inputs without provisioning. The rehearsal
creates a fresh `.tmp/fv6c-*/FactoryVisionAI` and prints its relative location.
It extracts the pinned Python runtime, checks the publisher and uses offline
uv to install locked packages in copy mode. It checks dependencies, the wheel,
installed package and licenses, runtime notice inventory and synthetic CPU NMS.
It does not start a server, open a camera, run a model or change global settings.
The existing uv cache may be used and updated. Review the report as below.

### First install

Only after a successful rehearsal and separate approval on a clean profile,
check that no previous installation is present. Use the same PowerShell session.

~~~powershell
& $Python @SetupArgs --install
if ($LASTEXITCODE -ne 0) { throw 'Installation cancelled or stopped' }
~~~

Confirm the displayed per-user location by typing INSTALL. Enter cancels.
Non-interactive input cannot confirm installation. The installation refuses
an existing destination, including an incomplete or empty folder. No shortcuts,
registry edits, global PATH changes or automatic startup are needed.

### Verify and start

For a rehearsal, **replace the first line** with `$HomeDir` set to the printed
trial path. Only the first block is needed for verification. Keep the report private.

~~~powershell
$HomeDir = Join-Path $env:LOCALAPPDATA 'FactoryVisionAI'
$App = Join-Path $HomeDir 'App/Scripts/python.exe'
$Station = Join-Path $HomeDir 'Bundle/station.py'
& $App -I -B $Station --verify
if ($LASTEXITCODE -ne 0) { throw 'Verification stopped' }
~~~

Compare `Bundle/verified.json` with the release evidence. Expect matching
wheel_sha256 and station_baseline, BASELINE_MATCHES, INVENTORY_MATCH, CPU NMS
PASS and deployment_allowed false. One Streamlit notice gap remains.
The local report checks consistency. It cannot authenticate the publisher
or demonstrate independent custody. See the [license review](../licensing.md).

Only for an attended synthetic demo after verification, run the following.

~~~powershell
& $App -I -B $Station
~~~

Open http://127.0.0.1:8501 manually once the server is ready. Stop with Ctrl+C.
Keep Station private and separate from App, Runtime and Bundle. Do not import
protected data. Use the [backup protocol](inspection-backup-v1.md) separately.

### If a check fails

Keep the stage code and build ID. For profile or destination check the local
environment, disk space and any existing installation. For cache check that
the trusted app cache is complete. For tools, signature, wheel, runtime, package
or verify, stop and have the custodian check the approved inputs and installation.
Keep partial folders intact. Do not launch, overwrite or retry into such a folder.
Review the [maintenance protocol](station-maintenance.md) before considering any
version change. Updating, rollback, migration, uninstall, physical station
acceptance, legal review and redistribution remain separate work.
