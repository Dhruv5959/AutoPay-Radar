"""Execute the private notebook from the root using python -m src.run_eda."""

import os
from tempfile import TemporaryDirectory

import nbformat
from nbclient import NotebookClient

from .config import ROOT

BOOK = ROOT / "notebooks/05b_exploratory_analysis.ipynb"


def main() -> None:
    book = nbformat.read(BOOK, as_version=4)
    with TemporaryDirectory(dir=ROOT / ".venv") as temp:
        os.environ["JUPYTER_RUNTIME_DIR"] = temp
        os.environ["IPYTHONDIR"] = temp
        os.environ["MPLCONFIGDIR"] = temp
        NotebookClient(
            book, timeout=180, kernel_name="python3", resources={"metadata": {"path": str(ROOT)}}
        ).execute()
        nbformat.validate(book)
        executed = [cell for cell in book.cells if cell.cell_type == "code"]
        if not all(cell.execution_count and cell.outputs for cell in executed):
            raise ValueError("Missing executed notebook output")
        nbformat.write(book, BOOK)
        print(f"Executed {len(executed)} code cells.")


if __name__ == "__main__":
    main()
