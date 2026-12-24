import pathlib, sys
sys.stdout.reconfigure(encoding='utf-8')

p = pathlib.Path('rust-backend/real.py')
t = p.read_text(encoding='utf-8')
assert '\r' not in t

BS = chr(92)
Q = chr(34)

# the broken text: one backslash before the quotes
broken = '#[system_call = ' + BS + Q + 'ui_push' + BS + Q + ']'
fixed = '#[system_call = ' + BS + BS + Q + 'ui_push' + BS + BS + Q + ']'
assert broken in t, 'broken form not found'
t = t.replace(broken, fixed, 1)

p.write_text(t, encoding='utf-8', newline='')
print('fixed real.py:', fixed)
