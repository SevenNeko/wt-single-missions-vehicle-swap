[更新记录](CHANGELOG.md)

~~大肥鱼协助制作~~

把 War Thunder **官方单机任务 / 战役**里写死的玩家载具，换成指定机型，并可选整套挂载组合。  
AI 编队、船只、目标、触发器、简报全部逐字节保留，任务名使用官方中文。

- **独立运行**：不需要启动游戏，也不依赖特定游戏版本或整合版。
- **内置数据包**：自带一份按当前版本生成的数据（任务原文 + 机型 + 挂载 + 中文名），开箱即可生成任务。
- **可同步**：游戏更新后，选择游戏目录点一次「同步数据包」，按当前版本重新生成。
- **产物干净**：只往 `UserMissions` 写一个 `.blk`；不碰任何 `.vromfs.bin`、存档和可执行文件。

当前内置数据：**幽灵 35 2.63.0.13**｜130 个空战任务｜1680 个机型｜1680 套挂载。

---

## 下载与安装

### 推荐：exe（不需要装 Python）

1. 下载 `1.0.2.zip` 并解压到任意目录（路径带中文也可以）。
2. 双击 `替换器.exe`。
3. 第一次启动会读取同目录 `_internal/data` 里的内置数据包，可直接生成任务。

`wtswap-cli.exe` 是同一份程序的命令行入口，排查问题或批量生成时用。

---

## 使用方法

1. **选任务**：左侧列表只列空战任务（含「太平洋战场」礼包战役）。搜索框支持中文名、文件名、机型。
2. **选载具**：右侧选要换成的机型；不选就是「原样导出」——只把任务搬进用户任务列表，机型与挂载一个不动。
3. **选挂载**：★ 是默认挂载，其余是该机型的全部组合，下方会显示每个挂点用了什么。
4. **改任务名**：输入框里是自动生成的中文显示名，可以随意改；下方实时显示最终文件名。
5. **选输出位置**：
   - 选了游戏目录 → 默认直接写进 `<游戏目录>/UserMissions`；
   - 没选游戏目录，或想放别处 → 选「自选目录」。
6. **生成**：左上「战斗 → 玩家自创任务」刷新。

同一任务可以生成多个机型 / 挂载变体，文件名带机型与挂载短名，不会互相覆盖。  
同名文件已存在时会先问你是否覆盖。

### 同步数据包

游戏大版本更新后：

1. 点「选择游戏目录」，选到包含 `mis.vromfs.bin` 的那一层；
2. 点「同步数据包」，等 1~3 分钟（1680 个机型的挂载要全部解析一遍）；
3. 完成后顶部会显示新的「数据：版本名 版本号」，列表按新版本刷新。

正式客户端与其他整合版都能作为数据来源——工具只读它们的三份归档，不写游戏目录。

---

## 已知限制

- **必须已拥有任务里选定的载具**。这是账号侧授权，任务文件无法声明或绕过；未拥有时会提示「解锁此任务条件，购买对应载具」。
- `*_killstreak`（陆战核弹机）无法使用：商城从不上架，也没有授权入口。它的核弹挂载估测只是触发器，没有实际效果。
- 真核弹挂载来自 `nt_` 前缀的核战冲突模式载具；要在普通任务里用，需要单独复制一份载具 `.blk` 并注册为新单位。
- AI 僚机能使用无制导火箭弹；能否使用炸弹与导弹尚未确认，估测可以使用。
- 部分机型在自定义任务里会出现机枪手视角错位，原因未知。
- 坦克 / 舰船任务不在支持范围（都是教学与基准图，没有战役价值），列表里已排除。

---

## 项目结构

```
app/
├── swap_app.py          启动器入口（薄壳，保持路径不变）
├── mission_swap.py      CLI 兼容入口
└── wtswap/
    ├── paths.py         源码 / exe 两种形态的路径定位
    ├── models.py        只读数据模型
    ├── errors.py        类型化错误 + 退出码
    ├── l10n.py          官方中文表
    ├── gamever.py       游戏版本号读取与大版本中文名对照
    ├── blkio/           唯一接触 vendor 与 zstandard 的边界
    ├── domain/          玩家槽位、挂载短名、输出命名
    ├── sources/         内置数据包 / 游戏归档两种数据源
    ├── service.py       查询、预览、生成、原子写、清单
    ├── export.py        归档 → 数据包（format 3）
    ├── cli.py
    └── gui/             tkinter 界面与自检
vendor/                  第三方 BLK 解析库（见 THIRD_PARTY_NOTICES.md）
data/                    内置数据包
packaging/               PyInstaller 入口与 spec
tests/                   单元测试与数据包契约测试
```

分层规则：`gui / cli → service → domain → sources → blkio`，只能向下依赖。  
`domain` 不读文件、不碰 `sys.path`；`blkio` 是唯一 import `vendor` 的地方。

---

## 开发

```bat
python -m pip install -e ".[dev]"
python -m pytest                      :: 41 项，含 130 个任务的玩家槽位校验与数据包契约
python app\swap_app.py --selftest      :: 无人工干预的界面冒烟
python build_exe.py                   :: 产出 dist\替换器\ 与 zip
```

数据包格式见 `data/meta.json`：

- `format`：当前为 3，格式不匹配会要求重新同步；
- `version_number` / `version_name`：游戏版本号（从归档头读取，如 `2.63.0.13`）与大版本中文名（如 `幽灵 35`，按版本号查 `gamever.py` 的对照表，导出时可用 `--version-name` 覆盖）；
- `pack_version`：按任务库归档日期生成（如 `2026.12.17`），跨机器可读；
- `preset_source`：`unit`，默认挂载取自单位定义里的 `_default`，不再依赖整合版 roster。

命令行常用：

```bat
wtswap --info
wtswap --list
wtswap --loadouts tornado_gr1
wtswap --mission gamedata/missions/singlemissions/britain/britain_channelbattles.blk ^
        --vehicle tornado_gr1 --preset tornado_gr1_1000lb_default --wing split --preview
wtswap --export-snapshot data --root "D:\Program Files\WarThunder"
```

---

## 许可

本项目代码以 MIT 发布，见 `LICENSE`。  
`vendor/` 下第三方组件版权归各自作者，来源与许可状态见 `THIRD_PARTY_NOTICES.md`。  
本项目与 Gaijin Entertainment 无关，不分发任何游戏资源；数据包只包含生成任务所需的公开字段与官方中文名。
