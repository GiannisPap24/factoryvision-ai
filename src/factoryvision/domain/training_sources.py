"""5K.2 development registry. Public claims are separate from accepted evidence."""

import hashlib
import json
from dataclasses import asdict, dataclass

from factoryvision.domain import dataset_sources

CR7 = "cr7-det"
SYNTH = "synthetic-metal"
RECEIVABLE = (CR7, SYNTH)
CR7_URL = "https://zenodo.org/api/records/14264153/files/CR7-DET.zip/content"
CR7_BYTES = 53_049_441
CR7_BOXES = 11_020
CR7_MD5 = "411d3cf20b9949cdc369b4f7124ea6d3"
MAX_ARCHIVE = 512 * 1024**2
MAX_RETENTION_DAYS = 30
RECEIPT_SCHEMA = "fv-training-receipt-v2"
CC_BY = "https://creativecommons.org/licenses/by/4.0/"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def fingerprint(value):
    return hashlib.sha256(canonical(value)).hexdigest()


@dataclass(frozen=True)
class Source:
    title: str
    provider: str
    release: str
    images: int | None
    licence: str | None
    reference: str
    scope: str
    limitation: str
    route: str = "review_only"


_NEW = {
    CR7: Source(
        "CR7-DET",
        "Shengquan Jiang & Xiaoyu Wang",
        "10.5281/zenodo.14264153 · v1",
        4140,
        "CC BY 4.0",
        "https://zenodo.org/records/14264153",
        "Steel · object detection",
        "Cold-rolled steel. Class 5 marks linear scratches. The 11,020 YOLO annotations "
        "are boxes across seven classes. They cannot establish performance on aluminium.",
        "zenodo",
    ),
    SYNTH: Source(
        "Synthetic Industrial Metal Surface Defects",
        "Tatheer Abbas",
        "Kaggle v2 · 2026-02-20",
        15000,
        "CC BY 4.0",
        "https://www.kaggle.com/datasets/tatheerabbas/synthetic-industrial-metal-surface-defects",
        "Synthetic · image classification",
        "Five generated classes at 256 × 256, including 3,000 scratch images. Preserve "
        "the published training and validation roles. No physical plates or defect boxes.",
        "local_stream",
    ),
    "aluminium-10": Source(
        "Aluminium_",
        "Aluminium Defect Detection",
        "Roboflow v1 · 2024-05-16",
        4200,
        "CC BY 4.0",
        "https://universe.roboflow.com/aluminium-defect-detection/aluminium_/dataset/1",
        "Aluminium · unidentified classes",
        "The project lists 4,200 images and ten numeric classes. The version lists 8,400. "
        "Resolve the class map, rights and parent images before any use.",
    ),
}
SOURCE_IDS = (*_NEW, *dataset_sources.SOURCE_IDS)


def record(key):
    if type(key) is not str or key not in SOURCE_IDS:
        raise ValueError("Unknown training source.")
    if key in _NEW:
        return _NEW[key]
    row = dataset_sources.report([key])["sources"][key]
    return Source(
        row["title"],
        row["provider"],
        row["identifier"],
        row["reported_images"],
        row["declared_license"],
        next(iter(row["references"].values())),
        row["issue"],
        row["next_step"],
    )


def plan(key):
    entry = record(key)
    result = {
        "schema": "fv-training-source-v1",
        "scope": "development_planning_only",
        "review_date": "2027-01-02",
        "source": key,
        "record": asdict(entry),
        "data_access_granted": False,
        "training_allowed": False,
        "mixing_allowed": False,
        "evaluation_allowed": False,
        "deployment_allowed": False,
        "5f_b_allowed": False,
        "licence_reference": CC_BY if entry.licence == "CC BY 4.0" else None,
        "release_contents": "UNVERIFIED",
        "rights_for_study": "UNVERIFIED",
        "prior_exposure": "UNVERIFIED",
        "group_separation": "UNVERIFIED",
        "label_quality": "UNVERIFIED",
    }
    if key == CR7:
        result["transfer"] = {
            "metadata": "https://zenodo.org/records/14264153/export/json",
            "bytes": CR7_BYTES,
            "publisher_md5": CR7_MD5,
            "independent_sha256": "UNVERIFIED",
        }
    if key == SYNTH:
        result["published_split"] = {"train": 12000, "validation": 3000}
    return result
