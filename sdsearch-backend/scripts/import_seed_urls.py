from pathlib import Path

from app.services.crawler_service import add_seeds


def main():
    path = Path(__file__).resolve().parents[1] / "resources" / "seed_urls.txt"
    urls = [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    print(f"Added {add_seeds(urls)['affected']} seed URLs.")


if __name__ == "__main__":
    main()
