"""Exercise the command line using the bundled synthetic document."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
import csv
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET


from harnesslab.__main__ import main


ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "synthetic-demo.json"
WARNING = "SYNTHETIC DEMONSTRATION \N{EM DASH} NOT FOR VEHICLE USE"
PRODUCTS = {"diagram.svg", "diagram.pdf", "pin-table.csv"}
LOCK_FILE = ".harnesslab.lock"
LOCK_METADATA = {LOCK_FILE: b""} if os.name == "posix" else {}
OUTPUT_ENTRIES = PRODUCTS | LOCK_METADATA.keys()


class CliTests(unittest.TestCase):
    def run_cli(self, *arguments, env=None):
        return subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "harnesslab", *map(str, arguments)],
            cwd=ROOT,
            env=env,
            capture_output=True,
            timeout=10,
            encoding="utf-8",
        )

    def test_validate_command_success_and_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            source = directory / "input.json"
            source.write_bytes(DEMO.read_bytes())
            valid = self.run_cli("validate", source)
            self.assertEqual(valid.returncode, 0, valid.stderr)
            self.assertIn("valid", valid.stdout.lower())
            self.assertIn("2 modules", valid.stdout)
            self.assertIn("3 nets", valid.stdout)
            self.assertEqual(valid.stderr, "")

            broken = json.loads(source.read_bytes())
            del broken["title"]
            source.write_text(json.dumps(broken), encoding="utf-8")
            invalid = self.run_cli("validate", source)
            self.assertNotEqual(invalid.returncode, 0)
            self.assertIn(str(source), invalid.stderr)
            self.assertIn("$.title", invalid.stderr)
            self.assertEqual(invalid.stdout, "")
            self.assertEqual(set(directory.iterdir()), {source})

    def test_generate_writes_three_outputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "generated"
            result = self.run_cli("generate", DEMO, "--out-dir", destination)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual({path.name for path in destination.iterdir()}, OUTPUT_ENTRIES)

            svg = ET.parse(destination / "diagram.svg").getroot()
            self.assertIn(WARNING, list(svg.itertext()))
            self.assertTrue((destination / "diagram.pdf").read_bytes().startswith(b"%PDF-"))
            with (destination / "pin-table.csv").open(encoding="utf-8", newline="") as table:
                rows = list(csv.DictReader(table))
            self.assertEqual(len(rows), 10)
            self.assertEqual(rows[0]["net_id"], "lantern-feed")

    def test_invalid_input_writes_nothing(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            source = directory / "broken.json"
            source.write_text("{", encoding="utf-8")
            destination = directory / "should-not-exist"

            result = self.run_cli("generate", source, "--out-dir", destination)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn(str(source), result.stderr)
            self.assertIn("line 1", result.stderr)
            self.assertFalse(destination.exists())

    def test_paths_with_spaces(self):
        with tempfile.TemporaryDirectory(prefix="harness workspace ") as temporary:
            directory = Path(temporary)
            source = directory / "synthetic input.json"
            source.write_bytes(DEMO.read_bytes())
            destination = directory / "nested folder" / "output files"

            result = self.run_cli("generate", source, "--out-dir", destination)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual({path.name for path in destination.iterdir()}, OUTPUT_ENTRIES)

    def test_generate_reports_unwritable_output_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "already-a-file"
            destination.touch()

            result = self.run_cli("generate", DEMO, "--out-dir", destination)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn(str(destination), result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_output_name_collision_preserves_existing_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary)
            existing = destination / "diagram.svg"
            existing.write_bytes(b"previous result")
            collision = destination / "diagram.pdf"
            collision.mkdir()

            result = self.run_cli("generate", DEMO, "--out-dir", destination)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("diagram.pdf", result.stderr)
            self.assertEqual(existing.read_bytes(), b"previous result")
            self.assertEqual(set(destination.iterdir()), {existing, collision})

    def test_generation_rolls_back_after_a_later_replacement_fails(self):
        for previous in ({name: f"old {name}".encode() for name in PRODUCTS}, {}):
            with self.subTest(previous=bool(previous)), tempfile.TemporaryDirectory() as temporary:
                destination = Path(temporary)
                for name, content in previous.items():
                    (destination / name).write_bytes(content)
                unrelated = destination / "keep.txt"
                unrelated.write_bytes(b"unrelated")
                replace = Path.replace
                error_message = "injected PDF replacement failure"

                def replace_with_pdf_failure(source, target):
                    if source.name == "diagram.pdf" and Path(target) == destination / "diagram.pdf":
                        self.assertTrue((destination / "diagram.svg").read_bytes().startswith(b"<?xml"))
                        raise PermissionError(error_message)
                    return replace(source, target)

                error = io.StringIO()
                arguments = ["harnesslab", "generate", str(DEMO), "--out-dir", str(destination)]
                with (
                    patch.object(sys, "argv", arguments),
                    patch.object(Path, "replace", replace_with_pdf_failure),
                    redirect_stderr(error),
                ):
                    result = main()

                self.assertNotEqual(result, 0)
                self.assertIn(error_message, error.getvalue())
                self.assertEqual(
                    {path.name: path.read_bytes() for path in destination.iterdir()},
                    {**previous, unrelated.name: b"unrelated", **LOCK_METADATA},
                )

    def test_interrupted_replacements_restore_the_original_output_set(self):
        for had_outputs in (False, True):
            for point in ("after-svg", "before-pdf"):
                with self.subTest(had_outputs=had_outputs, point=point), tempfile.TemporaryDirectory() as temporary:
                    destination = Path(temporary)
                    previous = {name: f"old {name}".encode() for name in PRODUCTS} if had_outputs else {}
                    for name, content in previous.items():
                        (destination / name).write_bytes(content)
                    replace = Path.replace

                    def interrupt_replacement(source, target):
                        if source.parent.name != "previous":
                            if point == "after-svg" and source.name == "diagram.svg":
                                replace(source, target)
                                raise KeyboardInterrupt
                            if point == "before-pdf" and source.name == "diagram.pdf":
                                self.assertTrue((destination / "diagram.svg").read_bytes().startswith(b"<?xml"))
                                raise KeyboardInterrupt
                        return replace(source, target)

                    error = io.StringIO()
                    arguments = ["harnesslab", "generate", str(DEMO), "--out-dir", str(destination)]
                    with (
                        patch.object(sys, "argv", arguments),
                        patch.object(Path, "replace", interrupt_replacement),
                        redirect_stderr(error),
                    ):
                        try:
                            result = main()
                        except KeyboardInterrupt:
                            result = None

                    self.assertEqual(
                        {path.name: path.read_bytes() for path in destination.iterdir()},
                        {**previous, **LOCK_METADATA},
                    )
                    self.assertEqual(result, 130)
                    self.assertIn("interrupted", error.getvalue().lower())

    def test_interrupted_replacements_keep_backups_when_rollback_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary)
            existing = destination / "diagram.svg"
            existing.write_bytes(b"previous SVG")
            replace = Path.replace

            def interrupt_then_prevent_rollback(source, target):
                if source.parent.name == "previous" and source.name == "diagram.svg":
                    raise PermissionError("injected rollback failure")
                if source.name == "diagram.pdf":
                    raise KeyboardInterrupt
                return replace(source, target)

            error = io.StringIO()
            arguments = ["harnesslab", "generate", str(DEMO), "--out-dir", str(destination)]
            with (
                patch.object(sys, "argv", arguments),
                patch.object(Path, "replace", interrupt_then_prevent_rollback),
                redirect_stderr(error),
            ):
                try:
                    result = main()
                except KeyboardInterrupt:
                    result = None

            backups = list(destination.glob(".harnesslab-*/previous/diagram.svg"))
            self.assertEqual(len(backups), 1)
            self.assertIn(str(backups[0].parent), error.getvalue())
            self.assertEqual(backups[0].read_bytes(), b"previous SVG")
            self.assertNotEqual(result, 0)
            self.assertIn("injected rollback failure", error.getvalue())


    def test_invalid_source_date_epoch_is_concise(self):
        for epoch in ("tomorrow", "9" * 50):
            with self.subTest(epoch=epoch), tempfile.TemporaryDirectory() as temporary:
                destination = Path(temporary) / "generated"
                result = self.run_cli(
                    "generate", DEMO, "--out-dir", destination,
                    env={**os.environ, "SOURCE_DATE_EPOCH": epoch},
                )

                self.assertNotEqual(result.returncode, 0)
                self.assertIn("SOURCE_DATE_EPOCH", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertFalse(destination.exists())

    @unittest.skipUnless(os.name == "posix", "POSIX directory permissions required")
    def test_generate_in_a_write_search_only_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "write-search-only"
            destination.mkdir()
            destination.chmod(0o300)
            try:
                if os.access(destination, os.R_OK):
                    self.skipTest("The runner can bypass directory read permissions")
                result = self.run_cli("generate", DEMO, "--out-dir", destination)
                self.assertEqual(result.returncode, 0, result.stderr)
            finally:
                destination.chmod(0o700)

            self.assertEqual({path.name for path in destination.iterdir()}, OUTPUT_ENTRIES)

    @unittest.skipUnless(os.name == "posix", "POSIX lock file required")
    def test_lock_rejects_symlink_and_special_file_without_following(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            outside = root / "dangling-target"

            for entry in ("symlink", "fifo", "fifo-with-reader"):
                with self.subTest(entry=entry):
                    destination = root / entry
                    destination.mkdir()
                    previous = destination / "diagram.svg"
                    previous.write_bytes(b"previous SVG")
                    lock = destination / LOCK_FILE
                    reader = None
                    if entry == "symlink":
                        lock.symlink_to(outside)
                    else:
                        os.mkfifo(lock)
                        if entry == "fifo-with-reader":
                            reader = os.open(lock, os.O_RDONLY | os.O_NONBLOCK)
                    try:
                        result = self.run_cli("generate", DEMO, "--out-dir", destination)
                    finally:
                        if reader is not None:
                            os.close(reader)

                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(LOCK_FILE, result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertFalse(outside.exists())
                    self.assertEqual(previous.read_bytes(), b"previous SVG")
                    self.assertEqual(set(destination.iterdir()), {lock, previous})
                    if entry == "symlink":
                        self.assertEqual(lock.readlink(), outside)
                    else:
                        self.assertTrue(lock.is_fifo())


    def test_concurrent_publications_with_distinct_temp_settings_are_serialized(self):
        worker = '''
import os
from pathlib import Path
import sys
from tempfile import gettempdir
import time

from harnesslab.__main__ import main

assert Path(gettempdir()) == Path(os.environ['TMPDIR'])
role = sys.argv.pop(1)
destination = Path(sys.argv[-1])
if role == 'first':
    replace = Path.replace

    def fail_after_svg(source, target):
        if source.name == 'diagram.pdf' and Path(target) == destination / 'diagram.pdf':
            assert b'First publisher' in (destination / 'diagram.svg').read_bytes()
            print('first installed SVG', flush=True)
            assert sys.stdin.readline().strip() == 'fail'
            raise PermissionError('injected PDF replacement failure')
        return replace(source, target)

    Path.replace = fail_after_svg
else:
    sleep = time.sleep

    def observe_wait(seconds):
        time.sleep = sleep
        print('second is waiting', flush=True)
        return sleep(seconds)

    time.sleep = observe_wait

status = main()
print(f'{role} exit {status}', flush=True)
raise SystemExit(status)
'''
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            destination = root / 'output'
            destination.mkdir()
            for name in PRODUCTS:
                (destination / name).write_bytes(f'old {name}'.encode())

            publishers = {}
            for role in ('first', 'second'):
                temp = root / f'{role}-temp'
                temp.mkdir()
                fixture = json.loads(DEMO.read_bytes())
                fixture['modules'][0]['connectors'][0]['pins'][0]['label'] = f'{role.title()} publisher'
                source = root / f'{role}.json'
                source.write_text(json.dumps(fixture), encoding='utf-8')
                env = {**os.environ, 'TEMP': str(temp), 'TMP': str(temp), 'TMPDIR': str(temp),
                       'SOURCE_DATE_EPOCH': ''}
                publishers[role] = source, env

            reference = root / 'reference'
            source, env = publishers['second']
            result = self.run_cli('generate', source, '--out-dir', reference, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)

            def start(role):
                source, env = publishers[role]
                return subprocess.Popen(
                    [sys.executable, '-X', 'utf8', '-c', worker, role, 'generate',
                     str(source), '--out-dir', str(destination)],
                    cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, encoding='utf-8',
                )

            with ThreadPoolExecutor(max_workers=1) as reader:
                first = start('first')
                second = None
                try:
                    first_status = reader.submit(first.stdout.readline).result(timeout=10)
                    self.assertEqual(first_status.strip(), 'first installed SVG')
                    second = start('second')
                    second_status = reader.submit(second.stdout.readline).result(timeout=10)
                    _, first_error = first.communicate('fail\n', timeout=10)
                    _, second_error = second.communicate(timeout=10)
                finally:
                    for process in (first, second):
                        if process is not None and process.poll() is None:
                            process.kill()
                            process.wait(timeout=10)
                    for process in (first, second):
                        if process is not None:
                            for stream in (process.stdin, process.stdout, process.stderr):
                                stream.close()

            self.assertEqual(first.returncode, 1, first_error)
            self.assertIn('injected PDF replacement failure', first_error)
            self.assertEqual(second.returncode, 0, second_error)
            self.assertEqual({path.name for path in destination.iterdir()}, OUTPUT_ENTRIES)
            for name in sorted(PRODUCTS):
                self.assertTrue((destination / name).read_bytes() == (reference / name).read_bytes(), name)
            self.assertEqual(second_status.strip(), 'second is waiting')
