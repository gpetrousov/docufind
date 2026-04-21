# KadCodes Extractor Split — Walkthrough

## What Changed

### New Files

| File | Purpose |
|------|---------|
| [kadcodes_schema.py](file:///home/george/Haystack/model_citzens/kadcodes_schema.py) | `KADCODES_RESPONSE_SCHEMA` — dedicated schema with `callCode`, `kadCodes`, `excludedKadCodes`, `kadCodeNotes` |
| [kadcodes_prompt.txt](file:///home/george/Haystack/model_citzens/kadcodes_prompt.txt) | Focused system prompt for KAD code extraction (document navigation, format rules, exclusion handling) |
| [kadcodes_extractor.py](file:///home/george/Haystack/model_citzens/kadcodes_extractor.py) | Standalone extractor — uploads PDF to Gemini, uses kadcodes-specific prompt/schema |
| [merge_outputs.py](file:///home/george/Haystack/model_citzens/merge_outputs.py) | Merges kadCodes JSON back into the main extractor output |

### Modified Files

| File | Change |
|------|--------|
| [response_schema.py](file:///home/george/Haystack/model_citzens/response_schema.py) | Removed `kadCodes` from `RESPONSE_SCHEMA` properties and `required` list |
| [system_prompt.txt](file:///home/george/Haystack/model_citzens/system_prompt.txt) | Removed kadCodes-specific instruction line |

## Usage

```bash
# 1. Main extraction (no longer includes kadCodes)
python extractor.py --input call.pdf --output main.json

# 2. KadCodes extraction (dedicated)
python kadcodes_extractor.py --input call.pdf --output kadcodes.json

# 3. Merge results
python merge_outputs.py --main main.json --kadcodes kadcodes.json --output final.json
```

## Verification

- All Python files pass `py_compile` syntax check ✅
- The `validator.py` requires no changes — it already handles `kadCodes` as an independent domain
