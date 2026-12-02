"""Compose shared expert templates with explicit mode plugins."""
import json
import re

MODES = ("all-information", "diet-only")
LANGUAGES = ("auto", "en", "zh")


def detect_prompt_language(text):
    """Use Chinese prompts when a participant profile contains Han characters."""
    return "zh" if re.search(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]", text) else "en"

def load_expert_prompts(prompt_root, manifest, mode, language="en"):
    if mode not in MODES:
        raise ValueError("Unsupported scoring mode: " + mode)
    plugin = prompt_root / "plugins" / mode
    prompts = {}
    for system, entry in manifest.items():
        values = {
            "assessment_basis": (plugin / "tasks" / (system + ".txt")).read_text(encoding="utf-8").strip(),
            "background_support": (plugin / "background" / (system + ".txt")).read_text(encoding="utf-8").strip(),
            "output_schema": json.dumps({k: (("<0-100，女性参与者填写 NA>" if language == "zh" else "<0-100 or NA for female participants>") if k in ("prostate_ca", "bph") else "<0-100>") for k in entry["output_fields"]}, ensure_ascii=False),
        }
        template = (prompt_root / entry["prompt_file"]).read_text(encoding="utf-8")
        prompts[system] = re.sub(r"\{(assessment_basis|background_support|output_schema)\}",
                                 lambda match: values[match.group(1)], template)
    return prompts
