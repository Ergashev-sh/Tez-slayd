"""Application entry point. Bot and web startup will be wired here."""

from src.config import settings


def main() -> None:
    print("Tez Slayd Bot project scaffold is ready.")
    print(f"Environment: {settings.APP_ENV}")


if __name__ == "__main__":
    main()
