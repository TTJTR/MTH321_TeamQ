# MTH321 Team Q – Project 3 report (revised)

## Build the report

Open **Method.tex** as the main document in Overleaf, or from this folder run:

    latexmk -pdf Method.tex

Alternatively use:

    pdflatex -interaction=nonstopmode -halt-on-error Method.tex
    bibtex Method
    pdflatex -interaction=nonstopmode -halt-on-error Method.tex
    pdflatex -interaction=nonstopmode -halt-on-error Method.tex

The supplied source uses the instructor's 11pt article and A4 2 cm margins, with the template's seven main sections. No optional Python generation is needed to compile the manuscript: all figure PDFs and tables are included. Appendix A contains the supplied individual contribution statements of Han Liu, Jiasheng Xu and Meichen Ding; the statements for Tianrui Ji and Jingyan Wei still need to be supplied by those members before a full-team submission. Appendix B is the team AI Transparency Log, and Appendix C contains additional derivations for the method section. The current source compiles to 32 pages with `latexmk -pdf Method.tex`.

## Source structure

- Method.tex: report title, member information, abstract, prescribed section structure, bibliography and appendix headings.
- model_section.tex, algorithm_context.tex, analysis_support.tex, verification_design.tex, results_section.tex, interpretation.tex, reproducibility.tex, conclusion.tex: report sections.
- algorithm_section.tex: original Team Q algorithm text, copied without edits from project3/algorithm_section/algorithm_section.tex at repository snapshot c4d2fea3451b5166e64e6ba61cb58e9fb04ea508. SHA256: e7ec433fe19fdac5bb6c46f1f96075874dd4906215555a834ae80217f0f57c52. The outer group in Method.tex adjusts only heading nesting to retain the course template's section 2; original figures, captions, text and tables remain unchanged.
- figures/fig01 through fig09: repository's original PDF figures. Figures 6–9 from the repository's supplementary figures are used in the Results section of this draft, not the deferred appendices.
- figures/fig10_core_mass_drift.pdf, figures/fig11_fitted_refinement.pdf and tables/fitted_orders.tex: report-only post-processing of existing CSVs.
- support/: source CSV copies and post-processing script plus derived CSVs, with no additional simulation/training claim.
- tables/core_final.tex, meno.tex and paper_baselines.tex: original algorithm tables.
- refs.bib: references.
- derivations_appendix.tex: additional Core, Deep and Open derivations used in the method section, including modified equations, Fourier symbols, the characteristic map and the Godunov/entropy details.
- ICS/: individual contribution statements supplied by Han Liu, Jiasheng Xu and Meichen Ding. The Meichen Ding statement records her theory, derivation and verification-design contribution; Tianrui Ji's and Jingyan Wei's statements remain to be added.

## Optional regeneration of the report-only diagnostics

From the report folder:

    python -m pip install numpy matplotlib
    python support/report_diagnostics.py

The report script regenerates both extra figures, slope table and derived CSVs from the bundled original data snapshots. The data were taken from the project3/algorithm_section/results/ folder (core_errors.csv, core_pulse_history.csv) and project3/test/results/ folder (separated_core.csv, matched_accuracy.csv). It is not a full solver rerun. For complete numerical and model workflows follow the exact commands in Section 6 and the upstream READMEs.

Repository: https://github.com/TTJTR/MTH321_TeamQ/tree/main/project3

This package is the **editable report**, not the separate executable code or presentation required for the full course submission. GPU evidence is explicitly described as archived; the report does not claim new formal GPU runs.
