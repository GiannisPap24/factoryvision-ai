# Local demonstration setup

**Runtime:** Windows AMD64, Python 3.14.10, uv 0.13.5.
Owned source is MIT licensed. This source-only release contains no datasets or weights.

## First installation

Verified: Windows AMD64, Python 3.14.10, uv 0.13.5. Other platforms and
Python versions are not verified. You need Git and internet access for the first
installation. Open PowerShell in a folder where you want the checkout:

```powershell
git clone https://github.com/GiannisPap24/factoryvision-ai.git
if ($LASTEXITCODE -ne 0) { throw 'Clone failed' }
Set-Location factoryvision-ai
```

If already cloned, open PowerShell at that repository root instead.

### Download and verify local tools

Run these bootstrap blocks once for a new checkout. Existing verified tools can
be reused; the guards deliberately refuse to overwrite their directories. The following
blocks use project-local tools, without global installation or activation. Obtain
and verify the official standalone
[uv 0.13.5](https://github.com/astral-sh/uv/releases/tag/0.13.5):

```powershell
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force '.tools' | Out-Null
$uvArchive = Join-Path (Get-Location) '.tools/uv-0.13.5-windows.zip'
if (Test-Path '.tools/uv-0.13.5') { throw 'uv directory already exists; verify and reuse it explicitly' }
Invoke-WebRequest 'https://github.com/astral-sh/uv/releases/download/0.13.5/uv-x86_64-pc-windows-msvc.zip' -OutFile $uvArchive
if ((Get-FileHash -LiteralPath $uvArchive -Algorithm SHA256).Hash.ToLowerInvariant() -ne 'a38b8d1902b7cfbc76b423ba1bb456f623f42064cdc72628b6075b89afd1019a') { throw 'uv archive digest mismatch' }
Expand-Archive -LiteralPath $uvArchive -DestinationPath '.tools/uv-0.13.5'
$uvVersion = & .tools/uv-0.13.5/uv.exe --version
if ($LASTEXITCODE -ne 0 -or $uvVersion -notmatch '^uv 0\.13\.5(?: |$)') { throw 'uv version verification failed' }
```

Next obtain the official full Python Windows runtime (not the embeddable ZIP).
This verifies the pinned digest and PSF signature before execution. Do not overwrite
an existing runtime directory.

```powershell
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force '.tools' | Out-Null
$archive = Join-Path (Get-Location) '.tools/python-3.14.10-amd64.zip'
Invoke-WebRequest 'https://www.python.org/ftp/python/3.14.10/python-3.14.10-amd64.zip' -OutFile $archive
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne 'cc28026a650970cc1570bb127312f1f9634eb67abfe157ae6ca1acbbc627d091') { throw 'Python archive digest mismatch' }
if (Test-Path '.tools/python-3.14.10') { throw 'Runtime directory already exists; verify and reuse it explicitly' }
Expand-Archive -LiteralPath $archive -DestinationPath '.tools/python-3.14.10'
$signature = Get-AuthenticodeSignature '.tools/python-3.14.10/python.exe'
if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'O=Python Software Foundation') { throw 'Python signer verification failed' }
& .tools/python-3.14.10/python.exe -c "import sys; assert sys.version_info[:3] == (3, 14, 10)"
if ($LASTEXITCODE -ne 0) { throw 'Python version verification failed' }
```

### Install locked dependencies

Run from the repository root after verifying the tools. The default sync includes
development dependencies so the same environment supports the demo and CI checks.
Initial installation needs internet access; `UV_OFFLINE` must not be set to `1`
unless all required dependencies are already cached.

```powershell
$env:UV_PROJECT_ENVIRONMENT = Join-Path (Get-Location) '.venv-31410'
$env:UV_CACHE_DIR = Join-Path (Get-Location) '.uv-cache'
$env:UV_PYTHON_DOWNLOADS = 'never'
.tools/uv-0.13.5/uv.exe sync --locked --extra app --python .tools/python-3.14.10/python.exe
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
```

Set `UV_PROJECT_ENVIRONMENT` in
external terminals before every project uv operation; VS Code supplies it to new
integrated terminals. Workspace automatic activation is disabled; the configured
PATH selects the interpreter without running an activation script. In an external terminal, verify with
`.venv-31410/Scripts/python.exe -c "import sys; print(sys.executable, sys.version)"`
and `.tools/uv-0.13.5/uv.exe run --locked --offline python -c "import sys; print(sys.executable)"`.

Initial dependency installation uses upstream package sources. Cached checks can
use `--offline`. The explicit PyTorch CPU index is preserved. No dataset or model
weights are downloaded. No activation, global PATH edit or security-policy change
is required. The app listens only on `127.0.0.1:8501`; stop it with Ctrl+C.
Run from the research root only when using approved existing artifacts.

## First synthetic demo

### Windows application dependency compatibility

The application uses the [official CPU pair](https://pytorch.org/get-started/previous-versions/)
**torch 2.14.1+cpu** and **torchvision 0.29.1+cpu**. On the reviewed Windows
machine, Smart App Control blocked `torchvision/_C.pyd` from 0.28.0+cpu
(WinError 4551). That prevented registration of `torchvision::nms`. The new
pair passed native CPU non-maximum suppression with the policy unchanged.
Earlier research reports describe their original environments. This software
check does not establish equivalence of trained-model results across versions.

After the locked sync above, check the native extension with

```powershell
.venv-31410/Scripts/python.exe -B scripts/smoke_torch.py
if ($LASTEXITCODE -ne 0) { throw 'Native CPU check failed' }
```

Expect `"passed": true` and `"native_torchvision_nms": [0]`. The local report
under `reports/` can contain paths. Keep it private. If registration fails,
check the matching file and time in the Windows CodeIntegrity Operational
log. [Event 3077](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/operations/appcontrol-debugging-and-troubleshooting)
can confirm an enforced block. The NMS message alone cannot establish the
cause. Preserve security settings and use the locked pair together.

The `app` extra explicitly pins **pandas 3.0.6** alongside **Streamlit 1.66.1**.
The same constraint is present in wheel metadata for compatible installers using
the app extra; `uv sync --locked --extra app` also verifies the locked artifacts.
The supported environment remains Windows AMD64, Python 3.14.10, uv 0.13.5 and
the CPU-only PyTorch pair above.

This pin follows a confirmed Windows Smart App Control native-extension block
with pandas 3.1.0 on the reviewed machine. The official pandas 3.0.6 wheel passed
an isolated application/browser smoke and 69 focused tests with SAC, antivirus
and real-time protection enabled. An earlier 30-second pandas 3.0.6 import
timeout remains unexplained; later successful runs do not establish its cause.
Reputation and scanning behavior can differ across systems and over time, so
this is not a guarantee for every Windows installation.

Use the [official pandas 3.0.6 release](https://pypi.org/project/pandas/3.0.6/).
The reviewed Windows CPython 3.14 wheel is
`pandas-3.0.6-cp314-cp314-win_amd64.whl`, SHA-256
`77ccbe5057aece6fc172b9b77f19c04335af6882bc2e10c8f3ee4e6bfb3da553`.
If an import stalls or Windows blocks a component, stop and retain bounded,
sanitized diagnostics. Do not disable SAC or Defender, add security exceptions,
or repeatedly retry imports. Dependency changes need a new acceptance run.

### Launch and generate examples

Start the app from the repository root:

```powershell
.venv-31410/Scripts/python.exe -m factoryvision.app
```

Open **http://127.0.0.1:8501**. Overview offers **Open Inspect**, **Open
synthetic demo** and **Open Model Catalog** even without verified models.
Missing weights are expected. Choose that demo action (or **Demo** in the header), then **Generate
synthetic demo**. Two original geometric images pass validation and one deliberately
invalid input is rejected. Choose **Download synthetic demo CSV** or **Download
synthetic demo JSON** to save the examples explicitly. No file is written automatically.

This is **not real inference or defect detection**. Scores, thresholds and research
flags are null; the demo schema cannot be used as a Quality Control Research Report.
No datasets, weights or private files are needed. Model Catalog and its model-card
downloads are also available. Inspect, Compare and Batch can preview permitted inputs.
Inference and batch research reports require verified artifacts.

For later launches, run `.venv-31410/Scripts/python.exe -m factoryvision.app` from
the repository root. You do not need to repeat downloads or installation.

## Troubleshooting

| Symptom | What to do |
|---|---|
| Models show **Unavailable** and inspection is disabled | Expected in the public checkout. Use Catalog and Demo; real inference requires the exact verified artifacts below. |
| `uv` or `python` is not recognized | Use the explicit `.tools/uv-0.13.5/uv.exe` and `.venv-31410/Scripts/python.exe` paths from the repository root. Activation and global PATH changes are unnecessary. |
| The Python environment or Streamlit is missing | Complete **Install locked dependencies** with `--extra app`; launch with that environment's interpreter. |
| An uncached dependency cannot be found in offline mode | For an online installation, remove the terminal-only override with `Remove-Item Env:UV_OFFLINE -ErrorAction SilentlyContinue`, then repeat the locked sync. Do not change the lockfile to resolve a cache miss. |
| Port 8501 is already in use | Stop the previous FactoryVision session with Ctrl+C in its terminal. If another application owns the port, resolve that conflict before launching; do not terminate unrelated processes. |
| An archive digest, Python signer or version check fails | Stop setup. Check the official source and pinned values; do not bypass verification or disable Windows protections. |

Linux, macOS, GPU execution and other Python versions are not verified release
targets. See [development checks](development.md) for the supported local gate.

## Missing or damaged model files

Overview lists availability. Inspection stays disabled when a selected model is
unavailable. Research summaries remain readable without assets; local example
images show an unavailable message. No predictions are fabricated.

Restore the original approved files at the relative paths recorded in
`src/factoryvision/inference/*artifacts.json`, including their dependent metadata
and pretrained backbone. Every model must pass hash and semantic checks.
Do not edit hashes to force an arbitrary checkpoint to load. A missing download
link is intentional: no model redistribution package has been licensed or published.
[Reproduction prerequisites](reproduction.md) describe creating new research runs.
Fresh source installation is supported; one-command reproduction of sealed private
experiments from source alone is not currently provided.

## Enroll a new inspection station

Use a new private local directory on Windows, outside the source tree and
synced folders, under the Windows profile that will run the app. Stop the
app before enrollment. Use the existing installed Python environment in
a private interactive console. Check the directory before proceeding.

```powershell
Get-Location
python -I -m factoryvision.inspection_accounts init
```

Choose the administrator ID and enter a unique password twice at the
hidden prompts. IDs use 3–32 lowercase letters, digits or hyphens and
start with a letter. Use 15–128 characters for the password. There is
no default password or reset override. Do not lose the administrator
credential. Enrollment refuses an existing inspection history, visual
or manual case store, or previous enrollment. It cannot import or encrypt old files.

Use this launch sequence **every time** in that same directory. The
environment variable also blocks owner mode when starting from a wrong
directory or when both enrollment indicators have been lost. Configure
it in the trusted launcher. Its presence is sufficient, even if empty.

```powershell
$env:FACTORYVISION_INSPECTION_REQUIRE_LOGIN = "1"
python -I -m factoryvision.app
```

Sign in as administrator and add the [inspection accounts](interface.md#inspection-accounts-5g7).
Sign out of the station before another person signs in. To change your
own password, use `python -I -m factoryvision.inspection_accounts password`
from the same private console and directory. This ends prior access.
If sign-in or setup fails, preserve the original files. Check the launch
directory, Windows profile and [recovery constraints](../SECURITY.md#inspection-station-recovery).
Never retry enrollment over a partially created station.

## Exploring the operations dashboard

On a fresh local workspace, open **Overview → Overview mode**. Try
**Supervision** with empty stores, then **Research evidence** with the
packaged methods. **Inspection** returns to the normal entry points.
On an enrolled station, sign in with the appropriate account. To set
up a research-only user, the administrator selects **Researcher** under
**Inspection role**. Existing users keep their current permissions.
See [role views and counting rules](interface.md#operations-dashboard-v31)
and the [cold backup comparison](../SECURITY.md#inspection-station-recovery).

## Inspecting an image

For a [manual inspection](interface.md#manual-inspection-5g8), turn on
**Manual inspection** in Inspect. Check the region and retention period
before saving. To request a second review, start in a protected station
with separate operator and supervisor accounts.

To try [product traceability](interface.md#product-traceability-5g9)
in an isolated demo directory, enable **Product traceability** on a
synthetic manual input. Choose **QR** and paste
`FV1|P42|LOT9|0007|L2|AM|S1|TOP`. Verify and confirm the codes before
saving the permitted crop. Repeat with view `SIDE`. In **Reports**, open
product search and find production lot `LOT9`. Expect one item with two
manual records. The first traced save upgrades its store. Before using
an existing station, plan for older builds to lose access to that store.

Select Category, open Inspect, select one model, upload JPEG/PNG, confirm
permitted use and press Run inspection. Use Compare to select multiple compatible
models and view their separately scaled maps side by side. Uploads remain in process memory; results update only
on explicit execution. Changing image, models or consent invalidates results.
Changing category clears both categories' result and upload references. A browser
reload starts a new Streamlit session; disconnected session retention follows
Streamlit's session timeout. Clear explicitly when done; no secure erasure is claimed.
An unenrolled directory is intended for one trusted local owner.
On an enrolled station, only supervisors can export inspection data.

Before changing workspace or category, read the notice in the
application header. **Lock navigation** blocks accidental category and workspace
changes until you unlock. It cannot protect against Clear or refresh.
Current images, results and associated Human Review notes are
cleared on workspace changes; the synthetic demo is cleared too. Save and export
notes first, including synthetic practice notes. A completed batch and saved
reviews survive navigation between Batch Inspection and Reports only. Unsaved
form edits may be lost even on that pair. Notices do not intercept navigation or
automatically persist data. Existing Clear controls remain available.

For [local inspection history](interface.md#local-inspection-history-5l), open
**Overview → Inspection history**. Saving is off in every new session. To try it,
select **Enable saving this session** before a permitted run with a verified
model. Starting from the same working directory reopens the same history when
requested. The synthetic demo, preview and human review never add records.

Use self-created, non-sensitive images for demonstrations. Synthetic inputs test
software behavior only and say nothing about real defect performance. Scores are
method-specific; read the heatmap ceiling and interpretation beside each result.
Large MetalParts images require many native tiles and more time and RAM. If CPU
inference fails, clear and retry with one model or a smaller supported input.
Do not resize an official test image to bypass its protection.

## Batch inspection

Open **Batch** in the header, choose the category and one compatible
model, and use **Choose batch images** to select multiple PNG/JPEG files. Reduce
the image limit if desired (1–20, default/hard maximum 20). Review accepted and
rejected previews, confirm permitted category-matched inputs, then press **Run
batch inspection**. Processing is sequential on CPU. Completion lists successful,
rejected, failed and skipped rows; choose an individual result to see its aligned
original, heatmap, overlay and reconstruction/reference where supported.

Changing category, model, uploads or limit invalidates results. Details and other
reruns do not repeat inference. Use **Clear batch** to release the selection and
results, or to explicitly retry an interrupted/completed batch. Navigation away
clears batch state except between Batch Inspection and Reports, which retain the
completed snapshot. Returning to Batch Inspection shows a retained report until
Clear batch starts a new selection. Reports offers deterministic CSV/JSON exports.
There is no cancellation, resume or background processing. Cashew flags use frozen research thresholds only;
MetalParts shows continuous scores without a binary decision.

Uploads are capped at 8 MiB each and the accepted selection at 32 MiB total.
The aggregate/count checks occur after Streamlit receives uploads: they are not
network transport or operating-system memory quotas. Use one trusted local
session; many simultaneous uploads/sessions can still exhaust memory. Display
previews have a maximum side of 384 pixels; full-resolution maps are discarded
after each image. Original validation caps remain 4096 per side and 16M pixels;
MetalParts requires at least 256 per side. See the
[batch and report contract](reporting.md).

## Licensing and release

- [VisA official registry](https://registry.opendata.aws/visa/): CC BY 4.0,
  Zou et al. (2022), *SPot-the-Difference Self-Supervised Pre-training for Anomaly Detection
  and Segmentation*. Attribute the source and indicate modifications.
- [AmazonScience RobustAD](https://huggingface.co/datasets/AmazonScience/RobustAD):
  dataset card declares CC BY 4.0. The preserved MetalParts revision is
  `82c642b2d18be60f2dab104f8dd4dea1f4ccfacb`. Review the full card and included notices
  before any redistribution; historical local acquisition is not a publication licence review.
- [Torchvision pretrained-model notice](https://github.com/pytorch/vision#pre-trained-models):
  weights can carry terms derived from their training datasets, separate from source-code licensing.
  ResNet18 `IMAGENET1K_V1` originates at
  `https://download.pytorch.org/models/resnet18-f37072fd.pth`, SHA-256
  `f37072fd47e89c5e827621c5baffa7500819f7896bbacec160b1a16c560e07ec`.
  Commercial redistribution rights have not been cleared by this milestone.
- FactoryVision-owned source and synthetic content use MIT, Copyright (c) 2026
  GiannisPap24. Third-party dependencies, datasets and weights keep separate terms.

The public README screenshots show the source-only interface and original synthetic
geometry. Private research previews, audit reports and workstation details are
excluded. See the [publication record](publication.md) and [successful hosted CI](ci.md).

## Batch research reports

After explicit batch execution, choose Open quality report or Reports. Review
the Quality Control Research Report and
choose Download research CSV or Download research JSON. Exports use the completed
snapshot and never rerun inference. Invalid results disable downloads; partial
failures remain visible with null predictions. Switching inputs/model/category or
clearing invalidates exports. Save only when needed and handle downloaded results
as local research records. See [schema, privacy and workflow](reporting.md).

## Check input brightness offline

From the activated environment, run the built-in example:

```powershell
python -m factoryvision check-input --demo
```

For a permitted single JPEG or PNG, pass its original bytes on standard input.
For example, in **Windows Command Prompt** with the project environment active:

```bat
python -m factoryvision check-input --stdin < example.png
```

The command applies the same bounded decoder and protected-image exclusions as
Inspect. It emits one JSON object. Exit 0 means the decoder accepted the image.
Exit 2 returns a rejection reason. Accepted reports include dimensions, pixel
count, minimum, maximum and mean 8-bit luma (Pillow RGB-to-L conversion), and
pixel counts at exactly 0 and 255. A narrow range may warrant checking the
lighting or the scene. The command applies no quality threshold, records no
filename or image bytes, and never opens a camera or runs a model.

Add `--sharpness` to either command for the same edge contrast shown in Inspect.
This opts into `input-quality-v2` and adds `edge_contrast_rms` to accepted
reports. The value is the root mean square of differences between all horizontal
and vertical neighbouring 8-bit luma pixels, from 0 to 255. A one-pixel image
returns `null`. Compare repeat shots of a fixed scene at the same scale and
lighting. Texture and noise also affect this measurement.

### Checking a physical camera

Use a permitted, non-sensitive printed pattern on a trusted local workstation.
Record the browser, camera model, image dimensions and lighting for each trial.

For a [Camera Control Center](interface.md#camera-control-center) trial,
first rehearse in Demo with no device. Obtain separate operator approval for
the exact changes before adjusting a real camera. With safe framing, record
the initial modes, reported manual values, dimensions and preview timing.
Try one permitted change at a time. Compare the request, displayed values
and actual scene after settling. Check that the shutter stays unavailable
while verifying or after a mismatch. Restore and verify the original setup
before the next change, still or exit. Stop on uncertainty. Record driver
refusals and missing controls separately. A stopped stream cannot restore
device settings. Repeat the interruption and reconnect checks below with
fresh consent and confirm no earlier request is replayed.

1. With the operator present, cover the lens before opening **Inspect → Camera**
   in a fresh private session. The browser prompt may include a preview. Deny
   access and confirm the block in the browser's site permissions. When the
   browser reports denial, expect **Camera access denied** in both setup and
   preview. A waiting message alone is inconclusive. Verify there is no live
   preview or **Take Photo** control. In the same tab, select **Upload**,
   check that the denial message disappears and check the readings
   for a known synthetic file. Leave confirmation unchecked and verify that
   **Run inspection** stays disabled. Clear the image and close the private
   session. Stop here for a denial-only test.
2. With device permission, check **Exposure**, **Manual exposure** and
   **Focus** during **Live preview**. Record the browser's labels separately.
   A manual option alone cannot confirm a lock. Keep the printed target in
   a fixed position and use the same settling interval before each shot.
   Take a still. Open **Compare capture readings** and select **Use as reference**.
   Record the brightness and edge contrast before any model run.
3. Open **Six-shot check**. Use **Clear photo** for each retake, wait for
   the preview to settle and select **Record reading**. Keep the setup fixed
   for shots 2 and 3. Change one condition for 4 and 5, such as lighting.
   Restore the initial setup for 6. Confirm the sequence only if you followed
   it. Compare the return with the initial range. If it differs, check
   exposure, timing and framing, then repeat in a fresh series. Keep the
   original readings separate. Check the reading count after each action.
   If it resets, keep any manual notes separate from the app's six-shot
   export. Save the [numeric exports](interface.md) before resetting via
   **Manage reference**. Log actual device and setup conditions separately.
4. With the operator present and a safe field of view, disconnect the camera
   during **Live preview**. Check the browser indicator. Expect **Camera
   signal lost** and the disappearance of **Take Photo**. If the preview
   stalls, avoid taking a photo and record the displayed status. Select
   **Stop camera**, check the indicator and dismiss any outstanding browser
   prompt. Verify that **Upload** still accepts a permitted file.
5. Reconnect the intended camera. Select **Camera** from Upload or **Restart
   camera** from the stopped state. Verify a fresh preview without prior
   readings, photo or confirmation. Clear the inspection, check that the
   camera indicator turns off, then return to Inspect and check again.

Physical device and permission results are best recorded per browser and device.
Keep example images out of shared reports unless separately cleared.

### Choosing a target for motion checks

Prefer a high-contrast checkerboard with visible edges in both directions.
Uniform stripes can hide motion parallel to the stripes. In a separate
six-shot series, keep the target at the same distance and scale. For shots
4–5 vary only the motion in one direction, with the pattern filling the
same area throughout. Keep hands and personal details outside the frame.
Use a new series for the other direction. If only a stationary target is
available, leave physical motion unverified.

An edge contrast drop alone cannot distinguish blur from a change in
contrast or texture. On a fixed-focus device, changing the distance also
changes the scale. Document this limitation before interpreting a repeat.
