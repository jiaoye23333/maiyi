"""Audit which fee functions are used where"""
with open(r'd:\自制工具\库存管理\OMDashboard\pages\02_📊_低库存水平费测算.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

print("=== sim_fees usage (T30-only rule - OLD) ===")
for i, line in enumerate(lines, 1):
    s = line.strip()
    if 'sim_fees(' in s and not s.startswith('def ') and not s.startswith('#'):
        ctx = ''
        for j in range(max(0,i-5), i):
            l = lines[j].strip()
            if l.startswith('def ') or l.startswith('with ') or l.startswith('# ==='):
                ctx = l[:60]
                break
        print(f'  L{i}: {s[:100]}  [ctx: {ctx}]')

print("\n=== sim_weekly usage (T30-only rule - OLD) ===")
for i, line in enumerate(lines, 1):
    s = line.strip()
    if 'sim_weekly(' in s and not s.startswith('def ') and not s.startswith('#'):
        ctx = ''
        for j in range(max(0,i-5), i):
            l = lines[j].strip()
            if l.startswith('def ') or l.startswith('with ') or l.startswith('# ==='):
                ctx = l[:60]
                break
        print(f'  L{i}: {s[:100]}  [ctx: {ctx}]')

print("\n=== sim_weekly_t30_t90 usage (BOTH<28 rule - CORRECT) ===")
for i, line in enumerate(lines, 1):
    s = line.strip()
    if 'sim_weekly_t30_t90(' in s and not s.startswith('def ') and not s.startswith('#'):
        ctx = ''
        for j in range(max(0,i-5), i):
            l = lines[j].strip()
            if l.startswith('def ') or l.startswith('with ') or l.startswith('# ==='):
                ctx = l[:60]
                break
        print(f'  L{i}: {s[:120]}  [ctx: {ctx}]')
