import sqlite3

db_path = 'cryptodb.sqlite'
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

cursor.execute("PRAGMA table_info(bot_signals);")
columns = cursor.fetchall()
print("Table Schema (bot_signals):")
for col in columns:
    print(col)

conn.close()
