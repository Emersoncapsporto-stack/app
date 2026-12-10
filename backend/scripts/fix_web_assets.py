"""Run after `expo export --platform web`: copies web_dist/assets/node_modules -> web_dist/assets/vendor_nm.
Deploy pipelines drop any folder named node_modules, which broke icon fonts in production; the backend
serves /assets/node_modules/... from vendor_nm when the original path is missing."""
import shutil
from pathlib import Path

DIST = Path(__file__).resolve().parent.parent / "web_dist" / "assets"
src, dst = DIST / "node_modules", DIST / "vendor_nm"
if src.is_dir():
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    print("copied", sum(1 for p in dst.rglob("*") if p.is_file()), "files to", dst)
