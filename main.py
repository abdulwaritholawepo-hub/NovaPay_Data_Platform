import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gold_batch_loader.gold_merchant_batch import gold_merchant_batch_loader
from gold_batch_loader.gold_transaction_batch import transaction_batch_loader
def execution():
    gold_merchant_batch_loader()
    transaction_batch_loader()

if __name__ == "__main__":
    execution()
