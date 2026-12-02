import argparse
import sys
from pathlib import Path

from assembler import (
    AssemblerError,
    ir_to_bytes,
    parse_yaml,
    translate_to_ir,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ассемблер учебной виртуальной машины, вариант 21"
    )

    parser.add_argument(
        "--input",
        required=True,
        help="Путь к исходному YAML-файлу",
    )

    parser.add_argument(
        "--output",
        required=True,
        help="Путь к выходному двоичному файлу",
    )

    parser.add_argument(
        "--test",
        action="store_true",
        help="Вывести машинные байты каждой команды",
    )

    return parser.parse_args(argv)


def assemble(
    input_path: Path,
    output_path: Path,
) -> tuple[list, list[bytes], bytes]:
    if input_path.resolve() == output_path.resolve():
        raise AssemblerError(
            "Входной и выходной файлы не должны совпадать"
        )

    commands = parse_yaml(input_path)
    intermediate = translate_to_ir(commands)

    encoded_commands = [
        ir_to_bytes(command) for command in intermediate
    ]

    binary_data = b"".join(encoded_commands)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(binary_data)

    return intermediate, encoded_commands, binary_data


def print_test_results(intermediate: list, encoded: list[bytes]) -> None:
    for command, encoded_command in zip(intermediate, encoded):
        hex_bytes = ", ".join(
            f"0x{byte:02X}" for byte in encoded_command
        )

        print(
            f"Тест (A={command['A']}, B={command['B']}, "
            f"C={command['C']}):"
        )

        print(hex_bytes)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    try:
        intermediate, encoded, binary_data = assemble(
            Path(args.input),
            Path(args.output),
        )
    except (AssemblerError, OSError, UnicodeError) as error:
        print(
            f"Ошибка ассемблирования: {error}",
            file=sys.stderr,
        )
        return 1

    if args.test:
        print_test_results(intermediate, encoded)

    print(
        f"Количество ассемблированных команд: {len(encoded)}"
    )
    print(
        f"Размер двоичного файла: {len(binary_data)} байт"
    )

    if not args.test:
        print("Успешно скомпилировано.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
