## Summary

<!-- Describe what this pull request changes and why. Link related issues, e.g., Closes #123. -->

## Type of change

- [ ] Case projection / update from PRAgent
- [ ] Learning path, collection, or navigation update
- [ ] Scripts, validation, or CI workflow
- [ ] Documentation or collaboration tooling
- [ ] Evaluation or audit asset

## Public boundary & PRAgent check

- [ ] Any `cases/` or `cases/catalog.json` updates were projected from PRAgent (not hand-edited), or this PR does not modify cases
- [ ] No raw paper PDFs, arXiv source archives, standalone original figures, digitized source curves, PRAgent internal runtime/prompts, local paths, or secrets are included
- [ ] Any limited source-vs-reproduction comparison panel cites the official paper and states that visual agreement is not author-data-level equivalence (or N/A)

## Verification

- [ ] Branched from latest `origin/main` using a short-lived feature branch (`--no-track`)
- [ ] `python scripts/render_case_catalog.py --check`
- [ ] `python scripts/validate_public_cases.py`
- [ ] `python -m unittest discover -s tests -q`
- [ ] `python -m compileall -q scripts tests evaluation cases`
- [ ] `python scripts/check_repo_hygiene.py`
- [ ] `python evaluation/claim-first-100/validate.py` (if touching `evaluation/`)

## Notes for reviewers

<!-- Highlight any open questions, caveats, or reproduction boundaries reviewers should check. -->
