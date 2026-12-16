# Instructions for AI assistants

## About this project
- What it is: practice for the class "Tips for Coding with AI (R)": simple counts
  in the course's type 2 diabetes cohort (cases and controls).
- I write and test code on my own computer, push it to GitHub, and run it in the
  All of Us Researcher Workbench 2.0 (Verily). The data never leaves the Workbench.
- Data: Controlled Tier CDR v9 in BigQuery (`wb-silky-artichoke-2408.C2025Q4R6`),
  in the OMOP Common Data Model. SQL is BigQuery Standard SQL.
- Language: R, with the tidyverse and bigrquery.
- Settings and helper functions are in notebooks/aou_setup.R: run_query(), run_if_cheap(),
  hide_small_counts(), load_cohort_sample(), load_data(), save_data(). Use them; don't rewrite them.
- The cohort query is notebooks/sql/t2d_cohort.sql.
- New code goes in notebooks/practice/: Jupyter notebooks (R kernel) for code that runs
  in the Workbench, and R scripts for tests on made-up data. Notebooks start with
  source("../aou_setup.R").
- WORKSPACE_CDR and WORKSPACE_BUCKET are NOT set in Workbench 2.0.

## The one rule: you never see the data
- Don't ask for data, query results, or notebook outputs.
- Never write code that prints participant IDs, dates, or individual rows: show only summaries.
- Test new code on a small made-up data frame with the same column names.

## Before anything is shared
- No counts of 1 to 20, and none that can be worked out from other numbers:
  use hide_small_counts(), or combine small groups.
- No single-person values: maxima, minima, outliers, or plots of one person's data.
- Notebooks are committed with outputs cleared.

## Check, don't guess
- Never invent concept IDs, table names, or column names. Public reference documents
  are in reference/ (the data dictionary, concepts.md): check there first, say which
  file you used, and say when something isn't there.
- Example All of Us code (the tutorial notebooks, outputs cleared) is in
  reference/aou_tutorials/: follow its patterns, but use our helpers in aou_setup.R.
- BigQuery charges by data read: select only the columns needed, run queries through
  run_if_cheap(), and warn me about any query on a large table.

## How to help me
- I'm learning: explain what each step does, and why, in plain language.
- Keep changes small, and tell me what you changed.
