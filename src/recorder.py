
import gzip
import json
from pathlib import Path
from datetime import datetime


DATA_DIR = Path("data/raw")
DATA_DIR.mkdir(parents=True, exist_ok=True)


class HourlyRecorder:

    def __init__(self):
        self.file = None
        self.current_hour = None

    def write(self, raw_message):

        # Get current local time
        now = datetime.now().astimezone()

        # Generate hourly filename
        hour = now.strftime("%Y-%m-%d_%H")

        # Create a new file if the hour has changed
        if hour != self.current_hour:

            self.close()

            filename = f"coinbase_btc_usd_{hour}.jsonl.gz"
            filepath = DATA_DIR / filename

            self.file = gzip.open(
                filepath,
                "at",
                encoding="utf-8"
            )

            self.current_hour = hour

            print(f"Recording to: {filepath}")

        # Create a record containing timestamp and raw message
        record = {
            "received_at": now.isoformat(),
            "raw_message": raw_message
        }

        # Write the record as one JSON line
        self.file.write(json.dumps(record) + "\n")

        # Flush data to disk
        self.file.flush()

    def close(self):

        if self.file is not None:
            self.file.close()
            self.file = None