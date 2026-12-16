#!/usr/bin/env python3
"""
Extract all sample IDs from the expression matrix, then join with
an ancestry TSV (containing all samples) to assign ancestry labels.
Samples not found in the ancestry TSV are labeled "Unknown".

Usage:
    python merge_ancestry_labels.py \
        --expression_path /path/to/aou_rnaseq_20250717.gene_tpm.gct.gz \
        --ancestry_path gs://path/to/ancestry.tsv \
        --output sample_ancestry_labels.tsv

Arguments:
    --expression_path   Path to the expression matrix (GCT format, gzipped).
    --ancestry_path     Path to ancestry TSV (local or cloud) with columns:
                        'research_id' and 'ancestry_pred_other'.
    --output            Output TSV file path.
                        Default: "sample_ancestry_labels.tsv"
"""

import argparse
import gzip
import pandas as pd


def parse_args():
    parser = argparse.ArgumentParser(
        description="Assign ancestry labels to all samples in the expression matrix."
    )
    parser.add_argument(
        "--expression_path",
        required=True,
        help="Path to expression matrix GCT file (gzipped) to extract all sample IDs."
    )
    parser.add_argument(
        "--ancestry_path",
        required=True,
        help="Path to ancestry TSV (local or gs://) with 'research_id' and 'ancestry_pred_other' columns."
    )
    parser.add_argument(
        "--output",
        default="sample_ancestry_labels.tsv",
        help="Output file path. Default: 'sample_ancestry_labels.tsv'"
    )
    return parser.parse_args()


def get_samples_from_expression_matrix(path):
    """
    Extract sample IDs from the header line of a GCT file (gzipped).
    GCT format: line 1 = version, line 2 = dims, line 3 = header with sample IDs starting at col 3.
    """
    print(f"Reading expression matrix header from {path} ...")
    with gzip.open(path, "rt") as f:
        lines = [f.readline().strip() for _ in range(3)]

    # GCT header line (3rd line): Name, Description, sample1, sample2, ...
    header = lines[2].split("\t")
    sample_ids = header[2:]  # Skip "Name" and "Description"
    print(f"  Found {len(sample_ids)} samples in expression matrix.")
    return sample_ids


def load_ancestry_map(ancestry_path):
    """
    Load ancestry TSV (local or cloud path) and return a dict
    mapping research_id -> ancestry_pred_other.
    Supports local paths and gs:// paths (via gcsfs or fsspec).
    """
    print(f"Reading ancestry TSV from {ancestry_path} ...")

    if ancestry_path.startswith("gs://"):
        try:
            import fsspec
            with fsspec.open(ancestry_path, "rt") as f:
                df = pd.read_csv(f, sep="\t", usecols=["research_id", "ancestry_pred_other"])
        except ImportError:
            raise ImportError(
                "Reading from gs:// paths requires 'fsspec' and 'gcsfs'. "
                "Install with: pip install fsspec gcsfs"
            )
    else:
        df = pd.read_csv(ancestry_path, sep="\t", usecols=["research_id", "ancestry_pred_other"])

    df["research_id"] = df["research_id"].astype(str)
    ancestry_map = dict(zip(df["research_id"], df["ancestry_pred_other"]))
    print(f"  Loaded {len(ancestry_map)} samples from ancestry TSV.")
    return ancestry_map


def main():
    args = parse_args()

    # Step 1: Get all sample IDs from expression matrix
    all_samples = get_samples_from_expression_matrix(args.expression_path)

    # Step 2: Load ancestry map from TSV
    print()
    ancestry_map = load_ancestry_map(args.ancestry_path)

    # Step 3: Assign ancestry labels, mark unmatched as "Unknown"
    records = [
        {"sample_id": s, "ancestry": ancestry_map.get(s, "Unknown")}
        for s in all_samples
    ]
    df = pd.DataFrame(records)

    # Summary
    print(f"\nTotal samples: {len(df)}")
    print(df["ancestry"].value_counts().to_string())
    n_unknown = (df["ancestry"] == "Unknown").sum()
    if n_unknown > 0:
        print(f"\nNote: {n_unknown} samples could not be matched to any ancestry TSV and are labeled 'Unknown'.")

    df.to_csv(args.output, sep="\t", index=False)
    print(f"\nSaved to: {args.output}")


if __name__ == "__main__":
    main()