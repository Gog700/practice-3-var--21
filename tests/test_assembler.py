import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
INPUT_PATH = ROOT_DIR / "programs" / "test.yaml"
MAIN_PATH = SRC_DIR / "main.py"

sys.path.insert(0, str(SRC_DIR))

from assembler import (
    AssemblerError,
    SPECS,
    ir_to_bytes,
    parse_yaml,
    translate_to_ir,
)


EXPECTED_COMMANDS = (
    bytes([0x3E, 0x0A, 0x00, 0x08, 0x00]),
    bytes([0xE0, 0x40, 0x01]),
    bytes([0x14, 0x43, 0x05, 0x00, 0x00]),
    bytes([0x49, 0x51, 0x02]),
)

EXPECTED_BINARY = b"".join(EXPECTED_COMMANDS)


def run_cli(
    input_path: Path,
    output_path: Path,
    test_mode: bool = False,
) -> subprocess.CompletedProcess[str]:
    command = [
        sys.executable,
        str(MAIN_PATH),
        "--input",
        str(input_path),
        "--output",
        str(output_path),
    ]

    if test_mode:
        command.append("--test")

    return subprocess.run(
        command,
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        check=False,
    )


class TestAssembler(unittest.TestCase):

    def setUp(self) -> None:
        self.commands = parse_yaml(INPUT_PATH)
        self.intermediate = translate_to_ir(self.commands)

    def test_parser_reads_all_commands(self) -> None:
        self.assertEqual(len(self.commands), 4)

        self.assertEqual(
            [item["name"] for item in self.commands],
            ["load_const", "read", "write", "sqrt"],
        )

    def test_encoding_matches_specification(self) -> None:
        actual = tuple(
            ir_to_bytes(command) for command in self.intermediate
        )

        self.assertEqual(actual, EXPECTED_COMMANDS)

    def test_full_binary_has_expected_size(self) -> None:
        actual = b"".join(
            ir_to_bytes(command) for command in self.intermediate
        )

        self.assertEqual(actual, EXPECTED_BINARY)
        self.assertEqual(len(actual), 16)
        self.assertEqual(len(self.intermediate), 4)

    def test_zero_and_maximum_operands_are_valid(self) -> None:
        for name, spec in SPECS.items():
            command = {
                "name": name,
                "b": spec["max_b"],
                "c": spec["max_c"],
            }

            with self.subTest(command=name):
                result = translate_to_ir([command])

                self.assertEqual(
                    len(ir_to_bytes(result[0])),
                    spec["size"],
                )

    def test_negative_and_overflow_operands_are_rejected(self) -> None:
        for name, spec in SPECS.items():
            for field, maximum in (
                ("b", spec["max_b"]),
                ("c", spec["max_c"]),
            ):
                for invalid in (-1, maximum + 1):
                    command = {
                        "name": name,
                        "b": 0,
                        "c": 0,
                    }

                    command[field] = invalid

                    with self.subTest(name=name, field=field):
                        with self.assertRaises(AssemblerError):
                            translate_to_ir([command])

    def test_missing_operands_are_rejected(self) -> None:
        for missing in ("b", "c"):
            command = {
                "name": "load_const",
                "b": 1,
                "c": 2,
            }

            del command[missing]

            with self.subTest(field=missing):
                with self.assertRaises(AssemblerError):
                    translate_to_ir([command])

    def test_unknown_command_is_rejected(self) -> None:
        command = {
            "name": "unknown",
            "b": 0,
            "c": 0,
        }

        with self.assertRaises(AssemblerError):
            translate_to_ir([command])

    def test_non_integer_operand_is_rejected(self) -> None:
        for value in ("12", True, 1.5):
            command = {
                "name": "read",
                "b": value,
                "c": 0,
            }

            with self.subTest(value=value):
                with self.assertRaises(AssemblerError):
                    translate_to_ir([command])

    def test_cli_test_mode_writes_binary_and_prints_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "test.bin"

            result = run_cli(
                INPUT_PATH,
                output_path,
                test_mode=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)

            self.assertIn(
                "Количество ассемблированных команд: 4",
                result.stdout,
            )

            self.assertIn(
                "Размер двоичного файла: 16 байт",
                result.stdout,
            )

            self.assertEqual(
                output_path.read_bytes(),
                EXPECTED_BINARY,
            )

            for expected in EXPECTED_COMMANDS:
                line = ", ".join(
                    f"0x{byte:02X}" for byte in expected
                )

                self.assertIn(line, result.stdout)

    def test_cli_normal_mode_writes_binary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "normal.bin"

            result = run_cli(INPUT_PATH, output_path)

            self.assertEqual(result.returncode, 0, result.stderr)

            self.assertIn(
                "Количество ассемблированных команд: 4",
                result.stdout,
            )

            self.assertIn(
                "Размер двоичного файла: 16 байт",
                result.stdout,
            )

            self.assertIn(
                "Успешно скомпилировано.",
                result.stdout,
            )

            self.assertEqual(
                output_path.read_bytes(),
                EXPECTED_BINARY,
            )

    def test_cli_reports_invalid_input(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "invalid.yaml"
            output_path = Path(directory) / "invalid.bin"

            source.write_text(
                "- name: load_const\n  b: -1\n  c: 2\n",
                encoding="utf-8",
            )

            result = run_cli(source, output_path)

            self.assertEqual(result.returncode, 1)

            self.assertIn(
                "Ошибка ассемблирования:",
                result.stderr,
            )

            self.assertFalse(output_path.exists())


if __name__ == "__main__":
    unittest.main()
