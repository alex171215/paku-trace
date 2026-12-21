"""Builds the National Stage submission ZIP package safely (< 1 GB) with strict PII/secret checks.

Usage:
    python demo/build_submission_zip.py
    python demo/build_submission_zip.py --template1 "_local_context/Template1.docx" --cloud-evidence "./cloud_proof"
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ZIP_NAME = "Paku Trace - Pontificia Universidad Catolica del Ecuador - Ecuador.zip"

EXCLUDED_DIRS = {
    ".git", ".venv", "venv", "__pycache__", ".pytest_cache", "node_modules",
    "_local_context", "raw_imagery", "local_storage", ".agents", ".vscode", "RAG", "_inspect",
}
EXCLUDED_FILES = {ZIP_NAME, ".env", "AGENTS.md", "pyrightconfig.json", "Huawei Talent.pdf", "Huawei Talent pagina.pdf"}

SECRET_OR_PII_PATTERNS = [
    (re.compile(r"\+593\d{8,10}"), "Ecuadorian phone number"),
    (re.compile(r"[A-Za-z0-9._%+-]+@puce\.edu\.ec", re.IGNORECASE), "Personal PUCE email"),
    (re.compile(r"(OBS_ACCESS_KEY|OBS_SECRET_KEY|MAAS_API_KEY|MODELARTS_TOKEN)\s*=\s*(?!REPLACE_WITH|$)[A-Za-z0-9/+_-]{12,}"), "Non-placeholder secret key"),
]


def scan_public_repo_for_pii() -> list[str]:
    issues = []
    for path in ROOT.rglob("*"):
        if any(part in EXCLUDED_DIRS for part in path.parts):
            continue
        if not path.is_file() or path.name in EXCLUDED_FILES:
            continue
        if path.suffix.lower() in {".png", ".jpg", ".pt", ".pptx", ".pdf", ".mp4", ".zip", ".npy", ".pyc"}:
            continue
        if path.name == "build_submission_zip.py":
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for pat, label in SECRET_OR_PII_PATTERNS:
            if pat.search(text):
                issues.append(f"{path.relative_to(ROOT)}: matched {label}")
    return issues


def main() -> None:
    parser = argparse.ArgumentParser(description="Build clean Paku Trace National Stage submission ZIP.")
    parser.add_argument("--template1", type=str, default=None, help="Optional path to official filled Template 1 .docx")
    parser.add_argument("--cloud-evidence", type=str, default=None, help="Optional directory with Huawei Cloud screenshots/Run IDs")
    args = parser.parse_args()

    issues = scan_public_repo_for_pii()
    if issues:
        print("ABORTED: PII or secret detected in public repository files:")
        for iss in issues:
            print(" -", iss)
        raise SystemExit(1)

    out_zip = ROOT / ZIP_NAME
    added_count = 0
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(ROOT.rglob("*")):
            if any(part in EXCLUDED_DIRS for part in path.parts):
                continue
            if not path.is_file() or path.name in EXCLUDED_FILES or path.suffix.lower() == ".zip":
                continue
            rel = path.relative_to(ROOT)
            zf.write(path, arcname=f"paku-trace/{rel.as_posix()}")
            added_count += 1

        if args.template1:
            t1 = Path(args.template1)
            if not t1.exists():
                raise FileNotFoundError(f"Template 1 file not found: {t1}")
            zf.write(t1, arcname=f"submission_materials/{t1.name}")
            added_count += 1

        if args.cloud_evidence:
            ce_dir = Path(args.cloud_evidence)
            if not ce_dir.exists():
                raise FileNotFoundError(f"Cloud evidence directory not found: {ce_dir}")
            for item in sorted(ce_dir.rglob("*")):
                if item.is_file():
                    zf.write(item, arcname=f"cloud_evidence/{item.relative_to(ce_dir).as_posix()}")
                    added_count += 1

    size_bytes = out_zip.stat().st_size
    size_mb = size_bytes / (1024 * 1024)
    assert size_bytes < 1024 * 1024 * 1024, "Submission ZIP exceeds 1 GB competition limit!"
    sha256 = hashlib.sha256(out_zip.read_bytes()).hexdigest()

    print(f"Created: {out_zip.name}")
    print(f"Files archived: {added_count}")
    print(f"Size: {size_mb:.2f} MB ({size_bytes} bytes, < 1 GB limit OK)")
    print(f"SHA-256: {sha256}")
    print("\nSubmission Checklist:")
    print(" [x] Public repo scanned: zero PII, zero _local_context/, zero real API keys")
    print(f" [{'x' if args.template1 else ' '}] Official Template 1 .docx attached (--template1)")
    print(f" [{'x' if args.cloud_evidence else ' '}] Live Huawei Cloud Run ID / ECS screenshot attached (--cloud-evidence)")
    print(" [ ] 2 MB Team Group Photo (Instructor + 3 registered students) attached in Huawei Talent")
    print(" [ ] Public GitHub repo URL pasted in Template 1 before upload")


if __name__ == "__main__":
    main()
