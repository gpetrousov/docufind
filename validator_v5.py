
#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from openpyxl import load_workbook
from openpyxl.styles import PatternFill

YES_VALUES = {"Y", "YES", "TRUE", "1"}
HIGH = "HIGH"
MEDIUM = "MEDIUM"
LOW = "LOW"

GREEN_FILL = PatternFill(fill_type="solid", fgColor="E2F0D9")
YELLOW_FILL = PatternFill(fill_type="solid", fgColor="FFF2CC")
RED_FILL = PatternFill(fill_type="solid", fgColor="FDE9E7")

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NUMERIC_CODE_RE = re.compile(r"^\d+(?:\.\d+)+$")


@dataclass
class Rule:
    field_path: str
    field_type: str
    required: bool
    domain: Optional[str]
    severity: str
    allow_blank: bool
    note: str = ""


@dataclass
class AllowedDomain:
    exact: set[str]
    norm_text: set[str]
    norm_code: set[str]
    labels: set[str]
    entries: List[Tuple[str, str]]


@dataclass
class ValidationIssue:
    field_path: str
    original_value: Any
    checked_value: Any
    rule_type: str
    domain: Optional[str]
    severity: str
    required: bool
    is_valid: bool
    error_type: str
    penalty: float
    status_note: str
    self_correction_applied: bool = False
    correction_method: str = ""
    review_required: bool = False


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", text)
        if unicodedata.category(ch) != "Mn"
    )


def norm_text(value: Any) -> str:
    text = normalize_text(value)
    if not text:
        return ""
    text = strip_accents(text).upper()
    text = text.replace("–", "-").replace("—", "-")
    replacements = {
        "Ι.Κ.Ε.": "ΙΚΕ",
        "Ι.Κ.Ε": "ΙΚΕ",
        "Α.Ε.": "ΑΕ",
        "Α.Ε": "ΑΕ",
        "Ε.Π.Ε.": "ΕΠΕ",
        "Ε.Π.Ε": "ΕΠΕ",
        "Ο.Ε.": "ΟΕ",
        "Ο.Ε": "ΟΕ",
        "Ε.Ε.": "ΕΕ",
        "Ε.Ε": "ΕΕ",
        "Μ.Α.Ε.": "ΜΑΕ",
        "Μ.Α.Ε": "ΜΑΕ",
        "Μ.Ε.Π.Ε.": "ΜΕΠΕ",
        "Μ.Ε.Π.Ε": "ΜΕΠΕ",
        "Μ.Ι.Κ.Ε.": "ΜΙΚΕ",
        "Μ.Ι.Κ.Ε": "ΜΙΚΕ",
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    text = re.sub(r"[(){}\[\],;:/\\]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def norm_code(value: Any) -> str:
    text = normalize_text(value)
    if not text:
        return ""
    text = text.replace(",", ".").replace(" ", "")
    if re.match(r"^\d+$", text):
        return str(int(text))
    if NUMERIC_CODE_RE.match(text):
        parts = text.split(".")
        out = []
        for p in parts:
            if p.isdigit():
                out.append(str(int(p)))
            else:
                out.append(p)
        return ".".join(out)
    return norm_text(text).replace(" ", "")


def is_yes(value: Any) -> bool:
    return normalize_text(value).upper() in YES_VALUES


def is_blank(value: Any) -> bool:
    return normalize_text(value) == ""


def is_valid_iso_date(value: Any) -> bool:
    text = normalize_text(value)
    if not ISO_DATE_RE.match(text):
        return False
    try:
        datetime.strptime(text, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def is_number(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return not (isinstance(value, float) and math.isnan(value))
    text = normalize_text(value)
    if text == "":
        return False
    text = text.replace(",", ".")
    try:
        float(text)
        return True
    except ValueError:
        return False


def flatten_json(data: Any, prefix: str = "") -> Dict[str, Any]:
    flat: Dict[str, Any] = {}
    if isinstance(data, dict):
        for k, v in data.items():
            p = f"{prefix}.{k}" if prefix else k
            flat.update(flatten_json(v, p))
    elif isinstance(data, list):
        if not data and prefix:
            flat[prefix] = []
        for i, item in enumerate(data, start=1):
            p = f"{prefix}[{i}]"
            if isinstance(item, (dict, list)):
                flat.update(flatten_json(item, p))
            else:
                flat[p] = item
    else:
        if prefix:
            flat[prefix] = data
    return flat


def get_nested_value(data: Any, path: str) -> Any:
    cur = data
    for token in re.split(r"\.(?![^\[]*\])", path):
        m = re.match(r"^([^\[]+)(.*)$", token)
        if not m:
            return None
        key = m.group(1)
        rest = m.group(2)
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
        for idx in re.findall(r"\[(\d+)\]", rest):
            if not isinstance(cur, list):
                return None
            i = int(idx) - 1
            if i < 0 or i >= len(cur):
                return None
            cur = cur[i]
    return cur


def base_rule_key(path: str) -> str:
    return re.sub(r"\[\d+\]", "[*]", path)


def base_value_key(path: str) -> str:
    return re.sub(r"\[\d+\]", "", path)


def expand_rules(flattened: Dict[str, Any], rules: List[Rule]) -> List[Tuple[str, Rule]]:
    rule_map = {base_rule_key(r.field_path): r for r in rules}
    pairs: Dict[str, Rule] = {}

    # validate every present flattened path that matches a rule template
    for field_path in flattened.keys():
        b = base_rule_key(field_path)
        if b in rule_map:
            pairs[field_path] = rule_map[b]

    # also include required fields missing entirely
    for rule in rules:
        if not rule.required:
            continue
        b = base_rule_key(rule.field_path)
        present = any(base_rule_key(k) == b for k in flattened.keys())
        if not present:
            pairs[rule.field_path] = rule

    return sorted(pairs.items(), key=lambda x: x[0])


def canonical_domain(domain: Optional[str]) -> Optional[str]:
    if not domain:
        return domain
    aliases = {
        "investmentAmount.companySize": "companySizeCodes",
        "supportRate.companySize": "companySizeCodes",
        "investmentAmount.regionCodeEntity": "regionCodes",
        "supportRate.regionCodeEntity": "regionCodes",
        "expenseClassCode": "expenseClassCode",
        "expenseId": "expenseId",
        "legalFormCodes": "legalFormCodes",
        "companySizeCodes": "companySizeCodes",
        "regionCodes": "regionCodes",
        "kadCodes": "kadCodes",
        "lawCode": "lawCode",
        "fundingSourceCode": "fundingSourceCode",
        "subsidyTypeCodes": "subsidyTypeCodes",
    }
    return aliases.get(domain, domain)


def workbook_to_domains(workbook_path: str) -> Dict[str, AllowedDomain]:
    wb = load_workbook(workbook_path, data_only=True)
    allowed: Dict[str, AllowedDomain] = {}

    def ensure(domain: str) -> AllowedDomain:
        if domain not in allowed:
            allowed[domain] = AllowedDomain(set(), set(), set(), set(), [])
        return allowed[domain]

    # mapping sheets with domain/code/label
    for sheet_name in ["legal_forms_mapping", "company_size_mapping", "regionCodes_mapping"]:
        if sheet_name not in wb.sheetnames:
            continue
        ws = wb[sheet_name]
        headers = [normalize_text(c.value) for c in ws[1]]
        idx = {h: i for i, h in enumerate(headers)}
        for row in ws.iter_rows(min_row=2, values_only=True):
            if all(v is None for v in row):
                continue
            domain = normalize_text(row[idx.get("domain", -1)])
            code = normalize_text(row[idx.get("code", -1)])
            label = normalize_text(row[idx.get("label", -1)])
            active = row[idx.get("active", -1)] if "active" in idx else 1
            if not domain or not is_yes(active):
                continue
            dom = ensure(domain)
            for val in [code, label]:
                if val:
                    dom.exact.add(val)
                    dom.norm_text.add(norm_text(val))
                    dom.norm_code.add(norm_code(val))
            if label:
                dom.labels.add(norm_text(label))
            dom.entries.append((code, label))

    # expense ids and derived expense class codes
    if "expense_id_mapping" in wb.sheetnames:
        ws = wb["expense_id_mapping"]
        headers = [normalize_text(c.value) for c in ws[1]]
        idx = {h: i for i, h in enumerate(headers)}
        exp_dom = ensure("expenseId")
        cls_dom = ensure("expenseClassCode")
        for row in ws.iter_rows(min_row=2, values_only=True):
            if all(v is None for v in row):
                continue
            active = row[idx.get("active", -1)] if "active" in idx else 1
            if not is_yes(active):
                continue
            code = normalize_text(row[idx.get("code", -1)])
            label = normalize_text(row[idx.get("label", -1)])
            cls = normalize_text(row[idx.get("expenseClassCode", -1)])
            if code:
                exp_dom.exact.add(code)
                exp_dom.norm_text.add(norm_text(code))
                exp_dom.norm_code.add(norm_code(code))
                if label:
                    exp_dom.norm_text.add(norm_text(label))
                exp_dom.entries.append((code, label))
            if cls:
                cls_dom.exact.add(cls)
                cls_dom.norm_text.add(norm_text(cls))
                cls_dom.norm_code.add(norm_code(cls))
                cls_dom.entries.append((cls, cls))

    # KAD
    if "kad_mapping" in wb.sheetnames:
        ws = wb["kad_mapping"]
        headers = [normalize_text(c.value) for c in ws[1]]
        idx = {h: i for i, h in enumerate(headers)}
        dom = ensure("kadCodes")
        code_col = "KAD" if "KAD" in idx else headers[0]
        label_col = "Description" if "Description" in idx else None
        for row in ws.iter_rows(min_row=2, values_only=True):
            code = normalize_text(row[idx.get(code_col)])
            label = normalize_text(row[idx.get(label_col)]) if label_col else ""
            if not code:
                continue
            dom.exact.add(code)
            dom.norm_text.add(norm_text(code))
            dom.norm_code.add(norm_code(code))
            if label:
                dom.norm_text.add(norm_text(label))
            dom.entries.append((code, label))

    # built-in domains not present in mapping sheets
    builtins = {
        "fundingSourceCode": ["ΕΤΠΑ", "ΕΚΤ", "ΕΚΤ+", "ΤΑΜΕΙΟ ΣΥΝΟΧΗΣ", "ΕΓΤΑΑ", "EMFAF", "ΕΣΠΑ", "ESPA"],
        "subsidyTypeCodes": ["ΕΠΙΧΟΡΗΓΗΣΗ", "DE MINIMIS", "DEMINIMIS", "ΑΜΕΣΗ ΕΠΙΧΟΡΗΓΗΣΗ"],
        "lawCode": ["ΚΑΝΟΝΙΣΜΟΣ ΕΕ 651/2014", "651/2014", "ΓΑΚ", "ΚΑΝΟΝΙΣΜΟΣ ΕΕ 2023/2831", "2023/2831", "DE MINIMIS", "DEMINIMIS"],
    }
    for domain, values in builtins.items():
        dom = ensure(domain)
        for val in values:
            dom.exact.add(val)
            dom.norm_text.add(norm_text(val))
            dom.norm_code.add(norm_code(val))
            dom.entries.append((val, val))

    return allowed


def load_thresholds(workbook_path: str) -> Dict[str, Any]:
    wb = load_workbook(workbook_path, data_only=True)
    thresholds: Dict[str, Any] = {
        "auto_display_min_score": 90,
        "human_review_below_score": 85,
        "critical_field_override": "YES",
        "penalty_missing_required_high": 20,
        "penalty_missing_required_medium": 12,
        "penalty_invalid_enum_high": 15,
        "penalty_invalid_enum_medium": 9,
        "penalty_invalid_type_high": 10,
        "penalty_invalid_type_medium": 6,
        "penalty_self_correction_applied": -5,
    }
    if "Thresholds" not in wb.sheetnames:
        return thresholds
    ws = wb["Thresholds"]
    headers = [normalize_text(c.value) for c in ws[1]]
    idx = {h: i for i, h in enumerate(headers)}
    for row in ws.iter_rows(min_row=2, values_only=True):
        parameter = normalize_text(row[idx.get("parameter", -1)])
        value = row[idx.get("value", -1)]
        if parameter:
            thresholds[parameter] = value
    return thresholds


def load_rules(workbook_path: str) -> List[Rule]:
    wb = load_workbook(workbook_path, data_only=True)
    ws = wb["Field_Rules"]
    headers = [normalize_text(c.value) for c in ws[1]]
    idx = {h: i for i, h in enumerate(headers)}
    rules: List[Rule] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if all(v is None for v in row):
            continue
        rules.append(
            Rule(
                field_path=normalize_text(row[idx["field_path"]]),
                field_type=normalize_text(row[idx["field_type"]]).lower(),
                required=is_yes(row[idx["required"]]),
                domain=canonical_domain(row[idx["domain"]]) if idx.get("domain") is not None else None,
                severity=normalize_text(row[idx["severity"]]).upper() or MEDIUM,
                allow_blank=is_yes(row[idx["allow_blank"]]),
                note=normalize_text(row[idx["note"]]) if idx.get("note") is not None else "",
            )
        )
    return rules


def load_correction_memory(workbook_path: str) -> Dict[Tuple[str, str], str]:
    wb = load_workbook(workbook_path, data_only=True)
    if "Correction_Memory" not in wb.sheetnames:
        return {}
    ws = wb["Correction_Memory"]
    headers = [normalize_text(c.value) for c in ws[1]]
    idx = {h: i for i, h in enumerate(headers)}
    corr = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        if all(v is None for v in row):
            continue
        approved = row[idx.get("approved", -1)] if "approved" in idx else "Y"
        if not is_yes(approved):
            continue
        field_path = normalize_text(row[idx.get("field_path", -1)])
        wrong = normalize_text(row[idx.get("wrong_value", -1)])
        corrected = row[idx.get("corrected_value", -1)]
        if field_path and wrong and corrected is not None:
            corr[(base_rule_key(field_path), norm_text(wrong))] = corrected
    return corr


def built_in_plausible(domain: Optional[str], value: Any) -> bool:
    val_text = normalize_text(value)
    nt = norm_text(value)
    nc = norm_code(value)
    domain = canonical_domain(domain)

    if domain == "companySizeCodes":
        return nt in {
            "ΠΟΛΥ ΜΙΚΡΗ", "ΠΟΛΥΜΙΚΡΗ", "ΜΙΚΡΗ", "ΜΕΣΑΙΑ", "ΜΕΓΑΛΗ",
            "MICRO", "SMALL", "MEDIUM", "LARGE",
        }
    if domain == "regionCodes":
        return bool(nt) and any(ch.isalpha() for ch in nt)
    if domain == "legalFormCodes":
        hints = [
            "ΑΝΩΝΥΜΗ", "ΕΤΑΙΡΕΙΑ", "ΙΚΕ", "ΕΠΕ", "ΟΜΟΡΡΥΘΜ", "ΕΤΕΡΟΡΡΥΘΜ",
            "ΑΤΟΜΙΚ", "ΣΥΝΕΤΑΙΡΙΣ", "ΚΟΙΝΩΝΙΚ", "ΑΣΤΙΚ", "ΚΟΙΝΟΠΡΑΞ",
        ]
        return any(h in nt for h in hints)
    if domain == "expenseId":
        return bool(re.match(r"^\d{1,2}\.\d{1,2}(?:\.\d+)?$", nc))
    if domain == "expenseClassCode":
        return bool(re.match(r"^\d{1,2}$", nc))
    if domain == "kadCodes":
        return bool(re.match(r"^\d{1,2}(?:\.\d{1,2}){1,3}$", nc))
    if domain == "fundingSourceCode":
        return nt in {"ΕΤΠΑ", "ΕΚΤ", "ΕΚΤ+", "ΤΑΜΕΙΟ ΣΥΝΟΧΗΣ", "ΕΓΤΑΑ", "EMFAF", "ΕΣΠΑ", "ESPA"}
    if domain == "subsidyTypeCodes":
        return any(x in nt for x in ["ΕΠΙΧΟΡΗΓ", "DE MINIMIS", "DEMINIMIS", "ΕΝΙΣΧΥ"])
    if domain == "lawCode":
        return bool(nt)
    return False


def validate_type(rule: Rule, value: Any) -> Tuple[bool, str]:
    if value is None or value == "":
        return (not rule.required) or rule.allow_blank, "missing_required" if rule.required and not rule.allow_blank else ""
    ft = rule.field_type
    if ft in {"string", "enum"}:
        return True, ""
    if ft == "date_iso":
        return (is_valid_iso_date(value), "invalid_type" if not is_valid_iso_date(value) else "")
    if ft == "number_or_blank":
        return (is_number(value), "invalid_type" if not is_number(value) else "")
    return True, ""


STRICT_MAPPING_DOMAINS = {
    "expenseId",
    "expenseClassCode",
    "companySizeCodes",
    "fundingSourceCode",
    "subsidyTypeCodes",
}

SOFT_FALLBACK_DOMAINS = {
    "legalFormCodes",
    "regionCodes",
    "kadCodes",
    "lawCode",
}


def validate_domain(rule: Rule, value: Any, domains: Dict[str, AllowedDomain]) -> Tuple[bool, str, str]:
    if value is None or value == "":
        return True, "", "blank_allowed"
    domain_name = canonical_domain(rule.domain)
    if not domain_name:
        return True, "", "no_domain"

    dom = domains.get(domain_name)
    nt = norm_text(value)
    nc = norm_code(value)
    raw = normalize_text(value)

    # Strict controlled vocabularies must be present in the workbook and must match it.
    # No plausibility fallback here, otherwise missing workbook coverage goes unnoticed.
    if domain_name in STRICT_MAPPING_DOMAINS:
        if dom and dom.entries:
            if raw in dom.exact or nt in dom.norm_text or nc in dom.norm_code:
                return True, "", "domain_exact_or_normalized_match"
            return False, "invalid_enum", "not_in_allowed_domain"
        return False, "invalid_enum", "domain_mapping_missing_or_value_not_allowed"

    # For softer text-like domains we prefer workbook membership when it matches, but we
    # allow a plausibility fallback because those mappings are often incomplete.
    if dom and dom.entries:
        if raw in dom.exact or nt in dom.norm_text or nc in dom.norm_code:
            return True, "", "domain_exact_or_normalized_match"
        if domain_name in SOFT_FALLBACK_DOMAINS and built_in_plausible(domain_name, value):
            return True, "", "plausibility_match"
        return False, "invalid_enum", "not_in_allowed_domain"

    if domain_name in SOFT_FALLBACK_DOMAINS and built_in_plausible(domain_name, value):
        return True, "", "plausibility_match"

    return False, "invalid_enum", "not_in_allowed_domain"


def apply_field_specific_checks(field_path: str, rule: Rule, value: Any, payload: Dict[str, Any]) -> Tuple[bool, str]:
    if value in (None, ""):
        return True, ""

    if field_path.endswith(".expenseClassCode"):
        parent = field_path.rsplit(".", 1)[0]
        expense_id = get_nested_value(payload, parent + ".expenseId")
        if expense_id not in (None, ""):
            if norm_code(expense_id).split(".")[0] != norm_code(value):
                return False, "expense_class_mismatch"

    if field_path.endswith(".lawCode"):
        if not built_in_plausible("lawCode", value):
            # let mapping decide normally; do not add extra failure
            return True, ""

    return True, ""


def penalty_for(thresholds: Dict[str, Any], error_type: str, severity: str) -> float:
    sev = (severity or MEDIUM).upper()
    if error_type == "missing_required":
        key = "penalty_missing_required_high" if sev == HIGH else "penalty_missing_required_medium"
        return float(thresholds.get(key, 20 if sev == HIGH else 12))
    if error_type in {"invalid_enum", "expense_class_mismatch"}:
        key = "penalty_invalid_enum_high" if sev == HIGH else "penalty_invalid_enum_medium"
        return float(thresholds.get(key, 15 if sev == HIGH else 9))
    if error_type == "invalid_type":
        key = "penalty_invalid_type_high" if sev == HIGH else "penalty_invalid_type_medium"
        return float(thresholds.get(key, 10 if sev == HIGH else 6))
    return 0.0


def score_and_decide(issues: List[ValidationIssue], thresholds: Dict[str, Any], payload: Dict[str, Any]) -> Tuple[float, str, List[str]]:
    score = 100.0 + sum(-issue.penalty for issue in issues)
    score = max(0.0, min(100.0, score))

    hard_fail_reasons = []
    if payload.get("minFundingAmount") in (None, "") and payload.get("maxFundingAmount") in (None, ""):
        hard_fail_reasons.append("Both funding bounds are missing.")
    if isinstance(payload.get("expenses"), list) and len(payload.get("expenses")) == 0:
        hard_fail_reasons.append("Expenses list is empty.")
    if isinstance(payload.get("supportRates"), list) and len(payload.get("supportRates")) == 0:
        hard_fail_reasons.append("Support rates list is empty.")

    critical_invalid = any((not i.is_valid) and i.severity == HIGH for i in issues)
    auto_min = float(thresholds.get("auto_display_min_score", 90))
    review_below = float(thresholds.get("human_review_below_score", 85))
    critical_override = is_yes(thresholds.get("critical_field_override", "YES"))

    if hard_fail_reasons:
        decision = "HITL"
    elif score < review_below:
        decision = "HITL"
    elif critical_invalid and critical_override:
        decision = "REVIEW_RECOMMENDED"
    elif score >= auto_min:
        decision = "AUTO_DISPLAY"
    else:
        decision = "REVIEW_RECOMMENDED"

    return round(score, 2), decision, hard_fail_reasons


def make_retry_note(issues: List[ValidationIssue], hard_fail_reasons: List[str]) -> str:
    lines = []
    if hard_fail_reasons:
        lines.append("Blocking issues:")
        for reason in hard_fail_reasons:
            lines.append(f"- {reason}")
    bad = [i for i in issues if not i.is_valid][:10]
    if bad:
        if lines:
            lines.append("")
        lines.append("Re-check these fields:")
        for i in bad:
            lines.append(f"- {i.field_path}: {i.status_note}")
    return "\n".join(lines).strip()


def validate_payload(payload: Dict[str, Any], workbook_path: str, doc_id: str = "AUTO") -> Dict[str, Any]:
    thresholds = load_thresholds(workbook_path)
    rules = load_rules(workbook_path)
    domains = workbook_to_domains(workbook_path)
    correction_memory = load_correction_memory(workbook_path)

    flattened = flatten_json(payload)
    issues: List[ValidationIssue] = []
    self_correction_rows: List[Dict[str, Any]] = []

    for field_path, rule in expand_rules(flattened, rules):
        raw_value = get_nested_value(payload, field_path)
        if raw_value is None and field_path in flattened:
            raw_value = flattened[field_path]
        checked_value = raw_value
        applied = False
        correction_method = ""

        mem_key = (base_rule_key(field_path), norm_text(raw_value))
        if raw_value not in (None, "") and mem_key in correction_memory:
            checked_value = correction_memory[mem_key]
            applied = True
            correction_method = "correction_memory"

        ok_type, type_err = validate_type(rule, checked_value)
        is_valid = ok_type
        err = type_err
        note = ""

        if ok_type and checked_value not in (None, "") and rule.domain and rule.field_type in {"string", "enum"}:
            dom_ok, dom_err, dom_note = validate_domain(rule, checked_value, domains)
            is_valid = dom_ok
            err = dom_err
            note = dom_note

        if is_valid:
            struct_ok, struct_err = apply_field_specific_checks(field_path, rule, checked_value, payload)
            if not struct_ok:
                is_valid = False
                err = struct_err
                note = struct_err

        penalty = penalty_for(thresholds, err, rule.severity) if not is_valid else 0.0
        if applied and is_valid:
            penalty += float(thresholds.get("penalty_self_correction_applied", -5))

        if is_valid and applied:
            status_note = "Valid after approved correction memory."
        elif is_valid and note == "plausibility_match":
            status_note = "Valid by format/plausibility fallback; mapping sheet appears incomplete."
        elif is_valid:
            status_note = "Valid."
        elif err == "missing_required":
            status_note = "Required field is missing."
        elif err == "invalid_type":
            status_note = f"Value has wrong format for {rule.field_type}."
        elif err == "invalid_enum":
            status_note = "Value not found in allowed mapping/domain."
            if note == "domain_mapping_missing_or_value_not_allowed":
                status_note = "Controlled value missing from workbook mapping or not allowed by mapping."
        elif err == "expense_class_mismatch":
            status_note = "expenseClassCode does not match the prefix of expenseId."
        else:
            status_note = "Needs review."

        issues.append(
            ValidationIssue(
                field_path=field_path,
                original_value=raw_value,
                checked_value=checked_value,
                rule_type=rule.field_type,
                domain=rule.domain,
                severity=rule.severity,
                required=rule.required,
                is_valid=is_valid,
                error_type=err if not is_valid else "",
                penalty=penalty,
                status_note=status_note,
                self_correction_applied=applied,
                correction_method=correction_method,
                review_required=not is_valid,
            )
        )

        self_correction_rows.append({
            "doc_id": doc_id,
            "field_path": field_path,
            "raw_value": normalize_text(raw_value),
            "rule_type": rule.field_type,
            "domain": rule.domain,
            "prior_fix": correction_memory.get(mem_key, ""),
            "suggested_value": normalize_text(checked_value),
            "correction_method": correction_method or "none",
            "self_corrected_value": normalize_text(checked_value),
            "self_correction_applied": "Y" if applied else "N",
            "evidence_value": "",
        })

    score, decision, hard_fail_reasons = score_and_decide(issues, thresholds, payload)

    return {
        "doc_id": doc_id,
        "score": score,
        "decision": decision,
        "hard_fail_reasons": hard_fail_reasons,
        "retry_note": make_retry_note(issues, hard_fail_reasons),
        "issues": [asdict(i) for i in issues],
        "self_correction_rows": self_correction_rows,
        "summary": {
            "total_checked": len(issues),
            "invalid_count": sum(1 for i in issues if not i.is_valid),
            "corrected_count": sum(1 for i in issues if i.self_correction_applied),
            "hard_fail_count": len(hard_fail_reasons),
        },
    }


def write_review_sheets(output_workbook: str, report: Dict[str, Any]) -> None:
    wb = load_workbook(output_workbook)
    for name in ["Self_Correction", "Validation_Detail", "Human_Review"]:
        if name not in wb.sheetnames:
            wb.create_sheet(name)

    # Self_Correction
    ws = wb["Self_Correction"]
    ws.delete_rows(2, ws.max_row)
    sc_headers = ["doc_id", "field_path", "raw_value", "rule_type", "domain", "prior_fix", "suggested_value", "correction_method", "self_corrected_value", "self_correction_applied", "evidence_value"]
    for i, h in enumerate(sc_headers, start=1):
        ws.cell(1, i).value = h
    for r, row in enumerate(report["self_correction_rows"], start=2):
        for c, h in enumerate(sc_headers, start=1):
            ws.cell(r, c).value = row.get(h)

    # Validation_Detail
    ws = wb["Validation_Detail"]
    ws.delete_rows(2, ws.max_row)
    vd_headers = ["doc_id", "field_path", "original_value", "checked_value", "evidence_value", "rule_type", "domain", "severity", "required", "requires_evidence", "is_valid", "error_type", "penalty", "status_note"]
    for i, h in enumerate(vd_headers, start=1):
        ws.cell(1, i).value = h
    for r, issue in enumerate(report["issues"], start=2):
        row = {
            "doc_id": report["doc_id"],
            "field_path": issue["field_path"],
            "original_value": normalize_text(issue["original_value"]),
            "checked_value": normalize_text(issue["checked_value"]),
            "evidence_value": "",
            "rule_type": issue["rule_type"],
            "domain": issue["domain"],
            "severity": issue["severity"],
            "required": "Y" if issue["required"] else "N",
            "requires_evidence": "N",
            "is_valid": "Y" if issue["is_valid"] else "N",
            "error_type": issue["error_type"],
            "penalty": issue["penalty"],
            "status_note": issue["status_note"],
        }
        for c, h in enumerate(vd_headers, start=1):
            cell = ws.cell(r, c)
            cell.value = row.get(h)
        fill = GREEN_FILL if issue["is_valid"] else (YELLOW_FILL if issue["severity"] == MEDIUM else RED_FILL)
        for c in range(1, len(vd_headers) + 1):
            ws.cell(r, c).fill = fill

    # Human_Review
    ws = wb["Human_Review"]
    ws.delete_rows(2, ws.max_row)
    hr_headers = ["doc_id", "field_path", "checked_value", "evidence_value", "review_required", "reviewer_final_value", "reviewer_comment", "approved_to_memory"]
    for i, h in enumerate(hr_headers, start=1):
        ws.cell(1, i).value = h
    review_rows = [i for i in report["issues"] if not i["is_valid"]]
    for r, issue in enumerate(review_rows, start=2):
        row = {
            "doc_id": report["doc_id"],
            "field_path": issue["field_path"],
            "checked_value": normalize_text(issue["checked_value"]),
            "evidence_value": "",
            "review_required": "Y",
            "reviewer_final_value": "",
            "reviewer_comment": issue["status_note"],
            "approved_to_memory": "",
        }
        for c, h in enumerate(hr_headers, start=1):
            ws.cell(r, c).value = row.get(h)

    wb.save(output_workbook)


def validate_json_file(input_json: str, workbook_path: str, output_workbook: Optional[str] = None, output_report_json: Optional[str] = None, doc_id: str = "AUTO") -> Dict[str, Any]:
    payload = json.loads(Path(input_json).read_text(encoding="utf-8"))
    report = validate_payload(payload, workbook_path, doc_id=doc_id)

    if output_report_json:
        Path(output_report_json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if output_workbook:
        out = Path(output_workbook)
        if Path(workbook_path).resolve() != out.resolve():
            out.write_bytes(Path(workbook_path).read_bytes())
        write_review_sheets(str(out), report)

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate extractor JSON against ESPA workbook mappings and format rules.")
    parser.add_argument("--input-json", required=True)
    parser.add_argument("--workbook", required=True)
    parser.add_argument("--output-workbook")
    parser.add_argument("--output-report-json")
    parser.add_argument("--doc-id", default="AUTO")
    args = parser.parse_args()

    report = validate_json_file(
        input_json=args.input_json,
        workbook_path=args.workbook,
        output_workbook=args.output_workbook,
        output_report_json=args.output_report_json,
        doc_id=args.doc_id,
    )
    print(f'{report["decision"]} | {report["score"]}')


if __name__ == "__main__":
    main()
