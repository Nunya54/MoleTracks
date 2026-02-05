from app import app, db, Person, Task
from datetime import datetime, timedelta


def seed():
    with app.app_context():
        db.create_all()
        print('DB initialized with tables')


if __name__ == '__main__':
    seed()
