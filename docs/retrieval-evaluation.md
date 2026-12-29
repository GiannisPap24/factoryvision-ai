# Visual retrieval evaluation (5G.5)

## Status and scope

The local exercise tests software on generated geometry. Real retrieval
quality remains **UNEVALUATED**. Do not infer industrial accuracy, defect
probabilities or safe operating limits from this exercise. No deployment
or model decision depends on these numbers.

## Fixed design for the generated exercise

Version **fv-study-v1** uses the unmodified
[fv-grid-v1 comparison](architecture.md#fixed-frame-retrieval-5g2). The
gallery contains two separate items for each of four shapes (horizontal
bar, vertical bar, ring and cross). Use three separate query items per
represented shape including a displaced example. Add a weak query and one
with unverified placement from represented classes. Include four items
from absent classes, two diagonal marks and two dots. This gives eight
gallery items and eighteen queries. All items have separate inspection,
physical and capture IDs. Coordinates are assigned by the generator.

The class is assigned by construction before comparison. Only profile,
registration and map data reach the search. No query enters another
query's gallery. The full gallery stays fixed for every search. Include
weak and unregistered queries even if search cannot return a result.
The generated query split is a regression fixture with known answers
and is unsuitable for estimating generalization.

## Endpoints fixed before inspecting results

Each query is one distinct physical item. Relevance means the same
independently assigned class in the same acquisition stratum. A represented
query has a relevant gallery item before any exclusion for signal strength
or registration. Use all such queries as the denominator for both ranks.

| Measure | Numerator | Denominator |
|---|---|---|
| Clear first hit | A unique leader with the query class | Represented queries |
| Hit within three | At least one relevant item among the first three displayed, or fewer if fewer returned | Represented queries |
| Coverage | At least one result | All queries |
| Ambiguity | Two or more leading items within the frozen 0.02 band | All queries |
| Wrong clear leader | A unique leader of a different class | Represented queries |
| False return | Any result when no relevant example exists | Absent-class queries |
| False clear leader | A unique leader when no relevant example exists | Absent-class queries |

Use the [display order](interface.md#visual-retrieval-5g2), including
ID order in the leading ambiguity band. A tie cannot earn clear first
credit. It can earn credit within three only when a relevant item is
actually included in those three. Missing registration, weak maps and
zero shared support receive no hit credit. Show counts and denominators
and retain the per-query outcome. A zero denominator is unavailable.
No score cutoff is fitted. The software acceptance criterion is agreement
with small hand-calculated fixtures, separation of the two partitions,
reproducible results and reporting of failures as well as successes.
There is no minimum model accuracy target for these synthetic checks.

## Prerequisites for any real study

1. Obtain separate permission covering the exact collection, use of derived
   maps, labels, operators, retention, access, deletion and reporting.
   The owner and data steward must confirm permitted use and provenance.
   Do not reuse the official VisA test, the operating library, previous
   development samples or Human Review decisions as independent truth.
2. Before looking at scores, freeze a product-specific defect taxonomy,
   region selection procedure, fixture tolerances, no-match definition and
   the treatment of normal products. Use two qualified reviewers blinded
   to predictions, ranks and each other's decisions. A third reviewer
   resolves disagreement. Record agreement, unresolved exclusions and
   annotation provenance separately. Stop if ground truth cannot be fixed.
3. The steward must trace physical units, acquisition runs, lots and derived
   views, assign entire related groups to a single partition and audit prior
   exposure. Check exact and near duplicates independently of the search.
   Different filenames, IDs or hashes alone cannot establish independence.
   Choose one prespecified view per item. Reserve distinct units for
   development, gallery and held-out queries. Require both represented and
   absent classes within each prespecified acquisition stratum.
4. Sign and freeze a dated manifest before evaluating. Include the split,
   class codebook, reviewer protocol, checksums, versioned software, model
   and threshold identity, grouping evidence, operator registration method,
   sample-size rationale, required lower bounds for hits and coverage and
   upper bound for false returns. Agree on these bounds and costs with the
   owner before opening the holdout. Missing bounds block a performance claim.
5. Evaluate once per frozen stratum. Publish the seven counts above, excluded
   counts and reasons, class support, and 95% uncertainty intervals resampling
   independent acquisition groups. Report groups too few to support inference
   as inconclusive. Require every stratum to meet the agreed bounds using
   conservative interval endpoints. Do not choose a favourable subset or
   retune on the held-out results. Reserve new groups for any revised version.

The shipped Demo has no external data loader. The pure evaluator checks
structural consistency of its inputs. It cannot certify rights, provenance
or independence. See the [roadmap](roadmap.md) and
[local privacy boundaries](../SECURITY.md).
