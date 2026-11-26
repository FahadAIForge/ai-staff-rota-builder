#!/usr/bin/env python3
"""Generate the 5 live-test payloads for the AI Staff Rota Builder from
rota-tests.json. Writes tests/test-a.json ... tests/test-e.json.
A normal week; B Sara unavailable Fri; C Bilal 36h already worked;
D Wed evening also needs a barista (Hina unavailable Wed); E Usman sick Wed.
"""
import json, copy, os

base = json.load(open('/home/hatch/workspace/linkedin/staged/2026-11-26-staff-rota/rota-tests.json'))
outdir = '/home/hatch/workspace/linkedin/staged/2026-11-26-staff-rota/tests'
os.makedirs(outdir, exist_ok=True)

def request(staff=None, demand=None):
    return {
        'staff': staff if staff is not None else base['staff'],
        'demand': demand if demand is not None else base['demand'],
        'rules': base['rules'],
        'week': base['week'],
    }

def staff_with(name, **changes):
    s = copy.deepcopy(base['staff'])
    for m in s:
        if m['name'] == name:
            m.update(changes)
    return s

def staff_without_day(name, day):
    s = copy.deepcopy(base['staff'])
    for m in s:
        if m['name'] == name:
            m['available'] = [d for d in m['available'] if d != day]
    return s

tests = {}
tests['a'] = request()
tests['b'] = request(staff=staff_without_day('Sara', 'Fri'))
tests['c'] = request(staff=staff_with('Bilal', hoursWorked=36))
d_dem = copy.deepcopy(base['demand'])
d_dem['coverage']['Wed']['evening'] = ['barista', 'cook', 'cashier']
tests['d'] = request(demand=d_dem)
tests['e'] = request(staff=staff_without_day('Usman', 'Wed'))

for k, v in tests.items():
    p = os.path.join(outdir, 'test-%s.json' % k)
    with open(p, 'w') as f:
        json.dump(v, f, indent=2)
    print('wrote', p)
