"""Load the test suite without requiring test_ prefixes on module filenames."""
from pathlib import Path


def load_tests(loader, suite, _pattern):
    for path in sorted(Path(__file__).parent.glob("*.py")):
        if not path.name.startswith("_"):
            suite.addTests(loader.loadTestsFromName(f"{__name__}.{path.stem}"))
    return suite
