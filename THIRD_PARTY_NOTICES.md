# 第三方组件声明

`vendor/` 里的代码不是本项目作者编写的，按原样随包分发，未做修改（仅在上层
`app/wtswap/blkio/` 里对导入顺序与 Construct 参数做了兼容处理）。

| 路径 | 组件 | 用途 | 许可状态 |
| --- | --- | --- | --- |
| `vendor/python/construct` | [Construct](https://github.com/construct/construct) | 二进制结构解析 | MIT（上游声明） |
| `vendor/blk/src/blk` | `blk` BLK 格式读写库 | 任务 BLK 解码 / 序列化 | **待核实**：随宿主工具分发，目录内未附许可文件 |
| `vendor/asset-reader/archives.py` | vromfs 归档读取 | 读 `*.vromfs.bin` | **待核实**：同上 |

## 公开发布前的注意事项

1. `assets/icon.ico` 是游戏自带的商标素材，**不属于本项目 MIT 许可**，仅按使用者要求
   随发布包提供。原创图标保留在 `assets/icon-original.ico`，执行
   `python tools/make_icon.py` + 复制回 `icon.ico` 即可移除。
2. `blk` 与 `asset-reader` 的来源需要确认。如果上游有许可限制，公开发布时应：
   - 改为依赖 PyPI 上的同源包（若存在），或
   - 从发布包中移除这两个组件，只提供「由用户自行放入 vendor」的说明。
3. 本项目不分发任何游戏资源。数据包仅包含任务 BLK 的文本副本、机型代号、
   挂载预设名与官方中文名——这些是生成用户任务所必需的字段。
4. 本项目与 Gaijin Entertainment 无关，不代表其立场。

如果你是本仓库中某个组件的作者并希望调整署名或许可展示方式，请提 issue。
