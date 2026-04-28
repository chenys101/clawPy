import sys
from unittest.mock import MagicMock

class MockModule(MagicMock):
    pass

sys.modules['finshare'] = MockModule()
sys.modules['finshare.sources'] = MockModule()
sys.modules['finshare.core'] = MockModule()

import sqlite3
import pandas as pd
from datetime import datetime

# Create a mock database
conn = sqlite3.connect('test_mock.db')
conn.execute("CREATE TABLE daily_quotes (code TEXT, trade_date TEXT, close_price REAL)")
conn.execute("INSERT INTO daily_quotes VALUES ('000001', '2026-04-28', 10.0)")
conn.execute("INSERT INTO daily_quotes VALUES ('000001', '2026-04-27', 9.0)")
conn.execute("INSERT INTO daily_quotes VALUES ('000001', '2026-04-26', 8.0)")

conn.execute("INSERT INTO daily_quotes VALUES ('000002', '2026-04-28', 20.0)")
conn.execute("INSERT INTO daily_quotes VALUES ('000002', '2026-04-27', 15.0)")
conn.execute("INSERT INTO daily_quotes VALUES ('000002', '2026-04-26', 10.0)")
conn.commit()
conn.close()

sys.path.insert(0, '/workspace')
from stk.core.rps import RPSCalculator
calc = RPSCalculator('test_mock.db')
df = calc.calculate_all_stocks_rps(period=3, end_date='2026-04-28')
print(df)
