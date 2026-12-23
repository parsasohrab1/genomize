# Cell Reports Methods manuscript

Revised files for the incomplete Cell Reports Methods submission and for the Molecular Genetics and Genomics funding check on the same title.

- [`barekat-Genomics.docx`](barekat-Genomics.docx) is the manuscript file to upload (the repository retains its original filename).
- [`MANUSCRIPT.md`](MANUSCRIPT.md) is the same text.
- [`COVER_LETTER.txt`](COVER_LETTER.txt) is for the editor-only cover letter in Editorial Manager.

What changed relative to the previous draft:

- Funding Declaration: this research received no specific grant.
- Declaration of interests, author contributions, lead contact, and data and code availability were added. Code: https://github.com/parsasohrab1/Genomize
- Venue line set to Cell Reports Methods.
- HLA-B*57:01 notation corrected.
- Claims aligned with the worker: single-sample VCF mode (not GVCF), MarkDuplicates yes, BQSR and VQSR no, reference bundle mounted rather than baked into the image, no acknowledgement gate on export.
- Benchmark statement uses the recorded simulated fixture: recall 1.00, precision 0.71, two extra calls.
- Continuous integration is described as running `research/pgx_equity` tests, not the bioinformatics worker, on every change.
- Technology-readiness wording no longer says the clinical pipeline was shown in a relevant environment. TRL 4 in `docs/validation/TRL.md` applies to the separate population-equity component.
- Summary shortened to one paragraph under 150 words.

The submitting author still has to approve the submission at https://www.editorialmanager.com/CR-METHODS/ before Cell Reports Methods can send it to the editors.
