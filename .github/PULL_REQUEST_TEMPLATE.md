<!-- Thanks for the PR! Fill in what's relevant and delete the rest. -->

## Summary

<!-- What does this change, and why? -->

## Type of change

- [ ] Bug fix
- [ ] New feature
- [ ] Mapper support
- [ ] Documentation
- [ ] CI / tooling
- [ ] Other:

## Checklist

- [ ] `ruff check .` passes
- [ ] `ruff format --check .` passes
- [ ] `mypy nerd` passes
- [ ] `pytest tests/ -v` passes locally, with `cc65` installed (so `test_pipeline_integration.py` actually runs against the real toolchain instead of skipping)
- [ ] No copyrighted ROM data is included anywhere in this PR — test fixtures are synthetic/generated in-memory (see `tests/test_pipeline_integration.py` for the pattern)
- [ ] `docs/` and/or `README.md` updated if this changes documented behavior

## Related issues

<!-- Closes #123 -->
