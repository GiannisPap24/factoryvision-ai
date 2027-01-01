# Security and privacy

FactoryVision AI runs on loopback under one trusted local Windows profile
for protected inspection stations. Owner mode remains single-user.
Keep the app off the public internet and outside multi-tenant deployments. The launcher binds `127.0.0.1:8501`, keeps
CORS/XSRF protections, disables telemetry and static serving, and validates uploads.
These controls do not establish production security or industrial reliability.

Full input images stay in process/session memory. Explicit visual saves can
retain a crop. Clearing a session does not securely erase RAM.
Inspect starts in Upload mode. Choosing Camera mounts the local browser's
video-only still-photo control. Browser device permission controls access to the
live preview. Taking a photo passes a JPEG to the local app for validation and
measurements. The separate image-permission checkbox and Run action gate inference.
While Camera is selected, a bundled Streamlit component checks the native
preview's video track, frame timing and available camera permission status.
During live preview it displays known exposure and focus modes and whether
the browser lists manual exposure. These labels and permission status stay
in the browser, outside the measurements and exports. The component never
reads pixels, changes settings, requests another device or sends telemetry.
The separate [Camera Control Center](docs/interface.md#camera-control-center)
can adjust only the current preview track after an explicit Apply or Restore.
It keeps constraints and readings in browser memory. It never requests a
device, reads image pixels or sends settings to the server. An operator must
check the frame, approve adjustments and verify restoration before leaving.
Ending a stream does not guarantee that the hardware resets. Both shutter
checks are interface aids. Keep validating the scene and every received input.
Select Upload or clear the inspection to leave camera mode.
Count and aggregate upload limits apply after reception and are not operating-system
memory quotas. Do not expose the server publicly or upload sensitive images.
Datasets, weights, secrets, private audit logs and local environments are excluded
from the source release. Dependency installation uses separately licensed upstream
packages; no dependency binaries are bundled here.

## Protected inspections

[Enrollment](docs/local-demo.md#enroll-a-new-inspection-station) is opt-in and
only supports a fresh local Windows station. Keep the profile, launcher,
working directory and backups under trusted custody. Always launch with
`FACTORYVISION_INSPECTION_REQUIRE_LOGIN` set. A marker or station directory
also requires authentication. Without either indicator after a restart,
an unconfigured launcher can start a new unprotected owner workspace.

The [operations dashboard](docs/interface.md#operations-dashboard-v31) limits the researcher account
to packaged evidence. Inspection administrators manage accounts and checks
without access to inspection contents.

The [inspection roles](docs/interface.md#inspection-accounts-5g7) are
application permissions. They assume a trusted OS owner controlling the
console and filesystem. They cannot isolate mutually hostile users with
shell access to that profile. Use named, anonymous IDs and distinct
passwords. The app uses salted scrypt verifiers and Windows current-user
DPAPI to protect accounts, the latest 1,024 events, history, visual
cases and manual cases. The live station has no portable decryption
key or plaintext fallback. The offline inspection export below uses a
separate recovery key for each authorized copy.
Each protected manual crop has a separate encrypted entry. Its random
storage handle, approximate size and the number of entries can be visible
to someone with filesystem access. Preserve the whole station file.
Do not place model artifacts, original images or downloads in this store.
The separate 6A credentials, logs, archives and backups cannot restore it.

Activity records UTC time, action, account ID, status and optionally a
short target digest or managed account ID. Failed login attempts show no
claimed identity. The rolling log is local, can lose older events and
cannot prove who was at the keyboard. It records no review text, frames,
paths or passwords. A prepared browser export still requires a valid
supervisor session when requested. Revocation cannot recall delivered
bytes, prevent copying displayed values, clear browser caches or guarantee
that a suspended tab blanks immediately. Sign out before handover. Do not
leave a live or disconnected session unattended.

## Inspection station recovery

For an enrolled station, follow [5G.12 inspection backup and recovery](docs/protocols/inspection-backup-v1.md)
to create a separate encrypted file and rehearse reconstruction in a new
directory. Keep the key apart from the file and record its SHA-256 and
earliest deadline independently. A verified file alone cannot prove
recovery. Invalidate outdated copies after deletions and enforce disposal
of all retained material including isolated drills.

The [Recovery Status Center](docs/protocols/inspection-backup-v1.md#check-a-destination-after-an-interruption)
uses a sealed local receipt and a live inspection administrator grant.
It reports counts and checks without exposing inspection contents. A
custodian with the original copy, separate key and fingerprint can check
a locked destination in a private console under its Windows profile.
Neither check changes access or proves freshness against a rollback of
the whole station. Keep unresolved destinations offline and preserve
any SQLite sidecars.

For [5G.13 station migration](docs/protocols/station-migration-v1.md),
use generated data only. Keep the two installations and their custody
records independent. Normal sign-in remains closed on receipt until the
two new credentials and the original evidence pass handover. Record the
observed machines, reboot and witnesses separately. The software receipt
alone cannot prove any of these or authorize retirement of the source.

The procedure below covers a same-profile cold restore. It does not
provide independent audit custody or rollback detection.

### Verify a freshly made copy

From the original enrolled directory, after making the offline copy in
step 1 below and before reopening the station, an administrator can run
`python -I -m factoryvision.inspection_accounts verify-backup`. Use a
trusted private console. Enter the absolute local directory containing
the copied `.factoryvision` tree and sign in at the prompts. Leave both
locations untouched during comparison. The app must remain stopped.

The command compares the separate marker and station file byte digests
with the locked originals before writing the login event. It rejects
self-comparison, links, missing files, sidecars and mismatches. It reads
the copy as bytes and never opens it as a database. A successful check
records the comparison time in the live station. Login and audit updates
immediately change the live bytes. A later comparison needs a fresh copy.
Subsequent inspection or managed account changes mark the match outdated.
A failed check creates no success record. The dashboard may still show
an older success. Audit-only updates do not indicate changed inspection
data. Keep separate evidence of the snapshot time, hashes and custody.
Matching files cannot establish recoverability or substitute for a drill.

### Cold restore procedure

1. With the app and administrative consoles stopped, preserve the current
   `.factoryvision/inspection-login.required` marker and
   `.factoryvision/inspection-access/station.sqlite3` together. If a
   SQLite sidecar exists, preserve everything and stop for storage review.
   Keep the pair private. Record SHA-256 digests and the snapshot time
   separately under trusted custody. Replace obsolete backups after account
   or data changes and enforce the original case and crop deadlines.
2. Recover only the latest independently verified pair to the original
   directory on the same station and Windows profile, with all sessions
   stopped and destination files absent. Preserve damaged files separately.
   Confirm both digests before starting. An older copy can reinstate
   credentials, deleted records or earlier role assignments. If freshness,
   custody, retention or profile recovery is uncertain, keep access closed.
3. Launch with the required-login setting. Review accounts and activity as
   administrator. Confirm a restricted ID can read expected retained records
   but cannot export or delete. Check assignments as supervisor. Investigate
   missing records before resuming work. Never use initialization as recovery.

## Owner-mode storage

[Local inspection history](docs/interface.md#local-inspection-history-5l) is optional.
Treat `.factoryvision/`, SQLite sidecars and backups as private. The database is
unencrypted and shared by sessions using the same launch directory. Use a trusted
local directory with private access permissions outside synced or shared folders.
Do not commit, package, upload or open a database supplied by another party.
History CSV and JSON files include stable run IDs, UTC times, scores and model
identities. Keep downloads private. Removing a record leaves downloaded copies
and backups intact and cannot guarantee secure erasure.

[Defect Memory](docs/interface.md#defect-memory-with-earlier-inspections)
reads existing history on request. Its separate Human Review file chooser
accepts only explicitly selected local JSON exports for comparison. File
names appear in the chooser and the full files, including revision notes,
reach the local Streamlit process. Use only your own permitted, non-sensitive
exports. Validation checks structure and registered methods. Files are unsigned
and cannot prove authenticity or reviewer identity. The comparison omits
notes and writes no review archive. Clearing the selection does not securely
erase browser or process memory or delete downloaded copies.

**[Product traceability](docs/interface.md#product-traceability-5g9)** is
optional. Only enter approved, non-sensitive production codes. These
values can reveal business activity and correlate records. Never enter
personal details, credentials or customer information. Treat decoded
scanner text as untrusted. Check it against the physical label. Format
validation cannot establish authenticity or uniqueness.

Links share the parent record's access controls, storage and deletion
policy. Owner-mode databases are unencrypted. Protected stations include
the saving account and protect links with the inspection store. Readers,
operators and supervisors can search across the station's saved records.
Only operators and supervisors can record new links on a protected station.
Deleting one record leaves independently retained records and backups
unchanged. Trace fields are excluded from the application exports.
The first traced save upgrades its store beyond older builds' support.

**[Before and after reinspection](docs/interface.md#before-and-after-reinspection-5g10)**
requires a traced case. Operator and supervisor accounts can record one
post-repair view with a separate permission check. Reader accounts can
browse the pair. The station records the account, save time, second set of
production codes, action and conclusion. The original case owns these
details. Both crops use its original 30-day deadline. Deleting the case
also deletes its repair. Treat backups and caches accordingly.
No full second image, uploaded filename, metadata or free-text notes
belong in this record. A matching label, a distinct crop and human
alignment checks cannot prove image origin, capture time, physical identity
or a successful repair. Keep production release decisions separate.

**[Root cause analysis](docs/interface.md#root-cause-analysis-5g11)**
stores structured assessments with each case. Each revision includes a UTC
time, role, station alias where enrolled, defect, status, optional cause and
evidence category or reason. Do not enter personal data in production codes.
No supporting attachment or free-text record is collected. Owner storage
is unencrypted. Protect these records, their backups and displayed small
groups as sensitive operational data. Deletion or expiry of the parent
removes its assessments from the live store. Older backups remain separate.
The first assessment upgrades that case store beyond older builds' support.

On enrolled stations, readers can see case history, operators can record
hypotheses and unresolved findings, and supervisors can confirm, revise a
confirmation and view aggregates. A local owner can perform all three tasks.
A session attestation does not independently verify evidence, prove causation
or establish separation between investigator and approver. Revisions are
append-only through the application, without independent custody. Keep these
observations outside model evaluation, personnel and release decisions.

[Pre-shift cards](docs/interface.md#pre-shift-check-5e4) contain numeric
setup and shift identifiers, capture context, marked positions and readings.
Keep them private. Only the local owner or a supervisor can issue a card
through the application. Treat imported files as untrusted. Their checksums
cannot establish approval, authenticity, custody or chronology. The guide
has no machine control or release authority.

The [Model Management Center](docs/model-catalog-demo.md#model-management-center)
compares public 5B exports by exact bytes, without deserializing uploads.
The file picker allows up to 1 MiB and the comparison accepts at most
64 KiB. Only use public registry metadata. A match does not establish
authorship, runtime compatibility or rights to the underlying data.
Switch and rollback practice has no link to model execution or storage.

[Dataset proposals](docs/dataset-builder.md) need their own documented
permission to use and retain the actual images, review evidence and codes.
The ZIP contains full-size pixels. Both ZIP and JSON contain the complete
record history with recoverable 8 × 8 RGB thumbnails and account aliases
where present. They are private and unencrypted. Use a controlled destination
and enforce the earliest deletion deadline across all copies. A download
cannot be recalled. Never commit a proposal or import a historical test.

AI Dataset Manager restricts the proposal and review controls to the local
owner or a signed-in inspection supervisor. Keep both receipts separate
from the manifest. The read-only review checks the supplied study, history,
expiry and receipts. The builder checks internal consistency only. A matching
digest cannot identify the custodian, prove rights or rule out earlier use.
Keep source release, acquisition, reviewer and group evidence separately.
Practice uses generated rows in session memory and has no proposal export.

[Blind review](docs/interface.md#blind-review-5j) isolates the review
session. Individual accounts and honest declarations are essential.
A retained record of participation can exclude someone. Blind offers and
commits check protected manual and inspection trace links under the station
lock. Invalid attribution on matching records blocks the check. Deleted,
unlinked or unrecorded work may leave no evidence of involvement. The service
cannot detect all earlier viewing, shared credentials, discussions or
selection bias. A recognisable crop is still sensitive. Admit only approved
regions and sign out before handover. This is separate from case approval,
ordinary second review and dataset permissions.

[Timed reviews](docs/reporting.md#timed-reviews-5i) accepts durations
only. Keep names and case codes out of this session field. The export
includes a nearest-rank percentile that equals one of the entered times.
Small groups can be recognizable even without a list. Restrict sharing.

[Production lot recurrence](docs/reporting.md#recurrence-by-production-lot-5h1)
is limited to supervisors and the local owner. Treat lot codes, case IDs
and small groups as sensitive. Landmark positions remain in the session.
The comparison adds no persisted registration, crop or export. Check the
original records for independent physical items and valid reference points.

**[Manual inspection](docs/interface.md#manual-inspection-5g8)** uses
unencrypted `.factoryvision/manual-inspections.sqlite3` in owner mode.
Keep it private. Permission to inspect a frame and permission to retain
the crop are separate. The store keeps IDs, UTC times, source, group,
dimensions, region coordinates, review state and structured observations.
For the [matte aluminium profile](docs/interface.md#metal-surface-inspection)
the case also retains the station setup, warning flags and human outcome.
The settings download includes source, dimensions, region, optional angle
and limits. Share only with authorized staff. A matching file cannot verify
the camera, fixture or material. No new image is retained with these settings.
The optional [golden reference](docs/interface.md#golden-reference-and-calibration)
holds a grayscale thumbnail of the inspection area, its luma digest, readings
and limits in the current session. Treat the thumbnail as image data. It can
show the entire scene when the area covers the frame. Use only permitted
content. Clear the inspection before handover. The application does not
include this reference or comparison in case storage, backups or exports.
The [surface difference view](docs/interface.md#surface-difference-visualization)
can reveal the part and its surroundings even when only changes are shown.
Treat the map and overlay like the original image. The inspection workflow
does not save either view. Browser display and manual screenshots can
still expose their contents.

The [manual surface report](docs/reporting.md#manual-surface-analytics)
can reveal production identifiers, dates and where findings recur.
Restrict screen access to the local owner or authorized supervisor.
The report uses live case metadata without loading crop pixels. It adds
no archive, export or retention period. Opening a source case can display
its retained crops. [Early warnings](docs/reporting.md#early-warning-rules)
also show case prefixes and exact UTC save times for the groups compared.
The report does not send notifications or retain warning history.
Clear the view before handing over the station.

The separate [metal inspection draft](docs/reporting.md#manual-metal-pdf)
is available to the local owner or, on a protected station, a supervisor.
The download checks the retained case revision and access again before
returning a PDF. The reference, exact times, observations and measurements
can identify work by correlation even without photos, account names or
production codes. Treat the PDF, browser downloads, print queues and any
completed forms as sensitive. Station expiry, logout and deletion cannot
recall a copy already delivered. Use approved local storage and printing,
apply site retention and keep copies out of the repository. The reference
is a lookup aid and provides no tamper protection.

[Quality actions](docs/interface.md#inspection-workflow-and-quality-rules)
require a protected supervisor account distinct from the original author.
Use individual accounts. Account separation cannot establish that two
different people acted or that a written concession exists. Station roles
do not grant site release authority. Use non-personal instruction and
concession codes only. Readers of the manual history can see those codes
and the recorded actor IDs. The station retains versioned rule settings
and their authors as configuration even after the last case expires.
Decision history follows case deletion and the 90-day case lifetime. The
protected activity ring and encrypted backups have separate lifetimes.
The local history cannot prove that the entire station was never rolled
back. Keep independent records as required by the site.

Protected stations also retain inspection account IDs. Only the selected
RGB crops are retained as image evidence. A [surface map](docs/interface.md#multi-defect-inspection-and-surface-mapping)
can disclose the relative positions of up to five findings. Inspect every
selected crop before consenting. Distinct regions together may cover at
most 75% of the frame with overlaps counted. This limit cannot guarantee
anonymity. The map entries, secondary crops and location reviews share
the first crop's 30-day deadline. Exclude sensitive subjects,
personal identifiers and official test data. No full frame, original metadata,
filename or free text belongs in this store. An optional
[line annotation](docs/interface.md#interactive-defect-annotation) can reveal
the location and shape of a suspected defect. Protect its coordinates and
location review like the crop. [Reference spans and a provisional grade](docs/interface.md#defect-measurement-and-severity-assessment)
can also disclose part dimensions and quality information. They share the
same restrictions and expire with the crop and line 30 days after the
initial save. The app records the operator's declarations and cannot certify
physical calibration or site authority. The case and observations expire
after 90 days. Expiry is enforced
on access and workbench reruns. Review does not authorize training reuse.
Protect backups under the same deadlines. An idle application cannot
scrub old backups, browser caches or process memory.

The [measurement repeatability check](docs/interface.md#measurement-verification-and-repeatability)
keeps its series in the current inspection session. Its optional numeric
download can disclose geometry, scale, reference lengths, positions and
measurement variation. It omits images, raw endpoints, filenames, account
names and case identifiers. Protected stations require export permission
and recheck it at download. The owner preview uses synthetic inputs only.
Store any downloaded copy under site controls and remove it when no longer
needed. Clearing the check cannot revoke a file already downloaded.

**[Visual memory](docs/interface.md#visual-memory-5g1)** uses a separate
unencrypted `.factoryvision/visual-memory.sqlite3` in the launch directory.
Keep this directory private to a single trusted owner, off shared or synced
storage. Other sessions using the same directory can view and delete cases.
No application login or encryption protects them. Do not copy in another
database, include it in support bundles or retain backups beyond the same
deadlines. Do not store sensitive scenes, people, personal identifiers or test data.
The region, full-frame anomaly grid, group numbers and review decision
can all reveal product information. No source file, EXIF, filename, free
text, input hash or reviewer name belongs to the stored projection.

Optional [case follow-up](docs/interface.md#case-follow-up-5g6) keeps team
numbers, priorities, deadlines, status, timestamps and resolution choices
in the same unencrypted file until deletion or case expiry. Use anonymous
team codes only. These codes do not authenticate the editor or restrict
access. All trusted sessions can read and amend assignments. A local file
owner could modify history. Do not rely on it for independent audit.
The 6A diagnostic roles, archives and station backups exclude this file.

**[Find earlier maps](docs/interface.md#visual-retrieval-5g2)** reads selected
grids without fetching photo pixels. It computes descriptors in memory. There
is no saved similarity index or retention extension. Treat the displayed
overlays as private product information. Close the view before sharing a screen.

**Compare current map** uses the active result in memory. An additional
**Show both image regions** action reads one unexpired crop after checking
the current inventory. The standalone save control still requires explicit
permission. **Filter case library** limits the cases offered for browsing
and saved searches in one view. It grants no access rights and does not
hide cases from another local session or a separate Inspect comparison.
The generated evaluation cannot enroll cases from the local database.

The workstation UTC clock governs expiry. Crop removal is due after 30 days.
The case expires after 90 days or 180 days from a confirmed reference action.
Cleanup requires a running app and writable local storage. If the store is
locked or the expiry check fails, resolve the warning and refresh. Contents
can remain on disk until a successful check. Deleting a case does not clear
existing displays, the current result, backups or separate exports. SQLite
page clearing cannot guarantee secure erasure on the physical drive.

The [offline preparation commands](docs/protocols/offline-readiness.md)
accept coded metadata, simulate fictional handoffs in a private local
temporary folder or check an installed app. Keep codebooks and baseline
receipts separately. Treat group counts as potentially sensitive. Use a
trusted, idle installation with its local interpreter and metadata services.
The station report cannot establish source authenticity, dependency file
integrity, scientific eligibility or permission to operate equipment.

[Station maintenance](docs/protocols/station-maintenance.md) requires
trusted local Python and private local working and temporary directories.
Keep approved wheel identities and backup receipts separately. The package
check reads bounded copies without importing their code. Only synthetic
records and disposable selectors are used by the rollback and sender drills.
Assume exclusive custody during checks. The tools do not protect against a
compromised host or concurrent replacement. Operational counts and incident
categories may be sensitive. The 5K custody input includes reconstructible
previews. Restrict command history and process visibility for receipt IDs.
Do not put private manifests or reports in source control.

The [supervisor rehearsal](docs/protocols/station-maintenance.md#6b-supervisor-loss)
uses two separate interpreters per case and temporary files on the same
trusted host. Its checkpoint is local. It provides no independent custody
or protection against restoring every file to a previous state.
The [runtime notice inventory](docs/licensing.md#runtime-inventory-reference)
requires a trusted local interpreter and application. It limits reads
to the bundled reference and selected metadata and notices of expected
distributions. It reports additional packages by count only. Treat the
result as private configuration information. It cannot verify executable
files, resolve licensing or grant deployment approval.

Use the [Station Health Center](docs/interface.md#station-health-center)
on a trusted loopback session. Obtain permission before selecting a file.
Streamlit receives its name and bytes when selected, even before a check
or the proposal confirmation. Keep manifests, receipts, aggregate counts
and downloaded briefs private. The app does not import these files into
inspection history. Clear session checks and sign out before handover.
This clears the app view and results without guaranteeing memory erasure
or removing downloaded files. Technical administrators have no route to
the proposal and workload tools. An unenrolled workspace assumes a trusted
single owner.

The [stability command](docs/protocols/stability.md) uses the same local
6A.20 transport with disposable principals and a separate temporary
journal per request. Review the schedule and limits before starting.
The UI cannot dispatch work from a report or plan. It accepts a bounded
synthetic report only after the owner or supervisor requests a check.
An exact plan digest establishes consistency, not authorization or file
authenticity. Keep reports under controlled access. Incomplete cleanup
requires local reconciliation before another run. The two built-in checks
share a single [disposable reservation](docs/protocols/stability.md#disposable-journals-and-interrupted-cycles).
Retained workspaces keep their full continuity protection. If disposal fails,
preserve the remaining files privately. They can include account verifiers.

The opt-in [6A.20 rehearsal](docs/protocols/inference-rehearsal-v1.md)
runs one fixed synthetic measurement with separate operator and supervisor
diagnostics accounts. Use a disposable workspace. Keep the receipt private
and separate from the journal. Both accounts and the original files are needed
for status recovery. Preserve ambiguous evidence for manual review. The
local checks assume trusted installed code and cannot establish independent
custody or prevent rollback of all copies. No upload or model route is enabled.

The optional [synthetic probe API](docs/protocols/local-probe-api-v1.md)
runs on an ephemeral loopback port. Only the trusted local Streamlit process
or a standalone local client should call it. Each listener uses
[separate bearer credentials](docs/protocols/local-probe-api-v1.md#caller-permissions)
for reading, submitting and cancelling. Status is the default permission.
The credentials expire after 120 seconds or on listener closure, whichever
comes first. Keep them in memory and out of logs.
[Windows caller verification](docs/protocols/local-probe-api-v1.md#windows-caller-verification)
also requires the client connection to belong to the listener process with
its original primary token, logon and session. A separate program under
the same account is denied. Code in the trusted process, shared sockets,
Streamlit users and direct filesystem access remain outside this check.
Unknown or interrupted work and uncertain cleanup disable action grants
at launch. No caller identifiers are written to the activity log.
Never forward the port or use this interface with real images.
Preserve the original journal and companion file together. After a restore,
loss of either file or an uncertain outcome, stop and reconcile with the
owner. Never use a fresh database to retry a possibly executed request.

[Local diagnostics accounts](docs/protocols/local-probe-api-v1.md#local-diagnostics-accounts)
are optional for the synthetic workbench. Use a private launch directory
and set `FACTORYVISION_PROBE_REQUIRE_LOGIN=1` for every shared launch and
audit command. Check for the sign-in form before handing over the station.
Keep the account database, marker, backups and any sidecars private. The
database includes IDs, roles, salted password verifiers and failure counters.
The existing Windows user and filesystem permissions remain the trust boundary.
A person who controls the terminal, the code or these files can bypass the
application policy. The station owner can issue replacement passwords.
There is no protection against a hostile local administrator, joint rollback
of all account files or password sharing. Anyone with access to the browser
can use an unattended session. Sign out explicitly and lock the workstation.
The roles apply only to 6A diagnostics and do not protect Inspect, uploads,
other app history or standalone owner tools. Keep these out of shared reach.

The workbench checks roles at the service boundary as well as in the UI.
See [OWASP authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html).
Account names and passwords must stay out of request bodies, worker commands,
request journals, independent logs, timings and browser exports. The diagnostics
password is submitted only to
the trusted loopback Streamlit server. Never enter a Windows password.

[Account activity](docs/protocols/local-probe-api-v1.md#account-activity)
is sensitive, even with pseudonymous references. Only the supervisor view
resolves them to diagnostics IDs. Use one ID per person, never recycle IDs,
and keep the screen and account database private. A local file reader can
correlate records with the account roster. The digest chain detects accidental
changes against its stored head. Both live in the same trust boundary.
A complete rollback, deliberate rewrite or loss of the original account store
can erase attribution. The independent log and its retained copy cannot
restore names. No claim of independent identity proof is made.
See [OWASP logging guidance](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
on collecting only the required fields and limiting access to records.

[Activity archives](docs/protocols/local-probe-api-v1.md#activity-retention-and-archives)
remain sensitive. Limit filesystem access to the trusted station account
and designated custodians. The owner sets those permissions. Path checks
do not establish private ACLs or guarantee durable storage. Keep archives
on a persistent private volume outside temporary and cleanup locations.
The app uses user-scoped
[Windows DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata).
[Decryption](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptunprotectdata)
normally needs the same Windows credentials and computer. A process with
that access may read the archive. Keep the original account store, markers,
journals, profile and every archive available. Preserve separate protected
copies under independent custody. File identity checks and profile binding
limit restoration. A copied database alone cannot recover the station.

Only the archive files gain this encryption. Moving rows does not securely
erase SQLite pages, backups or other local traces. No automatic purge,
independent signature, rollback protection against a coordinated rewrite
or automatic disaster recovery service is provided. Keep all versions private and
out of source control, build outputs, support bundles and screenshots.

[Recovery readiness](docs/protocols/local-probe-api-v1.md#recovery-readiness-6a19)
is for enrolled synthetic diagnostics only. A successful offline check
records the source contents digest, backup fingerprint, event count and
UTC times in a profile-protected local cache. Access requires a current
diagnostics administrator. A missing, damaged or replayed cache cannot
replace the owner's independent records. The inactive drill uses temporary
sensitive working files. Use private storage outside shared or synced
folders. Regular cleanup is not secure erasure. Never rely on this check
for the separate inspection databases.

[Offline recovery](docs/protocols/local-probe-api-v1.md#offline-backup-and-station-replacement)
adds a distinct, sensitive `.fvbk` snapshot. It contains account IDs,
roles, per-account activity and synthetic results. It excludes login
verifiers, passwords, images, user-supplied paths and sessions. The Windows
[CNG authenticated cipher API](https://learn.microsoft.com/en-us/windows/win32/api/bcrypt/ns-bcrypt-bcrypt_authenticated_cipher_mode_info)
provides AES-256-GCM with a fresh 96-bit nonce and 128-bit tag. The private
console generates a fresh 256-bit key per file. No passphrase derivation
or plaintext fallback is available. The file and the matching key give
access to these records and the ability to prepare a replacement. Protect
the key as a recovery credential. Keep a separate trusted record of the
latest file SHA-256 and station activity. Avoid command history, recording,
screenshots, shared terminals, logs and support tickets. The key is shown
once. Closing the terminal does not guarantee erasure of memory or scrollback.

The administrator authorizes creation. A custodian needs the key and
trusted receipt to restore. The tool cannot enforce physical separation,
check that the original machine has stopped, prevent cloning by a trusted
key holder or detect replacement of all copies and receipts together.
Prepare private local folders with appropriate ACLs and offline protection.
Keep the original station retired. Review every identity before restoring
access. A restored log is reconstructed evidence for continued diagnostics.
Preserve the original snapshot, logs and any independent reference.

The [synthetic API limits](docs/protocols/local-probe-api-v1.md#resource-limits)
cover a single application process. A separate application instance has
its own budget. If worker cleanup is uncertain, preserve the original logs
and confirm termination before considering another launch. Starting another
instance cannot establish the previous outcome.

**Demo → Capture diagnostics** uses a private, single-owner log in
`.factoryvision/diagnostics`. Run creates `checks.sqlite3`, `checks.sqlite3-guard`
and `owner.id`. First use also creates a 32-byte integrity digest at
`.factoryvision-recovery/checks.sqlite3-seal` under the same application root
and a 32-byte [profile receipt](docs/protocols/local-probe-api-v1.md#continuity-after-restart)
under `%LOCALAPPDATA%/FactoryVision/ProbeContinuity/v1`. Keep both folders
and the profile receipt private and intact. Opening or refreshing allows
status requests only. A run authorizes the selected sequence and its cancellations.
The workbench keeps its credentials in server memory. The journal ID grants no API
access.

Only the Demo client can request a scoped transfer of the five built-in
patterns. The API checks exact PNG bytes before reservation. The isolated
worker rechecks those bytes before decoding. No general upload route is
enabled. Timing reports contain only synthetic measurements and client times.

The profile receipt can detect a joint rollback of both workspace folders
after restart at the same path under the same Windows profile. The digests
cannot reconstruct a missing log. A [process-local check](docs/protocols/local-probe-api-v1.md#continuity-across-sessions)
also remembers observed records across tabs while the application runs.
All locations depend on the same local user. After restart, a matching
rollback or complete loss of all locations can escape detection. Changing
profiles or launch roots can also hide prior work. Stop on suspected loss
even if the screen looks empty. Follow the [recovery steps](docs/protocols/local-probe-api-v1.md#workbench-recovery)
before considering further use. Earlier workbench logs remain view-only.

The optional [independent activity log](docs/protocols/local-probe-api-v1.md#independent-activity-log)
is private operational history. Keep its original file in a dedicated local
directory outside the application and Windows profile, preferably on
separately retained storage. The application opens it for append and read
only after explicit preparation. Preserve the same launch configuration.
The chain can detect inconsistent copies while one survives. A local user
can still alter all copies. The activity log is unsigned, unencrypted and
cannot certify execution, identify an operator or authorize recovery.
For an enrolled workspace, use
[read-only verification](docs/protocols/local-probe-api-v1.md#verify-the-original-workspace)
before reopening after a disruption. In the app select
[Demo → Verify history](docs/model-catalog-demo.md#verify-history) before
opening diagnostics or refreshing the log. Either of those actions can
record an interruption. A matching snapshot can still contain
an unresolved request. Keep every original file, including SQLite sidecars.
Neither verification nor inspection grants permission to repeat work.
A separately [retained copy](docs/protocols/local-probe-api-v1.md#compare-with-a-retained-copy)
can reveal a rollback of all live files if the copy still includes events
that were lost. Its provenance, expected length and independent custody
remain the owner's responsibility. Matching a prefix cannot detect a
later loss beyond that prefix or a joint rollback including the copy.
Keep the live log, retained copies and command output private.

Use the pinned runtime and lockfile, and review updates explicitly. A clean local
check does not prove every dependency vulnerability is absent. The
[initial hosted CI run](https://github.com/GiannisPap24/factoryvision-ai/actions/runs/40376270944)
passed on 2026-10-26; passing CI is not a security guarantee.

## Reporting a vulnerability privately

GitHub private vulnerability reporting is enabled for this repository. Open
[Security and quality → Advisories](https://github.com/GiannisPap24/factoryvision-ai/security/advisories)
and choose **Report a vulnerability**. GitHub sign-in is required to submit a report.
Do not post secrets or exploit details in public issues, comments or social posts.

Include the affected source commit, a minimal synthetic reproduction and the
potential impact. Omit credentials, private dataset images, customer information,
model weights and unrelated environment logs. No response-time or supported-version
commitment is implied. Ordinary non-sensitive software feedback belongs in
[GitHub Issues](https://github.com/GiannisPap24/factoryvision-ai/issues).
