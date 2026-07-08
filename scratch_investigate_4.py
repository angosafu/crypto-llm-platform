import sqlite3

db = sqlite3.connect('cryptodb.sqlite')
cursor = db.cursor()

cursor.execute("SELECT component, score, description FROM bot_signal_scores WHERE signal_id=54140")
scores = cursor.fetchall()
print("Scores for Signal 54140:")
for s in scores:
    print(f"  {s[0]}: {s[1]} - {s[2]}")

db.close()
