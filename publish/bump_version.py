"""Write the new version number into the VERSION file.

semantic-release calls this script automatically in its "prepare" step
(configured in release.config.js via @semantic-release/exec):

    python publish/bump_version.py 1.2.3
"""

import sys
from pathlib import Path

# VERSION lives in the repository root (one folder above publish/).
VERSION_FILE = Path(__file__).resolve().parent.parent / "VERSION"


def main() -> None:
    # The new version is passed as the first command-line argument.
    if len(sys.argv) != 2:
        sys.exit("Usage: python publish/bump_version.py <new-version>")

    new_version = sys.argv[1].strip()
    old_version = VERSION_FILE.read_text().strip() if VERSION_FILE.exists() else "none"

    # Overwrite the file with the new version (plus a trailing newline).
    VERSION_FILE.write_text(new_version + "\n")
    print(f"VERSION updated: {old_version} -> {new_version}")


if __name__ == "__main__":
    main()
