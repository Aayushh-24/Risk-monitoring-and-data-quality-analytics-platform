import sys
from streamlit.testing.v1 import AppTest

pages = [
    "dashboard/app.py",
    "dashboard/pages/1_Trigger_Monitoring.py",
    "dashboard/pages/2_Closure_Tracking.py",
    "dashboard/pages/3_Data_Quality.py",
    "dashboard/pages/4_Audit_Center.py",
]

any_fail = False
for p in pages:
    at = AppTest.from_file(p)
    at.run(timeout=90)
    if at.exception:
        any_fail = True
        print(f"\n=== FAIL: {p} ===")
        for e in at.exception:
            print(e.stack_trace[-1] if e.stack_trace else e.message)
            print(e.message)
    else:
        print(f"OK: {p}  ({len(at.get('tabs')) if at.get('tabs') else 0} tab groups)")

sys.exit(1 if any_fail else 0)
