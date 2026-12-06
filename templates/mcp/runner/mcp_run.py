"""Point d'entree du runner de Code Execution MCP (genere par Forge-my-Project, issue #75)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from forge_mcp_runner.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
