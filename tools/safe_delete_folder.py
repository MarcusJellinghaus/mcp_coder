#!/usr/bin/env python3
"""Safe folder deletion utility for Windows.

Two modes of operation:

1. DIAGNOSE (default): Scans entire folder with handle64.exe upfront to show
   all locking processes. Useful for understanding what's blocking deletion.

2. DELETE (--delete): Tries to delete immediately, only runs handle64.exe on
   specific files that fail. Faster when most files aren't locked.

Escalation strategy for --delete:
    1. Try shutil.rmtree
    2. If OSError (e.g. reserved name like NUL): delete reserved names, retry
    3. If file locked, move it to temp
    4. If move fails and --kill-lockers, find and kill locker, retry move
    5. Repeat until done or max retries

Usage:
    python tools/safe_delete_folder.py <folder_path>                    # diagnose
    python tools/safe_delete_folder.py <folder_path> --delete           # delete
    python tools/safe_delete_folder.py <folder_path> --delete -k        # delete + kill
    python tools/safe_delete_folder.py --retry-pending <workspace_base> # retry .to_be_deleted

Note: --kill-lockers (-k) is STRONGLY RECOMMENDED when using --delete.
      Without it, locked files will cause deletion to fail.

Library Alternative:
    For programmatic use within mcp_coder, use the library function instead:
        from mcp_coder.utils.folder_deletion import safe_delete_folder
    The library version (src/mcp_coder/utils/folder_deletion.py) provides a
    cleaner API without CLI features like handle64.exe diagnostics or process
    killing, but shares the same staging directory for locked files.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

# =============================================================================
# Protected Processes - NEVER kill these, just report as blocking
# =============================================================================
PROTECTED_PROCESSES: set[str] = {
    "explorer.exe",  # Windows Explorer - killing causes desktop issues
}


if TYPE_CHECKING:
    from collections.abc import Callable


@dataclass
class DiagnosticResult:
    """Results from folder diagnostics."""

    path: Path
    exists: bool = False
    is_directory: bool = False
    is_empty: bool = True
    contents: list[str] = field(default_factory=list)
    permissions_ok: bool = False
    locking_processes: list[str] = field(default_factory=list)


# =============================================================================
# Handle64.exe Management
# =============================================================================


def _get_sysinternals_dir() -> Path:
    r"""Get %LOCALAPPDATA%\Sysinternals\ directory."""
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        return Path(local_app_data) / "Sysinternals"
    return Path.home() / ".sysinternals"


def _download_handle_executable() -> str | None:
    """Download Sysinternals Handle tool if not present."""
    import io
    import urllib.request
    import zipfile

    target_dir = _get_sysinternals_dir()
    url = "https://download.sysinternals.com/files/Handle.zip"
    exe_name = "handle64.exe" if sys.maxsize > 2**32 else "handle.exe"
    target_path = target_dir / exe_name

    if target_path.exists():
        return str(target_path)

    print(f"  Downloading handle64.exe from {url}...")

    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            zip_data = response.read()

        with zipfile.ZipFile(io.BytesIO(zip_data)) as zf:
            for name in zf.namelist():
                if name.lower() == exe_name.lower():
                    target_dir.mkdir(parents=True, exist_ok=True)
                    with zf.open(name) as src, open(target_path, "wb") as dst:
                        dst.write(src.read())
                    print(f"  Downloaded to {target_path}")
                    return str(target_path)
        return None
    except Exception as e:  # noqa: BLE001
        print(f"  Warning: Download failed: {e}")
        return None


def _find_handle_executable() -> str | None:
    """Find handle64.exe in PATH or standard locations, auto-download if needed."""
    exe_name = "handle64.exe" if sys.maxsize > 2**32 else "handle.exe"

    # Check PATH
    try:
        result = subprocess.run(
            ["where", exe_name], capture_output=True, text=True, timeout=5, check=False
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip().split("\n")[0]
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass

    # Check standard location
    exe_path = _get_sysinternals_dir() / exe_name
    if exe_path.exists():
        return str(exe_path)

    # Auto-download
    return _download_handle_executable()


def _run_handle_exe(handle_exe: str, path: Path) -> list[str]:
    """Run handle64.exe and return list of locking processes."""
    print("  Running handle64.exe (may take 1-3 minutes on first run)...")

    try:
        result = subprocess.run(
            [handle_exe, "-accepteula", "-nobanner", str(path)],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        print("  handle64.exe done.")

        locking = []
        if result.returncode == 0 and result.stdout.strip():
            for line in result.stdout.strip().split("\n"):
                if line.strip() and "No matching handles found" not in line:
                    locking.append(line.strip())
        return locking

    except subprocess.TimeoutExpired:
        return ["[ERROR] handle64.exe timed out"]
    except OSError as e:
        return [f"[ERROR] {e}"]


# =============================================================================
# Process Killing
# =============================================================================


def _kill_detected_lockers(locking_processes: list[str]) -> list[str]:
    """Kill processes detected by handle64.exe, skipping protected ones."""
    # Positive platform guard: mypy skips the block silently on other
    # platforms, whereas code after a platform-guarded early return is
    # reported as unreachable under warn_unreachable. The block must not end
    # in a return either: the shared return below would be unreachable on
    # Windows.
    results: list[str] = []
    if sys.platform == "win32":
        for proc_info in locking_processes:
            if proc_info.startswith("[ERROR]") or proc_info.startswith("[INFO]"):
                continue

            # Parse: "cmd.exe  pid: 35140  type: File  ..."
            match = re.search(r"^(\S+)\s+pid:\s*(\d+)", proc_info)
            if not match:
                continue

            proc_name = match.group(1)
            pid = int(match.group(2))

            # Skip protected processes
            if proc_name.lower() in {p.lower() for p in PROTECTED_PROCESSES}:
                results.append(f"PROTECTED (not killed): {proc_name} (PID {pid})")
                continue

            try:
                result = subprocess.run(
                    ["taskkill", "/F", "/PID", str(pid)],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                if result.returncode == 0:
                    results.append(f"KILLED: {proc_name} (PID {pid})")
                elif "not found" in result.stderr.lower():
                    results.append(f"ALREADY GONE: {proc_name} (PID {pid})")
                else:
                    results.append(f"FAILED: {proc_name} (PID {pid})")
            except Exception as e:  # noqa: BLE001
                results.append(f"ERROR: {proc_name} (PID {pid}): {e}")

    return results


# =============================================================================
# Windows Reserved Name Handling
# =============================================================================

# Windows reserved device names that cannot be used as file/folder names
# via standard Win32 API calls. The \\?\ prefix bypasses this restriction.
_WINDOWS_RESERVED_NAMES: set[str] = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def _is_windows_reserved_name(path: Path) -> bool:
    r"""Check if a path's filename is a Windows reserved device name.

    Reserved names (NUL, CON, PRN, AUX, COM1-9, LPT1-9) cannot be
    accessed through normal Win32 APIs. They require the \\?\ prefix.
    """
    # Check stem (name without extension) since e.g. "nul.txt" is also reserved
    return path.stem.upper() in _WINDOWS_RESERVED_NAMES


def _delete_reserved_name(path: Path) -> tuple[bool, str]:
    r"""Delete a file/folder with a Windows reserved device name.

    Uses the \\?\ extended-length path prefix to bypass Win32 name
    validation, allowing operations on reserved names like NUL, CON, etc.

    Falls back to `rd /s /q` for directories if the direct approach fails.
    """
    # Platform guard with both branches: mypy skips the non-matching branch
    # silently on each platform (see _kill_detected_lockers).
    if sys.platform == "win32":
        # Build \\?\C:\...\nul style path
        resolved = str(path.resolve())
        unc_path = (
            f"\\\\?\\{resolved}" if not resolved.startswith("\\\\?\\") else resolved
        )

        try:
            if path.is_dir():
                # Use rd /s /q with the \\?\ path for directories
                result = subprocess.run(
                    ["cmd", "/c", "rd", "/s", "/q", unc_path],
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                if result.returncode == 0 or not path.exists():
                    return True, f"Deleted reserved-name directory via rd: {path.name}"
                return False, f"rd failed: {result.stderr.strip()}"
            # Use del with the \\?\ path for files
            result = subprocess.run(
                ["cmd", "/c", "del", "/f", "/q", unc_path],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if result.returncode == 0 or not path.exists():
                return True, f"Deleted reserved-name file via del: {path.name}"
            return False, f"del failed: {result.stderr.strip()}"
        except Exception as e:  # noqa: BLE001
            return False, f"Failed to delete reserved name {path.name}: {e}"
    else:
        return False, "Reserved name handling is Windows-only"


def _delete_reserved_names_recursive(root: Path, quiet: bool = False) -> list[str]:
    """Walk a directory tree and delete any files/folders with reserved names.

    Must be done before shutil.rmtree since rmtree cannot handle these names.
    Processes deepest paths first (bottom-up) so nested reserved names work.

    Returns list of paths that were successfully deleted.
    """
    deleted: list[str] = []
    # Positive platform guard: see _kill_detected_lockers.
    if sys.platform == "win32":
        # Collect all reserved-name entries (bottom-up for safe deletion)
        reserved_paths: list[Path] = []
        try:
            for dirpath, dirnames, filenames in os.walk(root, topdown=False):
                parent = Path(dirpath)
                for name in filenames:
                    child = parent / name
                    if _is_windows_reserved_name(child):
                        reserved_paths.append(child)
                for name in dirnames:
                    child = parent / name
                    if _is_windows_reserved_name(child):
                        reserved_paths.append(child)
        except (PermissionError, OSError):
            pass

        for rpath in reserved_paths:
            if not quiet:
                print(f"  Removing reserved-name entry: {rpath}")
            success, msg = _delete_reserved_name(rpath)
            if success:
                deleted.append(str(rpath))
                if not quiet:
                    print(f"    -> {msg}")
            elif not quiet:
                print(f"    -> FAILED: {msg}")

    return deleted


# =============================================================================
# Folder Deletion
# =============================================================================

MAX_DELETE_RETRIES = 50  # Max locked files to move before giving up


def _rmtree_remove_readonly(func: Callable[..., None], path: str, _exc: object) -> None:
    """Error handler for shutil.rmtree to handle readonly files.

    Note: Library equivalent: mcp_coder.utils.folder_deletion._rmtree_remove_readonly()
    """
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _get_staging_dir() -> Path:
    """Get the temp staging directory path.

    Note: Library equivalent: mcp_coder.utils.folder_deletion._get_default_staging_dir()
    """
    import tempfile

    return Path(tempfile.gettempdir()) / "safe_delete_staging"


def _move_file_to_temp(filepath: Path) -> tuple[bool, str]:
    """Move a locked file to temp directory.

    Note: Library equivalent: mcp_coder.utils.folder_deletion._move_to_staging()
    """
    import uuid

    temp_base = _get_staging_dir()
    unique_name = f"{filepath.stem}_{uuid.uuid4().hex[:8]}{filepath.suffix}"
    temp_dest = temp_base / unique_name

    try:
        temp_base.mkdir(parents=True, exist_ok=True)
        shutil.move(str(filepath), str(temp_dest))
        return True, str(temp_dest)
    except (PermissionError, OSError) as e:
        return False, str(e)


def _cleanup_staging(quiet: bool = False) -> tuple[int, int]:
    """Try to delete everything in the staging directory.

    Note: Library equivalent: mcp_coder.utils.folder_deletion._cleanup_staging()

    Returns:
        Tuple of (deleted_count, remaining_count)
    """
    staging_dir = _get_staging_dir()
    if not staging_dir.exists():
        return 0, 0

    deleted = 0
    remaining = 0

    for item in staging_dir.iterdir():
        try:
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()
            deleted += 1
        except (PermissionError, OSError):
            remaining += 1

    # Try to remove the staging dir itself if empty
    try:
        if staging_dir.exists() and not any(staging_dir.iterdir()):
            staging_dir.rmdir()
    except (PermissionError, OSError):
        pass

    return deleted, remaining


def _extract_path_from_error(error: PermissionError | OSError) -> Path | None:
    """Extract file path from a PermissionError or OSError."""
    # Error format: [WinError 5] Access is denied: 'C:\\path\\to\\file'
    if error.filename:
        return Path(error.filename)
    # Try parsing from string representation
    match = re.search(r"['\"]([^'\"]+)['\"]$", str(error))
    if match:
        return Path(match.group(1))
    return None


def _is_directory_empty(path: Path) -> bool:
    """Check if a directory is empty.

    Note: Library equivalent: mcp_coder.utils.folder_deletion._is_directory_empty()
    """
    try:
        return not any(path.iterdir())
    except (PermissionError, OSError):
        return False


def _try_rmdir_with_kill(
    path: Path,
    kill_lockers: bool,
    quiet: bool,
    killed_procs: list[str],
) -> tuple[bool, str]:
    """Try to remove an empty directory, killing lockers if needed.

    Note: Library equivalent (without kill): mcp_coder.utils.folder_deletion._try_delete_empty_directory()

    Args:
        path: Empty directory to remove
        kill_lockers: Whether to kill locking processes
        quiet: Suppress output
        killed_procs: List to append kill results to (modified in place)

    Returns:
        Tuple of (success, message)
    """

    def log(msg: str) -> None:
        if not quiet:
            print(f"  {msg}")

    # First attempt: simple rmdir
    try:
        path.rmdir()
        if not path.exists():
            return True, "Deleted empty directory"
    except (PermissionError, OSError):
        pass  # Expected if locked

    if not kill_lockers:
        return False, f"Empty directory locked: {path} (use --kill-lockers)"

    # Find and kill lockers on the directory itself
    log(f"LOCKED: {path.name} (empty directory) - finding locker...")
    handle_exe = _find_handle_executable()
    if not handle_exe:
        return False, "Cannot find handle64.exe to identify lockers"

    lockers = _run_handle_exe(handle_exe, path)
    if not lockers:
        # No lockers found but still can't delete - try move as fallback
        return False, f"No lockers found but cannot delete: {path}"

    # Kill the lockers
    kill_results = _kill_detected_lockers(lockers)
    for msg in kill_results:
        log(msg)
        killed_procs.append(msg)

    if any("KILLED" in msg for msg in kill_results):
        time.sleep(1)  # Wait for handles to release

    # Retry rmdir after killing
    try:
        path.rmdir()
        if not path.exists():
            return True, "Deleted empty directory after killing lockers"
    except (PermissionError, OSError) as e:
        # Still locked - try move as last resort
        moved, _ = _move_file_to_temp(path)
        if moved:
            return True, "Moved empty directory to staging"
        return False, f"Still locked after killing: {e}"

    return True, "Deleted empty directory"


def _delete_folder(  # noqa: C901  # complexity baseline, #1894
    path: Path, kill_lockers: bool = False, quiet: bool = False
) -> tuple[bool, str, list[str], list[str]]:
    """Delete folder with escalating strategies for locked files.

    Note: Library equivalent (without kill): mcp_coder.utils.folder_deletion.safe_delete_folder()
    The library version provides a simpler API without process killing or diagnostics.

    Strategy (escalates as needed):
        1. For empty directories: try rmdir, then kill lockers, then move
        2. For non-empty: try rmtree
        3. If OSError (e.g. reserved name like NUL): scan & delete reserved names, retry
        4. If file locked, try move to temp
        5. If move fails AND kill_lockers=True, kill locker, retry move
        6. Retry delete

    Args:
        path: Folder to delete
        kill_lockers: If True, kill locking processes as last resort
        quiet: Suppress progress output

    Returns:
        Tuple of (success, message, moved_files, killed_processes)
    """
    if not path.exists():
        return True, "Already gone", [], []

    moved_files: list[str] = []
    killed_procs: list[str] = []

    def log(msg: str) -> None:
        if not quiet:
            print(f"  {msg}")

    for _ in range(MAX_DELETE_RETRIES):
        # Check if folder is already gone (e.g., moved in previous iteration)
        if not path.exists():
            return True, "Folder removed", moved_files, killed_procs

        # Special handling for empty directories
        # Empty dirs can be locked at the directory level (not file level)
        if _is_directory_empty(path):
            success, message = _try_rmdir_with_kill(
                path, kill_lockers, quiet, killed_procs
            )
            if success:
                if "moved" in message.lower():
                    moved_files.append(path.name)
                return True, message, moved_files, killed_procs
            # If we couldn't delete an empty dir, no point retrying with rmtree
            return False, message, moved_files, killed_procs

        try:
            if sys.version_info >= (3, 12):
                shutil.rmtree(  # pylint: disable=unexpected-keyword-arg
                    path, onexc=_rmtree_remove_readonly
                )
            else:
                shutil.rmtree(  # pylint: disable=deprecated-argument
                    path, onerror=_rmtree_remove_readonly
                )

            if not path.exists():
                return True, "Deleted directly", moved_files, killed_procs
            return False, "Folder still exists after rmtree", moved_files, killed_procs

        except PermissionError as e:
            locked_path = _extract_path_from_error(e)
            if not locked_path or not locked_path.exists():
                # Check if root path is gone - that's success
                if not path.exists():
                    return True, "Folder removed", moved_files, killed_procs
                return (
                    False,
                    f"Permission denied (cannot identify file): {e}",
                    moved_files,
                    killed_procs,
                )

            # Check if locked path is the root directory itself
            # This can happen when the directory becomes empty during deletion
            if locked_path == path:
                success, message = _try_rmdir_with_kill(
                    path, kill_lockers, quiet, killed_procs
                )
                if success:
                    if "moved" in message.lower():
                        moved_files.append(path.name)
                    return True, message, moved_files, killed_procs
                # Continue to try other strategies

            # Step 1: Try move
            moved, _ = _move_file_to_temp(locked_path)
            if moved:
                log(f"MOVED: {locked_path.name}")
                moved_files.append(locked_path.name)
                # Check if this move removed the entire target folder
                if not path.exists():
                    return (
                        True,
                        "Folder removed (moved to staging)",
                        moved_files,
                        killed_procs,
                    )
                continue  # Retry delete

            # Step 2: Move failed - escalate to kill (if allowed)
            if not kill_lockers:
                return (
                    False,
                    f"Cannot move locked file: {locked_path} (use --kill-lockers)",
                    moved_files,
                    killed_procs,
                )

            log(f"LOCKED: {locked_path.name} - finding locker...")
            handle_exe = _find_handle_executable()
            if handle_exe:
                lockers = _run_handle_exe(handle_exe, locked_path)
                if lockers:
                    kill_results = _kill_detected_lockers(lockers)
                    for msg in kill_results:
                        log(msg)
                        killed_procs.append(msg)
                    if any("KILLED" in msg for msg in kill_results):
                        time.sleep(1)  # Wait for handles to release

            # Step 3: Try move again after kill
            moved, _ = _move_file_to_temp(locked_path)
            if moved:
                log(f"MOVED: {locked_path.name}")
                moved_files.append(locked_path.name)
                # Check if this move removed the entire target folder
                if not path.exists():
                    return (
                        True,
                        "Folder removed (moved to staging)",
                        moved_files,
                        killed_procs,
                    )
                continue  # Retry delete

            # Can't handle this file
            return (
                False,
                f"Cannot delete or move: {locked_path}",
                moved_files,
                killed_procs,
            )

        except OSError as e:
            # Check if folder is actually gone
            if not path.exists():
                return True, "Folder removed", moved_files, killed_procs

            # [WinError 1] "Incorrect function" typically means a reserved
            # device name (NUL, CON, etc.) — scan and remove them, then retry
            if sys.platform == "win32":
                reserved_deleted = _delete_reserved_names_recursive(path, quiet=quiet)
                if reserved_deleted:
                    log(
                        f"Deleted {len(reserved_deleted)} reserved-name"
                        " entry(ies), retrying..."
                    )
                    if not path.exists():
                        return (
                            True,
                            "Folder removed (reserved names only)",
                            moved_files,
                            killed_procs,
                        )
                    continue  # Retry rmtree

            return False, f"OS error: {e}", moved_files, killed_procs

    return (
        False,
        f"Too many locked files (>{MAX_DELETE_RETRIES})",
        moved_files,
        killed_procs,
    )


# =============================================================================
# Diagnostics
# =============================================================================


def diagnose_folder(path: Path) -> DiagnosticResult:
    """Run diagnostics on a folder."""
    result = DiagnosticResult(path=path)

    result.exists = path.exists()
    if not result.exists:
        return result

    result.is_directory = path.is_dir()
    if not result.is_directory:
        return result

    try:
        result.contents = [item.name for item in path.iterdir()]
        result.is_empty = len(result.contents) == 0
    except PermissionError:
        pass

    result.permissions_ok = os.access(path, os.W_OK)

    # Find locking processes
    handle_exe = _find_handle_executable()
    if handle_exe:
        result.locking_processes = _run_handle_exe(handle_exe, path)
    else:
        result.locking_processes = ["[INFO] handle64.exe not available"]

    return result


def print_diagnostic_report(diag: DiagnosticResult) -> None:
    """Print diagnostic report."""
    print(f"\nPath: {diag.path}")
    print(f"Exists: {diag.exists}")

    if not diag.exists:
        print("[!] Folder does not exist")
        return

    print(f"Is Directory: {diag.is_directory}")
    print(f"Is Empty: {diag.is_empty}")
    print(f"Permissions OK: {diag.permissions_ok}")

    if diag.contents and not diag.is_empty:
        print(f"Contents: {len(diag.contents)} items")

    if diag.locking_processes:
        print("\nLocking processes:")
        for proc in diag.locking_processes:
            print(f"  {proc}")


# =============================================================================
# Main
# =============================================================================


def _print_deletion_summary(
    path: Path,
    success: bool,
    message: str,
    moved_files: list[str],
    killed_procs: list[str],
) -> None:
    """Print a clear summary of the deletion operation."""
    print(f"\n{'-' * 50}")
    print(f"Summary for: {path.name}")
    print("-" * 50)

    # What was done
    if moved_files:
        print(f"  -> Moved to staging: {len(moved_files)} item(s)")
        for name in moved_files:
            print(f"       {name}")
    else:
        print("  -> Moved to staging: 0 items")

    if killed_procs:
        killed_count = sum(1 for p in killed_procs if "KILLED" in p)
        protected_count = sum(1 for p in killed_procs if "PROTECTED" in p)
        print(f"  x  Processes killed: {killed_count}")
        if protected_count:
            print(f"  !  Protected (not killed): {protected_count}")
    else:
        print("  x  Processes killed: 0")

    # Final status
    print()
    if success:
        print(f"  [OK] FOLDER DELETED: {message}")
    else:
        print(f"  [FAIL] DELETION FAILED: {message}")


# =============================================================================
# Retry Pending (.to_be_deleted)
# =============================================================================

_TO_BE_DELETED_FILENAME = ".to_be_deleted"


def _load_to_be_deleted(workspace_base: Path) -> set[str]:
    """Load folder names from .to_be_deleted registry."""
    path = workspace_base / _TO_BE_DELETED_FILENAME
    try:
        return {line.strip() for line in path.read_text().splitlines() if line.strip()}
    except FileNotFoundError:
        return set()
    except (OSError, UnicodeDecodeError) as e:
        print(f"  Warning: Failed to read {path}: {e}")
        return set()


def _save_to_be_deleted(workspace_base: Path, entries: set[str]) -> None:
    """Write remaining entries back to .to_be_deleted, or delete if empty."""
    path = workspace_base / _TO_BE_DELETED_FILENAME
    if not entries:
        path.unlink(missing_ok=True)
        return
    path.write_text("\n".join(sorted(entries)) + "\n")


def _retry_pending(  # noqa: C901  # complexity baseline, #1894
    workspace_base_str: str,
    quiet: bool = False,
    no_cleanup: bool = False,
) -> int:
    """Process all folders listed in .to_be_deleted.

    For each entry:
    - If folder is gone: remove stale entry
    - If folder exists: attempt delete with kill-lockers, remove entry on success

    Returns exit code (0 = all succeeded, 1 = some failures).
    """
    workspace_base = Path(workspace_base_str).resolve()
    if not workspace_base.is_dir():
        print(f"Error: workspace base does not exist: {workspace_base}")
        return 1

    registry_path = workspace_base / _TO_BE_DELETED_FILENAME
    entries = _load_to_be_deleted(workspace_base)
    if not entries:
        if not registry_path.exists():
            print(f"Warning: {registry_path} not found")
        else:
            print(f"No pending deletions in {registry_path}")
        return 0

    if not quiet:
        print(
            f"Found {len(entries)} pending deletion(s) in {workspace_base / _TO_BE_DELETED_FILENAME}"
        )

    exit_code = 0
    remaining = set(entries)
    any_deletions = False

    for folder_name in sorted(entries):
        folder_path = workspace_base / folder_name

        if not quiet:
            print(f"\n{'=' * 50}")
            print(f"Processing: {folder_path}")
            print("=" * 50)

        if not folder_path.exists():
            print("  [OK] Already gone, removing stale entry")
            remaining.discard(folder_name)
            continue

        any_deletions = True

        # Delete .code-workspace file if present (matches cleanup.py behavior)
        workspace_file = workspace_base / f"{folder_name}.code-workspace"
        if workspace_file.exists():
            try:
                workspace_file.unlink()
                if not quiet:
                    print(f"  Deleted workspace file: {workspace_file.name}")
            except OSError as e:
                print(f"  Warning: Failed to delete workspace file: {e}")

        print(f"  Deleting {folder_path}...")
        success, message, moved_files, killed_procs = _delete_folder(
            folder_path, kill_lockers=True, quiet=quiet
        )

        if not quiet:
            _print_deletion_summary(
                folder_path, success, message, moved_files, killed_procs
            )

        if success:
            remaining.discard(folder_name)
        else:
            exit_code = 1

    # Update .to_be_deleted with remaining entries
    _save_to_be_deleted(workspace_base, remaining)

    # Post-cleanup staging
    if any_deletions and not no_cleanup:
        staging_dir = _get_staging_dir()
        if staging_dir.exists():
            if not quiet:
                print(f"\n{'=' * 50}")
                print("Cleaning up staging directory...")
                print("=" * 50)

            deleted, still_locked = _cleanup_staging(quiet=quiet)

            if not quiet:
                if deleted > 0 or still_locked > 0:
                    print(f"  Cleaned: {deleted} item(s)")
                    if still_locked > 0:
                        print(
                            f"  Still locked: {still_locked} item(s) (will retry next run)"
                        )
                else:
                    print("  Staging directory is empty")

    # Summary
    removed_count = len(entries) - len(remaining)
    if not quiet:
        print(f"\n{'=' * 50}")
        print(f"Retry summary: {removed_count}/{len(entries)} entries resolved")
        if remaining:
            print(f"  Still pending: {', '.join(sorted(remaining))}")
        print("=" * 50)

    return exit_code


def main() -> int:  # noqa: C901  # complexity baseline, #1894
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Delete folders by killing locking processes",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Diagnose locks (default behavior)
    python tools/safe_delete_folder.py "C:\\path\\folder"

    # Delete after killing lockers (RECOMMENDED)
    python tools/safe_delete_folder.py "C:\\path\\folder" --delete --kill-lockers

    # Retry all pending deletions from .to_be_deleted
    python tools/safe_delete_folder.py --retry-pending "C:\\path\\workspace"

Note: --kill-lockers (-k) is STRONGLY RECOMMENDED when using --delete.
      Without it, locked files will cause deletion to fail.
        """,
    )
    parser.add_argument("paths", nargs="*", help="Folder path(s) to process")
    parser.add_argument("--delete", action="store_true", help="Delete the folder(s)")
    parser.add_argument(
        "--kill-lockers", "-k", action="store_true", help="Kill locking processes"
    )
    parser.add_argument("--quiet", "-q", action="store_true", help="Minimal output")
    parser.add_argument(
        "--no-cleanup", action="store_true", help="Skip cleanup of staging directory"
    )
    parser.add_argument(
        "--retry-pending",
        metavar="WORKSPACE_BASE",
        help="Read .to_be_deleted from WORKSPACE_BASE and delete listed folders (implies --delete -k)",
    )

    args = parser.parse_args()

    if not args.paths and not args.retry_pending:
        parser.error("either paths or --retry-pending is required")

    # --retry-pending mode: read .to_be_deleted and process each entry
    if args.retry_pending:
        return _retry_pending(
            args.retry_pending, quiet=args.quiet, no_cleanup=args.no_cleanup
        )

    exit_code = 0
    any_deletions = False

    for path_str in args.paths:
        path = Path(path_str).resolve()

        if not args.quiet:
            print(f"\n{'=' * 50}")
            print(f"Processing: {path}")
            print("=" * 50)

        if not args.delete:
            # DIAGNOSE mode: scan entire folder with handle64 upfront
            diag = diagnose_folder(path)
            if not args.quiet:
                print_diagnostic_report(diag)
            if diag.exists:
                print("\n[!] Use --delete to delete the folder")
            continue

        # DELETE mode: skip upfront diagnose, handle locks as needed
        if not path.exists():
            print("\n[OK] Already gone")
            continue

        any_deletions = True

        # Delete with escalating strategy:
        # 1. Try delete
        # 2. If fails, move locked file
        # 3. If move fails, kill locker (if --kill-lockers), retry move
        print(f"\nDeleting {path}...")
        success, message, moved_files, killed_procs = _delete_folder(
            path, kill_lockers=args.kill_lockers, quiet=args.quiet
        )

        if not args.quiet:
            _print_deletion_summary(path, success, message, moved_files, killed_procs)

        if not success:
            exit_code = 1

    # Post-cleanup: try to clean up staging directory
    if any_deletions and not args.no_cleanup:
        staging_dir = _get_staging_dir()
        if staging_dir.exists():
            if not args.quiet:
                print(f"\n{'=' * 50}")
                print("Cleaning up staging directory...")
                print("=" * 50)

            deleted, remaining = _cleanup_staging(quiet=args.quiet)

            if not args.quiet:
                if deleted > 0 or remaining > 0:
                    print(f"  Cleaned: {deleted} item(s)")
                    if remaining > 0:
                        print(
                            f"  Still locked: {remaining} item(s) (will retry next run)"
                        )
                else:
                    print("  Staging directory is empty")

    # Print feedback request
    if not args.quiet:
        print(f"\n{'=' * 50}")
        print("FEEDBACK REQUEST: Please copy this entire output to:")
        print("  https://github.com/MarcusJellinghaus/mcp_coder/issues/410")
        print("This helps improve the tool for everyone.")
        print("=" * 50)

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
