from io import BytesIO
from hashlib import sha1, sha256
from collections import OrderedDict
from struct import Struct, error as StructError
from typing import (Any, BinaryIO, Callable, Container, Iterable, Mapping, MutableSequence, NamedTuple, Optional,
                    OrderedDict as ODict, Sequence, Tuple, Type, TypeVar, Union)
import construct as ct
from construct import len_, this
from zstandard import FLUSH_FRAME, ZstdCompressor, ZstdDecompressor, ZstdError
from blk.types import (Bool, Color, DictSection, Float, Float2, Float3, Float4, Float12, Int, Int2, Int3, Int4, Long, Name,
                       Parameter, Section, Str, UByte, Var, Value, false, true)
from .constants import BlkType, codes_types_map, types_codes_map
from .error import ComposeError, SerializeError
from .typed_named_tuple import TypedNamedTuple

__all__ = [
    'Fat',
    'InvNames',
    'NamesFile',
    'compose_fat',
    'compose_names',
    'compose_partial_fat',
    'compose_partial_fat_zst',
    'compose_partial_names',
    'compose_partial_slim',
    'compose_partial_slim_zst',
    'compose_slim',
    'compose_slim_zst',
    'compose_slim_zst_dict',
    'serialize_fat',
    'serialize_fat_zst',
    'serialize_partial_fat',
    'serialize_slim',
    'serialize_names',
    'serialize_partial_names',
    'serialize_partial_slim',
    'serialize_slim_zst',
    'serialize_slim_zst_dict',
]

RawCString = ct.NullTerminated(ct.GreedyBytes).compile()

NameCon = ct.ExprAdapter(
    RawCString,
    lambda obj, ctx: Name.of(obj),
    lambda obj, ctx: obj.encode()
).compile()

String = ct.ExprAdapter(
    RawCString,
    lambda obj, ctx: Str.of(obj),
    lambda obj, ctx: obj.encode()
).compile()

types_cons_map = {
    UByte: ct.Byte.compile(),
    Int: ct.Int32sl.compile(),
    Long: ct.Int64sl.compile(),
    Float: ct.Float32l.compile(),
    Bool: ct.Int32ul.compile(),
}

types_cons_map[Color] = ct.ExprSymmetricAdapter(
    (types_cons_map[Color.type])[Color.size],
    lambda o, _: tuple(reversed(o[:-1])) + (o[-1], ),
).compile()

for c in (Float12, Float4, Float3, Float2, Int4, Int3, Int2):
    types_cons_map[c] = (types_cons_map[c.type])[c.size].compile()

NamesCon = ct.FocusedSeq(
    'names',
    'names_count' / ct.Rebuild(ct.VarInt, ct.len_(ct.this.names)),
    'names' / ct.If(this.names_count,
                    ct.Prefixed(ct.VarInt, NameCon[ct.this.names_count]))
).compile()

NameStr = Union[Name, Str]
NamesSeq = Sequence[NameStr]
NamesIt = Iterable[NameStr]
NamesMap = ODict[NameStr, int]


class InvNames(OrderedDict):
    """Name => name_id"""

    def __init__(self, names: Iterable[Union[Name, Str]] = None) -> None:
        super().__init__()
        if names:
            for i, name in enumerate(names):
                self[name] = i

    @classmethod
    def of(cls, section: DictSection, include_strings: bool = True) -> 'InvNames':
        inst = InvNames()
        inst.update_(section, include_strings)
        return inst

    def update_(self, section: DictSection, include_strings: bool):
        self.add_names(section)
        if include_strings:
            self.add_strings(section)

    def add_names(self, section: DictSection):
        for name in section.names():
            if name not in self:
                self[name] = len(self)

    def add_strings(self, section: DictSection):
        for item in section.bfs_sorted_pairs():
            value = item[1]
            if isinstance(value, Str):
                if value not in self:
                    self[value] = len(self)


class NamesAdapter(ct.Adapter):
    def _decode(self, obj: Optional[NamesSeq], context: Container, path: str) -> NamesSeq:
        return () if obj is None else obj

    def _encode(self, obj: NamesMap, context: Container, path: str) -> NamesIt:
        return obj.keys()


Names = NamesAdapter(NamesCon)

TaggedOffset = ct.ByteSwapped(ct.Bitwise(ct.Sequence(ct.Bit, ct.BitsInteger(31)))).compile()


class ParamInfo(NamedTuple):
    name_id: int
    type_id: int
    data: bytes


ParamInfoCon = TypedNamedTuple(
    ParamInfo,
    ct.Sequence(
        'name_id' / ct.Int24ul,
        'type_id' / ct.Byte,
        'data' / ct.Bytes(4)
    )
).compile()

_PARAMETER_RECORD = Struct('<I4s')
_PARAMETER_BATCH_SIZE = 4096
_NAME_ID_MASK = 0xffffff
_UNSIGNED32 = Struct('<I')
_INLINE_SCALARS = {Int: Struct('<i'), Float: Struct('<f'), Bool: _UNSIGNED32}


class ParameterTable(ct.Construct):
    """Read and write fixed-width FAT records in bounded batches."""

    def _parse(self, stream, context, path):
        if context._params.get("packed_parameters", False):
            packed = bytearray()
            for start in range(0, context.params_count, _PARAMETER_BATCH_SIZE):
                count = min(_PARAMETER_BATCH_SIZE, context.params_count - start)
                packed.extend(ct.stream_read(stream, count * _PARAMETER_RECORD.size, path))
            return memoryview(packed)
        records = ct.ListContainer()
        for start in range(0, context.params_count, _PARAMETER_BATCH_SIZE):
            count = min(_PARAMETER_BATCH_SIZE, context.params_count - start)
            data = ct.stream_read(stream, count * _PARAMETER_RECORD.size)
            records.extend(ParamInfo(packed & _NAME_ID_MASK, packed >> 24, value)
                           for packed, value in _PARAMETER_RECORD.iter_unpack(data))
        return records

    def _build(self, obj, stream, context, path):
        for start in range(0, len(obj), _PARAMETER_BATCH_SIZE):
            records = obj[start:start + _PARAMETER_BATCH_SIZE]
            data = bytearray(len(records) * _PARAMETER_RECORD.size)
            for index, (name_id, type_id, value) in enumerate(records):
                if not (0 <= name_id <= _NAME_ID_MASK and 0 <= type_id <= 255
                        and isinstance(value, (bytes, bytearray)) and len(value) == 4):
                    raise ct.ValidationError('Invalid BLK parameter record', path=path)
                _PARAMETER_RECORD.pack_into(data, index * _PARAMETER_RECORD.size,
                                            name_id | (type_id << 24), value)
            ct.stream_write(stream, bytes(data), len(data))
        return obj

Id_of_root = None


class BlockInfo(NamedTuple):
    name_id: int
    params_count: int
    blocks_count: int
    block_offset: Optional[int]


BlockInfoCon = TypedNamedTuple(
    BlockInfo,
    ct.Sequence(
        'name_id' / ct.ExprAdapter(
            ct.VarInt,
            lambda obj, ctx: obj - 1 if obj else Id_of_root,
            lambda obj, ctx: 0 if obj is Name.of_root else obj + 1
        ),
        'params_count' / ct.VarInt,
        'blocks_count' / ct.VarInt,
        'block_offset' / ct.IfThenElse(this.blocks_count > 0, ct.VarInt, ct.Computed(None))
    )
).compile()

def _read_block_varint(stream, path):
    byte = stream.read(1)
    if not byte:
        raise ct.StreamError("Truncated BLK block descriptor", path=path)
    value = byte[0]
    if value < 128:
        return value
    value &= 127
    shift = 7
    while True:
        byte = stream.read(1)
        if not byte:
            raise ct.StreamError("Truncated BLK block descriptor", path=path)
        part = byte[0]
        value |= (part & 127) << shift
        if part < 128:
            return value
        shift += 7


def _append_block_varint(output, value):
    while value >= 128:
        output.append((value & 127) | 128)
        value >>= 7
    output.append(value)


class BlockInfoTable(ct.Construct):
    def _parse(self, stream, context, path):
        blocks = ct.ListContainer()
        for _ in range(context.blocks_count):
            name_id = _read_block_varint(stream, path)
            params = _read_block_varint(stream, path)
            children = _read_block_varint(stream, path)
            offset = _read_block_varint(stream, path) if children else None
            blocks.append(BlockInfo(name_id - 1 if name_id else Id_of_root, params, children, offset))
        return blocks

    def _build(self, obj, stream, context, path):
        output = bytearray()
        for name_id, params, children, offset in obj:
            try:
                _append_block_varint(output, 0 if name_id is Name.of_root else name_id + 1)
                _append_block_varint(output, params)
                _append_block_varint(output, children)
                if children:
                    _append_block_varint(output, offset)
            except (TypeError, ValueError, OverflowError) as error:
                raise ct.ValidationError("Invalid BLK block descriptor", path=path) from error
        ct.stream_write(stream, bytes(output), len(output), path)
        return obj


BlockCon = """Структура файла, за исключением таблицы имен имен""" * ct.Struct(
    'blocks_count' / ct.Rebuild(ct.VarInt, len_(this.blocks)),
    'params_count' / ct.Rebuild(ct.VarInt, len_(this.params)),
    'params_data' / ct.Prefixed(ct.VarInt, ct.GreedyBytes),
    'params' / ParameterTable(),
    'blocks' / BlockInfoTable(),
).compile()

Pair = Tuple[Name, Value]
LongValue = Union[Str, Float12, Float4, Float3, Float2, Int4, Int3, Int2, Long]
LongValueType = Union[Type[Str], Type[Float12], Type[Float4], Type[Float3], Type[Float2], Type[Int4], Type[Int3], Type[Int2],
                      Type[Long]]
ParametersMap = ODict[Union[Name, LongValue], int]
ValuesMap = Mapping[LongValueType, ParametersMap]
ParameterInfo = Tuple[int, int, bytes]
ParameterInfos = MutableSequence[ParameterInfo]
BlockInfoT = Tuple[int, int, int, Optional[int]]
BlockInfos = MutableSequence[BlockInfoT]
ParameterT = Tuple[Name, Parameter]
Parameters = MutableSequence[ParameterT]
SectionT = Tuple[Optional[Name], DictSection]
Sections = MutableSequence[SectionT]
T = TypeVar('T')
VT = Union[T, Callable[[ct.Container], T]]


class BlockAdapter(ct.Adapter):
    def __init__(self, subcon,
                 names_or_inv_names: VT[Union[NamesSeq, NamesIt, InvNames]],
                 strings_in_names: VT[bool] = False,
                 external_names: VT[bool] = False,
                 *, top_level: Optional[Union[str, Iterable[str]]] = None
                 ):
        """
        names: int => Name для разбора
        inv_names: Name => int для построения
        """

        super().__init__(subcon)
        self.params_data: BytesIO = ...

        self.names_or_inv_names = names_or_inv_names
        self.strings_in_names = strings_in_names
        self._strings_in_names: bool = ...
        self.external_names = external_names
        self.top_level = (None if top_level is None else frozenset(
            (top_level,) if isinstance(top_level, str) else top_level))

    def parse_params_data(self, con: ct.Construct, offset) -> Any:
        self.params_data.seek(offset)
        return con.parse_stream(self.params_data)

    def build_params_data(self, con: ct.Construct, value) -> int:
        offset = self.params_data.tell()
        con.build_stream(value, self.params_data)
        return offset

    def _decode(self, obj: ct.Container, context, path) -> DictSection:
        names: NamesSeq = ct.evaluate(self.names_or_inv_names, context)

        self.params_data = BytesIO(obj.params_data)
        strings = {}

        def children(block):
            if block.blocks_count:
                return range(block.block_offset, block.block_offset + block.blocks_count)
            return ()

        def name_of(block):
            return Name.of_root if block.name_id is Id_of_root else names[block.name_id]

        selected = None
        root_children = children(obj.blocks[0])
        if self.top_level is not None:
            root_children = tuple(i for i in root_children if name_of(obj.blocks[i]) in self.top_level)
            selected = {0, *root_children}
            pending = list(root_children)
            while pending:
                for i in children(obj.blocks[pending.pop()]):
                    if i not in selected:
                        selected.add(i)
                        pending.append(i)

        blocks = ([DictSection() for _ in obj.blocks] if selected is None
                  else {i: DictSection() for i in selected})
        packed_parameters = isinstance(obj.params, memoryview)
        offset = 0
        for i, block in enumerate(obj.blocks):
            end = offset + block.params_count
            if selected is None or i in selected:
                section = blocks[i]
                if packed_parameters:
                    stride = _PARAMETER_RECORD.size
                    packed = obj.params[offset * stride:end * stride]
                    records = ((tag & _NAME_ID_MASK, tag >> 24, value)
                               for tag, value in _PARAMETER_RECORD.iter_unpack(packed))
                else:
                    records = obj.params[offset:end]
                for name_id, type_id, data in records:
                    name = names[name_id]
                    if i == 0 and self.top_level is not None and name not in self.top_level:
                        continue
                    cls = codes_types_map[type_id]
                    if cls is Str:
                        packed, = _UNSIGNED32.unpack(data)
                        value = strings.get(packed)
                        if value is None:
                            index = packed & 0x7fffffff
                            if packed & 0x80000000:
                                value = Str(names[index])
                            else:
                                terminator = obj.params_data.find(b'\x00', index)
                                if terminator < 0:
                                    raise ct.StreamError('BLK string is missing its terminator', path=path)
                                value = Str.of(obj.params_data[index:terminator])
                            strings[packed] = value
                    elif cls in (Float12, Float4, Float3, Float2, Int4, Int3, Int2, Long):
                        index, = _UNSIGNED32.unpack(data)
                        value = cls(self.parse_params_data(types_cons_map[cls], index))
                    elif cls in (Int, Float):
                        number, = _INLINE_SCALARS[cls].unpack(data)
                        value = cls(number)
                    elif cls is Bool:
                        number, = _UNSIGNED32.unpack(data)
                        value = true if number else false
                    elif cls is Color:
                        value = cls(types_cons_map[cls].parse(data))
                    section.append(name, value)
                for child in (root_children if i == 0 else children(block)):
                    section.append(name_of(obj.blocks[child]), blocks[child])
            offset = end
        return blocks[0]

    def _encode(self, obj: DictSection, context, path) -> ct.Container:
        inv_names: InvNames = ct.evaluate(self.names_or_inv_names, context)
        self._strings_in_names = ct.evaluate(self.strings_in_names, context)
        external_names = ct.evaluate(self.external_names, context)
        if external_names:
            inv_names.update_(obj, include_strings=True)

        self.params_data = BytesIO()
        params: ParameterInfos = []
        blocks: BlockInfos = []
        block_offset_var = Var(0)

        values_maps: ValuesMap = dict((cls, OrderedDict())
                                      for cls in (Str, Float12, Float4, Float3, Float2, Int2, Int3, Int4, Long))
        """value -> offset"""

        if not self._strings_in_names:
            map_ = values_maps[Str]
            for _, value in obj.bfs_sorted_pairs():
                if isinstance(value, Str) and (value not in map_):
                    map_[value] = self.params_data.tell()
                    self.params_data.write(value.encode() + b'\x00')

            pos = self.params_data.tell()
            pad = -pos % 4
            self.params_data.write(b'\x00'*pad)

        for item in obj.bfs_sorted_pairs():
            self.build_item(item, inv_names, values_maps, params, blocks, block_offset_var)

        return {
            'params_data': self.params_data.getvalue(),
            'params': params,
            'blocks': blocks
        }

    def build_item(self, item: Pair, inv_names: NamesMap, values_maps: ValuesMap,
                   params: ParameterInfos, blocks: BlockInfos, block_offset_var: Var):
        name, value = item
        name_id = inv_names.get(name, Name.of_root)

        if isinstance(value, Parameter):
            cls = value.__class__
            code = types_codes_map[cls]

            if cls is Str:
                if self._strings_in_names:
                    map_ = inv_names
                    tag = 1
                else:
                    map_ = values_maps[cls]
                    tag = 0
                offset = map_[value]
                if not 0 <= offset < 1 << 31:
                    raise ct.FormatFieldError('BLK string offset exceeds 31 bits')
                data = _UNSIGNED32.pack((tag << 31) | offset)
            else:
                con = types_cons_map[cls]
                if cls in (Float12, Float4, Float3, Float2, Int4, Int3, Int2, Long):
                    map_ = values_maps[cls]
                    if value not in map_:
                        map_[value] = self.build_params_data(con, value)
                    offset = map_[value]
                    data = _UNSIGNED32.pack(offset)
                elif cls in _INLINE_SCALARS:
                    try:
                        data = _INLINE_SCALARS[cls].pack(value)
                    except (StructError, OverflowError) as error:
                        raise ct.FormatFieldError(str(error)) from error
                elif cls is Color:
                    data = con.build(value)

            params.append((name_id, code, data))

        elif isinstance(value, Section):
            params_count, blocks_count = value.size()

            if not blocks_count:
                block_offset = None
            else:
                if name_id is Name.of_root:  # root
                    block_offset_var.value = 1
                block_offset = block_offset_var.value
                block_offset_var.value += blocks_count
            blocks.append((name_id, params_count, blocks_count, block_offset))


Fat = ct.FocusedSeq(
    'block',
    'header' / ct.Const(BlkType.FAT, ct.Byte),
    'names' / ct.Rebuild(Names, lambda ctx: InvNames.of(ctx.block, ctx._params.strings_in_names)),
    'block' / BlockAdapter(BlockCon, this.names, lambda ctx: ctx._params.strings_in_names),
)

Slim = ct.FocusedSeq(
    'block',
    'header' / ct.Const(BlkType.SLIM, ct.Byte),
    'names' / ct.Rebuild(Names, {}),
    'block' / BlockAdapter(BlockCon, lambda ctx: ctx._params.names_or_inv_names, True, True),
)


def _read_inline_names(stream):
    count = ct.VarInt.parse_stream(stream)
    if not count:
        return ()
    size = ct.VarInt.parse_stream(stream)
    path = '(parsing) -> names'
    if count > size:
        raise ct.StreamError('BLK name table cannot contain the declared number of names', path=path)
    data = ct.stream_read(stream, size, path)
    parts = data.split(b'\x00', count)
    if len(parts) != count + 1:
        raise ct.StreamError('BLK name table is missing a terminator', path=path)
    # Prefixed tables consume the declared extent even if padding follows the
    # last name. Decode only the declared names, as in the original reader.
    return [Name.of(name) for name in parts[:-1]]


def compose_partial_fat(istream: BinaryIO, *, top_level=None) -> DictSection:
    """
    Сборка секции из потока со встроенными именами.
    Входной поток не содержит первого байта 0x01.

    :param istream: входной поток
    :return: секция
    :raises ComposeError: ошибка при распаковке
    """

    try:
        names = _read_inline_names(istream)
        return BlockAdapter(BlockCon, names, top_level=top_level).parse_stream(
            istream, packed_parameters=True)
    except (TypeError, ValueError, ct.ConstructError) as e:
        raise ComposeError(str(e))


def compose_partial_fat_zst(istream: BinaryIO, dctx: ZstdDecompressor) -> DictSection:
    """
    Сборка секции из потока со встроенными именами.
    Входной поток не содержит первого байта 0x02.

    :param istream: входной поток
    :param dctx: декомпрессор
    :return: секция
    :raises ComposeError: ошибка при распаковке
    """

    try:
        size = ct.Int24ul.parse_stream(istream)
        zstd_istream = dctx.stream_reader(istream)
        return compose_fat(zstd_istream)
    except (ct.ConstructError, ZstdError) as e:
        raise ComposeError(str(e))


def compose_fat(istream: BinaryIO, *, top_level=None) -> DictSection:
    try:
        ct.Const(BlkType.FAT, ct.Byte).parse_stream(istream)
    except ct.ConstructError as e:
        raise ComposeError(str(e))

    return compose_partial_fat(istream, top_level=top_level)


# todo: remove
def serialize_partial_fat(section: DictSection, ostream: BinaryIO, strings_in_names: bool = False) -> None:
    """Дамп секции со встроенными именами в поток.

    :param section: секция
    :param ostream: выходной поток
    :param strings_in_names: значения строковых параметров находятся в своем блоке или в блоке имен.
    :return:
    """

    inv_names = InvNames.of(section, strings_in_names)
    try:
        Names.build_stream(inv_names, ostream)
        BlockAdapter(BlockCon, inv_names, strings_in_names).build_stream(section, ostream)
    except (TypeError, ValueError, ct.ConstructError) as e:
        raise SerializeError(str(e))


def serialize_fat(section: DictSection, ostream: BinaryIO, strings_in_names: bool = False) -> None:
    try:
        ct.Byte.build_stream(BlkType.FAT, ostream)
    except ct.ConstructError as e:
        raise SerializeError(str(e))

    serialize_partial_fat(section, ostream, strings_in_names)


def serialize_fat_zst(section: DictSection, cctx: ZstdCompressor, ostream: BinaryIO, strings_in_names: bool = False) -> None:
    try:
        ct.Byte.build_stream(BlkType.FAT_ZST, ostream)
        fat_stream = BytesIO()
        serialize_fat(section, fat_stream, strings_in_names)
        zstd_data = cctx.compress(fat_stream.getvalue())
        ct.Prefixed(ct.Int24ul, ct.GreedyBytes).build_stream(zstd_data, ostream)

    except (ct.ConstructError, ZstdError) as e:
        raise SerializeError(str(e))


def compose_partial_slim(names: NamesSeq, istream: BinaryIO, *, top_level=None) -> DictSection:
    """
    Сборка секции из потока. Имена в списке.
    Входной поток не содержит первого байта 0x03.

    :param names: общие имена или строки
    :param istream: входной поток
    :return: секция
    """

    try:
        Names.parse_stream(istream)
        return BlockAdapter(BlockCon, names, top_level=top_level).parse_stream(
            istream, packed_parameters=top_level is not None)
    except (TypeError, ValueError, ct.ConstructError) as e:
        raise ComposeError(str(e))


def compose_slim(names: NamesSeq, istream: BinaryIO, *, top_level=None) -> DictSection:
    try:
        ct.Const(BlkType.SLIM, ct.Byte).parse_stream(istream)
    except ct.ConstructError as e:
        raise ComposeError(str(e))

    return compose_partial_slim(names, istream, top_level=top_level)


def compose_partial_slim_zst(names: NamesSeq, istream: BinaryIO, dctx: ZstdDecompressor, *, top_level=None) -> DictSection:
    try:
        zstd_stream = dctx.stream_reader(istream)
        return compose_partial_slim(names, zstd_stream, top_level=top_level)
    except ZstdError as e:
        raise ComposeError(str(e))


def compose_slim_zst(names: NamesSeq, istream: BinaryIO, dctx: ZstdDecompressor, *, top_level=None) -> DictSection:
    try:
        ct.Const(BlkType.SLIM_ZST, ct.Byte).parse_stream(istream)
    except ct.ConstructError as e:
        raise ComposeError(str(e))

    return compose_partial_slim_zst(names, istream, dctx, top_level=top_level)


def compose_slim_zst_dict(names: NamesSeq, istream: BinaryIO, dctx: ZstdDecompressor, *, top_level=None) -> DictSection:
    try:
        ct.Const(BlkType.SLIM_ZST_DICT, ct.Byte).parse_stream(istream)
    except ct.ConstructError as e:
        raise ComposeError(str(e))

    return compose_partial_slim_zst(names, istream, dctx, top_level=top_level)


def compose_partial_names(istream: BinaryIO) -> NamesSeq:
    """
    Сборка списка имен из потока.
    Входной поток не содержит идентификаторов карты и словаря (первые 40 байт).

    :param istream: входной поток
    :return: имена или строки
    :raises ComposeError: Ошибка при построении карты имен
    """

    try:
        return Names.parse_stream(istream)
    except (TypeError, ValueError, ct.ConstructError) as e:
        raise ComposeError(str(e))


class NamesFile(NamedTuple):
    table_digest: bytes
    dict_digest: bytes
    names: NamesSeq


# todo: NamesFileCon
def compose_names(istream: BinaryIO, dctx: ZstdDecompressor) -> NamesFile:
    """
    Сборка карты имен из входного потока.

    :param istream: входной поток
    :param dctx: декомпрессор
    :return: пространство имен для файла имен
    :raises ComposeError: ошибка при построении карты имен
    """

    try:
        table_digest = ct.stream_read(istream, 8)
        dict_digest = ct.stream_read(istream, 32)
        zstd_istream = dctx.stream_reader(istream)
        names = compose_partial_names(zstd_istream)
        return NamesFile(table_digest, dict_digest, names)
    except (ct.ConstructError, ZstdError) as e:
        raise ComposeError(str(e))


# todo: remove
def serialize_partial_slim(section: DictSection, inv_names: InvNames, ostream: BinaryIO) -> None:
    """Сборка секции с именами из отображения в поток.
    Отображение имен может расширяться.
    Все строковые параметры находятся в блоке имен.

    :param section: секция
    :param inv_names: отображение имя или строка => индекс
    :param ostream:
    :return:
    """

    try:
        Names.build_stream({}, ostream)
        BlockAdapter(BlockCon, inv_names, True, True).build_stream(section, ostream)
    except (TypeError, ValueError, ct.ConstructError) as e:
        raise SerializeError(str(e))


def serialize_slim(section: DictSection, inv_names: InvNames, ostream: BinaryIO) -> None:
    try:
        ct.Byte.build_stream(BlkType.SLIM, ostream)
    except ct.ConstructError as e:
        raise SerializeError(str(e))

    serialize_partial_slim(section, inv_names, ostream)


def serialize_slim_zst(section: DictSection, inv_names: InvNames, cctx: ZstdCompressor, ostream: BinaryIO) -> None:
    try:
        ct.Byte.build_stream(BlkType.SLIM_ZST, ostream)
        zstd_ostream = cctx.stream_writer(ostream)
        serialize_partial_slim(section, inv_names, zstd_ostream)
        zstd_ostream.flush(FLUSH_FRAME)
    except ZstdError as e:
        raise SerializeError(str(e))


def serialize_slim_zst_dict(section: DictSection, inv_names: InvNames, cctx: ZstdCompressor, ostream: BinaryIO) -> None:
    try:
        ct.Byte.build_stream(BlkType.SLIM_ZST_DICT, ostream)
        zstd_ostream = cctx.stream_writer(ostream)
        serialize_partial_slim(section, inv_names, zstd_ostream)
        zstd_ostream.flush(FLUSH_FRAME)
    except ZstdError as e:
        raise SerializeError(str(e))


# todo: remove
def serialize_partial_names(inv_names: NamesMap, ostream) -> None:
    """Сборка имен в поток."""

    try:
        Names.build_stream(inv_names, ostream)
    except (TypeError, ValueError, ct.ConstructError) as e:
        raise SerializeError(str(e))


def serialize_names(inv_names: NamesMap, dict_digest: bytes, cctx: ZstdCompressor, ostream: BinaryIO) -> None:
    """Сборка карты имен в поток.

    :param inv_names: таблица имен (name => index)
    :param dict_digest: идентификатор словаря
    :param cctx: компрессор
    :param ostream: выходной поток
    :raises SerializeError: ошибка при построении файла карты имен.
    """

    try:
        tmp = BytesIO()
        Names.build_stream(inv_names, tmp)
        # Алгоритм получения table_id я не знаю. Пусть будет 16 первых символов от sha1 дайджеста.
        buf = tmp.getbuffer()
        table_digest = sha1(buf).digest()[:8]
        ct.stream_write(ostream, table_digest, 8)
        ct.stream_write(ostream, dict_digest, 32)
        zstd_ostream = cctx.stream_writer(ostream)
        ct.stream_write(zstd_ostream, bytes(buf), len(buf))
        zstd_ostream.flush(FLUSH_FRAME)
    except (TypeError, ValueError, ct.ConstructError, ZstdError) as e:
        raise SerializeError(str(e))
