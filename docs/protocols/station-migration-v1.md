# Windows station migration rehearsal (5G.13)

This is a supervised **synthetic** transfer between two Windows installations.
The console generates a new disposable station with one reviewed training part.
Existing workspaces and ordinary [inspection backups](inspection-backup-v1.md)
are outside the rehearsal. No step retires a station or authorizes production.
Use only stations and media approved by the owner.

**Σύντομος οδηγός.** Εγκαταστήστε την ίδια έκδοση και στους δύο υπολογιστές.
Στον πρώτο υπολογιστή το `prepare` παράγει μία νέα συνθετική επιθεώρηση.
Μεταφέρετε μόνο το κρυπτογραφημένο αρχείο της δοκιμής. Φυλάξτε το κλειδί
χωριστά και καταγράψτε ανεξάρτητα το Transfer ID. Στον δεύτερο υπολογιστή
το `receive` αφήνει τους λογαριασμούς κλειδωμένους. Κρατήστε το Destination ID.
Μετά την επανεκκίνηση εκτελέστε `handover`. Φυλάξτε την τελική απόδειξη
και κρατήστε τον αρχικό σταθμό ανέπαφο. Αν διακοπεί η διαδικασία, αφήστε
την εφαρμογή κλειστή και ακολουθήστε την [ενότητα 5](#5-interruption-and-acceptance).

## 1. Prepare both installations

Use two trusted Windows AMD64 PCs with separate intended Windows profiles.
Check the UTC clocks, available storage, custody and the
[local security assumptions](../../SECURITY.md#inspection-station-recovery).
Keep the app, administrative consoles and background maintenance stopped
throughout. Work in a private, interactive PowerShell window without recording
or redirection. Choose existing restricted local parent folders, outside
the app, other station trees and synchronized folders. Avoid redirected
directories and links. Source and target station directories must be absent.

On each PC install the **same reviewed wheel** in a clean local environment
using the matching source distribution's `pyproject.toml` and `uv.lock`.
Compare both distribution SHA-256 values with the owner's independent
record before extraction or installation. Check
[Windows tool setup](../local-demo.md) for Python 3.14.10 and uv 0.13.5.
For example, from the extracted source distribution, with an approved
dependency cache and tools on PATH, use

~~~powershell
$env:UV_PROJECT_ENVIRONMENT = Join-Path (Get-Location) '.venv-rehearsal'
$env:UV_OFFLINE = '1'
uv sync --locked --extra app --no-dev --no-install-project --python 3.14.10
if ($LASTEXITCODE) { throw 'Locked dependencies unavailable' }
$py = Join-Path $env:UV_PROJECT_ENVIRONMENT 'Scripts\python.exe'
uv pip install --python $py --no-deps 'D:\Kit\factoryvision_ai-0.1.0-py3-none-any.whl'
if ($LASTEXITCODE) { throw 'Installation failed' }
uv pip check --python $py
if ($LASTEXITCODE) { throw 'Incompatible packages' }
& $py -I -m factoryvision.station_migration --help
~~~

If the locked packages are missing, have the approved installation process
provision them first. The kit contains application code and the dependency
lock. It excludes Python, the dependency cache, research data and weights.
Never copy the original virtual environment, `.factoryvision`, station
marker, SQLite files or profile. [Windows data protection](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata)
is applied afresh under the receiving profile.

## 2. First PC · prepare

~~~powershell
& $py -I -m factoryvision.station_migration prepare --station C:\Drills\Sender01 --file D:\Custody\trial.fvi5
~~~

Type `PREPARE`. Store the one-time recovery key privately, then re-enter it
at the hidden prompt. Clear console scrollback according to local policy.
The source is disposable. Four generated role IDs use random source
passwords that are discarded. The console records a generated manual case,
a product link and an independent supervisor role's response. These are
scripted roles and fabricated observations. No person, camera or AI is
needed to create the training part.

Record the build ID, file SHA-256, source event count, UTC deadline and
**Transfer ID** independently. The ID binds the file digest to a comparison
of package code, bundled resources, Python and direct application dependency
versions. This comparison assumes a trusted installation. It cannot certify
the origin of software or the physical machine.

Move a copy of `trial.fvi5` to approved private local storage on the second
PC. Keep the key and independent log separate from the media. Do not send
credentials in chat or store them in command arguments. Leave the first
station intact. The diagnostic 6A format and the ordinary 5G.12 restore
command cannot perform this handover.

## 3. Second PC · receive

~~~powershell
& $py -I -m factoryvision.station_migration receive --station C:\Drills\Receiver01 --file E:\Incoming\trial.fvi5
~~~

Enter the original Transfer ID and recovery key. Choose **different new**
passwords for `drill-admin` and `drill-reader`, each 15–128 characters.
Confirm each and type `RECEIVE`. Store the **Destination ID** from the
locked receipt independently. Confirm the original file and build digests
and deadline agree. No normal sign-in is available yet. Existing targets
cannot be reused or overwritten. A second receiver gets a different ID.

Restart the receiving PC with the same Windows profile. Re-establish
`$py` as the absolute path to the receiving environment's Python executable.
The console reopens the sealed station on disk. A process restart alone
cannot establish that a PC restarted or that two devices were present.

## 4. Second PC · handover

~~~powershell
& $py -I -m factoryvision.station_migration handover --station C:\Drills\Receiver01 --file E:\Incoming\trial.fvi5
~~~

Supply the transfer ID, key, destination ID and both new passwords.
Confirm `HANDOVER`. The console rechecks the case and original audit prefix,
uses temporary sign-ins for the administrator and reader, and tests both
permitted and denied operations. The two accounts become available in one
transaction with the handover event. The source operator and supervisor
remain disabled. Record the **Handover receipt** only after readback succeeds.

Only after a confirmed handover, check the result manually in the receiving
directory if authorized. If the receipt is missing, go to [section 5](#5-interruption-and-acceptance).
Use the same `$py` and keep the original app stopped.

~~~powershell
Set-Location -LiteralPath 'C:\Drills\Receiver01'
$env:FACTORYVISION_INSPECTION_REQUIRE_LOGIN = '1'
& $py -I -m factoryvision.app
~~~

As `drill-reader` check the manual case for `FV-DEMO`, lot `TRAINING`,
serial `PART-01`, both observations and the retained crop. Check that
export and deletion are unavailable. Sign out. As `drill-admin` review
the roster and original activity followed by the receiving and handover
events. The administrator cannot read cases. Sign out and close the app.

## 5. Interruption and acceptance

**Σε διακοπή κρατήστε τον σταθμό εκτός λειτουργίας και όλα τα αρχεία ανέπαφα.**
Ειδοποιήστε τον υπεύθυνο φύλαξης. Μη δοκιμάσετε σύνδεση για να δείτε αν
ολοκληρώθηκε η ενεργοποίηση.

- Αν υπάρχει αρχείο `-journal`, `-wal` ή `-shm`, ακόμη και κενό, αν απέτυχε
  έλεγχος ή αν η πρόσβαση είναι αβέβαιη, σταματήστε. Καμία επανάληψη,
  επιδιόρθωση ή διαγραφή, ακόμη κι αν έχετε και τα δύο ID.
- Αν διακόπηκε η παραλαβή πριν καταγράψετε το Destination ID, διατηρήστε τον
  παλιό φάκελο ανέπαφο. Μετά τον έλεγχο επαναλάβετε το `receive` με το
  επαληθευμένο αντίγραφο μόνο σε νέο φάκελο.
- Για επανάληψη του `handover` στον ίδιο προορισμό ο υπεύθυνος πρέπει να
  επιβεβαιώσει την πρόσβαση, την ακεραιότητα, τα δύο καταγεγραμμένα ID
  και τους υπόλοιπους ελέγχους της ενότητας και να εγκρίνει την επανάληψη.
  Αν η ενεργοποίηση εκκρεμεί, η επιτυχής επανάληψη ενεργοποιεί τους δύο
  λογαριασμούς μία φορά. Αν είχε ολοκληρωθεί, επιστρέφει την ίδια απόδειξη.
- Όσο ο σταθμός είναι κλειδωμένος, η κανονική σύνδεση απορρίπτεται πριν από
  τον έλεγχο κωδικού, χωρίς νέο συμβάν ή αλλαγή μετρητή. Η αποτυχία κατά
  τον έλεγχο κωδικού γνωστού λογαριασμού και η απόρριψη ενέργειας λόγω
  δικαιωμάτων καταγράφονται ως διαφορετικά συμβάντα.

**Stop first.** Keep the app closed and the station offline. Preserve the
entire station directory in place, including the marker and all SQLite files.
Keep the encrypted copy intact and the key separate. Never test the state by
signing in. A missing reply alone cannot establish whether activation
committed. After a sudden exit, read the instructions without opening a station.

~~~powershell
& $py -I -m factoryvision.station_migration --help
~~~

**Stop conditions take precedence over both IDs.** Refer failed checks,
uncertain access or custody, an unreadable station or **any** SQLite sidecar
(`-journal`, `-wal`, `-shm`, even empty) to the custodian for
[offline review](../../SECURITY.md#inspection-station-recovery). Do not
retry, sign in, open the database for repair, delete files or overwrite
the station. Preserve an unresolved destination. If the state cannot be
verified, reject the run and use a new synthetic source only after review.
Never truncate a full history, bypass a denial, accept changed records
or reuse expired material.

**Before a manual handover retry**, the custodian must verify an intact,
readable destination under the same Windows profile, no sidecars, both
independently recorded IDs, the original file digest and build, key and
account custody, UTC clock and deadline. Check the independent record of
the restart. If the evidence is insufficient, stop. The 5G.12 backup status
command cannot verify a migration. The console does not diagnose the
interruption or retry automatically. A repeated handover checks credentials
and roles again and can add audit events even if activation already committed.

| Interruption | Action after review |
|---|---|
| `prepare` stopped before the Transfer ID was recorded | Leave the partial source and file alone. Use a new source directory and a new file for a fresh drill. |
| `receive` stopped before the Destination ID was recorded | Preserve the partial destination offline. Use the verified transfer and its recorded Transfer ID with `receive` in a new directory only. Record the new Destination ID and restart the receiving PC. |
| Role checks finished, activation had not started | The accounts remain locked. Only with the checks above and custodian approval, repeat `handover` on the same destination. It can activate the two accounts once. |
| A write was interrupted and a SQLite journal remains | **Stop.** The outcome is unknown. Preserve everything offline, even with both IDs. No retry or repair. |
| Activation committed before confirmation reached the operator | The two accounts are already enabled. With the checks above and custodian approval, repeat `handover` on the same destination to obtain the original receipt without a second activation. |

### What the audit can show

- **Locked destination.** Ordinary sign-in stops before account lookup and
  password verification. There is no new login event, failure count change
  or retry delay from that refusal. An empty log of refusals cannot show
  that nobody tried to sign in.
- **Account checks.** Only `handover` can test the pending accounts while
  locked. During these checks and after activation, a failed password
  comparison for a known account records a denied login without attributing
  an identity and counts toward that account's retry limit.
- **Role checks.** A signed-in reader denied export or an administrator
  denied case access leaves a separate denial for that action. These events
  can occur during handover itself. They do not prove activation.

### Acceptance record

Use an independent private log for the two physical asset references,
witnesses, UTC times, both installation digests, receipt IDs, observed
restart, role checks and disposal. Do not include passwords or keys.
Receipt IDs support comparison and carry no digital signature. A local
round trip proves software behavior only. Separate-device observation,
reboot, custody and acceptance are human checks.

The original crop deadline caps the drill at 30 days from capture.
Complete checks and dispose of both drill stations, copies, partial files
and keys sooner under local policy. Expiry blocks receipt and handover.
It does not remove independent files or deactivate an accepted station.
No live migration, source decommissioning or cutover is part of this drill.
