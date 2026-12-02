
import re
from pathlib import Path


MIN_OPERAND = 0


class AssemblerError(ValueError):
    pass


SPECS = {
    "load_const": {
        "A": 14,
        "size": 5,
        "max_b": (1 << 22) - 1,
        "max_c": (1 << 7) - 1,
        "shift_b": 4,
        "shift_c": 26,
    },
    "read": {
        "A": 0,
        "size": 3,
        "max_b": (1 << 7) - 1,
        "max_c": (1 << 7) - 1,
        "shift_b": 4,
        "shift_c": 11,
    },
    "write": {
        "A": 4,
        "size": 5,
        "max_b": (1 << 7) - 1,
        "max_c": (1 << 25) - 1,
        "shift_b": 4,
        "shift_c": 11,
    },
    "sqrt": {
        "A": 9,
        "size": 3,
        "max_b": (1 << 7) - 1,
        "max_c": (1 << 7) - 1,
        "shift_b": 4,
        "shift_c": 11,
    },
}

_COMMAND_PATTERN = re.compile(
    r"-\s+name:\s*([A-Za-z_][A-Za-z0-9_]*)\s*"
)
_FIELD_PATTERN = re.compile(r"(b|c):\s*(-?\d+)\s*")


def _parse_command_start(
    line: str,
    current: dict[str, int | str] | None,
    commands: list[dict[str, int | str]],
) -> tuple[bool, dict[str, int | str] | None]:
    match = _COMMAND_PATTERN.fullmatch(line)

    if not match:
        return False, current

    if current is not None:
        commands.append(current)

    return True, {"name": match.group(1)}


def _parse_operand_line(
    line: str,
    line_number: int,
    current: dict[str, int | str] | None,
) -> tuple[bool, dict[str, int | str] | None]:
    match = _FIELD_PATTERN.fullmatch(line)

    if not match:
        return False, current

    if current is None:
        raise AssemblerError(
            f"Строка {line_number}: поле указано до команды"
        )

    field_name = match.group(1)

    if field_name in current:
        raise AssemblerError(
            f"Строка {line_number}: поле '{field_name}' повторяется"
        )

    current[field_name] = int(match.group(2))
    return True, current


def _parse_yaml_line(
    raw_line: str,
    line_number: int,
    current: dict[str, int | str] | None,
    commands: list[dict[str, int | str]],
) -> dict[str, int | str] | None:
    line = raw_line.split("#", maxsplit=1)[0].strip()

    if not line:
        return current

    matched, current = _parse_command_start(
        line, current, commands
    )

    if matched:
        return current

    matched, current = _parse_operand_line(
        line, line_number, current
    )

    if matched:
        return current

    raise AssemblerError(
        f"Строка {line_number}: некорректная запись: {raw_line.strip()}"
    )


def parse_yaml(filepath: str | Path) -> list[dict[str, int | str]]:
    path = Path(filepath)

    if not path.is_file():
        raise FileNotFoundError(f"Файл не найден: {path}")

    commands: list[dict[str, int | str]] = []
    current = None
    lines = path.read_text(encoding="utf-8").splitlines()

    for line_number, raw_line in enumerate(lines, start=1):
        current = _parse_yaml_line(
            raw_line, line_number, current, commands
        )

    if current is not None:
        commands.append(current)

    if not commands:
        raise AssemblerError("Входной файл не содержит команд")

    return commands


def _validate_operand(
    command_name: str,
    field_name: str,
    value: object,
    maximum: int,
) -> int:
    if type(value) is not int:
        raise AssemblerError(
            f"Команда '{command_name}': поле {field_name} "
            f"должно быть целым"
        )

    if value < MIN_OPERAND or value > maximum:
        raise AssemblerError(
            f"Команда '{command_name}': поле {field_name} должно быть "
            f"в диапазоне от {MIN_OPERAND} до {maximum}"
        )

    return value


def _validate_command_fields(
    command: dict[str, object],
    name: str,
) -> None:
    unknown_fields = set(command) - {"name", "b", "c"}

    if unknown_fields:
        fields = ", ".join(sorted(str(item) for item in unknown_fields))
        raise AssemblerError(
            f"Команда '{name}': неизвестные поля: {fields}"
        )

    missing_fields = {"b", "c"} - set(command)

    if missing_fields:
        fields = ", ".join(sorted(missing_fields))
        raise AssemblerError(
            f"Команда '{name}': отсутствуют обязательные поля: {fields}"
        )


def _translate_command(
    command: dict[str, object],
    number: int,
) -> dict[str, int | str]:
    name = command.get("name")

    if not isinstance(name, str) or name not in SPECS:
        raise AssemblerError(
            f"Команда {number}: неизвестная команда {name!r}"
        )

    _validate_command_fields(command, name)
    spec = SPECS[name]

    operand_b = _validate_operand(
        name, "B", command["b"], spec["max_b"]
    )
    operand_c = _validate_operand(
        name, "C", command["c"], spec["max_c"]
    )

    return {
        "name": name,
        "A": spec["A"],
        "B": operand_b,
        "C": operand_c,
        "size": spec["size"],
        "shift_b": spec["shift_b"],
        "shift_c": spec["shift_c"],
    }


def translate_to_ir(
    commands: list[dict[str, object]],
) -> list[dict[str, int | str]]:
    if not isinstance(commands, list) or not commands:
        raise AssemblerError("Список команд пуст или имеет неверный тип")

    intermediate = []

    for number, command in enumerate(commands, start=1):
        if not isinstance(command, dict):
            raise AssemblerError(
                f"Команда {number} должна быть объектом"
            )

        intermediate.append(_translate_command(command, number))

    return intermediate


def _validate_ir_metadata(
    command: dict[str, object],
    name: str,
    spec: dict[str, int],
) -> None:
    expected_values = {
        "A": spec["A"],
        "size": spec["size"],
        "shift_b": spec["shift_b"],
        "shift_c": spec["shift_c"],
    }

    for field_name, expected in expected_values.items():
        actual = command.get(field_name)

        if type(actual) is not int or actual != expected:
            raise AssemblerError(
                f"Команда '{name}': некорректное значение "
                f"поля {field_name}"
            )


def _encode_instruction(
    spec: dict[str, int],
    operand_b: int,
    operand_c: int,
) -> bytes:
    machine_value = (
        spec["A"]
        | (operand_b << spec["shift_b"])
        | (operand_c << spec["shift_c"])
    )

    return machine_value.to_bytes(
        spec["size"],
        byteorder="little",
    )


def ir_to_bytes(ir_command: dict[str, object]) -> bytes:
    if not isinstance(ir_command, dict):
        raise AssemblerError(
            "Промежуточная команда должна быть объектом"
        )

    name = ir_command.get("name")

    if not isinstance(name, str) or name not in SPECS:
        raise AssemblerError(
            f"Неизвестная команда в IR: {name!r}"
        )

    spec = SPECS[name]
    _validate_ir_metadata(ir_command, name, spec)

    operand_b = _validate_operand(
        name, "B", ir_command.get("B"), spec["max_b"]
    )
    operand_c = _validate_operand(
        name, "C", ir_command.get("C"), spec["max_c"]
    )

    return _encode_instruction(spec, operand_b, operand_c)
