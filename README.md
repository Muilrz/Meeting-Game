# Meeting Game 导师提交版（1229）

[查看提交报告](https://github.com/Muilrz/Meeting-Game/blob/5b8a816ee84e3f0456e06a04c7cb7ec7c9158ccb/MeetingGame_Submission_1209/01_TECHNICAL_REPORT.md) · [技术路线](https://github.com/Muilrz/Meeting-Game/blob/5b8a816ee84e3f0456e06a04c7cb7ec7c9158ccb/MeetingGame_Submission_1209/02_技术路线.pdf) · [下载全部 626 个文件](https://github.com/Muilrz/Meeting-Game/archive/5b8a816ee84e3f0456e06a04c7cb7ec7c9158ccb.zip)

本版以 `MeetingGame_Submission_1229.zip` 为准。压缩包里的目录名原为 `MeetingGame_Submission_1209/`，保持原样。报告标题为《动态协作中的亲社会行为倾向与团队协调机制设计》。后续预答辩材料沿用此版的实验范围、数据与结论，另行编辑。

## 版本与完整性

- [提交内容快照](https://github.com/Muilrz/Meeting-Game/tree/5b8a816ee84e3f0456e06a04c7cb7ec7c9158ccb) 为 `5b8a816ee84e3f0456e06a04c7cb7ec7c9158ccb`。快照仅包含原包解压后的内容。
- ZIP 原件共 17,572,141 字节，SHA-256 为 `45bea3eabb76c9491a9a9f4db545d2536d0807a6b852da1fa3f708ed076fa920`。
- `FILES.sha256` 记录原包内全部 626 个文件的哈希。原始日志共 540 局，18 个条件各 30 局，合计 30,942 个团队轮次和 106,436 张有效选票。
- 文件来源为本机下载目录中与会话附件同名、字节数一致的副本。附件端未取得独立哈希。

## 如何取回原件

上方的下载链接由 GitHub 重新打包，适合阅读和查阅代码。要恢复原 ZIP，请下载整个封存分支，解压后在含有 `restore.py` 的目录运行以下命令。只需 Python 3.8 或以上版本，无需联网。

```bash
python restore.py
```

脚本依次合并 `parts/` 中的六个分片，核对原件大小、SHA-256 和 626 个文件的内容，再写入原 ZIP。原件已存在时仅核验。分片、脚本和本说明均为封存时增加的辅助文件。

## 复现注意事项

原包的 ZIP 完整性检查通过。包内 `03_Replication/SHA256SUMS.txt` 沿用了先前复现版的清单，直接运行 `python reproduce.py check` 会在 `README.md` 处停止。626 条记录中，620 条在原路径上内容一致，另有以下六条路径差异。

| 原清单中的路径 | 提交包内的实际情况 |
| --- | --- |
| `README.md` | 复现目录内没有此文件 |
| `claude_analysis/behavior_dp.py`、`claude_analysis/common.py` | 两个文件位于 `els_analysis/`，各自哈希相同 |
| `docs/TECHNICAL_REPORT.md`、`docs/TECHNICAL_REPORT.pdf` | 提交报告在包顶层，内容有修改，仅提供 Markdown 版 |
| `docs/TECHNICAL_ROUTE.pdf` | 技术路线在包顶层，文件名为 `02_技术路线.pdf` |

需要运行旧清单对应的程序时，可单独下载[原复现分支的固定版本](https://github.com/Muilrz/Meeting-Game/archive/7b933ae77208400968bd3c0725c98cd364a29942.zip)。其中的报告与本次提交有差异。答辩引用以此处的提交报告为准。
