"""Build an offline study archive from source, excluding workspaces and raw missions."""

from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED


def package():
    files = [Path("README.md"), Path("REPRODUCE.md")]
    include = {
        ".py",
        ".txt",
        ".md",
        ".json",
        ".jsonl",
        ".svg",
        ".gz",
        ".csv",
        ".pdf",
        ".tex",
        ".bib",
        ".png",
        ".jpg",
        ".toml",
        ".yaml",
        ".tsv",
        ".sha256",
    }
    for folder in ("docs", "protocols", "paper", "python"):
        for p in Path(folder).rglob("*"):
            if (
                p.is_symlink()
                or not p.is_file()
                or {"build", "__pycache__", ".git"}.intersection(p.parts)
            ):
                continue
            if p.suffix in include or p.name == "Makefile":
                files.append(p)
    target = Path("releases/telemetry-study.zip")
    target.parent.mkdir(exist_ok=True)
    with ZipFile(target, "w") as z:

        def put(name, data):
            meta = ZipInfo(name, (2026, 12, 20, 0, 0, 0))
            meta.external_attr = 0o100644 << 16
            z.writestr(meta, data, compress_type=ZIP_DEFLATED, compresslevel=9)

        lines = []
        for p in sorted(files):
            data = p.read_bytes()
            put(p.as_posix(), data)
            lines.append(f"{sha256(data).hexdigest()}  {p.as_posix()}\n")
        put("SHA256SUMS", "".join(lines).encode())
    print(target, len(files), sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    package()
