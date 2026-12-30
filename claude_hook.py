#!/usr/bin/env python3
"""Claude Code hook：把会话状态写到 $XDG_RUNTIME_DIR/dynamic-island/claude/，由 Dynamic Island 监听。

每个会话一个 JSON 文件，会话结束时删除。任何异常都静默退出，不影响 Claude Code。
"""
import json
import os
import re
import sys
import time

STATES = {
    'UserPromptSubmit': 'working',
    'Notification': 'waiting',
    'PostToolUse': 'working',
    'Stop': 'done',
    'StopFailure': 'error',
}


def state_dir():
    base = os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}'
    return os.path.join(base, 'dynamic-island', 'claude')


def claude_pid():
    """沿父进程向上找到 claude，岛据此清理异常退出的会话。"""
    pid = os.getppid()
    while pid > 1:
        with open(f'/proc/{pid}/stat') as fh:
            head, tail = fh.read().rsplit(')', 1)
        if head.split('(', 1)[1] == 'claude':
            return pid
        pid = int(tail.split()[1])
    return None


def main():
    data = json.load(sys.stdin)
    session = data.get('session_id', '')
    # sdk 开头的入口是脚本或后台调用，没有人在终端前等。
    if not re.fullmatch(r'[\w-]+', session) or os.environ.get('CLAUDE_CODE_ENTRYPOINT', '').startswith('sdk'):
        return
    event = data.get('hook_event_name')
    path = os.path.join(state_dir(), f'{session}.json')
    if event == 'SessionEnd':
        if os.path.exists(path):
            os.unlink(path)
        return
    if event not in STATES:
        return

    try:
        with open(path) as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        old = {}
    # 只用来表示“已确认，继续运行”，其余工具调用不必更新。
    if event == 'PostToolUse' and old.get('state') != 'waiting':
        return
    now = time.time()
    state = {
        'session': session, 'state': STATES[event], 'at': now,
        'started': now if event == 'UserPromptSubmit' else old.get('started'),
        'prompt': old.get('prompt', ''),
        # 会话中途 cd 会改变 cwd，项目目录则始终是启动时的位置。
        'cwd': os.environ.get('CLAUDE_PROJECT_DIR') or data.get('cwd', ''),
        'pid': claude_pid(),
        'screen': os.environ.get('GNOME_TERMINAL_SCREEN', '').rsplit('/', 1)[-1],
    }
    if event == 'UserPromptSubmit':
        state['prompt'] = ' '.join(str(data.get('prompt', '')).split())[:60]
    os.makedirs(state_dir(), mode=0o700, exist_ok=True)
    tmp = f'{path}.{os.getpid()}.tmp'
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as fh:
        json.dump(state, fh, ensure_ascii=False)
    os.replace(tmp, path)


if __name__ == '__main__':
    try:
        main()
    except Exception:  # hook 出错不能打断会话
        pass
