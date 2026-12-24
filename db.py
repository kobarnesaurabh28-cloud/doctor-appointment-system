import os
import pymysql

CFG = dict(host=os.getenv("DB_HOST", "localhost"), user=os.getenv("DB_USER", "root"),
           password=os.getenv("DB_PASSWORD", ""))
NAME = "medibook"

def connect(database=NAME):
    return pymysql.connect(**CFG, database=database, autocommit=True,
                           cursorclass=pymysql.cursors.DictCursor)

def query(sql, args=(), one=False):
    con = connect()
    try:
        with con.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchone() if one else cur.fetchall()
    finally:
        con.close()
