"""SAMPLE-DATA server for UI development and browser (Playwright) tests.

Runs the real application (real API, services, database, agent and validation) but answers every outbound
provider request from the SYNTHETIC fixtures in `synthetic_providers.py`, uses a simulated Wikipedia MCP
supervisor, and uses the clearly labelled demo LLM provider. Nothing it shows is real research data: every
synopsis is marked "[synthetic fixture]" and every generated paragraph "[DEMO]". The UI shows a
"Sample data mode" banner because `mode` is "fixture".

Usage:  python backend/tests/fixtures/serve_fixture.py --port 8765 --data-dir <temp dir>
Never point --data-dir at your real `data/` folder.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "backend" / "src"))
sys.path.insert(0, str(ROOT / "mcp_servers" / "wikipedia" / "src"))
sys.path.insert(0, str(HERE.parent))  # tests/ (for conftest.FakeSupervisor)
sys.path.insert(0, str(HERE))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--dist", default=str(ROOT / "frontend" / "dist"))
    ap.add_argument("--llm", choices=["demo", "none"], default="demo")
    ap.add_argument("--wikipedia-down", action="store_true", help="simulate the MCP server being unavailable")
    args = ap.parse_args()

    import uvicorn
    from conftest import FakeSupervisor  # type: ignore[import-not-found]
    from synthetic_providers import transport  # type: ignore[import-not-found]

    from animeverse.api.app import create_app
    from animeverse.config import Settings

    data_dir = Path(args.data_dir) if args.data_dir else Path(tempfile.mkdtemp(prefix="animeverse-fixture-"))
    real_data = (ROOT / "data").resolve()
    if data_dir.resolve() == real_data:
        sys.exit("Refusing to use the real data/ folder for the sample-data server.")
    s = Settings()
    s.port = args.port
    s.data_dir = data_dir
    s.frontend_dist = Path(args.dist)
    s.mode = "fixture"
    s.llm_provider = args.llm
    s.allowed_origins = ("http://127.0.0.1:5173", "http://localhost:5173")
    app = create_app(s, transport=transport(), supervisor=FakeSupervisor(fail=args.wikipedia_down), start_mcp=False)
    print(f"SAMPLE-DATA server on http://127.0.0.1:{args.port} (data dir {data_dir})", file=sys.stderr)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
