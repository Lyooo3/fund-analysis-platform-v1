import pymysql

def create_database():
    connection = pymysql.connect(
        host='101.37.24.171',
        user='root',
        password='123456',
        charset='utf8mb4',
        cursorclass=pymysql.cursors.DictCursor
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("CREATE DATABASE IF NOT EXISTS fund_analysis_v1 DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            print("Database 'fund_analysis_v1' created or already exists.")
    finally:
        connection.close()

if __name__ == "__main__":
    create_database()
