import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from production_database.merchant_baseline_snapshot import (
    get_merchant_baseline_snapshot,
)

snapshot = get_merchant_baseline_snapshot()

print("Snapshot timestamp:", snapshot["snapshot_at"])
print("Merchant count:", len(snapshot["merchant_snapshot_list"]))

for merchant in snapshot["merchant_snapshot_list"]:
    print(
        merchant["merchant_id"],
        merchant["merchant_name"],
        merchant["event_sequence"],
    )
