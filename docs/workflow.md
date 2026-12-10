# 业务操作路径

分谱借阅口令 → 注有调名、声部及排练限制的取谱建议

| 接续来源 | 操作 | 可核验结果 |
|---|---|---|
| 上游登记 | `venue` | `{"rank": 1, "score": 100}` |
| venues | `dictionary` | `{"rank": 1, "score": 95}` |
| dictionaries | `rehearsal` | `{"rank": 1, "score": 86}` |
| rehearsals | `request` | `{"rank": 1, "score": 96}` |
| requests | `dispatch` | `{"rank": 1, "score": 100}` |

先执行 `python3 -m app demo`。示例会在临时数据库内重放当前结果、传入脏输入、撤回源记录、重新读取下游结果。`fixtures/desk.json` 可作为真实输入格式示例。
