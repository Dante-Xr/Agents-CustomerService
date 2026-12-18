# 旧文档迁移记录

`doc/` 是本次迁移的冻结输入：92 个源文件均保留原路径、原内容与 SHA-256，不会被重命名、删除或回写。

- [inventory.json](inventory.json) 记录每个源文件的路径、标题、版本、类型、行数、checkbox 数量与哈希。
- [migration-map.md](migration-map.md) 记录每个文件进入当前体系的位置或处置理由。
- `changes/archive/` 是历史摘要；其中的 `HIST-####` 不代表 GitHub Issue，也不能单独证明功能已完成。

旧 v0.2.5–v0.3.0 文档被登记为未来规划；旧 v0.1.0–v0.2.4 文档以历史资料归档。当前事实只以 [../specs/current.md](../specs/current.md) 为准。
