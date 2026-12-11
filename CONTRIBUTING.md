# 插件投稿与发布

1. Fork 本仓库，在 `plugins/<插件标识>/` 新建目录。提交 `plugin.json`、清单引用的界面 JSON、可选的 PNG 图标，以及说明用途、使用入口、权限和兼容版本的 `README.md`。声明许可证并提交必要的可编辑源文件。
2. 写字机面板命令参考 [书写笔序预览](plugins/org.inkstruct.stroke-preview)，插件库设置入口参考 [书写压力变换](plugins/org.inkstruct.writing-pressure)。保持插件标识稳定，每次发布修改内容时递增插件版本。声明式插件包包含清单、界面 JSON 和可选图标。
3. 运行 `python tools/build_catalog.py`，在 InkStruct 用「导入插件…」测试 `dist/` 中生成的包。提交源码和有变化的目录文件，并在 PR 中说明测试结果。GitHub Actions 会重新核对 `catalog.json`、`catalog-v2.json`、包大小和 SHA-256。
4. 维护者审核 PR。合并后从该提交重新打包，将各版本包发布到本仓库同名标签的 GitHub Release。用目录中的下载地址和 SHA-256 核对发布文件。

发布标签采用 `<插件标识>-v<版本>`，资产名采用 `<插件标识>-<版本>.inkplugin`。已经公开的版本号和附件用于重现审核过的包。修改内容时发布新版本。

提交前可开 Issue 讨论设计或申请长期协作。投稿使用 Fork 和 PR，维护者统一发布。
