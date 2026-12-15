# *All of Us* tutorial notebooks (code only)

These are the notebooks from the *All of Us* Researcher Workbench **tutorial workspace** *Getting Started with Controlled Tier Data* (CDR v9), written by the ***All of Us* Research Program** and **Verily**. We republish the **code** here for teaching, so you can read it, and give it to an AI assistant as examples of working *All of Us* code, without downloading anything from the Workbench.

**To run them, use the original tutorial workspace in the Workbench**: it has the right setup, and its notebooks are the newest versions. See [Featured Workspaces](https://support.researchallofus.org/hc/en-us/articles/360059633052-Featured-Workspaces).

## What we changed

Copied on **October 8, 2026**. Before publishing, we:

| Change | Why |
|---|---|
| **Cleared every output** | Outputs can contain results from *All of Us* data |
| **Removed 5 figures** from the text (a PCA plot of participants, and the Manhattan and Q-Q plots in the Hail and PLINK GWAS notebooks), each replaced by a note | They showed results from *All of Us* data. Run the notebook in the Workbench to see them |
| **Replaced workspace names** with placeholders: `<your-bucket>`, `<tutorial-notebooks-bucket>`, `<workspace-id>` | They named the tutorial authors' own workspaces. Put in your own values |
| **Replaced a user name** in two dsub job names with `<user>` | It identified a person |
| Left out a duplicate notebook (`…-Copy1`) | |

Nothing else was changed. The code may differ from the current tutorials in the Workbench.

## What's here

| Folder | What it covers |
|---|---|
| `Readme.ipynb` | The tutorial workspace's own overview |
| `Setting_Env_Variables*` | Environment setup that the other notebooks run (Python, R, RStudio, SAS) |
| `01_Getting Started with Verily Workbench` | The workspace, apps, and reading *All of Us* data (Python and R) |
| `02_How to Get Started with Controlled Tier Data` | Data 101: the OMOP tables and first queries (Python and R) |
| `03_Getting_Started_with_Genomic_Data` | srWGS, Hail, PLINK, lrWGS, microarray data, extracting genomic data, running notebooks in the background |
| `04_Getting_Started_with_Multiomics_Data` | RNA-seq, proteomics, and combining them |
| `05_How_to_use_workflow_tools` | dsub, Cromwell, and Nextflow |

## Permission and credit

The *All of Us* Research Program confirmed (December 2026) that tutorial code may be republished on GitHub, as long as it contains no participant-level data and no direct or inferable counts under 20, with outputs cleared and the code, comments, and documentation reviewed first. We did that review: see the table above.

Credit: the *All of Us* Research Program and Verily. If you use this code in your research, acknowledge the *All of Us* Research Program as its publication policy requires (our wording: [Acknowledgment and data availability](https://cwml.github.io/All-of-Us-Training-Resources/pages/courses/index.html#acknowledgment-and-data-availability)).

**Found something that shouldn't be here?** Open an issue on this repository, or tell the course instructors, and we'll remove it.
