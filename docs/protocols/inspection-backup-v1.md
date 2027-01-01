# Inspection backup and recovery (5G.12)

Use this offline Windows console for **enrolled inspection stations** only.
It creates an encrypted logical copy, verifies a held copy or rebuilds a
separate station for a drill. The original installation stays in place.
Unenrolled owner files are outside this format.

**Σύντομος οδηγός.** Κλείστε την εφαρμογή. Για τη δημιουργία αντιγράφου
χρειάζονται διαχειριστής και επόπτης. Φυλάξτε το κλειδί χωριστά από το
αρχείο και καταγράψτε ανεξάρτητα το αποτύπωμα SHA-256 και τη λήξη σε UTC.
Η επαλήθευση ελέγχει το αρχείο. Η δοκιμή επαναφοράς γράφει σε νέο ιδιωτικό
φάκελο και ελέγχει ξανά τα δεδομένα. Κρατήστε τον δοκιμαστικό σταθμό
εκτός παραγωγής. Σε αβεβαιότητα για διαγραφές ή δικαιώματα, σταματήστε.

## Choose the correct procedure

| Need | Evidence |
|---|---|
| Check a cold copy for the original Windows profile and path | [Station file comparison](../../SECURITY.md#inspection-station-recovery) with `inspection_accounts verify-backup`. The dashboard tracks this separate check. |
| Check a portable inspection file | `create` or `verify` reports **Inspection copy verified**. No station has been recovered. |
| Prove the retained records can be reconstructed here | `restore` reports **Isolated restore passed** after committed readback. This is a drill on the stated host and profile. |
| Recover synthetic 6A diagnostic records | Follow the [6A procedure](local-probe-api-v1.md#offline-backup-and-station-replacement). The `.fvbk` file and diagnostic credentials are separate. |

## Prepare

- Use the trusted installed build in a private, interactive Windows console
  without transcripts, screen sharing, redirection or command recording.
  Close the app and other maintenance tools. Check the clock, disk space,
  authorization to retain **every** included record and custody of the
  source. Keep all locations idle until completion.
- Choose restricted, non-synced local directories outside the code and
  station trees. Use absolute paths with existing parents. Keep the
  backup and drill in separate trees. Avoid links and redirected paths.
  The examples use fictional drives. Supply no secrets on the command line.
- Keep a separate private register with a station reference, two approving
  account IDs, build, UTC snapshot and deadline, counts, SHA-256, custodian,
  date and result of each verification or drill, and final disposal.
  Keep the key separately in approved secret storage. Possession of the
  file and key allows access to sensitive records including blind reviews.

## Create and verify

From the original enrolled working directory run

~~~powershell
python -I -m factoryvision.inspection_backup create --file D:\Custody\shift.fvi5
~~~

Type `CREATE`, then sign in as inspection administrator and as a separate
inspection supervisor. Use normal sessions. Both must remain valid through
publication. These sign-ins update the source login audit and attempt
counters. The snapshot itself uses a read-only transaction. It performs
no housekeeping and writes no comparison status. Record the one-time
64-character recovery key privately and re-enter it at the hidden prompt.
Losing the key makes this copy unusable. Clear console scrollback according
to local policy. Record the returned fingerprint independently.

To check the held file, including after moving it to approved storage, run

~~~powershell
python -I -m factoryvision.inspection_backup verify --file D:\Custody\shift.fvi5
~~~

Enter the SHA-256 from the independent register and the recovery key.
Compare the UTC dates and counts with the register. A digest calculated
from an untrusted file cannot establish its origin or freshness. Check
for superseding backups, later deletions, changed permissions or lost
custody before each use. Stop if evidence is missing or inconsistent.

## Rehearse recovery

Use a **new, absent** directory on the intended Windows profile. Confirm
permission for this drill and that every record can still be recovered.

~~~powershell
python -I -m factoryvision.inspection_backup restore --file D:\Custody\shift.fvi5 --station E:\Drills\station-01
~~~

Supply the independent digest, key, `RESTORE` and a new unique administrator
password twice. The console verifies the complete copy before creating the
directory, seals the data for the destination and checks the committed
records with all accounts disabled. Only the original administrator ID
gets a new usable credential after successful readback. The restored log
adds `backup.restore` with a fingerprint prefix. The 1,024-event limit
still applies and new events can displace the oldest entries.

Record the result separately. If authorized for a functional check, use
the [required-login configuration](../../SECURITY.md#inspection-station-recovery)
in the isolated directory. Check the roster and log as administrator.
Use a separately provisioned drill reader to compare expected runs, links,
case history and retained regions. Confirm restricted actions stay denied.
Close the drill. Never point production at it, merge records or retire
the source on this evidence. Use the separate [5G.13 rehearsal](station-migration-v1.md) for a
synthetic cross-station handover. Generated migration copies require
that console and cannot be restored by this command.

## Check a destination after an interruption

An application exit can occur on either side of the activation commit.
Keep the destination isolated. Do not retry in place. Check authorization,
the independent register and the earliest deadline first.

**With administrator access** open **Station Health Center → Recovery
status → Check restored station**. New restores save a sealed receipt
in the same transaction as the administrator activation and audit event.
The read-only scan authenticates the protected stores and crops, checks
the event, compares store versions and checks account IDs, roles and
enabled flags against that receipt. The screen shows only aggregate
account counts, check results, time and guidance. It never needs a key.
Normal login activity does not change the access comparison. Password
values, temporary login delays and later changes that were reversed
are outside this comparison. Review the audit separately.

**Without login, with an older restore or for an independent comparison**,
stop the app and use the private console under the destination Windows
profile. Supply the original portable copy and the **existing** isolated
directory. Enter the independently recorded fingerprint and the key
when prompted.

~~~powershell
python -I -m factoryvision.inspection_backup status --file D:\Custody\shift.fvi5 --station E:\Drills\station-01
~~~

The console verifies the archive, origin, retained audit continuity,
logical records, crops and roster. It checks any present receipt. Older
destinations without one require matching original evidence. The
`FVINS001` archive format is unchanged.

| Console outcome | Exit | Next action |
|---|---|---|
| Restore confirmed | 0 | Only the administrator is enabled and data match. Verify custody and perform the attended review before any handover. |
| Interrupted before activation | 1 | All accounts remain disabled. Preserve the destination. If authorized, verify the copy and rehearse in a new location. |
| Access or data differ | 1 | Review later records, role grants and deletions. A difference alone does not establish damage. Never overwrite later work. |
| Activation unconfirmed | 1 | The retained log may no longer cover the transition. Seek independent evidence. |
| Check could not finish | 2 | Keep all files and journals in place. Check the Windows profile, copy, key, fingerprint, permissions, deadlines and storage with the custodian. |

The check never repairs a database, removes a journal, retries the restore
or unlocks accounts. A missing success reply alone is inconclusive. The
receipt is local to this destination and cannot detect a rollback of the
entire station or establish that a copy is still the latest authorized one.

## Contents, limits and failure handling

- The encrypted stream contains saved scalar runs, manual and visual cases,
  retained crops and repair pairs, optional manual lines, reference spans,
  provisional line grades and their basis, location reviews, review and
  follow-up history, cause
  revisions, blind reviews, product links, recorded actor IDs, the role
  roster, supervisor ID, source marker digest and recent inspection activity.
  It cannot supply attribution missing from the source. It excludes original
  full inputs, unsaved work, models, diagnostic data, passwords, verifiers,
  session grants and the old station key material.
  Lines, scales, provisional grades and location reviews share the original
  crop deadline. After the first annotated save use a build supporting the
  updated manual schema for backup, restore and station migration, even
  after the line expires. Saving a scale or a provisional grade requires
  V1.4 support. Restored spans apply only to the original capture.
  The first [multi-finding save](../interface.md#multi-defect-inspection-and-surface-mapping)
  requires V1.6 support at both ends, including after expiry. One mapped
  case counts once. Inventory counts each retained crop once even when
  several traces use it. During a drill check each number, type, grade,
  position and location verdict against the source before its deadline.
  Confirm that only selected regions appear in the reconstructed view.
- First activation of [station quality rules](../interface.md#inspection-workflow-and-quality-rules)
  requires V1.10 support at both ends. Check the rule and action counts
  separately from cause and follow-up revisions. Verify rule numbers, codes,
  dates, actors, actions and concession references on the restored station.
  The rule history alone is meaningful backup content after the last case
  expires. A genuinely empty station is still refused. Reconfirm applicability
  and site authority before use on another computer.
- The `FVINS001` format uses the existing [Windows CNG](https://learn.microsoft.com/en-us/windows/win32/api/bcrypt/ns-bcrypt-bcrypt_authenticated_cipher_mode_info)
  AES-GCM provider with a random 32-byte key per copy. Authenticated blocks
  bind a snapshot identifier and position. The reader checks the file
  fingerprint, ordered records, fixed schemas, references, retained bytes
  and a final logical digest. It rebuilds tables in memory with local SQL.
  Each block carries at most 2 MiB of records. The file limit is 1 GiB.
  Filename, file size and filesystem times remain visible. Restored stores
  use the station's current-user [DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata)
  protection. Use a trusted OS owner and sufficient memory for rebuilding.
- The copy expires at the **earliest** included case or crop deadline,
  capped at 30 days from creation even for scalar history alone. A stricter
  local policy takes priority. Existing 30/90/180-day rules and renewal
  dates survive recovery. Neither verification nor restoration resets them.
  Expired source material blocks creation. Run the authorized station
  retention procedure separately before retrying.
- Replace superseded copies after changes. Withdraw affected copies and
  drills immediately after deletion or loss of authority. Dispose of copies,
  keys, drill data and any interrupted `.fvi5.partial` files under local
  policy by the earliest applicable deadline. Expiry checks require a
  correct clock. They cannot recall a copy, detect every rollback, enforce
  disposal or erase independent files.
- On failure keep the original and the custody evidence intact. Treat a
  missing success report as inconclusive. Keep any incomplete destination
  offline, investigate storage, identity, authorization, deadlines and
  integrity, then retry with a fresh destination. Never reuse a partial
  file, overwrite an existing station or bypass a failed check.
