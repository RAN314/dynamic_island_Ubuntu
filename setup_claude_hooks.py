#!/usr/bin/env python3
"""在 Claude Code 用户设置中添加（或用 --remove 移除）Dynamic Island 的 hooks。

只追加自己的条目，不改动其他设置；写入前备份为 settings.json.bak-island-<时间>。
"""
import json
import os
import shutil
import sys
import time

SETTINGS = os.path.join(os.environ.get('CLAUDE_CONFIG_DIR') or os.path.expanduser('~/.claude'), 'settings.json')
MARK = 'dynamic-island@desktop/claude_hook.py'
# 结尾的 || true：脚本缺失时退出码为 2，会被 Claude Code 当成拦截，必须避免。
COMMAND = f'/usr/bin/python3 "$HOME/.local/share/gnome-shell/extensions/{MARK}" 2>/dev/null || true'
EVENTS = {
    'UserPromptSubmit': {},
    'Notification': {'matcher': 'permission_prompt|elicitation_dialog'},
    'PostToolUse': {'async': True},
    'Stop': {},
    'StopFailure': {},
    'SessionEnd': {},
}


def is_ours(group):
    return any(MARK in h.get('command', '') for h in group.get('hooks', []))


def update(settings, remove):
    hooks = settings.setdefault('hooks', {})
    for event in list(hooks):
        hooks[event] = [g for g in hooks[event] if not is_ours(g)]
        if not hooks[event]:
            del hooks[event]
    if not remove:
        for event, opts in EVENTS.items():
            hook = {'type': 'command', 'command': COMMAND, 'timeout': 5}
            if opts.get('async'):
                hook['async'] = True
            group = {'matcher': opts['matcher']} if 'matcher' in opts else {}
            hooks.setdefault(event, []).append({**group, 'hooks': [hook]})
    if not hooks:
        del settings['hooks']


def main():
    remove = sys.argv[1:] == ['--remove']
    if sys.argv[1:] and not remove:
        sys.exit(f'用法：{sys.argv[0]} [--remove]')
    path = os.path.realpath(SETTINGS)
    with open(path, encoding='utf-8') as fh:
        raw = fh.read()
    settings = json.loads(raw)
    update(settings, remove)
    first = next((line for line in raw.splitlines()[1:] if line.strip()), '  ')
    text = json.dumps(settings, ensure_ascii=False, indent=len(first) - len(first.lstrip()) or 2)

    backup = f'{path}.bak-island-{time.strftime("%Y%m%d%H%M%S")}'
    shutil.copy2(path, backup)
    tmp = f'{path}.island-tmp'
    mode = os.stat(path).st_mode & 0o777
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), 'w', encoding='utf-8') as fh:
        fh.write(text + ('\n' if raw.endswith('\n') else ''))
    os.replace(tmp, path)
    print(f'{"已移除" if remove else "已添加"} Dynamic Island 的 hooks。备份：{backup}')


if __name__ == '__main__':
    main()
