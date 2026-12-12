"""BLK 编解码：唯一允许 `from blk... import` 的地方。

对外只暴露 section 级操作，上层不感知 BLK 库的类型系统。
"""

from __future__ import annotations

from io import BytesIO, StringIO

from .bootstrap import ensure

ensure()

import construct as ct  # noqa: E402

from blk.binary import compose_fat, compose_slim, compose_slim_zst, compose_slim_zst_dict  # noqa: E402
from blk.binary import NamesFile, serialize_fat  # noqa: E402
from blk.binary.error import ComposeError  # noqa: E402
from blk.text import serialize  # noqa: E402
from blk.text.dialect import StrictDialect  # noqa: E402
from blk.types import Bool, Int, Name, Str  # noqa: E402

_NAME_BYTES = ct.Prefixed(ct.VarInt, ct.GreedyBytes).compile()


def _shared_names(raw: bytes) -> NamesFile:
    """解码归档的共享名字表，保持索引顺序。"""
    try:
        stream = BytesIO(raw)
        table_digest = ct.stream_read(stream, 8)
        dictionary_digest = ct.stream_read(stream, 32)
        import zstandard

        with zstandard.ZstdDecompressor().stream_reader(stream) as decoded:
            count = ct.VarInt.parse_stream(decoded)
            if count == 0:
                return NamesFile(table_digest, dictionary_digest, ())
            data = _NAME_BYTES.parse_stream(decoded)
        if count > len(data):
            raise ValueError("共享名字表被截断")
        names = data.split(b"\0", count)
        if len(names) != count + 1:
            raise ValueError("共享名字表被截断")
        return NamesFile(table_digest, dictionary_digest,
                         [Name.of(name) for name in names[:-1]])
    except (ct.ConstructError, ValueError, zstandard.ZstdError) as error:  # type: ignore[name-defined]
        raise ComposeError(str(error)) from error


def decode_archive(archive, entry_name: str, *, top_level=None):
    """把归档里的一个 BLK 条目解成 section（支持 fat/slim/slim+zst/字典压缩）。"""
    cache = getattr(archive, "_blk_decode_cache", None)
    if cache is None:
        entries = {entry.name: entry for entry in archive.entries}
        names = _shared_names(archive.read(entries["nm"])) if "nm" in entries else None
        cache = (entries, names, {})
        archive._blk_decode_cache = cache
    entries, names, decompressors = cache
    data = archive.read(entries[entry_name])
    stream = BytesIO(data)
    if data[0] in (3, 4, 5) and names is None:
        raise ValueError("该 BLK 是 slim 编码，但归档缺少共享名字表（nm）")
    if data[0] == 5:
        import zstandard

        dict_name = names.dict_digest.hex() + ".dict"
        if dict_name not in entries:
            raise ValueError("字典压缩的 BLK 缺少声明的字典文件")
        if dict_name not in decompressors:
            dictionary = zstandard.ZstdCompressionDict(archive.read(entries[dict_name]))
            decompressors[dict_name] = zstandard.ZstdDecompressor(dict_data=dictionary)
        return compose_slim_zst_dict(names.names, stream, decompressors[dict_name],
                                     top_level=top_level)
    if data[0] == 4:
        import zstandard

        return compose_slim_zst(names.names, stream, zstandard.ZstdDecompressor(),
                                top_level=top_level)
    if data[0] == 3:
        return compose_slim(names.names, stream, top_level=top_level)
    if data[0] == 1:
        return compose_fat(stream, top_level=top_level)
    raise ValueError(f"无法识别的 BLK 编码：{data[0]}")


def section_from_fat(blob: bytes):
    """数据包里的任务正文：未压缩 fat BLK。"""
    return compose_fat(BytesIO(blob))


def to_fat_bytes(section) -> bytes:
    buffer = BytesIO()
    serialize_fat(section, buffer)
    return buffer.getvalue()


def to_text(section) -> str:
    out = StringIO()
    serialize(section, out, dialect=StrictDialect)
    return out.getvalue()


def pairs(node):
    """遍历 BLK 节点的全部 pair（同名键会被合并，不能按下标取）。"""
    if hasattr(node, "pairs"):
        return list(node.pairs())
    if isinstance(node, dict):
        return list(node.items())
    return []


def first(section, name, default=None):
    try:
        values = section[name]
    except (KeyError, IndexError, TypeError):
        return default
    return values[0] if values else default


def as_int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def put(section, name: str, value) -> None:
    section[Name.of(name)] = [value]


def put_str(section, name: str, value: str) -> None:
    put(section, name, Str(value))


def put_int(section, name: str, value: int) -> None:
    put(section, name, Int(value))


def put_bool(section, name: str, value: bool) -> None:
    put(section, name, Bool(1 if value else 0))


def append_str(section, name: str, value: str) -> None:
    """追加一个同名键：BLK 允许重复键，`modification:t=` 这类就是多条。"""
    if not value:
        return
    existing = {str(item) for item in section[name]} if name in section else set()
    if value in existing:
        return
    section.append(Name.of(name), Str(value))


def unique_name(group, stem: str) -> str:
    existing = {str(first(unit, "name") or "") for unit in group}
    if stem not in existing:
        return stem
    for index in range(2, 999):
        candidate = f"{stem}_{index}"
        if candidate not in existing:
            return candidate
    return stem


__all__ = ["decode_archive", "section_from_fat", "to_fat_bytes", "to_text", "pairs",
           "first", "as_int", "put", "put_str", "put_int", "put_bool", "append_str",
           "unique_name",
           "ComposeError"]
