# Project 3 method packet

This directory contains Meichen Ding's Method section and its appendices.

- [MTH321_Project3_Method.pdf](MTH321_Project3_Method.pdf) — 24-page method packet.
- [MTH321_Project3_Method.tex](MTH321_Project3_Method.tex) — LaTeX source.
- [METHOD_REQUIREMENTS_AUDIT.md](METHOD_REQUIREMENTS_AUDIT.md) — requirement-by-requirement audit.
- [MTH321_Project3_Method_compat.pdf](MTH321_Project3_Method_compat.pdf) — PDF 1.4 normalised copy for viewers that reject the pdfTeX build.
- [../ics/MeichendingICS.pdf](../ics/MeichendingICS.pdf) — standalone ICS.

Appendix C inputs `../ics/MeichendingICS_body.tex`, so keep the `ics/` directory
next to this report when compiling.

This is only the Method packet, not the complete team report. The full report
still needs Results, Interpretation and limitations, the team AI Transparency
Log, Conclusion, and the other four members' ICSs.

Compile from this directory:

```text
pdflatex -interaction=nonstopmode -halt-on-error MTH321_Project3_Method.tex
pdflatex -interaction=nonstopmode -halt-on-error MTH321_Project3_Method.tex
```
