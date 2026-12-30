---
name: factoryvision-ai-validation
description: Evaluate FactoryVision scientific evidence, independent dataset eligibility and frozen validation prerequisites. Use for 5F, dataset claims, exposure, label quality and limits of historical experiments.
---

# Scientific evidence review

Find the correct [dossier](../../../docs/reproduction.md#dataset-eligibility-dossier)
and compare it with [5F-A](../../../docs/protocols/offline-readiness.md#5f-a-evidence-triage).
Clarify the intended unit of inference and whether the claim concerns ranking,
calibration, detection or pixel localization. Respect source and candidate limits.

For metadata-only work use the authorized documents and public primary sources.
For each field cite the release identifier, usage rights, access state, grouping
by physical object, recording and lot, chronology of prior exposure, overlap
with development and historical tests, label source, adjudication and mask
quality. Mark unsupported fields UNVERIFIED. Different names or distinct
hashes cannot establish independent acquisition. Whole-object boxes do not
establish defect-pixel labels.

Keep the observed Cashew VisA test historical. Protect frozen splits, thresholds,
one-shot guards and model identities. Treat a reviewer who cannot account for
all decision-makers as incomplete exposure evidence. Return the evidence gap,
who could resolve it and the smallest permitted next action. Do not obtain data,
open imagery, train, run inference or start 5F-B during an eligibility review.
