"""5K.1.1 public source catalogue. Reading a record never admits data to a study."""

from dataclasses import asdict, dataclass

REVIEW_DATE = "2027-01-02"


@dataclass(frozen=True)
class _Source:
    provider: str
    title: str
    identifier: str
    declared_license: str | None
    reported_images: int | None
    reported_plates: int | None
    reported_dimensions: tuple[int, int] | None
    issue: str
    access: str
    acquisition: str
    labels: str
    next_step: str
    references: dict[str, str]


# Counts are publisher statements at different levels. Never sum them or infer
# object counts from filenames. An identifier can point to a paper or listing.
_CATALOG = {
    "fraunhofer": _Source(
        provider="Fraunhofer ITWM",
        title="Aluminum Plates Dual Dataset",
        identifier="10.24406/fordatis/361 · 2024-08-19",
        declared_license="MIT",
        reported_images=None,
        reported_plates=18,
        reported_dimensions=(2448, 2050),
        issue="Material conflict",
        access=(
            "Eight archives listed. MIT is linked in the metadata. Confirm coverage of images, "
            "masks and synthetic files."
        ),
        acquisition=(
            "The paper describes 18 lightly brushed aluminium plates. The README says steel. "
            "The mapping of both faces and repeated views is unresolved."
        ),
        labels=(
            "Seven plates with defects. The count with scratches is unknown. Only "
            "Real_defected lists masks. Keep synthetic variants separate."
        ),
        next_step=(
            "The custodian should reconcile the material and release, then map plates to "
            "faces, views, sessions and lots."
        ),
        references={
            "F1": "https://fordatis.fraunhofer.de/handle/fordatis/412?locale=en&mode=full",
            "F2": "https://fordatis.fraunhofer.de/bitstream/fordatis/412/10/readme.md",
            "F3": "https://arxiv.org/pdf/2501.09579v1#page=5",
        },
    ),
    "chukyo": _Source(
        provider="Chukyo University",
        title="Texture Image Dataset with Text of Defect Aspect",
        identifier="aluminum · DIA 2025 IS3-13",
        declared_license=None,
        reported_images=1296,
        reported_plates=None,
        reported_dimensions=(224, 224),
        issue="Missing plate records",
        access=(
            "A download and citation request are listed. The study date does not identify a "
            "release or grant rights."
        ),
        acquisition=(
            "Cropped and resized RGB views. The finish, number of physical plates and "
            "relationships between crops are unknown."
        ),
        labels=(
            "324 images per class. Scratch, normal, discoloration and foreign object have "
            "image labels and text. Other defects may also contain scratches."
        ),
        next_step=(
            "Check the release, use terms and plate map with the custodian. Track missing "
            "records in the Aluminium Evidence Register."
        ),
        references={
            "C1": "https://isl.sist.chukyo-u.ac.jp/archives/texture-with-text_en/",
            "C2": "docs/reproduction.md#aluminium-plate-scratch-evidence",
        },
    ),
    "scratchv2": _Source(
        provider="LDG-CSAFNet",
        title="ScratchV2",
        identifier="10.3390/s26247996 · scratchv2",
        declared_license=None,
        reported_images=370,
        reported_plates=10,
        reported_dimensions=(1024, 1024),
        issue="Missing plate identifiers",
        access=(
            "The paper points to a code repository. A versioned data archive and licence "
            "remain unverified."
        ),
        acquisition=(
            "Reflective aluminium with induced scratches. The paper describes a five / five "
            "plate split but reports missing plate IDs."
        ),
        labels=(
            "80 defective and 290 defect-free images. Two annotators drew masks and resolved "
            "disagreements by consensus."
        ),
        next_step=(
            "The authors should identify the archive, rights and original plate assignments. "
            "Keep induced marks distinct from production scratches."
        ),
        references={
            "S1": "https://www.mdpi.com/1424-8220/26/24/7996",
            "S2": "https://github.com/Mileyxu/LDG-CSAFNet/blob/c6582c05e885d9db95196fa7571dda5c973a7812/README.md",
        },
    ),
    "kolektor": _Source(
        provider="ViCoS Lab",
        title="KolektorSDD2",
        identifier="KSDD2",
        declared_license="CC BY-NC-SA 4.0",
        reported_images=3335,
        reported_plates=None,
        reported_dimensions=None,
        issue="Mixed defects",
        access=(
            "The publisher lists a non-commercial licence and a separate contact for "
            "commercial use."
        ),
        acquisition=(
            "Controlled production images. Material, item identities and suitability for matte "
            "aluminium remain unverified."
        ),
        labels=(
            "Kolektor Group annotated 356 defective images across several defect types and "
            "2,979 without defects. The positive count includes more than scratches."
        ),
        next_step=(
            "Check permitted use with the rights holder and obtain separate scratch labels "
            "before considering auxiliary research."
        ),
        references={"K1": "https://www.vicos.si/resources/kolektorsdd2/"},
    ),
    "nattee": _Source(
        provider="Nattee · Roboflow",
        title="Aluminium-Defect",
        identifier="v22",
        declared_license="CC BY 4.0",
        reported_images=1235,
        reported_plates=None,
        reported_dimensions=None,
        issue="Generic defect label",
        access=(
            "The project lists CC BY 4.0. Confirm the original collection and the scope of the "
            "grant for this version."
        ),
        acquisition=(
            "The image count is for the project. Original plates, acquisition groups and the "
            "lineage of augmented copies are unknown."
        ),
        labels=(
            "One detection class called defect. A generic box cannot establish a scratch label "
            "or a pixel mask."
        ),
        next_step=(
            "Exclude from scratch labels. The publisher would need to document provenance and "
            "a scratch-specific review."
        ),
        references={
            "N1": "https://universe.roboflow.com/nattee/aluminium-defect",
            "N2": "https://universe.roboflow.com/nattee/aluminium-defect/dataset/22",
        },
    ),
}
SOURCE_IDS = tuple(_CATALOG)


def _fraunhofer_checks():
    # Keyed like the 5F-A.2 checklist, with independent evidence and no
    # Chukyo reference codes. Citations identify context, never a resolution.
    def gap(owner, refs, known, needed):
        return {
            "status": "UNVERIFIED",
            "owner": owner,
            "references": refs,
            "known": known,
            "needed": needed,
        }

    return {
        "release_inventory": gap(
            "custodian",
            ["F1", "F2"],
            "Fordatis lists eight archives under aluminium. The attached README describes steel.",
            "Reconcile aluminium versus steel and identify the exact archive revision and file "
            "inventory.",
        ),
        "use_rights": gap(
            "rights_holder",
            ["F1"],
            "The record links the MIT licence. It does not list terms separately for each file.",
            "Confirm licence scope, attribution and permitted processing, derivative work, "
            "sharing and commercial use for each subset.",
        ),
        "custody": gap(
            "data_owner",
            ["F1"],
            "The public listing does not specify a FactoryVision storage or disposal plan.",
            "Record who may access the data, where copies may reside and when they must be "
            "removed.",
        ),
        "part_and_face": gap(
            "quality_lead",
            ["F3"],
            "The paper describes flat, uncoated, lightly brushed plates of 10 × 12 cm with "
            "borders masked out.",
            "Compare brushed and matte finishes. Define the inspected face, excluded edges and "
            "permitted machining marks.",
        ),
        "acquisition": gap(
            "acquisition_lead",
            ["F1", "F3"],
            "The robot used a grayscale camera and ring light. Long scratches could be missed "
            "where illumination changed.",
            "Verify the 12 reported views per sample, scale, light, face coverage and smallest "
            "visible scratch. Preserve the originals.",
        ),
        "physical_plates": gap(
            "custodian",
            ["F2", "F3"],
            "The paper counts 18 plates imaged from both sides. The README groups files by object.",
            "Map every view to a plate and face. Confirm what the a and b suffixes mean before "
            "grouping.",
        ),
        "sessions_and_lots": gap(
            "custodian",
            ["F2", "F3"],
            "The paper pairs 80 simulated examples with and without stains. A lighting change "
            "may also change the texture.",
            "Identify lots, sessions, shared frames and retakes. Trace all lighting and stain "
            "variants to their parent texture.",
        ),
        "prior_exposure": gap(
            "study_owner",
            ["F2", "F3"],
            "The study discloses results and sample assignments. This review used public text "
            "only.",
            "Record dated declarations from all decision makers, including exposure to "
            "published methods, results and labels.",
        ),
        "group_separation": gap(
            "independent_reviewer",
            ["F2", "F3"],
            "The README lists four choices for threshold selection. The published choice was "
            "plate_5_a.",
            "Reconcile the published folds with physical groups and all prior studies. Keep "
            "both faces together.",
        ),
        "duplicate_review": gap(
            "independent_reviewer",
            ["F2", "F3"],
            "No comparison with other FactoryVision sources appears in these records.",
            "Only with separate approval, check exact copies, neighbouring crops and near "
            "duplicates across sources.",
        ),
        "label_protocol": gap(
            "annotation_lead",
            ["F2", "F3"],
            "Scratch is class 4. The paper describes manual LabelMe annotations and impurities "
            "on one face.",
            "Verify manual LabelMe instructions and class 4 masks. Separate scratches from "
            "dents, bumps and surface impurities.",
        ),
        "reference_cases": gap(
            "annotation_lead",
            ["F1", "F3"],
            "The seven defective plates include several defect types. Only Real_defected lists "
            "masks.",
            "Obtain reviewed scratch counts by plate, including negatives, mixed defects and "
            "cases that cannot be assessed.",
        ),
        "adjudication": gap(
            "independent_reviewer",
            ["F2", "F3"],
            "The authors describe uncertainty around bump boundaries. Independent agreement on "
            "scratch referral remains unknown.",
            "Require two agreeing independent reviews for evaluation candidates and document "
            "disagreement resolution.",
        ),
    }


def _entry(key):
    source = _CATALOG[key]
    row = asdict(source)
    if source.reported_dimensions:
        row["reported_dimensions"] = list(source.reported_dimensions)
    row.update(
        eligibility="NOT CLEARED",
        release_verified=False,
        rights_for_study="UNVERIFIED",
        physical_group_map="UNVERIFIED",
        prior_exposure="UNVERIFIED",
        overlap="UNVERIFIED",
        independent_labels="UNVERIFIED",
    )
    if key == "fraunhofer":
        row["checks"] = _fraunhofer_checks()
    return row


def report(selection=None):
    """Return fresh JSON-ready snapshots for a list of IDs, or the whole registry."""
    keys = SOURCE_IDS if selection is None else selection
    if (
        not isinstance(keys, (list, tuple))
        or not 1 <= len(keys) <= len(SOURCE_IDS)
        or any(type(key) is not str or key not in _CATALOG for key in keys)
        or len(set(keys)) != len(keys)
    ):
        raise ValueError("Invalid source selection.")
    return {
        "schema": "dataset-source-registry-v1",
        "review_date": REVIEW_DATE,
        "scope": "public_metadata_only",
        "question": "suspected_scratch_for_human_reinspection",
        "unit": "one_physical_plate_at_initial_inspection",
        "sources": {key: _entry(key) for key in keys},
        "data_access_granted": False,
        "import_allowed": False,
        "mixing_allowed": False,
        "training_allowed": False,
        "evaluation_allowed": False,
        "deployment_allowed": False,
    }
