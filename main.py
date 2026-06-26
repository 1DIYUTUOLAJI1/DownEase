from __future__ import annotations

import sys


def main() -> int:
    if "--gui" in sys.argv:
        sys.argv.remove("--gui")
        from app.gui_app import main as gui_main

        return gui_main()

    if len(sys.argv) > 1:
        if "--cli" in sys.argv:
            sys.argv.remove("--cli")
        from app.cli import main as cli_main

        return cli_main()

    from app.gui_app import main as gui_main

    return gui_main()


if __name__ == "__main__":
    raise SystemExit(main())
