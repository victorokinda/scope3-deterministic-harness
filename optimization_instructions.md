Optimize the KIE skill files in src/skills/ against the PCFBench Task 7 EPD corpus at `/home/vick/.local/share/scope3-harness/pcfbench`:
1. Run `uv run scope3-harness pcfbench evaluate --dir /home/vick/.local/share/scope3-harness/pcfbench --split cv --provider openai-compatible --model gemini-3.8-flash --model-version gemini-3.8-flash` to measure baseline per-fold and average 5-fold CV pass rate.
2. Inspect per-family failure diagnostics (wrong indicator, wrong module, unit mismatch, or missing bridge). NEVER inspect or evaluate on the 40 locked test EPDs during iteration, and NEVER pass `expected_output` to the model.
3. Make small, targeted edits to the relevant family skill file in `src/skills/` (archiving the previous version to `src/skills/archive/`).
4. Re-run 5-fold CV evaluation. Keep the edit only if average CV pass rate improves; otherwise roll back from `src/skills/archive/`.
5. Only after CV optimization converges, run `--split test` once to report unbiased locked-test accuracy.
