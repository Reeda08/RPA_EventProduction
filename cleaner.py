from __future__ import annotations
from datetime import datetime
from pathlib import Path
import shutil
import zipfile

ARCHIVE_SOURCE_FOLDERS = [
    "tempeventcreate/processed",
    "eventupdate_processed",
]

DELETE_ONLY_FOLDERS = [
    "tempeventcreate/errors",
    "eventupdate_error",
    
]

ARCHIVE_OUTPUT_FOLDER = "archives"


def clear_folder_contents(folder: Path) -> tuple[int, int]:
    files_removed = 0
    dirs_removed = 0

    for item in folder.iterdir():
        if item.is_file() or item.is_symlink():
            item.unlink(missing_ok=True)
            files_removed += 1
        elif item.is_dir():
            shutil.rmtree(item)
            dirs_removed += 1

    return files_removed, dirs_removed


def archive_folder_contents(source_folder: Path, archive_folder: Path, timestamp: str) -> Path | None:
    items = list(source_folder.iterdir())
    if not items:
        return None

    archive_folder.mkdir(parents=True, exist_ok=True)
    zip_path = archive_folder / f"{source_folder.name}_{timestamp}.zip"

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in items:
            if item.is_file():
                zf.write(item, arcname=item.name)
            else:
                for child in item.rglob("*"):
                    if child.is_file():
                        zf.write(child, arcname=child.relative_to(source_folder))

    return zip_path


def process_archive_then_clear(base_dir: Path, archive_output: Path, timestamp: str) -> list[str]:
    summary: list[str] = []

    for folder_name in ARCHIVE_SOURCE_FOLDERS:
        folder = base_dir / folder_name

        if not folder.exists():
            summary.append(f"SKIP: {folder_name} does not exist")
            continue

        zip_path = archive_folder_contents(folder, archive_output, timestamp)
        files_removed, dirs_removed = clear_folder_contents(folder)

        if zip_path is None:
            summary.append(f"OK: {folder_name} was already empty")
        else:
            summary.append(
                f"OK: archived {folder_name} -> {zip_path.name}; removed {files_removed} files and {dirs_removed} dirs"
            )

    return summary


def process_delete_only(base_dir: Path) -> list[str]:
    summary: list[str] = []

    for folder_name in DELETE_ONLY_FOLDERS:
        folder = base_dir / folder_name

        if not folder.exists():
            summary.append(f"SKIP: {folder_name} does not exist")
            continue

        files_removed, dirs_removed = clear_folder_contents(folder)
        summary.append(f"OK: cleared {folder_name}; removed {files_removed} files and {dirs_removed} dirs")

    return summary


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    archive_output = base_dir / ARCHIVE_OUTPUT_FOLDER
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    print("RPA folder cleanup started")
    print(f"Base folder: {base_dir}")
    print()

    results = []
    results.extend(process_archive_then_clear(base_dir, archive_output, timestamp))
    results.extend(process_delete_only(base_dir))

    print("Cleanup summary:")
    for line in results:
        print(f"- {line}")

    print("\nCleanup completed.")


if __name__ == "__main__":
    main()
