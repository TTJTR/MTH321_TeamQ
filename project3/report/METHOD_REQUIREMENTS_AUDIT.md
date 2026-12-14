# Project 3 requirements audit

Audit date: 2026-12-14. Scope: the expanded Method section, appendices A–B, and the individual
statement in `project3/ics/MeichendingICS.tex` (also included as Method Appendix C)
inside `project3/report/MTH321_Project3_Method.tex`. The audit uses the Project 3 brief and the course submission/report checklist files
(these course files are not part of this upload). A tick below means the
requirement is met by the named artefact; it does not mean the remaining
report sections have been written.

## A. Method-section requirements

| # | Requirement | Where satisfied | Status |
|---|---|---|---|
| A1 | Complete IBVP: PDE, domain, coefficients, units or nondimensionalisation, initial/boundary data, compatibility, quantity of interest | Method §1.1–1.2; nondimensional period, speed, beta and time stated; periodic `u0` and travel-time period `2/sqrt(3)` | Met |
| A2 | Derive two schemes from the PDE, not just quote them | Method §2.2 upwind and §2.3 Lax–Wendroff, including Taylor expansion and centred differences | Met |
| A3 | Boundary enforcement and start-up/final-step policy | Method §2.4: periodic ring indices; both schemes are one-step, so no multistep start-up; shortened final step recomputes `nu` | Met |
| A4 | Stability/fidelity argument matched to the chosen pathway, with assumptions | Method §2.5 Fourier modal analysis, exact multipliers, `C <= 1`; assumptions are constant `a`, periodic data, one-step update; Deep/Open assumptions stated separately | Met |
| A5 | Falsification test capable of contradicting the stability claim | Method §3.3: `C = 1.01` at `N = 64` grows above 2 after 60 steps; `C = 1.05` at `N = 128`, `k = 48` grows; `C = 1` stays at one | Met |
| A6 | Separate spatial and temporal refinements, not diagonal only | Method §3.4: spatial semidiscrete generator with fixed `C = 1/64`; temporal test at fixed `N = 64`; Lax–Wendroff fixed-`h` temporal limit explained | Met |
| A7 | At least one PDE-specific fidelity diagnostic, quantified | Method §3.2: mass, periodic TV, phase, range, overshoot/undershoot, transition width, Open entropy and shock position | Met |
| A8 | Smooth and deliberately stressful tests | Method §1.1 and §3.5: smooth bump, square pulse, variable-speed compression, shock, high-frequency/square MENO challenges | Met |
| A9 | Numbers checked against a constructed oracle; oracle named | Method §3.1 and §3.5: exact shifted profile, characteristic map, fine-grid MUSCL–Godunov, independent Fourier modes | Met |
| A10 | Cost at matched accuracy, with cost measure defined and measured | Method §2.9 and §3.6: `N * N_step` and wall-clock, absolute `L2 = 0.008`, upwind `N = 1024`, LW `N = 128`, measured medians | Met |
| A11 | Report every table/figure's method, `h`, `dt`, final time, norm and reference | Method Tables 1–3 and the method text state the tiers, references, norms, grids, final times and acceptance criteria; the method section contains no results figures. Result-figure metadata remains for the full report | Met in Method; result figures pending |
| A12 | Conclusions narrow; limitations include discretisation, modelling/domain, computational | Method §4 and abstract state the method-scope limitations; the full report's Conclusion and Interpretation remain separate | Met for Method; full report pending |
| A13 | References cited where standard results are used | Method bibliography: MENO arXiv:2609.27739; LeVeque for finite-volume/Godunov; Gottlieb–Shu for SSP-RK | Met |
| A14 | Team-owned methods and trusted library interfaces identified | Method §3.7 separates the derived finite-volume updates/references from NumPy, PyTorch and Matplotlib; report-level AI/interface audit still required | Met in Method |

## B. Full-report requirements not satisfied by the Method section alone

These are required by the template and/or the checklist but are outside a
Method-only deliverable. They must be present in the final team report.

| # | Requirement | Current state | Action |
|---|---|---|---|
| B1 | Title page with team number, member names and student IDs | Method title block has Team Q and all five names/IDs; final report title page must repeat them | Carry into final report |
| B2 | Template structure: Question/model, Discretisation/analysis, Verification, Results, Interpretation/limitations, Reproducibility/AI audit, Conclusion, appendices | Method covers Question/model, Discretisation/analysis, Verification, a short scope section and appendices A–C | Merge Method into the full report; write Results, Interpretation, the team AI log and Conclusion |
| B3 | Results tables with observed orders; stability-boundary/energy evidence; quantitative fidelity comparison | Existing `project3/algorithm_section/Algorithm.tex` and `results/` contain the evidence; Method does not reproduce the result tables | Insert result tables/figures with self-contained captions |
| B4 | Interpretation and limitations connecting evidence to claims | Method states the claim boundaries but is not the Interpretation section | Write Interpretation/limitations using Method §1.3 and §3.5 |
| B5 | Reproducibility: environment, exact commands, complete team AI log | Method §3.7 gives commands; no team AI log appendix is present in the Method file | Add environment, exact output list and the full AI transparency log |
| B6 | Conclusion answering the driving question narrowly and naming the next decisive experiment | Not written | Write Conclusion |
| B7 | Appendix: individual contribution statements | Meichen Ding's ICS is Appendix C of the Method; the other four members' ICSs are separate | Compile and append all five ICSs in the full report |
| B8 | Report at least 8 pages | Method with appendices A–C is 24 pages, but it is not the full report | Final report page count after merge |
| B9 | Every report figure has a caption saying what is shown and why it matters | Method has tables, not result figures | Check captions in the full report |
| B10 | AI transparency log with two or three significant claim audits (assumptions, risk/falsifier, independent evidence, decision, limitations) | ICS contains one personal audit; no team-wide log in the Method file | Add the team log; link the personal ICS audits |

## C. Code and submission-package checks

| # | Requirement | Evidence | Status |
|---|---|---|---|
| C1 | `python code/run_all.py` regenerates every report figure; repository's driver path may differ | `project3/algorithm_section/run_all.py` exists; `project3/README.md` documents it and the validation record says a clean run reproduced eight CSVs and nine figures | Verified from record; not rerun in this audit |
| C2 | README gives environment setup plus one test and one output command | `project3/README.md`, `project3/test/README.md` give editable install, `unittest` and driver commands | Met |
| C3 | No absolute paths, caches, auxiliary files or secrets in the submitted archive | Source paths are relative; report build produced `.aux/.log/.out` next to the method | Clean build artefacts before zipping; create the code archive |
| C4 | Operators, initial data and boundary data separable and reusable | `periodic_meno` package plus `algorithm_section` drivers; boundary is periodic and data functions are separate in the codebase | Verified at design level; final archive review pending |
| C5 | Multistep start-up implemented and correct | Both reported Core schemes are one-step, so the requirement is conditional; Method §2.4 records this | Not applicable |
| C6 | Seeds fixed for random elements | MENO seeds 17, 42, 2026; data seed 3212026; Method §2.7 states them | Met in documentation |
| C7 | Figures reproducible; no stale PNGs | Validation record says nine figures regenerated and compared; audit did not delete/regenerate them | Verified from record |
| C8 | `.gitignore` excludes `.venv/`, `__pycache__/`, build artefacts | `project3/.gitignore` and `project3/advection_meno/.gitignore` exist | Met; inspect before archive |
| C9 | Code zip with README | No zip is created in `project3/` by this task | Pending |
| C10 | Slides PDF, full story, 10 min + 3 min Q&A | Not part of the Method task; `MTH321_Project3.pptx` is at workspace root, not in `project3/` | Pending for submission package |

## D. Corrections made in this audit

1. The Method's stability tolerance and falsification paragraph originally
   mixed the `C = 1.05`, `N = 128`, `k = 48`, 100-step algorithm probe with
   a 60-step threshold. It now reports both probes separately and states
   their grids, modes, step counts and amplitudes.
2. The Method's range/phase paragraph was broken into a display to remove a
   33 pt overfull line.
3. The Method now cites the MENO paper, LeVeque, and Gottlieb–Shu.
4. The personal ICS was rewritten for Meichen Ding (Team Q, verification
   lead, repository handle `Marek-17`) with repo evidence and included as
   Appendix C. An earlier draft carried an irrelevant `r = 20` reference
   from another team's review; it was removed.
5. The temporal separated-refinement grid was corrected from `N = 128` to
   the validation record's `N = 64`; the spatial test remains fixed
   `C = 1/64`.
6. Appendices A (derivations), B (verification evidence, requirement map and
   reproduction), and C (ICS) were added; Section 4 states the method-scope
   limitations. Compilation is 24 pages with no undefined references.

## E. Remaining actions before submission

1. Merge `MTH321_Project3_Method.tex` into the full report based on
   the course report template; add Results,
   Interpretation/limitations, Reproducibility, the team AI audit log,
   Conclusion and the remaining member ICS appendices.
2. Compile all five ICS files and append them; the team AI log must be
   complete, not only the personal audit in this ICS.
3. Run the submission checklist on a fresh machine: `unittest`, `run_all.py`,
   `test/validate_*.py`, `test/verify_meno.py`; then build the code zip and
   slides PDF.
4. Clean `.aux`, `.log`, `.out` and any cache files from the final archive;
   do not remove the source `.tex`/`.pdf` deliverables.
