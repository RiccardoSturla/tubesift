"""Put together the static site in _site. Run it from anywhere: ``python site/build.py``."""

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "_site"
APP = ["app.py", "sample.json", "example.json", ".streamlit/config.toml", "ui/*"]


def main() -> None:
    """Copy the page, and list for it the files that Python needs in the browser."""
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(ROOT / "site", OUT, ignore=shutil.ignore_patterns("*.py"))
    copies = {path.relative_to(ROOT): path for pattern in APP for path in ROOT.glob(pattern)}
    package = ROOT / "src"
    copies |= {path.relative_to(package): path for path in package.glob("tubesift/*.py")}
    addresses = {}
    for name, path in sorted(copies.items()):
        if path.is_file():
            # GitHub leaves hidden files out of the site, so .streamlit is served without its dot
            served = name.as_posix().removeprefix(".")
            (OUT / served).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(path, OUT / served)
            addresses[name.as_posix()] = served
    (OUT / "files.json").write_text(json.dumps(addresses), encoding="utf-8")
    print(f"{len(addresses)} files in {OUT}")


if __name__ == "__main__":
    main()
