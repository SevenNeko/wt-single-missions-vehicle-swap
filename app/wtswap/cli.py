"""命令行：保留 1.2.0 的全部参数与 JSON 字段，新增 --preview / --overwrite。

退出码：0 成功；2~9 对应 errors.SwapError 子类；1 其它错误。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, paths
from .console import force_utf8
from .errors import SwapError
from .models import KIND_AIR, BuildRequest
from .service import BuildService
from .sources.snapshot import SnapshotSource


def _emit(value) -> None:
    """直接写 UTF-8 字节：某些外壳把 stdout 设成 cp936，中文会抛编码错。"""
    raw = (json.dumps(value, ensure_ascii=False) + "\n").encode("utf-8")
    stream = getattr(sys.stdout, "buffer", None)
    if stream is not None:
        stream.write(raw)
        stream.flush()
    else:
        sys.stdout.write(raw.decode("utf-8", "replace"))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wtswap", description="替换器 · WT 单机任务载具替换器")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--root", "--game", dest="root", type=Path, default=None,
                        help="游戏目录；给了就用实时归档，不给则用内置数据包")
    parser.add_argument("--data", type=Path, default=None, help="数据包目录")
    parser.add_argument("--info", action="store_true", help="显示当前数据源")
    parser.add_argument("--export-snapshot", nargs="?", const="", default=None,
                        metavar="OUT", help="从游戏目录重新生成数据包")
    parser.add_argument("--version-name",
                        help="写进数据包的大版本中文名（默认按版本号查对照表）")
    parser.add_argument("--list", action="store_true", help="列出所有单机任务")
    parser.add_argument("--include-ground", action="store_true",
                        help="列表里包含坦克/舰船任务（默认排除）")
    parser.add_argument("--vehicles", metavar="KIND", help="列出可替换载具")
    parser.add_argument("--loadouts", metavar="MODEL", help="列出某机型的全部挂载")
    parser.add_argument("--kind", default=KIND_AIR, help="单位类型（当前只支持 armada）")
    parser.add_argument("--mission", help="任务条目路径")
    parser.add_argument("--vehicle", help="替换后的载具；不填则原样导出")
    parser.add_argument("--preset", help="挂载预设名")
    parser.add_argument("--wing", choices=("split", "keep"), default="split")
    parser.add_argument("--locname", help="自定义任务显示名")
    parser.add_argument("--force", action="store_true", help="允许使用清单外的载具")
    parser.add_argument("--stock", action="store_true",
                        help="按白板生成（applyAllMods=no）；默认按完全体（全部改装）")
    parser.add_argument("--overwrite", action="store_true", help="允许覆盖同名文件")
    parser.add_argument("--preview", action="store_true", help="只预览文件名与显示名，不写文件")
    parser.add_argument("--out", type=Path, default=None, help="输出目录")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出列表")
    parser.add_argument("--generated", action="store_true",
                        help="列出本工具生成过的文件（含是否还在、是否被改过）")
    parser.add_argument("--clean-generated", action="store_true",
                        help="按生成清单删除产物（还原）；被外部改过的默认保留")
    parser.add_argument("--delete-modified", action="store_true",
                        help="配合 --clean-generated：连被改过的文件也一起删")
    return parser


def main(argv: list[str] | None = None) -> int:
    force_utf8()
    args = _parser().parse_args(argv)

    try:
        if args.export_snapshot is not None:
            from .export import export_pack

            target = Path(args.export_snapshot) if args.export_snapshot else paths.default_data_dir()
            meta = export_pack(args.root, target,
                               log=lambda message: print(message, file=sys.stderr, flush=True),
                               version_name=args.version_name or "")
            _emit(meta)
            return 0

        if args.root:
            from .sources.archive import ArchiveSource

            source = ArchiveSource(args.root)
            service = BuildService(source, default_out=paths.game_user_missions(source.root))
        else:
            data = paths.find_data_dir(args.data)
            if data is None:
                from .errors import NoDataSource

                raise NoDataSource("没有找到内置数据包；请先执行一次 --export-snapshot。")
            source = SnapshotSource(data)
            service = BuildService(source, default_out=paths.default_out_dir())

        if args.info:
            _emit(service.source.info().to_dict())
        elif args.generated:
            rows = service.generated()
            if args.json:
                _emit(rows)
            else:
                for row in rows:
                    mark = "缺失" if not row["exists"] else ("已改" if row["modified"] else "完好")
                    print(f"{mark}  {row.get('created_at', ''):<20} "
                          f"{row.get('model', ''):<26} {row.get('output', '')}")
        elif args.clean_generated:
            result = service.clean_generated(keep_modified=not args.delete_modified)
            _emit(result)
            print(f"删除 {len(result['removed'])} 个；保留 {len(result['skipped'])} 个"
                  f"（被改过或用不了）；已缺失 {len(result['missing'])} 个",
                  file=sys.stderr)
        elif args.list:
            rows = service.missions(include_ground=args.include_ground)
            if args.json:
                _emit([row.to_dict() for row in rows])
            else:
                for row in rows:
                    print(f"{row.chapter:<16} {row.name_cn:<20} {row.file:<40} "
                          f"{row.model_cn:<24} {row.kind}")
        elif args.vehicles:
            rows = service.vehicles(args.vehicles)
            if args.json:
                _emit([row.to_dict() for row in rows])
            else:
                for row in rows:
                    print(f"{row.model:<34} {row.cn:<24} {row.weapons}")
        elif args.loadouts:
            rows = service.loadouts(args.loadouts, args.kind)
            if args.json:
                _emit([row.to_dict() for row in rows])
            else:
                for row in rows:
                    mark = "★" if row.default else " "
                    print(f"{mark} {row.name:<34} {row.label:<18} {' + '.join(row.slots) or '—'}")
        elif args.mission:
            request = BuildRequest(
                mission=args.mission, vehicle=args.vehicle, preset=args.preset,
                wing=args.wing, locname=args.locname,
                out_dir=args.out, allow_unknown=args.force, overwrite=args.overwrite,
                fully_upgraded=not args.stock)
            result = service.preview(request) if args.preview else service.build(request)
            _emit(result.to_dict())
        else:
            _parser().print_help()
        return 0
    except SwapError as error:
        payload = {"error": {"type": type(error).__name__, "title": error.title,
                             "message": error.message, "detail": error.detail}}
        _emit(payload)
        print(f"{error.title}：{error.message}", file=sys.stderr)
        return error.code
    except Exception as error:  # 兜底：给出类型与消息，不吞 traceback 以外的东西
        _emit({"error": {"type": type(error).__name__, "title": "未预期错误",
                         "message": str(error), "detail": ""}})
        print(f"未预期错误：{type(error).__name__}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
