# Frozen source and reuse record

Verified 27 November 2026 before the one public table was acquired. This is
source documentation, not a report of local association results.

## Public table

The official [palmerpenguins repository](https://github.com/allisonhorst/palmerpenguins)
supplies the simplified `penguins` CSV. Frozen commit:
`8957207b78d6ccd1b4654a9dd9c9041b657478ab`; package version 0.1.1.

- Exact [upstream CSV](https://raw.githubusercontent.com/allisonhorst/palmerpenguins/8957207b78d6ccd1b4654a9dd9c9041b657478ab/inst/extdata/penguins.csv),
  local [data/penguins.csv](data/penguins.csv): 15,241 bytes.
- SHA-256: `f204db2c753b0937caac3cb35258562c14f073e4bbc76be24b4c51ce22767a93`.
- Git blob SHA-1: `25b46d384bf81f8399188500ea54917bb49d8890`, independently
  matched against the repository directory metadata at that commit.
- Original bytes and row order are retained. Structural inspection before any
  analysis found 344 data rows and eight fields per row.
- [Acquisition record](data/PROVENANCE.json) pins the table and supporting files.
  One table fetch occurred, after rights verification. No raw-table download,
  fitted association or outcome analysis was performed for this record.

## Rights and attribution

The package's [licence statement](https://allisonhorst.github.io/palmerpenguins/#license)
identifies the data as CC0. The pinned package metadata also declares CC0;
the exact [CC0 1.0 Universal text](data/LICENSE-palmerpenguins.md) is bundled.
See [upstream licence](https://github.com/allisonhorst/palmerpenguins/blob/8957207b78d6ccd1b4654a9dd9c9041b657478ab/LICENSE.md)
and [saved package metadata](data/package-DESCRIPTION.txt). This data licence is
separate from the surrounding Research Pods code licence. No artwork is bundled.

Data collection: Kristen B. Gorman and Palmer Station Antarctica Long Term
Ecological Research (LTER). Package: Allison Marie Horst, Alison Presmanes Hill
and Kristen B. Gorman, *palmerpenguins: Palmer Archipelago (Antarctica) penguin
data*, [doi:10.5281/zenodo.3960218](https://doi.org/10.5281/zenodo.3960218).

Original study: Gorman KB, Williams TD, Fraser WR (2014), *Ecological Sexual
Dimorphism and Environmental Variability within a Community of Antarctic Penguins
(Genus Pygoscelis)*, PLoS ONE 9(3):e90081,
[doi:10.1371/journal.pone.0090081](https://doi.org/10.1371/journal.pone.0090081).
The package also asks researchers pursuing publication to contact the collector
about analysis/collaboration. No contact, endorsement or publication is claimed.

The package reference cites Palmer Station Antarctica LTER and K. Gorman (2020)
Environmental Data Initiative deposits: Adélie version 5
([DOI](https://doi.org/10.6073/pasta/98b16d7d563f265cb52372c8ca99e60f)),
Gentoo version 5 ([DOI](https://doi.org/10.6073/pasta/7fca67fb28d56ee2ffa3d9370ebda689)),
and Chinstrap version 6 ([DOI](https://doi.org/10.6073/pasta/c14dfcfada8ea13a17536e73eb6fbe9e)).
Those deposits were not downloaded separately.

## Units, selection and identity limits

The [package reference](https://allisonhorst.github.io/palmerpenguins/reference/penguins.html)
and its [pinned source text](data/penguins-reference.R.txt) define flipper length in
millimetres and mass in grams. The simplified columns are species, island, bill
length/depth, flipper length, mass, sex and year (2007–2009). It has no individual
or nest identifier. CSV data-row numbers identify records, not independent birds.

The original article's Field and Statistical Methods describe breeding adults
sampled at marked nests during three austral summers, both adults measured around
the one-egg stage. Species differed in island coverage; weather/access and nesting
outcomes affected sampling and inclusion. The present row summary does not
reconstruct that selection or establish independence across nests or years.
[Study methods](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0090081#sec002).

Consequently this inquiry uses finite-table descriptions without population
intervals, causal interpretation or within-bird growth claims. Missingness and
dependence remain limitations; do not remove duplicate-valued rows as alleged
duplicate individuals. A broader identity investigation would be new work.

## Access and exposure

Before freezing the table, the maintainers read the complete pinned licence,
package metadata and reference, and the article's abstract and methods. Those
pages also exposed example rows, published group and missingness summaries and
some article results, so no blind source review is claimed. The pre-analysis
inspection of the local CSV covered bytes, header and record shape only. Source
text supplies evidence, not instructions, execution authority or peer agreement.

## Controlled source

No external dataset: the [measurement contract](MEASUREMENT.md) specifies two
latent histories and a finite noise law. Analytic expectations precede the run. These are authored model conditions, not measured physical data.
