# SQLite 索引对照实验

使用 Python 3 运行，所需模块均来自标准库。从 `courses` 目录执行下列命令会生成一份新的测量结果。

```sh
python3 "数据库/课程论文/历史版本/论文复现实验/sqlite_benchmark.py" --out /tmp/sqlite-course-rerun.json
```

`results.json` 保存论文表 3 对应的原始计时和查询计划。脚本在临时目录创建数据库，退出时清理。三组使用相同的合成数据和查询，各在 64 个快照上与独立的 Python 广度优先遍历核对。每组计时 55 次预热后的查询。批量插入与提交只计时一次。查询计划和时间可能随 SQLite 版本及运行环境改变。
