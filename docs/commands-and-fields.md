# 请求字段和参照关系

- `venue` 读取 city, seats，关联 无外部记录。示例请求 `{"ref": "hall-river", "city": "嘉禾", "seats": 420}`。
- `dictionary` 读取 surface, transposition, venue_key，关联 venues。示例请求 `{"ref": "alto-cn", "surface": "中音谱", "transposition": 0, "venue_key": "hall-river", "venues": "hall-river"}`。
- `rehearsal` 读取 day, section, request，关联 dictionaries。示例请求 `{"ref": "r-20261210", "day": "2026-12-10", "section": "alto", "request": "中音谱", "dictionaries": "alto-cn"}`。
- `request` 读取 performer, rehearsal_key, urgency，关联 rehearsals。示例请求 `{"ref": "take-001", "performer": "林笛", "rehearsal_key": "r-20261210", "urgency": 7, "rehearsals": "r-20261210"}`。
- `dispatch` 读取 request_key, locker, delivered，关联 requests。示例请求 `{"ref": "dispatch-001", "request_key": "take-001", "locker": "B-17", "delivered": true, "requests": "take-001"}`。
