# SPDX-License-Identifier: GPL-3.0-or-later
"""Query the sibling reconstruction data (reports/ghidra-typed-sibling/).

Source: the firewere personal archive (Nikon-derived decompile; adopted as
verified knowledge only — see docs/research/FIREWERE-SIBLING-RU.md).
  name ADDR [ADDR...]   best symbol: verified (296) over full names (2800+)
  callers ADDR [-d N]   static call tree upward (dedup edges, 96.7% coverage)
  callees ADDR [-d N]   call tree downward
  tasks                 34 stock tk_cre_tsk sites: caller -> entry
  messages [ID]         489 message ids: senders / waiters / refs
  irq                   35 IRQ registrations: intid -> dispatcher
Static candidates, not proofs; verify before patching.
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT/'reports/ghidra-typed-sibling'


def load():
    cg = json.load(open(DIR/'callgraph.json', encoding='utf8'))
    verified = json.load(open(DIR/'symbols-verified.json', encoding='utf8'))
    names = json.load(open(DIR/'symbols.json', encoding='utf8'))
    return cg, verified, names


def addr_key(x):
    x = int(x, 16) if isinstance(x, str) else x
    return f'{x:#010x}'


def display_name(key, nodes, verified, names):
    v = verified.get('functions', {}) if isinstance(verified, dict) else {}
    n = nodes.get(key, {})
    best = n.get('name', '?')
    if isinstance(names, dict):
        best = names.get(key, best)
    return best


def tree(key, direction, depth, nodes):
    out, seen, frontier = [], {key}, [(key, 0)]
    while frontier:
        k, d = frontier.pop()
        node = nodes.get(k)
        if not node:
            continue
        edges = node['callers'] if direction == 'up' else node['callees']
        for e in edges:
            ek = e if isinstance(e, str) else e[0]
            if ek in seen:
                continue
            seen.add(ek)
            out.append((d+1, ek))
            if d+1 < depth:
                frontier.append((ek, d+1))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('command', choices=('name', 'callers', 'callees', 'tasks', 'messages', 'irq'))
    p.add_argument('args', nargs='*')
    p.add_argument('-d', type=int, default=1)
    a = p.parse_args()
    cg, verified, names = load()
    nodes = {k if isinstance(k, str) else addr_key(k): v
             for k, v in (cg['nodes'].items() if isinstance(cg['nodes'], dict)
                          else ((n[0], n[1]) for n in cg['nodes']))}

    def emit(key):
        node = nodes.get(key)
        print(key, display_name(key, nodes, verified, names),
              f"in={node['in_degree']} out={node['out_degree']}" if node else '(not in graph)')

    if a.command == 'name':
        vmap = verified.get('functions', {}) if isinstance(verified, dict) else {}
        for x in a.args:
            key = addr_key(x)
            print(key, 'verified:', json.dumps(vmap.get(key), ensure_ascii=False)[:160])
            emit(key)
    elif a.command in ('callers', 'callees'):
        key = addr_key(a.args[0])
        emit(key)
        for d, ek in tree(key, 'up' if a.command == 'callers' else 'down', a.d, nodes):
            print('  '*d + ek, display_name(ek, nodes, verified, names))
    elif a.command == 'tasks':
        for t in cg['tasks']:
            print(t.get('task_name') or t.get('task_entry'), '<-',
                  t.get('caller_name') or t.get('caller'),
                  t.get('task_entry', ''), t.get('note') or '')
    elif a.command == 'messages':
        m = cg['messages']
        if a.args:
            for x in a.args:
                key = x if x.startswith('0x') else hex(int(x))
                print(key, json.dumps(m.get(key, 'not found'), ensure_ascii=False)[:400])
        else:
            for k, v in sorted(m.items(), key=lambda kv: int(kv[0], 16)):
                print(k, 'send:', len(v.get('senders', [])), 'wait:', len(v.get('waiters', [])),
                      'refs:', ','.join(v.get('refs', [])[:3]))
    elif a.command == 'irq':
        for r in cg['irq']:
            print(r['intid'], r.get('registrar_name'), '->', r.get('dispatcher_name'))


if __name__ == '__main__':
    main()
