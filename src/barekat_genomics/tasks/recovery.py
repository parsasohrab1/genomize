"""Run independently of the broker so outages cannot prevent reconciliation."""

import logging
import time

from barekat_genomics.core.database import SessionLocal
from barekat_genomics.services.delivery import sweep


def main():
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            with SessionLocal() as db:
                count = sweep(db)
                if count:
                    logging.info("Reconciled %d jobs", count)
        except Exception:
            logging.exception("Recovery cycle failed")
        time.sleep(30)


if __name__ == "__main__":
    main()
