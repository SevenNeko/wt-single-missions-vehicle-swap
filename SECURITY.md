# 安全说明

## 这个工具会碰什么

- **只读**：游戏的 `mis.vromfs.bin` / `aces.vromfs.bin` / `lang.vromfs.bin`（同步数据包时）。
- **只写**：你指定的输出目录（默认 `<游戏目录>/UserMissions`）、工具目录下的  
  `data/`、`settings.json`、`generated.json`。
- **不写**：任何 `.vromfs.bin`、`aces.exe`、存档、注册表、系统目录。

工具不联网，不上传任何数据；exe 内不含自动更新。

## 发布包校验

每个 Release 附带 `SHA256SUMS.txt`。下载后建议核对：

```powershell
Get-FileHash .\1.0.0.zip -Algorithm SHA256
```

exe 未做代码签名，Windows SmartScreen 可能提示「未知发布者」；这是未签名程序的正常现象。
