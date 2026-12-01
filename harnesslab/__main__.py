"""Command-line entry point for HarnessLab."""

import argparse
from collections.abc import Iterator
from contextlib import contextmanager
import errno
from hashlib import sha256
import os
from pathlib import Path
from shutil import copy2
from stat import S_ISREG
import sys
from tempfile import TemporaryDirectory
import time

from .schema import SchemaError, load_document


class _RollbackError(OSError):
    """The staging directory holds backups needed for manual recovery."""


def _validate_source_date_epoch() -> None:
    epoch = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    if epoch:
        try:
            time.gmtime(int(epoch))
        except (ValueError, OverflowError, OSError) as error:
            raise ValueError("SOURCE_DATE_EPOCH must be an integer UTC timestamp in range") from error


@contextmanager
def _windows_publication_lock(destination: Path) -> Iterator[None]:
    import ctypes
    from ctypes import wintypes

    directory = destination.stat()
    identity = (
        f"{directory.st_dev}:{directory.st_ino}"
        if directory.st_ino
        else os.path.normcase(str(destination.resolve()))
    )
    name = r"Local\HarnessLab-" + sha256(os.fsencode(identity)).hexdigest()
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateMutexW
    create.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    create.restype = wintypes.HANDLE
    wait = kernel.WaitForSingleObject
    wait.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    wait.restype = wintypes.DWORD
    release = kernel.ReleaseMutex
    release.argtypes = (wintypes.HANDLE,)
    release.restype = wintypes.BOOL
    close = kernel.CloseHandle
    close.argtypes = (wintypes.HANDLE,)
    close.restype = wintypes.BOOL

    wait_acquired, wait_abandoned, wait_timeout = 0x00, 0x80, 0x102
    mutex = create(None, False, name)
    if not mutex:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        while True:
            status = wait(mutex, 0)
            if status in (wait_acquired, wait_abandoned):
                break
            if status != wait_timeout:
                raise ctypes.WinError(ctypes.get_last_error())
            time.sleep(0.05)
        try:
            yield
        finally:
            if not release(mutex):
                raise ctypes.WinError(ctypes.get_last_error())
    finally:
        close(mutex)


@contextmanager
def _posix_publication_lock(destination: Path) -> Iterator[None]:
    from fcntl import LOCK_EX, LOCK_NB, flock

    lock_file = destination / ".harnesslab.lock"
    flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
    # Keep the lock file in place so concurrent calls use the same inode.
    descriptor = os.open(lock_file, flags, 0o666)
    try:
        if not S_ISREG(os.fstat(descriptor).st_mode):
            raise OSError(f"{lock_file}: lock entry must be a regular file")
        while True:
            try:
                flock(descriptor, LOCK_EX | LOCK_NB)
                break
            except OSError as error:
                if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK):
                    raise
                time.sleep(0.05)
        yield
    finally:
        os.close(descriptor)


def _replace_outputs(staging: Path, destination: Path, filenames: tuple[str, ...]) -> None:
    publication_lock = _windows_publication_lock if os.name == "nt" else _posix_publication_lock
    with publication_lock(destination):
        _install_outputs(staging, destination, filenames)


def _output_state(path: Path) -> os.stat_result | None:
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def _restore_outputs(
    staging: Path, attempted: list[Path], originals: dict[Path, os.stat_result | None]
) -> None:
    failures = []
    for target in reversed(attempted):
        try:
            # A failed replacement leaves the staged source in place.
            # Avoid touching an original file that may still be locked.
            if _output_state(staging / target.name) is not None:
                continue
            original = originals[target]
            current = _output_state(target)
            if original is None:
                if current is not None:
                    target.unlink()
            elif current is None or not original.st_ino or not os.path.samestat(original, current):
                (staging / "previous" / target.name).replace(target)
        except BaseException as error:
            failures.append(f"{target.name}: {str(error) or type(error).__name__}")
    if failures:
        raise OSError(", ".join(failures))


def _install_outputs(staging: Path, destination: Path, filenames: tuple[str, ...]) -> None:
    previous = staging / "previous"
    previous.mkdir()
    originals: dict[Path, os.stat_result | None] = {}
    for filename in filenames:
        target = destination / filename
        if (original := _output_state(target)) is not None:
            copy2(target, previous / filename, follow_symlinks=False)
        originals[target] = original

    attempted = []
    try:
        for filename in filenames:
            target = destination / filename
            # An interrupt can surface after the operating system has replaced the file.
            attempted.append(target)
            (staging / filename).replace(target)
    except BaseException as error:
        try:
            _restore_outputs(staging, attempted, originals)
        except BaseException as rollback_error:
            cause = str(error) or type(error).__name__
            details = str(rollback_error) or type(rollback_error).__name__
            raise _RollbackError(
                f"{cause}. Rollback incomplete ({details}). Backups kept at {previous}"
            ) from error
        raise


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m harnesslab",
        description="Validate and render synthetic harness documents.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate", help="Check a JSON document.")
    validate.add_argument("input", metavar="INPUT.json", type=Path)
    generate = commands.add_parser("generate", help="Write SVG, PDF, and CSV files.")
    generate.add_argument("input", metavar="INPUT.json", type=Path)
    generate.add_argument("--out-dir", metavar="OUTPUT_DIR", type=Path, required=True)
    arguments = parser.parse_args()

    try:
        document = load_document(arguments.input)
    except SchemaError as error:
        print(error, file=sys.stderr)
        return 1

    diagnostics = list(document.diagnostics)
    if arguments.command == "generate":
        from .render import legibility_warnings
        diagnostics.extend(legibility_warnings(document))
    for diagnostic in diagnostics:
        print(f"Warning: {diagnostic}", file=sys.stderr)

    if arguments.command == "validate":
        print(
            f"Valid HarnessLab schema {document.schema_version}: "
            f"{len(document.modules)} modules, {len(document.nets)} nets."
        )
        return 0

    from .render import export_pin_csv, render_pdf, render_svg

    outputs = {
        "diagram.svg": render_svg,
        "diagram.pdf": render_pdf,
        "pin-table.csv": export_pin_csv,
    }
    destination = arguments.out_dir
    try:
        _validate_source_date_epoch()
        destination.mkdir(parents=True, exist_ok=True)
        for filename in outputs:
            output_path = destination / filename
            if output_path.is_dir():
                raise IsADirectoryError(f"{output_path} already exists as a directory")
        # Finish rendering before replacing any existing output.
        temporary = TemporaryDirectory(prefix=".harnesslab-", dir=destination, delete=False)
        staging = Path(temporary.name)
        recovery_needed = False
        try:
            for filename, render in outputs.items():
                render(document, staging / filename)
            _replace_outputs(staging, destination, tuple(outputs))
        except _RollbackError:
            recovery_needed = True
            raise
        finally:
            if not recovery_needed:
                temporary.cleanup()
    except KeyboardInterrupt:
        print(f"{destination}: generation interrupted", file=sys.stderr)
        return 130
    except (OSError, ValueError) as error:
        print(f"{destination}: could not write generated files: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
