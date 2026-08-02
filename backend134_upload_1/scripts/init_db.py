import models  # noqa: F401
from database import Base, engine


def main():
    Base.metadata.create_all(bind=engine)
    print("Database tables created or already present.")


if __name__ == "__main__":
    main()
