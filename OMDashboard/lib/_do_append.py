# Read the ps1 file and extract the python code, then append to the target
with open(r'd:\自制工具\库存管理\OMDashboard\pages\append_tabs.ps1', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the here-string content between $rest = @' and '@
start = content.find("$rest = @'") + len("$rest = @'")
end = content.rfind("'@")
py_code = content[start:end].strip()

# Remove the Add-Content and Write-Host lines at the end
if 'Add-Content' in py_code:
    py_code = py_code[:py_code.rfind('Add-Content')]

# Append to the target file
target = r'd:\自制工具\库存管理\OMDashboard\pages\02_📊_低库存水平费测算.py'
with open(target, 'a', encoding='utf-8') as f:
    f.write('\n')
    f.write(py_code)

print(f'Done - appended {len(py_code)} chars to {target}')
import os
print(f'File size now: {os.path.getsize(target)} bytes')
