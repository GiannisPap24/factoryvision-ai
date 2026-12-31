# Licensing and attribution

**4D-R3 owner decision (2026-10-26): MIT approved and applied.**
The owner confirmed control of the FactoryVision-owned source-code rights,
including relevant contributor/employer rights, and explicitly approved
`Copyright (c) 2026 GiannisPap24`. The complete [MIT License](../LICENSE)
covers original FactoryVision source and associated owned documentation and
synthetic content. Package metadata declares MIT and includes the licence file.
This records the owner's attestation; it is not an independent title investigation.

Third-party dependencies, datasets, images and pretrained/derived model assets
retain their separate terms. They are not relicensed by this grant. Dataset
and weight redistribution is not authorized by this milestone; all such assets
remain excluded. No material conflicting notice was identified in the reviewed
owned-source boundary. The source-only [public repository](https://github.com/GiannisPap24/factoryvision-ai)
was published on 2026-10-26 after owner approval and the final security/privacy review.
The exact 60-package [dependency table](milestone-4d-dependency-licenses.csv)
records the reviewed versions and notice inventory; private audit records are omitted.

4D verified the exact Streamlit 1.66.1 upstream Apache-2.0 licence, resolving its
source-licence identity; its installed wheel has no separately named licence file.
Bundled notices need more care than top-level metadata: NumPy/SciPy include GCC
runtime exceptions, Pillow includes FreeType alternatives, setuptools vendors an
LGPL-3.0 component, and torch carries a GPL-3.0 test-directory notice. These facts
do not by themselves relicense FactoryVision code. No dependency binaries are
vendored in the source release; any future bundled installer needs a separate
component/notice review. Pretrained and derived-weight distribution remains unresolved.

## Installed Python dependencies

The UX8I typography assets are a separate bundled third-party component: original
IBM Plex Sans TTFs from `@ibm/plex-sans@1.1.0`, internal font version 3.005, under
SIL Open Font License 1.1. The IBM copyright, Reserved Font Name **Plex** and full
license are retained with the files and included in package license metadata.
No font was subsetted, renamed internally, converted or relicensed as MIT.
See the [font inventory](../src/factoryvision/app/fonts/README.md) and its pinned
hash manifest. These are interface fonts, not datasets, model weights or dependency
wheels. They load locally without a font service or static directory endpoint.

The [current Windows application](local-demo.md#windows-application-dependency-compatibility)
uses torch 2.14.1+cpu and torchvision 0.29.1+cpu. The PyTorch wheel
declares 95 licence files and a compound licence expression. The torchvision
wheel declares one licence file and lists BSD. Preserve the upstream
notices when reviewing distribution. The project still distributes source
without those wheels.

The following table and the 4D inventory describe the original audit.
The locked Windows environment was inspected via installed distribution metadata
and licence/notice file inventories: 60 third-party distributions plus this project.
The public dependency table provides the per-package review summary.
This is metadata review, not a complete legal analysis of bundled components.

| Direct dependency/tool | Installed version | Observed licence metadata / review point |
|---|---|---|
| torch | 2.13.0+cpu | Compound SPDX expression and 107 licence/notice file paths; preserve bundled notices |
| torchvision | 0.28.0+cpu | BSD source notice; pretrained weights require separate provenance review |
| numpy | 2.5.4 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0; bundled notices |
| Pillow | 13.0.0 | MIT-CMU |
| scikit-learn | 1.9.1 | BSD-3-Clause |
| Streamlit | 1.66.1 | Apache-2.0 metadata; installed file inventory found no named licence file, upstream source notice verified in the completed audit |
| pytest / pytest-cov | 9.1.1 / 7.1.0 | MIT |
| Ruff / hatchling | 0.17.2 / 1.32.4 | MIT |

Transitives include MIT/BSD/Apache/PSF and MPL-2.0 metadata (certifi and pathspec),
dual-licence metadata (python-dateutil), and bundled scientific-library notices.
Do not describe the dependency tree as uniformly MIT or erase wheel notices.
The completed review covers this source-only distribution boundary; future
bundled installers require a new component and notice review. This source tree does not vendor dependency wheels.

## Runtime inventory reference

The [6C check](protocols/station-maintenance.md#6c-runtime-packages-and-notices)
uses a [Windows app reference](../src/factoryvision/runtime_notices.json).
It records package names, versions, notice counts and fingerprints only.
The source is an isolated app-only installation matching the project's
`uv.lock` on Windows AMD64, CPython 3.14.10. It excludes FactoryVision
itself and development tools. The historical 4D inventory above stays
separate. Neither inventory conveys distribution rights.

The app extra includes ReportLab 5.2.0 for local PDF generation. Its installed
metadata identifies a BSD license and includes `licenses/LICENSE`. The PDFs
embed subsets of the existing IBM Plex Sans fonts. Review the package and
font terms for the intended distribution before releasing a bundle.

The comparison covers `METADATA`, files under `licenses/` and top-level
AUTHORS, LICENSE, LICENCE, COPYING, COPYRIGHT and NOTICE files, including
dot or dash suffixes, in each expected `.dist-info` directory. Names of
other distributions are omitted. Additional `.dist-info` and `.egg-info`
entries in the interpreter's `purelib` directory contribute to a count.
This does not enumerate every import location, vendored dependency or
embedded notice. A metadata match says nothing about executable bytes.

To review a changed lock, use a fresh isolated app-only environment.
Verify each distribution and version against the new lock. Check the
selected files against the wheel installation records and account for
every declared License-File, including legacy top-level entries. Use
slash-separated paths relative to each distribution's metadata directory.
Map each selected path, including METADATA, to the lowercase SHA-256 hex
of its bytes. Hash the ASCII JSON of that mapping with sorted keys and
compact separators. Count notices separately from METADATA. Compare the
result with the previous inventory and resolve differences independently
before updating the reference, its LF-normalized digest and tests. Never
generate a replacement from the station under scrutiny.

## Research sources and assets

| Source | Provenance and limitation |
|---|---|
| VisA | Zou, Jeong, Pemula, Zhang and Dabeer, *SPot-the-Difference Self-Supervised Pre-training for Anomaly Detection and Segmentation* (2022). AWS registry identifies CC BY 4.0. Original archive/images stay local. |
| RobustAD MetalParts | AmazonScience/RobustAD, pinned revision `82c642b2d18be60f2dab104f8dd4dea1f4ccfacb`; dataset card identifies CC BY 4.0. Preserve source attribution and pinned metadata. Images/masks stay local. |
| ResNet18 | torchvision ImageNet-pretrained `resnet18-f37072fd.pth`; expected SHA-256 `f37072fd47e89c5e827621c5baffa7500819f7896bbacec160b1a16c560e07ec`. Frozen teacher/backbone, not newly trained by this project. |
| Local trained/fitted artifacts | Six methods remain private/ignored. Code licensing does not establish permission to distribute derived weights, memories or references. |
| Third-party sample imagery | None included in this source-only release. Historical images and private previews remain excluded. |
| Public README screenshots | Five reviewed captures of the owned interface and original geometry, without datasets or model predictions; repository presentation only, excluded from packages. |
| Synthetic demo | Original geometric images generated by project code in memory; no third-party imagery or pretrained model. Owned synthetic content is covered by MIT; no third-party imagery is included. |

The [VisA registry](https://registry.opendata.aws/visa/) and
[pinned RobustAD card](https://huggingface.co/datasets/AmazonScience/RobustAD/blob/82c642b2d18be60f2dab104f8dd4dea1f4ccfacb/README.md)
are attribution sources. Review [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
for attribution, link and modification-notice requirements before redistributing
eligible material. Dataset cards alone do not settle every downstream use.

[torchvision's source licence](https://github.com/pytorch/vision/blob/main/LICENSE)
must not be substituted for pretrained-data/weight rights. Its
[model documentation](https://docs.pytorch.org/vision/stable/models.html)
notes that pretrained models may have separate terms from their training data.
No automatic weight download or redistribution is authorized.
