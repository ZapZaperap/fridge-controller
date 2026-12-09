"""Load configuration and private secret files without network access."""

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import stat
import tomllib


@dataclass(frozen=True)
class Config:
    host: str
    port: int
    username: str
    state_file: Path
    password: str = field(repr=False)
    topic: str = field(repr=False)


def secret_file(value) -> str:
    path = Path(value)
    if not path.is_absolute():
        raise ValueError("Secret paths must be absolute")
    metadata = path.lstat()
    if (
        not stat.S_ISREG(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) not in {0o600, 0o640}
        or metadata.st_uid not in {0, os.getuid()}
        or metadata.st_size > 4096
    ):
        raise ValueError("Secret file ownership, type, size, or mode is invalid")
    value = path.read_text().rstrip("\r\n")
    if not value or "\n" in value or "\r" in value:
        raise ValueError("Secret file must contain one nonempty line")
    return value


def load_config(path) -> Config:
    with Path(path).open("rb") as stream:
        data = tomllib.load(stream)
    expected = {
        "mqtt": {"host", "port", "username", "password_file"},
        "ntfy": {"topic_file"},
        "state": {"file"},
    }
    if set(data) != set(expected):
        raise ValueError("Invalid configuration sections")
    for section, keys in expected.items():
        if not isinstance(data[section], dict) or set(data[section]) != keys:
            raise ValueError("Invalid configuration keys")
    mqtt = data["mqtt"]
    for key in ("host", "username", "password_file"):
        if not isinstance(mqtt[key], str) or not mqtt[key]:
            raise ValueError("Invalid MQTT configuration")
    if type(mqtt["port"]) is not int or not 1 <= mqtt["port"] <= 65535:
        raise ValueError("Invalid MQTT port")
    for value in (data["ntfy"]["topic_file"], data["state"]["file"]):
        if not isinstance(value, str) or not value:
            raise ValueError("Invalid configuration path")
    state_file = Path(data["state"]["file"])
    if not state_file.is_absolute():
        raise ValueError("State path must be absolute")
    password = secret_file(mqtt["password_file"])
    topic = secret_file(data["ntfy"]["topic_file"])
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", topic):
        raise ValueError("Invalid notification topic")
    return Config(
        host=mqtt["host"], port=mqtt["port"], username=mqtt["username"],
        state_file=state_file, password=password, topic=topic,
    )
