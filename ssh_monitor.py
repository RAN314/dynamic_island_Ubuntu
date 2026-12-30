#!/usr/bin/env python3
"""记录最近的 SSH 连接，供 Dynamic Island 的 SSH 标签页使用。

常驻运行，直到标准输入关闭：
  标准输出：状态有变化时输出一行 JSON：{"hosts": [...]}，已按显示顺序排好。
  标准输入：每行一条 JSON 命令：
    {"cmd": "probe", "ids": [...]}             检测这些主机的 SSH 端口是否可达
    {"cmd": "rename", "id": ..., "name": ...}  设置备注名，空字符串表示清除
    {"cmd": "pin", "id": ...}                  切换置顶
    {"cmd": "hide", "id": ...}                 从列表移除，再次连接时会重新出现
主机以“用户名@地址:端口”区分。首次运行时从 ~/.ssh/config 和 bash 历史导入列表。
只读取主机信息，不读取私钥，也不修改 ~/.ssh。
"""
import glob
import json
import os
import re
import select
import shlex
import socket
import subprocess
import sys
import threading
import time

SCAN_SEC = 5
PROBE_TTL = 30
STORE = os.path.join(os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share'),
                     'dynamic-island', 'ssh.json')
CONFIG = os.path.expanduser('~/.ssh/config')
HISTORY = os.path.expanduser('~/.bash_history')

OPTS_WITH_ARG = set('BbcDEeFIiJLlmOopQRSWw')
SKIP_OPTS = set('GOQVW')  # 查询类调用，以及 ProxyJump 派生的转发进程
GIT_RE = re.compile(r'\bgit[- ](upload-pack|receive-pack|upload-archive)\b')
IP_RE = re.compile(r'^[\d.]+$|:')


def parse_args(args):
    """解析 ssh 参数，返回 (目标, 用户, 端口)；不是普通连接时返回 None。"""
    user = port = dest = None
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if not arg.startswith('-') or arg == '-':
            dest = arg
            break
        for n, ch in enumerate(arg[1:], 1):
            if ch in SKIP_OPTS:
                return None
            if ch in OPTS_WITH_ARG:
                val = arg[n + 1:]
                if not val:
                    val = args[i] if i < len(args) else ''
                    i += 1
                if ch == 'l':
                    user = val
                elif ch == 'p':
                    port = val
                break
    if not dest or GIT_RE.search(' '.join(args[i:])):
        return None
    if dest.startswith('ssh://'):
        dest = dest[6:].rstrip('/')
        m = re.match(r'^(.*):(\d+)$', dest)
        if m:
            dest, port = m.group(1), port or m.group(2)
    if '@' in dest:
        name, dest = dest.rsplit('@', 1)
        user = user or name
    if not dest or dest.startswith('-') or user == 'git':
        return None
    return dest, user, port


class Resolver:
    """用 ssh -G 展开别名，得到实际的用户、地址和端口。"""

    def __init__(self):
        self.cache = {}
        self.stamp = None

    def __call__(self, dest, user=None, port=None):
        stamp = mtime(CONFIG)
        if stamp != self.stamp:
            self.cache.clear()
            self.stamp = stamp
        key = (dest, user, port)
        if key not in self.cache:
            self.cache[key] = self.query(*key)
        return self.cache[key]

    @staticmethod
    def query(dest, user, port):
        cmd = ['ssh', '-G', *(['-l', user] if user else []), *(['-p', port] if port else []), '--', dest]
        try:
            out = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=3).stdout
        except (OSError, subprocess.SubprocessError):
            return None
        conf = {}
        for line in out.splitlines():
            k, _, v = line.partition(' ')
            conf.setdefault(k, v)
        if not conf.get('hostname') or conf.get('user') == 'git':
            return None
        return {
            'user': conf.get('user', ''), 'host': conf['hostname'], 'port': int(conf.get('port', 22)),
            'proxied': any(conf.get(k, 'none') != 'none' for k in ('proxyjump', 'proxycommand')),
        }


def mtime(path):
    try:
        return os.stat(path).st_mtime
    except OSError:
        return None


def host_id(r):
    return f"{r['user']}@{r['host']}:{r['port']}"


def config_aliases(path=CONFIG, depth=0):
    """列出 ssh 配置中不含通配符的 Host 名，保持文件顺序。"""
    out = []
    try:
        with open(path, errors='ignore') as fh:
            lines = fh.read().splitlines()
    except OSError:
        return out
    for line in lines:
        words = line.replace('=', ' ', 1).split()
        if len(words) < 2:
            continue
        if words[0].lower() == 'host':
            out += [w for w in words[1:] if not re.search(r'[*?!]', w)]
        elif words[0].lower() == 'include' and depth < 4:
            for pat in words[1:]:
                pat = os.path.join(os.path.dirname(CONFIG), os.path.expanduser(pat))
                for sub in sorted(glob.glob(pat)):
                    out += config_aliases(sub, depth + 1)
    return out


def history_targets():
    """bash 历史里 ssh 连接过的目标，最近的在前。"""
    out = []
    try:
        with open(HISTORY, errors='ignore') as fh:
            lines = fh.read().splitlines()
    except OSError:
        return out
    for line in reversed(lines):
        if not re.match(r'\s*ssh\s', line):
            continue
        try:
            target = parse_args(shlex.split(line)[1:])
        except ValueError:
            continue
        if target and target not in out:
            out.append(target)
    return out


def boot_time():
    with open('/proc/stat') as fh:
        return next(int(line.split()[1]) for line in fh if line.startswith('btime'))


def established_inodes():
    out = set()
    for path in ('/proc/net/tcp', '/proc/net/tcp6'):
        try:
            with open(path) as fh:
                next(fh)
                out |= {f[9] for f in map(str.split, fh) if f[3] == '01'}
        except (OSError, StopIteration):
            continue
    return out


def ssh_processes():
    """当前用户的 ssh 客户端进程：(pid, 参数, 启动时间)。"""
    uid, hz, boot = os.getuid(), os.sysconf('SC_CLK_TCK'), boot_time()
    for pid in filter(str.isdigit, os.listdir('/proc')):
        try:
            with open(f'/proc/{pid}/comm') as fh:
                if fh.read().strip() != 'ssh':
                    continue
            if os.stat(f'/proc/{pid}').st_uid != uid:
                continue
            with open(f'/proc/{pid}/cmdline', 'rb') as fh:
                args = fh.read().decode(errors='replace').rstrip('\0').split('\0')
            with open(f'/proc/{pid}/stat') as fh:
                start = int(fh.read().rsplit(')', 1)[1].split()[19])
            yield pid, args[1:], boot + start / hz
        except (OSError, IndexError, ValueError):
            continue


def has_socket(pid, inodes):
    try:
        for fd in os.listdir(f'/proc/{pid}/fd'):
            m = re.match(r'socket:\[(\d+)\]', os.readlink(f'/proc/{pid}/fd/{fd}'))
            if m and m.group(1) in inodes:
                return True
    except OSError:
        pass
    return False


def reachable(host, port):
    """收到 SSH 横幅才算在线；只看握手会被透明代理误导。"""
    try:
        with socket.create_connection((host, port), timeout=1.5) as s:
            s.settimeout(2)
            return s.recv(4).startswith(b'SSH')
    except OSError:
        return False


def sort_key(r):
    """已连接、在线、未检测、不在线依次排列；同一档内置顶优先，再按最近连接时间。"""
    tier = 0 if r['since'] else {True: 1, None: 2, False: 3}[r['online']]
    return tier, not r['pinned'], -(r['last'] or 0)


class Monitor:
    def __init__(self):
        self.resolve = Resolver()
        self.hosts = {}
        self.live = {}  # id -> 本次连接的开始时间
        self.online = {}  # id -> (是否在线, 检测时间)
        self.probing = set()
        self.wake_r, self.wake_w = os.pipe()
        self.config_stamp = None
        self.last_out = None
        try:
            with open(STORE) as fh:
                self.hosts = json.load(fh)['hosts']
        except (OSError, ValueError, KeyError):
            for target in history_targets():
                self.add(self.resolve(*target))

    def add(self, r, alias=None):
        """登记一台主机，返回其 id。"""
        if not r:
            return None
        hid = host_id(r)
        e = self.hosts.setdefault(hid, {
            'user': r['user'], 'host': r['host'], 'port': r['port'], 'alias': None, 'name': '',
            'pinned': False, 'hidden': False, 'last': None, 'seq': len(self.hosts),
        })
        if alias and (not e['alias'] or IP_RE.search(e['alias'])):
            e['alias'] = alias
        return hid

    def save(self):
        try:
            os.makedirs(os.path.dirname(STORE), exist_ok=True)
            tmp = STORE + '.tmp'
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as fh:
                json.dump({'hosts': self.hosts}, fh, ensure_ascii=False, indent=1)
            os.replace(tmp, STORE)
        except OSError:
            pass

    def import_config(self):
        stamp = mtime(CONFIG)
        if stamp == self.config_stamp:
            return False
        self.config_stamp = stamp
        aliases = config_aliases()
        for e in self.hosts.values():
            if e['alias'] not in aliases:
                e['alias'] = None
        for alias in aliases:
            self.add(self.resolve(alias), alias)
        return True

    def scan(self):
        """更新正在进行的连接，返回需要保存的变化。"""
        now, inodes, live = time.time(), None, {}
        for pid, args, start in ssh_processes():
            target = parse_args(args)
            r = target and self.resolve(*target)
            if not r:
                continue
            if inodes is None:
                inodes = established_inodes()
            # 经跳板机的连接没有自己的 TCP 套接字，只能按存活时间判断。
            if not has_socket(pid, inodes) and not (r['proxied'] and now - start > 10):
                continue
            hid = self.add(r)
            live[hid] = min(start, live.get(hid, start))
        changed = live.keys() != self.live.keys()
        for hid in live.keys() | self.live.keys():
            if (hid in live) != (hid in self.live):
                self.hosts[hid].update(last=now, hidden=False)
        self.live = live
        return changed

    def probe(self, ids):
        now = time.time()
        for hid in ids:
            e = self.hosts.get(hid)
            if not e or hid in self.live or hid in self.probing or now - self.online.get(hid, (0, 0))[1] < PROBE_TTL:
                continue
            self.probing.add(hid)
            threading.Thread(target=self.probe_one, args=(hid, e['host'], e['port']), daemon=True).start()

    def probe_one(self, hid, host, port):
        self.online[hid] = (reachable(host, port), time.time())
        self.probing.discard(hid)
        os.write(self.wake_w, b'x')

    def handle(self, line):
        """执行一条命令，返回是否需要保存。"""
        try:
            msg = json.loads(line)
            cmd = msg['cmd']
            if cmd == 'probe':
                self.probe(msg['ids'])
                return False
            e = self.hosts[msg['id']]
            if cmd == 'rename':
                e['name'] = str(msg['name']).strip()[:40]
            elif cmd == 'pin':
                e['pinned'] = not e['pinned']
            elif cmd == 'hide':
                e.update(hidden=True, pinned=False)
            else:
                return False
            return True
        except (ValueError, KeyError, TypeError):
            return False

    def emit(self):
        if self.probing:  # 等这一批检测完再输出，避免列表反复重排
            return
        rows = []
        for hid, e in sorted(self.hosts.items(), key=lambda kv: kv[1]['seq']):
            if e['hidden']:
                continue
            rows.append({
                **{k: e[k] for k in ('user', 'host', 'port', 'alias', 'name', 'pinned', 'last')},
                'id': hid, 'since': self.live.get(hid),
                'online': True if hid in self.live else self.online.get(hid, (None,))[0],
            })
        rows.sort(key=sort_key)
        out = json.dumps({'hosts': rows}, ensure_ascii=False)
        if out != self.last_out:
            self.last_out = out
            print(out, flush=True)

    def run(self):
        buf, next_scan = b'', 0
        while True:
            dirty = False
            if time.monotonic() >= next_scan:
                dirty = self.import_config()
                dirty |= self.scan()
                next_scan = time.monotonic() + SCAN_SEC
            if dirty:
                self.save()
            self.emit()
            ready, _, _ = select.select([0, self.wake_r], [], [], max(0, next_scan - time.monotonic()))
            if self.wake_r in ready:
                os.read(self.wake_r, 4096)
            if 0 in ready:
                data = os.read(0, 65536)
                if not data:
                    return
                *lines, buf = (buf + data).split(b'\n')
                if any([self.handle(line) for line in lines]):
                    self.save()


def self_test():
    assert parse_args(['cat@10.0.0.1']) == ('10.0.0.1', 'cat', None)
    assert parse_args(['-p', '2222', '-l', 'bob', 'box', 'ls']) == ('box', 'bob', '2222')
    assert parse_args(['-tp2222', '-oFoo=bar', 'a@b']) == ('b', 'a', '2222')
    assert parse_args(['-T', '-D', '40001', 'laptop', 'bash']) == ('laptop', None, None)
    assert parse_args(['ssh://a@b:2200']) == ('b', 'a', '2200')
    assert parse_args(['-W', '[b]:22', 'jump']) is None
    assert parse_args(['git@github.com', "git-upload-pack 'x'"]) is None
    assert parse_args(['me@host', "git-receive-pack 'x'"]) is None
    assert parse_args(['-V']) is None
    assert parse_args([]) is None
    row = lambda i, since=None, online=None, pinned=False, last=None: dict(
        id=i, since=since, online=online, pinned=pinned, last=last)
    rows = [row('off', online=False, pinned=True, last=9), row('new'), row('on', online=True, last=1),
            row('on-recent', online=True, last=5), row('on-pin', online=True, pinned=True), row('live', since=3, online=True)]
    assert [r['id'] for r in sorted(rows, key=sort_key)] == ['live', 'on-pin', 'on-recent', 'on', 'new', 'off']
    print('ssh_monitor self-test passed')


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        self_test()
    else:
        try:
            Monitor().run()
        except (KeyboardInterrupt, BrokenPipeError):
            pass
