import sqlite3

paths = [
    r"C:\Users\ShriKrishna\Desktop\JNT\jobify\db.sqlite3",
    r"C:\Users\ShriKrishna\Desktop\JNT\Jobify-main\db.sqlite3",
    r"C:\Users\ShriKrishna\Downloads\Jobify-AI\Jobify-main\db.sqlite3",
]
tables = ["auth_user", "delivery_customer", "delivery_jobnotification", "delivery_appliedjob"]

for path in paths:
    print(path)
    con = sqlite3.connect("file:" + path + "?mode=ro", uri=True)
    for table in tables:
        try:
            count = con.execute(f"select count(*) from {table}").fetchone()[0]
        except sqlite3.Error:
            count = "table missing"
        print("   ", table, "=", count)
    con.close()