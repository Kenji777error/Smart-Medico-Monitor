import pymysql, getpass

pw = getpass.getpass("MySQL root password: ")
conn = pymysql.connect(host="localhost", user="root", password=pw)
with conn.cursor() as c:
    c.execute("DROP DATABASE IF EXISTS medication_monitoring")
    c.execute("CREATE DATABASE medication_monitoring "
              "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
conn.commit()
conn.close()
print("Database reset: medication_monitoring is now empty")