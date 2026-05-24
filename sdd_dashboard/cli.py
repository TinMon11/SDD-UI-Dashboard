import argparse
import json
import os
import tempfile
import webbrowser
from pathlib import Path

import uvicorn


def install_hooks(port: int) -> None:
    settings_path = Path.home() / ".claude" / "settings.json"

    if settings_path.exists():
        try:
            data = json.loads(settings_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            data = {}
    else:
        data = {}

    command = (
        f'curl -s -X POST http://localhost:{port}/api/hook'
        ' -H "Content-Type: application/json" -d @-'
    )

    hooks_section = data.setdefault("hooks", {})
    changed = False

    for event in ("SubagentStart", "SubagentStop"):
        entries = hooks_section.setdefault(event, [])
        # Remove any existing sdd-dashboard entries (identified by /api/hook in command)
        filtered = [
            entry for entry in entries
            if not any("/api/hook" in hook.get("command", "") for hook in entry.get("hooks", []))
        ]
        # Append fresh entry with current port
        filtered.append({
            "matcher": "",
            "hooks": [{"type": "command", "command": command}],
        })
        hooks_section[event] = filtered
        changed = True

    if changed:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(
            dir=settings_path.parent, prefix=".settings-", suffix=".json"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(json.dumps(data, indent=2))
            os.replace(tmp_path, settings_path)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
        print("Hooks installed in ~/.claude/settings.json")
    else:
        print("Hooks already present — skipping")


def main() -> None:
    parser = argparse.ArgumentParser(description="SDD Dashboard")
    parser.add_argument("--port", type=int, default=7000)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()

    install_hooks(args.port)
    print(f"SDD Dashboard running at http://localhost:{args.port}")

    if not args.no_open:
        webbrowser.open(f"http://localhost:{args.port}")

    uvicorn.run("sdd_dashboard.main:app", host="0.0.0.0", port=args.port, reload=False)


if __name__ == "__main__":
    main()
