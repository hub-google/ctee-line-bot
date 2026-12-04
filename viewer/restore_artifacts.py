"""Restore unexpired issue artifacts into the Pages staging directory; never write Git."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath
from zoneinfo import ZoneInfo

PUBLIC = Path(sys.argv[1]).resolve()
ARCHIVE = PUBLIC / "archive"
REPO = os.environ["GITHUB_REPOSITORY"]
TODAY = dt.datetime.now(ZoneInfo("Asia/Taipei")).date()
CUTOFF = TODAY - dt.timedelta(days=29)
TARGET = os.environ.get("CTEE_TARGET_DATE", "")
ISSUE_NAME = re.compile(r"ctee-issue-(\d{4}-\d{2}-\d{2})\Z")
SEED_NAME = "ctee-archive-seed"
LIMIT = 900 * 1024 * 1024

def in_window(name: str) -> bool:
    try:
        date = dt.date.fromisoformat(name)
        return date.isoformat() == name and CUTOFF <= date <= TODAY
    except ValueError:
        return False

def gh_json(*args):
    for attempt in range(3):
        try:
            return json.loads(subprocess.check_output(["gh", "api", *args], timeout=90))
        except (subprocess.SubprocessError, ValueError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)

def fetch_artifact(artifact, output: Path):
    artifact_id = int(artifact["id"])
    for attempt in range(3):
        try:
            with output.open("wb") as stream:
                subprocess.run(["gh", "api", f"repos/{REPO}/actions/artifacts/{artifact_id}/zip"],
                               stdout=stream, check=True, timeout=300)
            with zipfile.ZipFile(output) as archive:
                for name in archive.namelist():
                    p = PurePosixPath(name)
                    if p.is_absolute() or ".." in p.parts or "\\" in name:
                        raise ValueError(f"Unsafe archive member: {name}")
            return
        except (subprocess.SubprocessError, OSError, zipfile.BadZipFile):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)

def restore(artifact, seed=False):
    with tempfile.TemporaryDirectory(prefix="ctee-artifact-") as temp:
        root = Path(temp)
        download = root / "download.zip"
        unpacked = root / "unpacked"
        fetch_artifact(artifact, download)
        with zipfile.ZipFile(download) as bundle:
            bundle.extractall(unpacked)
        if seed:
            for day in sorted(unpacked.iterdir()):
                if day.is_dir() and in_window(day.name) and not (ARCHIVE / day.name).exists():
                    if not (day / "data.json").is_file():
                        raise RuntimeError(f"Missing archived manifest: {day.name}")
                    shutil.move(str(day), str(ARCHIVE / day.name))
        else:
            date = ISSUE_NAME.fullmatch(artifact["name"]).group(1)
            if not (unpacked / "data.json").is_file():
                raise RuntimeError(f"Missing issue manifest: {date}")
            shutil.move(str(unpacked), str(ARCHIVE / date))
        print(f"[歷史剪報] 已還原 {artifact['name']}（Artifact {artifact['id']}）", flush=True)

def main():
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    for path in ARCHIVE.iterdir():
        if path.is_dir() and not in_window(path.name):
            shutil.rmtree(path)
    pages = gh_json("--paginate", "--slurp", f"repos/{REPO}/actions/artifacts?per_page=100")
    artifacts = [a for p in pages for a in p["artifacts"] if not a["expired"]]
    artifacts.sort(key=lambda a: (a["created_at"], int(a["id"])), reverse=True)
    issues = {}
    seed = None
    for artifact in artifacts:
        name = artifact["name"]
        match = ISSUE_NAME.fullmatch(name)
        if match and in_window(match.group(1)):
            issues.setdefault(match.group(1), artifact)
        elif name == SEED_NAME and seed is None:
            seed = artifact
    # Freshly captured files take precedence over previous artifacts of the same date.
    for date, artifact in issues.items():
        if not (ARCHIVE / date).exists():
            restore(artifact)
    # The migration artifact only fills dates not superseded by independent daily artifacts.
    if seed:
        restore(seed, seed=True)
    dates = sorted(p.name for p in ARCHIVE.iterdir() if p.is_dir() and in_window(p.name))
    if not dates:
        raise RuntimeError("沒有可供發布的歷史剪報；保留目前正式網站")
    if TARGET and TARGET not in dates:
        raise RuntimeError(f"今日抓取資料缺失：{TARGET}")
    # Site size limits must not delete underlying Artifacts or block all publication.
    def size(path):
        return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    site_size = size(PUBLIC)
    # Leave space for the generated root manifest and index.
    while site_size > LIMIT - 1024 * 1024 and len(dates) > 1:
        oldest = next((d for d in dates if d != dates[-1] and d != TARGET), None)
        if oldest is None:
            break
        day = ARCHIVE / oldest
        site_size -= size(day)
        shutil.rmtree(day)
        dates.remove(oldest)
        print(f"::warning::網站容量限制，暫不發布 {oldest}；原 Artifact 仍保留")
    shutil.copyfile(ARCHIVE / dates[-1] / "data.json", PUBLIC / "data.json")
    subprocess.run([sys.executable, str(Path(__file__).with_name("update_history.py")), str(PUBLIC)], check=True)
    print(f"[歷史剪報] 已彙整 {len(dates)} 天，最新 {dates[-1]}，不寫入 Git", flush=True)

if __name__ == "__main__":
    main()
