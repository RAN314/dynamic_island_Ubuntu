#!/usr/bin/env python3
"""统计 Claude Code 最近 7 天每日的 token 用量，供 Dynamic Island 的 Claude 标签页使用。

输出一个 JSON 对象：
  "days": 从 6 天前到今天的 7 项，每项含 date 与 input / output / cache_write / cache_read。
数据来自 Claude Code 写在 ~/.claude/projects 下的会话日志，不联网、不读取登录凭据。
重复消息会去重；每个文件的解析结果按 (size, mtime) 缓存，刷新时只重新解析有变化的日志。
"""
import glob
import json
import os
import sys
import time
from datetime import datetime, timedelta

DAYS = 7
NAMES = ('input', 'output', 'cache_write', 'cache_read')
FIELDS = ('input_tokens', 'output_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens')
CACHE = os.path.join(os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'),
                     'dynamic-island', 'claude-usage.json')


def roots():
    dirs = [os.path.expanduser('~/.claude'), os.path.expanduser('~/.config/claude')]
    dirs += [d for d in os.environ.get('CLAUDE_CONFIG_DIR', '').split(',') if d]
    seen = []
    for d in dirs:
        p = os.path.realpath(os.path.join(d, 'projects'))
        if os.path.isdir(p) and p not in seen:
            seen.append(p)
    return seen


def parse_file(path):
    """Return {dedupe_key: [local_date, in, out, cache_write, cache_read]}."""
    entries = {}
    with open(path, 'rb') as fh:
        for raw in fh:
            if b'"output_tokens"' not in raw:
                continue
            try:
                row = json.loads(raw)
                msg = row.get('message') or {}
                usage = msg.get('usage')
                ts = row.get('timestamp')
                if not usage or not ts or msg.get('model') == '<synthetic>':
                    continue
                key = f"{msg.get('id')}:{row.get('requestId')}"
                day = datetime.fromisoformat(ts.replace('Z', '+00:00')).astimezone().date().isoformat()
                entries[key] = [day] + [int(usage.get(f) or 0) for f in FIELDS]
            except (ValueError, TypeError, AttributeError):
                continue
    return entries


def summarize(entries_by_file, today):
    dates = [(today - timedelta(days=n)).isoformat() for n in range(DAYS - 1, -1, -1)]
    out = {d: {'date': d, **dict.fromkeys(NAMES, 0)} for d in dates}
    seen = set()
    for entries in entries_by_file:
        for key, (day, *vals) in entries.items():
            if key in seen or day not in out:
                continue
            seen.add(key)
            for name, v in zip(NAMES, vals):
                out[day][name] += v
    return list(out.values())


def main():
    today = datetime.now().astimezone().date()
    cutoff = time.time() - 8 * 86400  # files untouched for 8 days hold nothing in the window
    try:
        with open(CACHE) as fh:
            cache = json.load(fh)
    except (OSError, ValueError):
        cache = {}

    fresh = {}
    for root in roots():
        for path in glob.glob(os.path.join(root, '**', '*.jsonl'), recursive=True):
            try:
                st = os.stat(path)
            except OSError:
                continue
            if st.st_mtime < cutoff:
                continue
            sig = [st.st_size, st.st_mtime]
            hit = cache.get(path)
            if hit and hit.get('sig') == sig:
                fresh[path] = hit
                continue
            try:
                fresh[path] = {'sig': sig, 'entries': parse_file(path)}
            except OSError:
                continue

    try:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        tmp = CACHE + '.tmp'
        with open(tmp, 'w') as fh:
            json.dump(fresh, fh)
        os.replace(tmp, CACHE)
    except OSError:
        pass

    json.dump({'days': summarize((v['entries'] for v in fresh.values()), today)}, sys.stdout)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--self-test':
        from datetime import date
        a = {'m1:r1': ['2026-12-10', 1, 2, 3, 4], 'm2:r2': ['2026-12-05', 10, 20, 30, 40],
             'm3:r3': ['2026-12-01', 99, 99, 99, 99]}
        b = {'m1:r1': ['2026-12-10', 1, 2, 3, 4]}  # duplicate across files (resumed session)
        s = summarize([a, b], date(2026, 12, 10))
        assert [d['date'] for d in s] == [f'2026-12-{n:02}' for n in range(4, 11)], s
        assert s[-1] == {'date': '2026-12-10', 'input': 1, 'output': 2, 'cache_write': 3, 'cache_read': 4}, s
        assert s[1] == {'date': '2026-12-05', 'input': 10, 'output': 20, 'cache_write': 30, 'cache_read': 40}, s
        assert sum(d['input'] for d in s) == 11, s
        print('claude_usage self-test passed')
    else:
        main()
