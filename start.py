#!/usr/bin/env python3
"""Default entry point for Nexus. Use --browser for the browser dashboard."""
import sys
sys.dont_write_bytecode = True
if __name__ == '__main__':
    try:
        if any(x in ('--browser','--port','--no-browser') or x.startswith('--port=') for x in sys.argv[1:]):
            from mirum_analysis.studio import main
            sys.argv=[v for v in sys.argv if v!='--browser']
        else:
            from nexus import main
        raise SystemExit(main())
    except (ImportError, OSError, ValueError) as exc:
        raise SystemExit(str(exc))
