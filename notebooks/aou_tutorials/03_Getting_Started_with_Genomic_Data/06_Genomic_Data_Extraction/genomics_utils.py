"""
genomics_utils.py
-----------------
Utility functions for randomly subsetting a cohort and extracting genomic data.

Functions
---------
1.  load_cohort_table                  - Load cohort CSV/TSV and validate person IDs
2.  random_sample_person_ids           - Randomly sample person IDs from a cohort DataFrame
3.  load_matrix_table                  - Load a Hail MatrixTable with optional validation
4.  subset_matrix_table_by_person_ids  - Subset a MatrixTable by a list of person IDs
5.  recompute_call_stats               - Recompute AC/AF/AN after filtering
6.  load_vds                           - Load a Hail Variant Dataset (VDS)
7.  filter_vds_by_samples_auto         - Filter a VDS by samples (auto method selection)
8.  filter_mt_by_intervals             - Filter a MatrixTable to specified genomic intervals
9.  filter_vds_by_intervals            - Filter a VDS to specified genomic intervals
10. filter_vds_by_chromosome           - Filter a VDS to one or more chromosomes
11. vds_to_dense_mt                    - Convert a sparse VDS to a dense MatrixTable
12. recompute_call_stats               - Recompute AC/AF/AN (extended version)
13. drop_fields                        - Drop unnecessary fields from a MatrixTable
14. export_matrix_table_to_vcf         - Export a MatrixTable to VCF format
"""

import logging
from pathlib import Path
from typing import Iterable, List, Literal, Optional, Union

import pandas as pd

logger = logging.getLogger(__name__)

_VALID_VCF_EXTENSIONS = (".vcf", ".vcf.gz", ".vcf.bgz")


# ---------------------------------------------------------------------------
# Function 1: Load Cohort Table
# ---------------------------------------------------------------------------

def load_cohort_table(
    path: str,
    sep: Optional[str] = None,
    person_id_col: str = "person_id",
    **read_csv_kwargs,
) -> pd.DataFrame:
    """
    Load a cohort table from CSV/TSV file and validate person ID column.

    Automatically handles:
    - Local and GCS paths (gs://)
    - Gzipped files (.csv.gz, .tsv.gz)
    - Delimiter inference from file extension
    - Person ID cleaning (convert to string, strip whitespace, remove missing values)
    - Duplicate detection (warns but keeps all rows)
    """
    # --- Infer delimiter from file extension ---
    if sep is None:
        if path.endswith((".csv", ".csv.gz")):
            sep = ","
        elif path.endswith((".tsv", ".txt", ".tsv.gz", ".txt.gz")):
            sep = "\t"
        else:
            raise ValueError(
                "Unable to infer delimiter. Please specify `sep` explicitly."
            )

    # --- Force person_id_col to be read as str directly ---
    dtype = read_csv_kwargs.pop("dtype", {})
    if person_id_col not in dtype:
        dtype[person_id_col] = str

    # --- Load the cohort table ---
    try:
        df = pd.read_csv(path, sep=sep, dtype=dtype, engine="c", **read_csv_kwargs)
    except FileNotFoundError:
        raise FileNotFoundError(f"Cohort file not found: {path}")
    except Exception as e:
        raise ValueError(f"Error reading cohort file: {e}")

    # --- Validate person_id column exists ---
    if person_id_col not in df.columns:
        raise ValueError(
            f"Column '{person_id_col}' not found. "
            f"Available columns: {list(df.columns)}"
        )

    if df.empty:
        raise ValueError("Cohort table is empty.")

    # --- Drop NaN first, then strip whitespace ---
    n_before = len(df)
    df = df.dropna(subset=[person_id_col])
    df[person_id_col] = df[person_id_col].str.strip()

    # --- Remove empty strings left after strip ---
    empty_mask = df[person_id_col] == ""
    n_empty = empty_mask.sum()
    if n_empty > 0:
        df = df[~empty_mask]

    n_missing = n_before - len(df)
    if n_missing > 0:
        logger.warning("Excluding %d rows with missing %s.", n_missing, person_id_col)

    df = df.reset_index(drop=True)

    # --- Check duplicates ---
    n_duplicates = df[person_id_col].duplicated().sum()
    if n_duplicates > 0:
        logger.warning("Found %d duplicate %s values.", n_duplicates, person_id_col)

    return df


# ---------------------------------------------------------------------------
# Function 2: Randomly Sample person_ids
# ---------------------------------------------------------------------------

def random_sample_person_ids(
    df: pd.DataFrame,
    person_id_col: str = "person_id",
    n: Optional[int] = None,
    frac: Optional[float] = None,
    random_state: Optional[int] = 42,
) -> List[str]:
    """
    Randomly sample person IDs from a cohort DataFrame.

    Parameters
    ----------
    df : pd.DataFrame
        Cohort DataFrame containing person IDs.
    person_id_col : str, optional
        Column name containing person IDs. Default: 'person_id'
    n : int or None, optional
        Number of samples to draw. Cannot be used with `frac`.
    frac : float or None, optional
        Fraction of samples to draw (0.0 to 1.0). Cannot be used with `n`.
    random_state : int or None, optional
        Random seed for reproducibility. Default: 42

    Returns
    -------
    List[str]
        Randomized list of person IDs as strings.
    """
    if df.empty:
        raise ValueError("Input DataFrame is empty.")

    if person_id_col not in df.columns:
        raise ValueError(
            f"Column '{person_id_col}' not found in DataFrame. "
            f"Available columns: {list(df.columns)}"
        )

    if n is not None and frac is not None:
        raise ValueError("Cannot specify both 'n' and 'frac'. Choose one.")

    total_ids = len(df)

    if n is not None and (n <= 0 or n > total_ids):
        raise ValueError(f"n must be between 1 and {total_ids}, got {n}.")

    if frac is not None and not (0.0 < frac <= 1.0):
        raise ValueError(
            f"frac must be between 0.0 (exclusive) and 1.0 (inclusive), got {frac}."
        )

    id_series = df[person_id_col]

    sampled = (
        id_series.sample(
            n=n,
            frac=frac if n is None else None,
            random_state=random_state,
        )
        if (n is not None or frac is not None)
        else id_series.sample(frac=1.0, random_state=random_state)
    )

    return sampled.tolist()


# ---------------------------------------------------------------------------
# Function 3: Load a Hail MatrixTable
# ---------------------------------------------------------------------------

def load_matrix_table(
    mt_path: str,
    validate: bool = True,
    show_info: bool = False,
):
    """
    Load a Hail MatrixTable with optional validation and metadata display.

    Parameters
    ----------
    mt_path : str
        Path to the MatrixTable (local or GCS).
    validate : bool, optional
        If True, checks if the path exists before loading. Default: True
    show_info : bool, optional
        If True, logs basic MatrixTable info (triggers Hail computation). Default: False

    Returns
    -------
    hl.MatrixTable
    """
    import hail as hl

    if validate and not hl.hadoop_exists(mt_path):
        raise FileNotFoundError(
            f"MatrixTable not found: {mt_path}. "
            "Set validate=False to skip this check."
        )

    try:
        mt = hl.read_matrix_table(mt_path)
    except Exception as e:
        raise ValueError(f"Failed to load MatrixTable from {mt_path}. Error: {e}") from e

    if show_info:
        counts = hl.struct(
            n_variants=hl.literal(mt.count_rows()),
            n_samples=hl.literal(mt.count_cols()),
        )
        logger.info(
            "Loaded MatrixTable: %s | Variants: %s | Samples: %s | "
            "Row key: %s | Col key: %s",
            mt_path,
            f"{counts.n_variants.value:,}",
            f"{counts.n_samples.value:,}",
            mt.row_key,
            mt.col_key,
        )

    return mt


# ---------------------------------------------------------------------------
# Function 4: Subset MatrixTable by person IDs
# ---------------------------------------------------------------------------

def subset_matrix_table_by_person_ids(
    mt,
    person_ids: List[str],
    mt_person_id_field: str = "s",
    method: Literal["auto", "literal", "join"] = "auto",
    literal_threshold: int = 5_000,
    show_stats: bool = True,
):
    """
    Subset a MatrixTable by a list of person IDs.

    Automatically selects the most efficient filtering method based on cohort size.
    For small cohorts (<5K), uses hl.literal() set filtering. For large cohorts (>=5K),
    uses semi-join with a Hail Table.

    Parameters
    ----------
    mt : hl.MatrixTable
    person_ids : list of str
    mt_person_id_field : str, optional. Default: 's'
    method : {'auto', 'literal', 'join'}. Default: 'auto'
    literal_threshold : int. Default: 5_000
    show_stats : bool. Default: True

    Returns
    -------
    hl.MatrixTable
    """
    import hail as hl

    if not person_ids:
        raise ValueError("person_ids list cannot be empty.")

    if method not in {"auto", "literal", "join"}:
        raise ValueError(
            f"method must be one of: 'auto', 'literal', 'join'. Got: '{method}'"
        )

    if mt_person_id_field not in mt.col:
        raise ValueError(
            f"Field '{mt_person_id_field}' not found in MatrixTable columns. "
            f"Available fields: {list(mt.col.keys())}"
        )

    person_id_set = set(str(pid) for pid in person_ids)
    n_requested = len(person_id_set)

    if method == "auto":
        method = "literal" if n_requested <= literal_threshold else "join"
        logger.info("Auto-selected method: '%s' (n=%s)", method, f"{n_requested:,}")

    if method == "literal":
        hl_set = hl.literal(person_id_set)
        mt_filtered = mt.filter_cols(hl_set.contains(mt[mt_person_id_field]))
    else:
        ht_ids = hl.Table.parallelize(
            [{mt_person_id_field: pid} for pid in person_id_set],
            key=mt_person_id_field,
        )
        mt_filtered = mt.semi_join_cols(ht_ids)

    if show_stats:
        n_original = mt.count_cols()
        n_filtered = mt_filtered.count_cols()
        match_rate = n_filtered / n_requested * 100

        msg = (
            f"MatrixTable filtering summary: "
            f"Original={n_original:,} | "
            f"Requested={n_requested:,} | "
            f"Matched={n_filtered:,} | "
            f"Match rate={match_rate:.1f}%"
        )

        if n_filtered < n_requested:
            n_unmatched = n_requested - n_filtered
            msg += f" | WARNING: {n_unmatched:,} IDs not found"

        logger.info(msg)

    return mt_filtered


# ---------------------------------------------------------------------------
# Function 5 / 12: Recompute AC/AF/AN
# ---------------------------------------------------------------------------

def recompute_call_stats(
    mt,
    info_field: str = "info",
    overwrite: bool = True,
):
    """
    Recompute allele count (AC), allele frequency (AF), and allele number (AN)
    after sample filtering or densification.

    Parameters
    ----------
    mt : hl.MatrixTable
        Must have GT entry field and alleles row field.
    info_field : str, optional
        Name of the info struct to store call stats. Default: "info"
    overwrite : bool, optional
        If True, replaces existing info field. If False, merges. Default: True

    Returns
    -------
    hl.MatrixTable
    """
    import hail as hl

    if "GT" not in mt.entry:
        raise KeyError(
            "'GT' entry field not found in MatrixTable. "
            f"Available entry fields: {list(mt.entry.keys())}"
        )
    if "alleles" not in mt.row:
        raise KeyError(
            "'alleles' row field not found in MatrixTable. "
            f"Available row fields: {list(mt.row.keys())}"
        )

    logger.info("Recomputing call stats (AC, AF, AN, ...).")

    call_stats = hl.agg.call_stats(mt.GT, mt.alleles)

    if overwrite:
        mt = mt.annotate_rows(**{info_field: call_stats})
    else:
        if info_field in mt.row:
            mt = mt.annotate_rows(
                **{info_field: mt[info_field].annotate(**call_stats)}
            )
        else:
            mt = mt.annotate_rows(**{info_field: call_stats})

    return mt


# ---------------------------------------------------------------------------
# Function 6: Load a Hail VDS
# ---------------------------------------------------------------------------

def load_vds(
    vds_path: str,
    validate: bool = True,
    show_info: bool = False,
):
    """
    Load a Variant Dataset (VDS) using Hail's VDS API.

    Parameters
    ----------
    vds_path : str
        Path to the VDS (local or GCS).
    validate : bool, optional. Default: True
    show_info : bool, optional. Default: False

    Returns
    -------
    hl.vds.VariantDataset
    """
    import hail as hl

    if validate and not hl.hadoop_exists(vds_path):
        raise FileNotFoundError(
            f"VDS not found: {vds_path}. "
            "Set validate=False to skip this check."
        )

    try:
        vds = hl.vds.read_vds(vds_path)
    except Exception as e:
        raise ValueError(f"Failed to load VDS from {vds_path}. Error: {e}") from e

    if show_info:
        ref_block = vds.reference_data
        var_block = vds.variant_data

        n_samples = ref_block.count_cols()
        n_ref_rows = ref_block.count_rows()
        n_var_rows = var_block.count_rows()

        logger.info(
            "Loaded VDS: %s | Samples: %s | "
            "Reference block rows: %s | Variant block rows: %s | "
            "Ref row key: %s | Var row key: %s | Col key: %s",
            vds_path,
            f"{n_samples:,}",
            f"{n_ref_rows:,}",
            f"{n_var_rows:,}",
            ref_block.row_key,
            var_block.row_key,
            ref_block.col_key,
        )

    return vds


# ---------------------------------------------------------------------------
# Function 7: Filter VDS by Samples
# ---------------------------------------------------------------------------

def filter_vds_by_samples_auto(
    vds,
    sample_ids: Union[Iterable[str], object],
    keep: bool = True,
    remove_dead_alleles: bool = False,
    table_threshold: int = 5_000,
):
    """
    Filter a VariantDataset by samples, automatically choosing the most
    appropriate method based on cohort size.

    Parameters
    ----------
    vds : hl.vds.VariantDataset
    sample_ids : iterable of str or hl.Table (keyed by 's')
    keep : bool. Default: True
    remove_dead_alleles : bool. Default: False
    table_threshold : int. Default: 5_000

    Returns
    -------
    hl.vds.VariantDataset
    """
    import hail as hl

    # If a pre-built hl.Table is passed, use it directly
    if isinstance(sample_ids, hl.Table):
        if "s" not in sample_ids.key:
            raise ValueError(
                "Provided hl.Table must be keyed by 's'. "
                f"Current key fields: {list(sample_ids.key.keys())}"
            )
        logger.info("Filtering VDS using pre-built hl.Table (keep=%s).", keep)
        return hl.vds.filter_samples(
            vds, sample_ids, keep=keep, remove_dead_alleles=remove_dead_alleles
        )

    # Python iterable path
    sample_id_set = set(str(s) for s in sample_ids)
    n_samples = len(sample_id_set)

    if n_samples == 0:
        raise ValueError("sample_ids cannot be empty.")

    if n_samples < table_threshold:
        method = "literal"
        hl_filter = hl.literal(sample_id_set, dtype=hl.tset(hl.tstr))
    else:
        method = "table"
        hl_filter = hl.Table.parallelize(
            [{"s": s} for s in sample_id_set], key="s"
        )

    logger.info(
        "Filtering VDS: method=%s, n_samples=%s, keep=%s.",
        method, f"{n_samples:,}", keep,
    )

    return hl.vds.filter_samples(
        vds, hl_filter, keep=keep, remove_dead_alleles=remove_dead_alleles
    )


# ---------------------------------------------------------------------------
# Function 8: Filter MatrixTable by Intervals
# ---------------------------------------------------------------------------

def filter_mt_by_intervals(
    mt,
    intervals: List[str],
    keep: bool = True,
    reference_genome: Optional[str] = None,
):
    """
    Filter a MatrixTable to a set of genomic intervals.

    Accepts any interval string format supported by Hail's
    ``hl.parse_locus_interval``, including bare chromosomes (``"chr22"``)
    and position ranges (``"chr22:20000000-20100000"``).

    Parameters
    ----------
    mt : hl.MatrixTable
        Input MatrixTable keyed by locus and alleles.
    intervals : list of str
        One or more interval strings, e.g.
        ``["chr22"]`` or ``["chr22:20000000-20100000", "chr21:1-1000000"]``.
    keep : bool, optional
        If True (default), retain variants *inside* the intervals.
        If False, retain variants *outside* the intervals.
    reference_genome : str or None, optional
        Reference genome to pass to ``hl.parse_locus_interval``
        (e.g. ``"GRCh38"``). If None, Hail uses the default reference.

    Returns
    -------
    hl.MatrixTable

    Examples
    --------
    >>> mt = filter_mt_by_intervals(mt, ["chr22"])
    >>> mt = filter_mt_by_intervals(mt, ["chr22:20000000-20100000"], keep=True)
    >>> mt = filter_mt_by_intervals(mt, ["chr1", "chr2:1-5000000"], keep=True)
    """
    import hail as hl

    if not intervals:
        raise ValueError("intervals list cannot be empty.")

    parse_kwargs = {}
    if reference_genome is not None:
        parse_kwargs["reference_genome"] = reference_genome

    try:
        parsed = [hl.parse_locus_interval(x, **parse_kwargs) for x in intervals]
    except Exception as e:
        raise ValueError(
            f"Failed to parse one or more interval strings: {intervals}. Error: {e}"
        ) from e

    logger.info(
        "Filtering MatrixTable by %d interval(s) (keep=%s): %s",
        len(intervals), keep, intervals,
    )

    mt_filtered = hl.filter_intervals(mt, parsed, keep=keep)

    logger.info("MatrixTable interval filter applied successfully.")
    return mt_filtered


# ---------------------------------------------------------------------------
# Function 9: Filter VDS by Intervals
# ---------------------------------------------------------------------------

def filter_vds_by_intervals(
    vds,
    intervals: List[str],
    reference_genome: Optional[str] = None,
):
    """
    Filter a VariantDataset to a set of genomic intervals.

    Accepts any interval string format supported by Hail's
    ``hl.parse_locus_interval``, including bare chromosomes (``"chr22"``)
    and position ranges (``"chr22:20000000-20100000"``).

    Parameters
    ----------
    vds : hl.vds.VariantDataset
        Input VariantDataset.
    intervals : list of str
        One or more interval strings, e.g.
        ``["chr22"]`` or ``["chr22:20000000-20100000", "chr21:1-1000000"]``.
    reference_genome : str or None, optional
        Reference genome to pass to ``hl.parse_locus_interval``
        (e.g. ``"GRCh38"``). If None, Hail uses the default reference.

    Returns
    -------
    hl.vds.VariantDataset

    Examples
    --------
    >>> vds = filter_vds_by_intervals(vds, ["chr22"])
    >>> vds = filter_vds_by_intervals(vds, ["chr22:20000000-20100000"])
    >>> vds = filter_vds_by_intervals(vds, ["chr1", "chr2:1-5000000"])
    """
    import hail as hl

    if not intervals:
        raise ValueError("intervals list cannot be empty.")

    parse_kwargs = {}
    if reference_genome is not None:
        parse_kwargs["reference_genome"] = reference_genome

    try:
        parsed = [hl.parse_locus_interval(x, **parse_kwargs) for x in intervals]
    except Exception as e:
        raise ValueError(
            f"Failed to parse one or more interval strings: {intervals}. Error: {e}"
        ) from e

    logger.info(
        "Filtering VDS by %d interval(s): %s",
        len(intervals), intervals,
    )

    vds_filtered = hl.vds.filter_intervals(vds, parsed)

    logger.info("VDS interval filter applied successfully.")
    return vds_filtered


# ---------------------------------------------------------------------------
# Function 10: Filter VDS by Chromosome
# ---------------------------------------------------------------------------

def filter_vds_by_chromosome(
    vds,
    chromosomes: Union[str, List[str]],
    keep: bool = True,
):
    """
    Filter a VariantDataset to one or more chromosomes.

    A thin, well-logged wrapper around ``hl.vds.filter_chromosomes`` that
    also accepts a bare string for convenience.

    Parameters
    ----------
    vds : hl.vds.VariantDataset
        Input VariantDataset.
    chromosomes : str or list of str
        Chromosome name(s) to keep or remove, e.g. ``"chr22"`` or
        ``["chr21", "chr22"]``.  Names must match the reference genome
        (include the ``"chr"`` prefix for GRCh38).
    keep : bool, optional
        If True (default), retain only the specified chromosomes.
        If False, remove the specified chromosomes.

    Returns
    -------
    hl.vds.VariantDataset

    Examples
    --------
    >>> vds = filter_vds_by_chromosome(vds, "chr22")
    >>> vds = filter_vds_by_chromosome(vds, ["chr21", "chr22"])
    >>> vds = filter_vds_by_chromosome(vds, "chrX", keep=False)
    """
    import hail as hl

    if isinstance(chromosomes, str):
        chromosomes = [chromosomes]

    if not chromosomes:
        raise ValueError("chromosomes list cannot be empty.")

    logger.info(
        "Filtering VDS to chromosome(s) (keep=%s): %s",
        keep, chromosomes,
    )

    if keep:
        vds_filtered = hl.vds.filter_chromosomes(vds, keep=chromosomes)
    else:
        vds_filtered = hl.vds.filter_chromosomes(vds, remove=chromosomes)

    logger.info("VDS chromosome filter applied successfully.")
    return vds_filtered


# ---------------------------------------------------------------------------
# Function 11: Densify VDS to Dense MatrixTable
# ---------------------------------------------------------------------------

def vds_to_dense_mt(
    vds,
    pass_fail_ft: bool = True,
):
    """
    Convert a sparse VariantDataset to a dense MatrixTable with standard
    genotype fields (GT, AD, and optionally FT as PASS/FAIL string).

    Parameters
    ----------
    vds : hl.vds.VariantDataset
    pass_fail_ft : bool, optional
        If True, converts FT from boolean to "PASS"/"FAIL". Default: True

    Returns
    -------
    hl.MatrixTable
    """
    import hail as hl

    logger.info("Converting VDS to dense MatrixTable (pass_fail_ft=%s).", pass_fail_ft)

    mt = vds.variant_data

    for field in ("LAD", "LGT", "LA"):
        if field not in mt.entry:
            raise ValueError(
                f"Entry field '{field}' not found in variant_data. "
                f"Available entry fields: {list(mt.entry.keys())}"
            )

    if pass_fail_ft and "FT" not in mt.entry:
        raise ValueError(
            "Entry field 'FT' not found in variant_data, but pass_fail_ft=True. "
            f"Available entry fields: {list(mt.entry.keys())}. "
            "Set pass_fail_ft=False or ensure FT field exists."
        )

    # Convert LAD → AD
    mt = mt.annotate_entries(
        AD=hl.vds.local_to_global(
            mt.LAD, mt.LA, n_alleles=hl.len(mt.alleles), fill_value=0, number="R"
        )
    )

    # Convert LGT → GT
    mt = mt.annotate_entries(GT=hl.vds.lgt_to_gt(mt.LGT, mt.LA))

    # Convert FT boolean → PASS/FAIL string
    if pass_fail_ft:
        mt = mt.annotate_entries(FT=hl.if_else(mt.FT, "PASS", "FAIL"))

    # Densify
    vds_transformed = hl.vds.VariantDataset(vds.reference_data, mt)
    mt_dense = hl.vds.to_dense_mt(vds_transformed)

    logger.info("Successfully converted VDS to dense MatrixTable.")
    return mt_dense


# ---------------------------------------------------------------------------
# Function 13: Drop Unnecessary Fields
# ---------------------------------------------------------------------------

def drop_fields(
    mt,
    fields_to_drop: Optional[List[str]] = None,
    drop_vqsr: bool = True,
    drop_local: bool = True,
    additional_fields: Optional[List[str]] = None,
):
    """
    Drop unnecessary fields from a MatrixTable after VDS processing.

    Default fields dropped:
    - Local allele fields (if drop_local=True): LAD, LGT, LA
    - VQSR fields (if drop_vqsr=True): as_vqsr, as_vets, tranche_data, etc.

    Parameters
    ----------
    mt : hl.MatrixTable
    fields_to_drop : list of str, optional. Overrides default behavior if provided.
    drop_vqsr : bool. Default: True
    drop_local : bool. Default: True
    additional_fields : list of str, optional. Extra fields to drop.

    Returns
    -------
    hl.MatrixTable
    """
    if fields_to_drop is None:
        fields_to_drop = []

        if drop_local:
            fields_to_drop.extend(["LAD", "LGT", "LA"])

        if drop_vqsr:
            fields_to_drop.extend([
                "as_vets",
                "as_vqsr",
                "tranche_data",
                "truth_sensitivity_snp_threshold",
                "truth_sensitivity_indel_threshold",
                "snp_vqslod_threshold",
                "indel_vqslod_threshold",
            ])

    if additional_fields:
        fields_to_drop.extend(additional_fields)

    fields_to_drop = list(dict.fromkeys(fields_to_drop))  # deduplicate, preserve order

    if not fields_to_drop:
        logger.info("No fields specified for dropping. Returning MatrixTable unchanged.")
        return mt

    entry_fields = [f for f in fields_to_drop if f in mt.entry]
    row_fields = [f for f in fields_to_drop if f in mt.row]
    col_fields = [f for f in fields_to_drop if f in mt.col]
    global_fields = [f for f in fields_to_drop if f in mt.globals]

    fields_to_drop_existing = list(set(entry_fields + row_fields + col_fields + global_fields))
    fields_not_found = [f for f in fields_to_drop if f not in fields_to_drop_existing]

    if fields_not_found:
        logger.debug("Requested fields not found in MatrixTable (skipping): %s", fields_not_found)

    if not fields_to_drop_existing:
        logger.info("None of the requested fields exist in MatrixTable. Returning unchanged.")
        return mt

    logger.info(
        "Dropping %d field(s): entry=%s, row=%s, col=%s, global=%s",
        len(fields_to_drop_existing),
        len(entry_fields), len(row_fields), len(col_fields), len(global_fields),
    )

    return mt.drop(*fields_to_drop_existing)


# ---------------------------------------------------------------------------
# Function 14: Export MatrixTable to VCF
# ---------------------------------------------------------------------------

def export_matrix_table_to_vcf(
    mt,
    output_path: str,
    overwrite: bool = False,
    parallel: Optional[str] = "separate_header",
    metadata: Optional[dict] = None,
    tabix: bool = True,
    bgzip: bool = True,
    entries_field_list: Optional[List[str]] = None,
    info_fields: Optional[List[str]] = None,
    validate: bool = True,
) -> None:
    """
    Export a Hail MatrixTable to VCF format with optional compression and indexing.

    Parameters
    ----------
    mt : hl.MatrixTable
        Must have 'locus' and 'alleles' as row keys.
    output_path : str
        Must end with .vcf, .vcf.gz, or .vcf.bgz.
    overwrite : bool. Default: False
    parallel : str or None. Default: 'separate_header'
    metadata : dict, optional
    tabix : bool. Default: True
    bgzip : bool. Default: True
    entries_field_list : list of str, optional. FORMAT fields to include.
    info_fields : list of str, optional. INFO fields to include.
    validate : bool. Default: True
    """
    import hail as hl

    if not output_path:
        raise ValueError("output_path cannot be empty.")

    if not output_path.endswith(_VALID_VCF_EXTENSIONS):
        raise ValueError(
            f"output_path must end with one of {list(_VALID_VCF_EXTENSIONS)}. "
            f"Got: '{output_path}'"
        )

    if parallel not in {None, "separate_header", "header_per_shard"}:
        raise ValueError(
            f"parallel must be None, 'separate_header', or 'header_per_shard'. "
            f"Got: '{parallel}'"
        )

    if tabix and not bgzip:
        logger.warning("tabix=True requires bgzip=True. Forcing bgzip=True.")
        bgzip = True

    if tabix and not output_path.endswith((".vcf.gz", ".vcf.bgz")):
        logger.warning(
            "tabix indexing requires compressed output (.vcf.gz or .vcf.bgz). "
            "Disabling tabix for current output_path: %s", output_path
        )
        tabix = False

    if not overwrite and hl.hadoop_exists(output_path):
        raise FileExistsError(
            f"Output file already exists: {output_path}. "
            "Set overwrite=True to replace it."
        )

    if validate:
        _validate_mt_for_vcf_export(mt)

    if entries_field_list is not None:
        missing = [f for f in entries_field_list if f not in mt.entry]
        if missing:
            raise ValueError(
                f"Entry fields not found in MatrixTable: {missing}. "
                f"Available: {list(mt.entry.keys())}"
            )

    if info_fields is not None:
        missing = [f for f in info_fields if f not in mt.row]
        if missing:
            raise ValueError(
                f"Row fields not found in MatrixTable: {missing}. "
                f"Available: {list(mt.row.keys())}"
            )

    if entries_field_list is not None:
        mt = mt.select_entries(*entries_field_list)

    if info_fields is not None:
        mt = mt.select_rows(*info_fields)

    export_kwargs = {
        "output": output_path,
        "parallel": parallel,
        "metadata": metadata or {},
    }

    logger.info(
        "Exporting MatrixTable to VCF: output=%s, parallel=%s, bgzip=%s, tabix=%s",
        output_path, parallel, bgzip, tabix,
    )

    try:
        hl.export_vcf(mt, tabix=tabix, **export_kwargs)
    except Exception as e:
        raise RuntimeError(f"Failed to export VCF: {e}") from e

    logger.info("Successfully exported VCF to %s.", output_path)
    if tabix:
        logger.info("Tabix index created: %s.tbi", output_path)


def _validate_mt_for_vcf_export(mt) -> None:
    """
    Validate MatrixTable structure for VCF export.
    Checks row key, locus type, alleles type, and GT field presence.
    """
    import hail as hl

    row_key = list(mt.row_key.keys())
    if row_key != ["locus", "alleles"]:
        raise ValueError(
            f"MatrixTable row key must be ['locus', 'alleles']. Got: {row_key}"
        )

    if not isinstance(mt.locus.dtype, hl.tlocus):
        raise ValueError(f"'locus' field must be of type tlocus. Got: {mt.locus.dtype}")

    if not isinstance(mt.alleles.dtype, hl.tarray):
        raise ValueError(f"'alleles' field must be an array. Got: {mt.alleles.dtype}")

    if "GT" not in mt.entry:
        logger.warning(
            "'GT' field not found in entry schema. VCF export will not include genotypes."
        )

    logger.debug("MatrixTable structure validated for VCF export.")
