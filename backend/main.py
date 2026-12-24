from db.database import test_connection

if __name__ == "__main__":
    if test_connection():
        print("Connected to PostgreSQL successfully!")
