"""Run isolated audit tools without replacing installed application dependencies."""
import importlib.metadata
import os
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
mode = sys.argv[1]
if mode == "inventory":
    entries = sorted(
        f"{d.metadata['Name']}=={d.version}"
        for d in importlib.metadata.distributions()
        if d.metadata["Name"].lower() != "trip-planner-backend"
    )
    (ROOT / "installed-python-requirements.txt").write_text("\n".join(entries) + "\n")
    print(f"Captured {len(entries)} installed distributions")
else:
    # Append so the application keeps resolving its original dependency versions.
    sys.path.append(str(ROOT / ".tools"))
    if mode == "vulnerabilities":
        sys.argv = ["pip-audit", "-r", str(ROOT / "installed-python-requirements.txt"), "--no-deps", "--disable-pip", "--progress-spinner", "off", "-f", "json", "-o", str(ROOT / "python-vulnerabilities.json")]
        runpy.run_module("pip_audit", run_name="__main__")
    elif mode == "coverage":
        import coverage
        import pytest
        os.chdir(ROOT.parent / "backend")
        sys.path.insert(0, str(Path.cwd()))
        cov = coverage.Coverage(source=["app"], branch=True, data_file=str(ROOT / ".coverage"))
        cov.start()
        result = pytest.main(["-q", "-p", "no:cacheprovider"])
        cov.stop()
        cov.save()
        with (ROOT / "coverage.txt").open("w") as output:
            cov.report(file=output, show_missing=True)
        cov.json_report(outfile=str(ROOT / "coverage.json"))
        raise SystemExit(result)
