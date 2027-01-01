#!/usr/bin/env python3
"""Extract TRAIL JSON only from a pinned archive. Standard library only.

Run with python3 -I from another directory. No upstream code is extracted
or executed. Only allowlisted regular JSON files are written.
"""
import argparse, hashlib, json, re, tarfile, zipfile
from pathlib import Path, PurePosixPath

PINNED_COMMIT = "0ffbed9db859b4a66250dc783fa4dccf86869595"
ALLOWED = re.compile(r"^(?:trail-benchmark-[0-9a-f]{40}/)?benchmarking/(?:data/(?:GAIA|SWE Bench)|processed_annotations_(?:gaia|swe_bench))/[0-9a-f]{32}\.json$")
MAX_FILE = 20_000_000
MAX_TOTAL = 260_000_000

def members(archive):
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                yield info.filename, info.file_size, (info.external_attr >> 16) & 0o170000 == 0o120000, lambda info=info: z.read(info)
    else:
        with tarfile.open(archive, "r:*") as t:
            for info in t.getmembers():
                def read(info=info):
                    f = t.extractfile(info)
                    return f.read() if f else b""
                yield info.name, info.size, info.issym() or info.islnk() or not info.isfile(), read

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    archive = Path(args.archive).resolve(); out = Path(args.out).resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit("output directory must be empty")
    out.mkdir(parents=True, exist_ok=True)
    total = 0; manifest = []
    # Reopen per member through a simple second pass is avoided by reading
    # allowlisted bytes during the single archive pass below.
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            iterable = [(i.filename, i.file_size, ((i.external_attr >> 16) & 0o170000) == 0o120000, z.read(i) if ALLOWED.match(i.filename) else None) for i in z.infolist()]
    else:
        iterable = []
        with tarfile.open(archive, "r:*") as t:
            for info in t.getmembers():
                data = None
                if ALLOWED.match(info.name) and info.isfile() and not info.issym() and not info.islnk():
                    f = t.extractfile(info); data = f.read() if f else b""
                iterable.append((info.name, info.size, info.issym() or info.islnk() or not info.isfile(), data))
    for name, size, unsafe, data in iterable:
        if not ALLOWED.match(name):
            continue
        if unsafe or size > MAX_FILE or data is None:
            raise SystemExit(f"unsafe or oversized allowlisted member: {name}")
        total += size
        if total > MAX_TOTAL:
            raise SystemExit("archive JSON total exceeds cap")
        rel = PurePosixPath(name)
        parts = rel.parts[1:] if rel.parts[0].startswith("trail-benchmark-") else rel.parts
        target = out.joinpath(*parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        manifest.append({"path": str(Path(*parts)), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    result = {"pinned_commit": PINNED_COMMIT, "archive": str(archive), "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "json_files": len(manifest), "total_bytes": total, "files": sorted(manifest, key=lambda x: x["path"])}
    (out / "manifest.json").write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("pinned_commit", "archive_sha256", "json_files", "total_bytes")}, indent=2, sort_keys=True))
if __name__ == "__main__":
    main()
