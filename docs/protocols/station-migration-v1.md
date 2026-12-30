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
Μετά την επανεκκίνηση εκτελέστε `handover`. Μόνο η τελική απόδειξη επιβεβαιώνει
τον έλεγχο της παράδοσης. Κρατήστε τον αρχικό σταθμό ανέπαφο.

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

Check the result manually in the receiving directory if authorized.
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

| Observation | Action |
|---|---|
| Preparation or receipt interrupted before its ID was recorded | Keep any partial files and station offline. Investigate and repeat the interrupted step with unused names. |
| Wrong key, ID, build, account or damaged data | Stop. Check custody, source record, installed versions and clock. Do not bypass a denial or substitute an unverified receipt. |
| Handover interrupted with both IDs available | Keep the app stopped. Retry `handover` on the same station. Until commit normal accounts stay disabled. If commit already succeeded the check reuses the event and receipt. Normal login attempts are audited and throttled. |
| History full, audit prefix changed, material expired or access uncertain | Reject the rehearsal. Repeat from a new generated source after review. Never truncate the original history to obtain a pass. |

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
